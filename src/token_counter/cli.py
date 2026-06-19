"""CLI 入口：参数解析 + 主流程编排"""

from __future__ import annotations
import argparse
import sys
import json
import os
from pathlib import Path
from typing import Optional

from . import __version__
from .models import ModelEntry
from .config import load as load_config, save_default, default_models
from .counter import TokenCounter, sort_results, compute_stats
from .output import print_table, print_json, print_csv
from .utils import resolve_proxy_candidates, get_cache_dir


def build_parser() -> argparse.ArgumentParser:
    """构建参数解析器"""
    parser = argparse.ArgumentParser(
        prog="token-counter",
        description="多模型 Token 计数工具 — 计算文本在不同 HuggingFace 分词器下的 token 数量",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  token-counter --text "你好世界"
  token-counter --text "你好" --models gpt2,bert
  token-counter -f input.txt
  token-counter --init
  token-counter --list-models
  echo "你好" | token-counter
  token-counter --proxy 7890
  token-counter --backend python
  token-counter --version
  token-counter --file-ub image.png    # UB 模式：不校验文件类型
  token-counter --files-ub a.png,b.txt # files UB 模式
        """,
    )

    # ── 输入 ──
    parser.add_argument("--text", "-t", default="", help="要计数的文本")
    parser.add_argument("--file", "-f", default="", help="包含文本的文件路径")
    parser.add_argument("--file-ub", default="",
                        help="包含文本的文件路径（UB 模式：不校验文件类型，允许任何文件）")
    parser.add_argument("--files", default="",
                        help="逗号分隔的多个文件路径（对比模型在不同文件间的 token 差异）")
    parser.add_argument("--files-ub", default="",
                        help="逗号分隔的多个文件路径（UB 模式：不校验文件类型，允许任何文件）")

    # ── 模型 ──
    parser.add_argument("--models", "-m", default="",
                        help="逗号分隔的模型ID列表（支持 name@/path/to/tokenizer.json）")
    parser.add_argument("--extra-models", "-e", default="",
                        help="额外追加的模型（显示 Ex: 前缀，不替换默认列表）")
    parser.add_argument("--config", "-c", default="config.json",
                        help="配置文件路径（默认 config.json）")
    parser.add_argument("--list-models", "-l", action="store_true",
                        help="列出配置文件中的所有模型")

    # ── 输出 ──
    parser.add_argument("--server-json", action="store_true",
                        help="服务端友好 JSON 输出（压缩、含 error 字段、全局错误捕获）")
    parser.add_argument("--output", "-o", default="table",
                        choices=["table", "json", "csv"],
                        help="输出格式（默认 table，--json 优先）")
    parser.add_argument("--no-color", action="store_true",
                        help="禁用彩色输出（纯文本表格）")
    parser.add_argument("--show-tokens", action="store_true",
                        help="显示具体的 token 列表")
    parser.add_argument("--desc", action="store_true",
                        help="按 token 数量降序排列（默认升序）")
    parser.add_argument("--sort-by", default="count", choices=["count", "name"],
                        help="排序字段（默认 count）")

    # ── 缓存 ──
    parser.add_argument("--cache", default="",
                        help="模型缓存目录（默认 ~/.cache/token-counter）")
    parser.add_argument("--clean-cache", action="store_true",
                        help="清理缓存的 tokenizer 文件")
    parser.add_argument("--list-cache", action="store_true",
                        help="列出缓存中的模型")
    parser.add_argument("--cache-info", action="store_true",
                        help="查看缓存统计信息")

    # ── 网络 ──
    parser.add_argument("--proxy", default="",
                        help="HTTP 代理地址（如 http://127.0.0.1:7890，或纯端口 7890）")
    parser.add_argument("--jobs", type=int, default=1,
                        help="并发下载/计数数量（默认 1）")

    # ── 动作 ──
    parser.add_argument("--init", action="store_true",
                        help="生成默认配置文件")
    parser.add_argument("--version", "-v", action="store_true",
                        help="显示版本号")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    # ── 版本信息 ──
    if args.version:
        print(f"token-counter v{__version__}")
        return

    # ── 初始化配置 ──
    if args.init:
        err = save_default(args.config)
        if err:
            print(f"错误: {err}", file=sys.stderr)
            sys.exit(1)
        print(f"默认配置文件已生成: {args.config}")
        return

    # ── 缓存清理 ──
    cache_dir = get_cache_dir(args.cache or None)
    if args.clean_cache:
        ct = TokenCounter(cache_dir=str(cache_dir))
        ct.clean_cache()
        return

    # ── 加载配置 ──
    models_config, config_err = load_config(args.config)
    cfg_models = models_config  # 别名

    # ── 列出缓存 ──
    ct = TokenCounter(cache_dir=str(cache_dir))
    if args.list_cache:
        entries = ct.list_cache()
        if not entries:
            print("缓存为空")
            return
        print(f"缓存目录: {cache_dir}")
        print(f"{'模型':<40} {'大小':>10}")
        print("-" * 52)
        for e in entries:
            print(f"{e['model_id']:<40} {e['size_str']:>10}")
        return

    if args.cache_info:
        info = ct.cache_info()
        print(f"缓存目录: {cache_dir}")
        print(f"模型数量: {info['count']}")
        print(f"总大小:   {info['total_size_str']}")
        if info["entries"]:
            print()
            for e in info["entries"]:
                print(f"  {e['model_id']:<40} {e['size_str']:>10}")
        return

    if args.list_models:
        if not cfg_models:
            print("配置文件中没有模型。请编辑配置文件或使用 --models 参数指定。")
            return
        print("配置中的模型列表:")
        for i, m in enumerate(cfg_models):
            if m.local_path:
                print(f"  {i+1}. {m.name} (本地: {m.local_path})")
            else:
                print(f"  {i+1}. {m.name}")
        return

    # ── 代理 ──
    proxy_list: list[str] = []
    if args.proxy:
        proxy_list = resolve_proxy_candidates(args.proxy)

    # ── 解析模型列表 ──
    models: list[ModelEntry] = []

    if args.models:
        parts = [p.strip() for p in args.models.split(",") if p.strip()]
        for entry in parts:
            if "@" in entry:
                name, _, local = entry.partition("@")
                models.append(ModelEntry(name=name, local_path=local))
            else:
                models.append(ModelEntry(name=entry))
    elif cfg_models:
        models = cfg_models
    else:
        models = default_models()

    # ── 追加 extra-models ──
    if args.extra_models:
        parts = [p.strip() for p in args.extra_models.split(",") if p.strip()]
        for entry in parts:
            if "@" in entry:
                name, _, local = entry.partition("@")
                models.append(ModelEntry(name=f"Ex:{name}", local_path=local))
            else:
                models.append(ModelEntry(name=f"Ex:{entry}"))

    # ── 多文件模式 ──
    if args.files:
        file_list = [f.strip() for f in args.files.split(",") if f.strip()]
        _run_files_mode(args, file_list, models, proxy_list, cache_dir, ub_mode=False)
        return
    if args.files_ub:
        file_list = [f.strip() for f in args.files_ub.split(",") if f.strip()]
        _run_files_mode(args, file_list, models, proxy_list, cache_dir, ub_mode=True)
        return

    if not models:
        if args.server_json:
            _print_json_error("没有指定模型。请使用 --models 参数或编辑配置文件。")
            sys.exit(0)
        print("错误: 没有指定模型。请使用 --models 参数或编辑配置文件。", file=sys.stderr)
        sys.exit(1)

    # ── 文件校验 ──
    if args.file and not args.file_ub:
        from .utils import check_not_image
        try:
            check_not_image(args.file)
        except ValueError as e:
            if args.server_json:
                _print_json_error(str(e))
                sys.exit(0)
            print(f"错误: {e}", file=sys.stderr)
            sys.exit(1)

    # ── 获取输入文本 ──
    input_file = args.file_ub if args.file_ub else args.file
    input_text = _get_input(args.text, input_file)
    if not input_text:
        if args.server_json:
            _print_json_error("请提供文本（--text, --file 或通过 stdin 输入）")
            sys.exit(0)
        print("错误: 请提供文本（--text, --file 或通过 stdin 输入）", file=sys.stderr)
        print()
        parser.print_help()
        sys.exit(1)
        if args.server_json:
            _print_json_error("没有指定模型。请使用 --models 参数或编辑配置文件。")
            sys.exit(0)
        print("错误: 没有指定模型。请使用 --models 参数或编辑配置文件。", file=sys.stderr)
        sys.exit(1)

    # ── 代理 ──
    proxy_list: list[str] = []
    if args.proxy:
        proxy_list = resolve_proxy_candidates(args.proxy)

    # ── 执行计数 + 输出 ──
    if args.server_json:
        _run_json_mode(args, input_text, models, proxy_list, cache_dir)
        return

    ct = TokenCounter(
        cache_dir=str(cache_dir) if args.cache else None,
        proxy_list=proxy_list or None,
        jobs=args.jobs or 1,
    )

    results = ct.count_all(models, input_text)

    # ── 排序 ──
    ascending = not args.desc
    sort_results(results, ascending=ascending, by=args.sort_by or "count")

    # ── 输出 ──
    if args.output == "json":
        print_json(results, input_text, args.show_tokens)
    elif args.output == "csv":
        print_csv(results, args.show_tokens)
    else:
        print_table(results, input_text, args.show_tokens, no_color=args.no_color)

    # ── 检查错误 ──
    if any(r.error for r in results):
        sys.exit(1)


def _get_input(text: str, file: str) -> str:
    """三源输入：--text > --file > stdin"""
    if text:
        return text

    if file:
        try:
            return Path(file).read_text(encoding="utf-8")
        except Exception as e:
            print(f"读取文件失败: {e}", file=sys.stderr)
            sys.exit(1)

    # stdin 管道
    if not sys.stdin.isatty():
        try:
            return sys.stdin.read().strip()
        except Exception:
            pass

    return ""


def _print_json_compact(results: list, input_text: str) -> None:
    """输出压缩 JSON（--json 模式，全局错误捕获）"""
    stats = compute_stats(results)
    models_data: list[dict] = []
    for r in results:
        d: dict = {"name": r.model_name, "tokens": r.token_count}
        if r.error:
            d["error"] = r.error
        else:
            d["error"] = "OK"
        models_data.append(d)

    output = {
        "text": input_text,
        "models": models_data,
        "stats": {
            "min": stats.min_count,
            "max": stats.max_count,
            "avg": round(stats.avg_count, 1) if stats.total_models > 0 else 0,
            "total": stats.total_models,
        },
        "error": "OK",
    }
    print(json.dumps(output, separators=(",", ":"), ensure_ascii=False))


def _print_json_error(msg: str) -> None:
    """输出错误 JSON（--json 模式）"""
    output = {
        "models": [],
        "stats": {"min": 0, "max": 0, "avg": 0, "total": 0},
        "error": msg,
    }
    print(json.dumps(output, separators=(",", ":"), ensure_ascii=False))


def _run_json_mode(
    args: argparse.Namespace,
    input_text: str,
    models: list,
    proxy_list: list[str],
    cache_dir: str,
) -> None:
    """--json 模式：全局错误捕获，输出压缩 JSON"""
    try:
        ct = TokenCounter(
            cache_dir=str(cache_dir) if args.cache else None,
            proxy_list=proxy_list or None,
            jobs=args.jobs or 1,
        )

        results = ct.count_all(models, input_text)

        ascending = not args.desc
        sort_results(results, ascending=ascending, by=args.sort_by or "count")

        _print_json_compact(results, input_text)
    except Exception as e:
        _print_json_error(str(e))


def _run_files_mode(
    args: argparse.Namespace,
    file_list: list[str],
    models: list,
    proxy_list: list[str],
    cache_dir: str,
    ub_mode: bool = False,
) -> None:
    """多文件模式：对比模型在不同文件间的 token 差异"""
    from pathlib import Path
    from .models import Result
    from .output import print_file_matrix, print_file_matrix_json

    # 读取所有文件内容
    texts: dict[str, str] = {}
    read_errors: list[str] = []
    for fpath in file_list:
        try:
            if not ub_mode:
                from .utils import check_not_image
                check_not_image(fpath)
            texts[fpath] = Path(fpath).read_text(encoding="utf-8")
        except Exception as e:
            read_errors.append(f"{fpath}: {e}")

    if not texts:
        msg = "所有文件读取失败"
        if read_errors:
            msg += "\n" + "\n".join(f"  {e}" for e in read_errors)
        if args.server_json:
            _print_json_error(msg)
        else:
            print(f"错误: {msg}", file=sys.stderr)
        return

    if read_errors and not args.server_json:
        print("警告: 部分文件读取失败:", file=sys.stderr)
        for e in read_errors:
            print(f"  {e}", file=sys.stderr)

    # 对每个文件执行计数
    file_results: dict[str, list[Result]] = {}
    ct = TokenCounter(
        cache_dir=str(cache_dir) if args.cache else None,
        proxy_list=proxy_list or None,
        jobs=args.jobs or 1,
    )

    for fname, content in texts.items():
        results = ct.count_all(models, content)
        ascending = not args.desc
        sort_results(results, ascending=ascending, by=args.sort_by or "count")
        file_results[fname] = results

    if args.server_json:
        print_file_matrix_json(file_results, list(texts.keys()))
    else:
        print_file_matrix(file_results, list(texts.keys()), no_color=args.no_color)
