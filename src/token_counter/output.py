"""输出格式化：表格 / JSON / CSV"""

from __future__ import annotations
import json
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
