"""输出格式化：表格 / JSON / CSV"""

from __future__ import annotations
import json
import os
import sys
from typing import Optional
from rich.text import Text

from .models import Result, Stats


def print_table(
    results: list[Result],
    input_text: str,
    show_tokens: bool = False,
    no_color: bool = False,
) -> None:
    """以表格形式输出结果（含排名、统计、差异列）"""
    from rich.console import Console
    from rich.table import Table

    console = Console(no_color=no_color)

    # ── 摘要 ──
    input_label = _truncate(input_text, 60)
    console.print(f"文本: {input_label}")

    stats = _compute_stats(results)
    success = sum(1 for r in results if not r.error)
    total = len(results)
    console.print(f"模型数量: {total}（成功 {success}，失败 {total - success}）\n")

    # ── 主表格（含差异列） ──
    table = Table(show_header=True, header_style="bold cyan")
    table.add_column("#", style="dim", width=4)
    table.add_column("模型", min_width=20)
    table.add_column("Tokens", justify="right", min_width=8)
    table.add_column("差值", justify="right", min_width=12)

    rank = 0
    min_count = stats.min_count
    max_count = stats.max_count
    has_multiple = stats.total_models > 1 and min_count != max_count

    for r in results:
        if r.error:
            table.add_row("-", r.model_name, "[red]ERR![/red]", "")
        else:
            rank += 1
            if has_multiple:
                diff = r.token_count - min_count
                if diff == 0:
                    diff_str = "[green](最少)[/green]"
                    row_style = "green"
                elif r.token_count == max_count:
                    pct = diff / min_count * 100
                    diff_str = f"+{diff} (+{pct:.1f}%)"
                    row_style = "red"
                else:
                    pct = diff / min_count * 100
                    diff_str = f"+{diff} (+{pct:.1f}%)"
                    row_style = ""
            else:
                diff_str = ""
                row_style = ""
            table.add_row(str(rank), r.model_name, str(r.token_count), diff_str, style=row_style)

    console.print(table)

    # ── 统计信息 ──
    if stats.total_models > 0:
        console.print()
        console.print("[bold]统计:[/bold]")
        console.print(f"  最少: {stats.min_count} token")
        console.print(f"  最多: {stats.max_count} token")
        console.print(f"  平均: {stats.avg_count:.1f} token")
        if stats.max_count > stats.min_count and stats.total_models > 1:
            ratio = stats.max_count / stats.min_count
            console.print(f"  倍率: 最多是最少的 {ratio:.2f} 倍")

    # ── 错误详情 ──
    errors = [r for r in results if r.error]
    if errors:
        console.print("\n[bold red]错误详情:[/bold red]")
        for r in errors:
            text = Text()
            text.append(f"  [{r.model_name}] {r.error}")
            console.print(text)
    # ── 具体 token 列表 ──
    if show_tokens:
        console.print()
        for r in results:
            if not r.error and r.tokens:
                console.print(f"[bold]{r.model_name}[/bold] Tokens: {r.tokens}")


def print_json(results: list[Result], input_text: str, show_tokens: bool = False) -> None:
    """JSON 输出"""
    data: list[dict] = []
    for r in results:
        d = {"model_name": r.model_name, "token_count": r.token_count}
        if r.error:
            d["error"] = r.error
        if show_tokens and r.tokens:
            d["tokens"] = r.tokens
        data.append(d)

    output = {"text": input_text, "results": data}
    print(json.dumps(output, indent=2, ensure_ascii=False))


def print_csv(results: list[Result], show_tokens: bool = False) -> None:
    """CSV 输出"""
    import csv
    writer = csv.writer(sys.stdout)

    if show_tokens:
        writer.writerow(["model", "tokens", "error", "token_list"])
    else:
        writer.writerow(["model", "tokens", "error"])

    for r in results:
        row = [r.model_name, r.token_count if not r.error else "", r.error]
        if show_tokens:
            row.append(" ".join(r.tokens) if r.tokens else "")
        writer.writerow(row)


# ── 内部辅助 ──────────────────────────────────────────────

def _compute_stats(results: list[Result]) -> Stats:
    """计算统计信息"""
    from .counter import compute_stats
    return compute_stats(results)


def _truncate(s: str, max_len: int) -> str:
    if len(s) <= max_len:
        return s
    return s[: max_len - 3] + "..."


# ── 多文件模式 ──────────────────────────────────────────────

def _shorten_paths(paths: list[str]) -> list[str]:
    """缩短文件路径：去掉最长公共前缀，只显示差异部分"""
    if len(paths) <= 1:
        return [os.path.basename(p) for p in paths]
    try:
        common = os.path.commonpath(paths)
        # 去掉公共前缀
        short = []
        for p in paths:
            rel = os.path.relpath(p, common)
            # 如果 rel 以 .. 开头，说明 common 不是真正的公共前缀，回退到 basename
            if rel.startswith(".."):
                short.append(os.path.basename(p))
            else:
                short.append(rel)
        return short
    except ValueError:
        return [os.path.basename(p) for p in paths]


def print_file_matrix(
    file_results: dict[str, list[Result]],
    file_order: list[str],
    no_color: bool = False,
) -> None:
    """多文件矩阵表格：模型 × 文件（单元格级标色）"""
    from rich.console import Console
    from rich.table import Table

    console = Console(no_color=no_color)

    # 缩短文件名
    short_names = _shorten_paths(file_order)
    name_map = dict(zip(file_order, short_names))

    # 提取模型名
    first_results = file_results[file_order[0]] if file_order else []
    model_names = [r.model_name for r in first_results]

    total_models = len(model_names)
    total_files = len(file_order)
    console.print(f"多文件对比: {total_files} 个文件 × {total_models} 个模型\n")

    # 构建表格
    table = Table(show_header=True, header_style="bold cyan")
    table.add_column("模型", min_width=20)

    for fname in file_order:
        table.add_column(name_map[fname], justify="right", min_width=8)

    has_range = total_files > 1
    if has_range:
        table.add_column("极差", justify="right", min_width=8)

    # 逐行填充，单元格级标色
    for midx, mname in enumerate(model_names):
        cells: list[str] = [mname]
        values: list[int] = []

        # 先收集所有数值
        for fname in file_order:
            results = file_results[fname]
            r = results[midx] if midx < len(results) else None
            if r and not r.error:
                values.append(r.token_count)
            else:
                values.append(-1)  # 无效标记

        valid = [v for v in values if v >= 0]
        row_min = min(valid) if valid else None
        row_max = max(valid) if valid else None

        for idx, fname in enumerate(file_order):
            results = file_results[fname]
            r = results[midx] if midx < len(results) else None
            if r and not r.error:
                val = r.token_count
                if no_color:
                    cells.append(str(val))
                elif row_min == row_max:
                    cells.append(str(val))
                elif val == row_min:
                    cells.append(f"[green]{val}[/green]")
                elif val == row_max:
                    cells.append(f"[red]{val}[/red]")
                else:
                    cells.append(str(val))
            elif r and r.error:
                cells.append("[red]ERR[/red]")
            else:
                cells.append("-")

        if has_range:
            if valid:
                rng = max(valid) - min(valid)
                cells.append(str(rng))
            else:
                cells.append("-")

        table.add_row(*cells)

    console.print(table)


def print_file_matrix_json(
    file_results: dict[str, list[Result]],
    file_order: list[str],
) -> None:
    """多文件 JSON 输出"""
    first_results = file_results[file_order[0]] if file_order else []
    model_names = [r.model_name for r in first_results]

    models_data: list[dict] = []
    for midx, mname in enumerate(model_names):
        entry: dict = {"name": mname, "results": {}}
        for fname in file_order:
            results = file_results[fname]
            r = results[midx] if midx < len(results) else None
            if r and not r.error:
                entry["results"][fname] = r.token_count
            elif r and r.error:
                entry["results"][fname] = {"error": r.error}
            else:
                entry["results"][fname] = None
        models_data.append(entry)

    output = {
        "files": file_order,
        "models": models_data,
        "error": "OK",
    }
    print(json.dumps(output, separators=(",", ":"), ensure_ascii=False))


def _print_file_matrix_json(
    file_results: dict[str, list[Result]],
    file_order: list[str],
) -> None:
    """多文件 JSON 输出（--server-json 模式，带全局错误捕获）"""
    try:
        print_file_matrix_json(file_results, file_order)
    except Exception as e:
        output = {
            "files": file_order,
            "models": [],
            "error": str(e),
        }
        print(json.dumps(output, separators=(",", ":"), ensure_ascii=False))
