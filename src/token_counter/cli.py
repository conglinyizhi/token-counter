"""CLI 入口：参数解析 + 主流程编排"""

from __future__ import annotations
import argparse
import sys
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
        """,
    )

    # ── 输入 ──
    parser.add_argument("--text", "-t", default="", help="要计数的文本")
    parser.add_argument("--file", "-f", default="", help="包含文本的文件路径")

    # ── 模型 ──
    parser.add_argument("--models", "-m", default="",
                        help="逗号分隔的模型ID列表（支持 name@/path/to/tokenizer.json）")
    parser.add_argument("--config", "-c", default="config.json",
                        help="配置文件路径（默认 config.json）")
    parser.add_argument("--list-models", "-l", action="store_true",
                        help="列出配置文件中的所有模型")

    # ── 输出 ──
    parser.add_argument("--output", "-o", default="table",
                        choices=["table", "json", "csv"],
                        help="输出格式（默认 table）")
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

    # ── 获取输入文本 ──
    input_text = _get_input(args.text, args.file)
    if not input_text:
        print("错误: 请提供文本（--text, --file 或通过 stdin 输入）", file=sys.stderr)
        print()
        parser.print_help()
        sys.exit(1)

    # ── 解析模型列表 ──
    models: list[ModelEntry] = []

    if args.models:
        # --models 优先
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

    if not models:
        print("错误: 没有指定模型。请使用 --models 参数或编辑配置文件。", file=sys.stderr)
        sys.exit(1)

    # ── 代理 ──
    proxy_list: list[str] = []
    if args.proxy:
        proxy_list = resolve_proxy_candidates(args.proxy)

    # ── 执行计数 ──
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
    output_fmt = args.output or "table"
    if output_fmt == "json":
        print_json(results, input_text, args.show_tokens)
    elif output_fmt == "csv":
        print_csv(results, args.show_tokens)
    else:
        print_table(results, input_text, args.show_tokens)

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
