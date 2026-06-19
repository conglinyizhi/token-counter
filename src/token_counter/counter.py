"""核心引擎：下载、缓存、计数"""

from __future__ import annotations
import os
import sys
import json
from pathlib import Path
from typing import Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

from .models import ModelEntry, Result, Stats
from .utils import (
    get_cache_dir,
    get_endpoint,
    download_file_with_retry,
    tokenizer_cache_path,
)


class TokenizerNotFoundError(RuntimeError):
    """仓库中没有 tokenizer.json"""
    def __init__(self, download_id: str):
        super().__init__(f"仓库 {download_id} 中没有 tokenizer.json")
        self.download_id = download_id


from .i18n import get as _t

def _load_hint(name: str, **kwargs: str) -> str:
    """从 i18n 系统加载翻译文本"""
    stem = name.rsplit(".", 1)[0] if "." in name else name
    return _t(stem, **kwargs)



class TokenCounter:
    """多模型 Token 计数器"""

    def __init__(
        self,
        cache_dir: str | None = None,
        proxy_list: list[str] | None = None,
        jobs: int = 1,
    ):
        self.cache_dir = get_cache_dir(cache_dir)
        self.proxy_list = proxy_list or []
        self.jobs = jobs

    # ── 路径解析 ──────────────────────────────────────────

    def resolve_tokenizer_path(self, entry: ModelEntry) -> str:
        """返回 tokenizer.json 的本地路径（仅标准格式）"""
        if entry.local_path:
            p = Path(entry.local_path)
            if not p.exists():
                raise FileNotFoundError(f"本地 tokenizer 文件不存在: {entry.local_path}")
            return str(p)

        download_id = entry.hf_id or entry.name
        cached = tokenizer_cache_path(self.cache_dir, download_id)
        if cached.exists():
            return str(cached)

        cached.parent.mkdir(parents=True, exist_ok=True)
        url = f"{get_endpoint()}/{download_id}/resolve/main/tokenizer.json"
        tmp = cached.with_suffix(".tmp")

        try:
            download_file_with_retry(url, str(tmp), self.proxy_list)
            tmp.rename(cached)
            print(f"正在下载 {entry.name} 的 tokenizer...", file=sys.stderr)
            print(f"  -> 已缓存到 {cached}", file=sys.stderr)
            return str(cached)
        except RuntimeError as e:
            if tmp.exists():
                tmp.unlink()
            # 404 → tokenizer.json 不存在，调用者处理
            if "HTTP 404" in str(e):
                raise TokenizerNotFoundError(download_id)
            err_msg = str(e)
            if "401" in err_msg:
                hint = _load_hint(
                    "401.txt",
                    mid=download_id,
                    cache=str(cached),
                )
            else:
                hint = _load_hint(
                    "download_failed.txt",
                    mid=download_id,
                    cache=str(cached),
                )
            raise RuntimeError(
                f"下载 tokenizer 失败 ({download_id}): {err_msg}\n{hint}"
            ) from e
        except Exception as e:
            if tmp.exists():
                tmp.unlink()
            err_msg = str(e)
            if "401" in err_msg:
                hint = _load_hint(
                    "401.txt",
                    mid=download_id,
                    cache=str(cached),
                )
            else:
                hint = _load_hint(
                    "download_failed.txt",
                    mid=download_id,
                    cache=str(cached),
                )
            raise RuntimeError(
                f"下载 tokenizer 失败 ({download_id}): {err_msg}\n{hint}"
            ) from e

    # ── 单模型计数 ────────────────────────────────────────

    def count_token(self, entry: ModelEntry, text: str) -> Result:
        """对单个模型计数（自动选择最佳方式）"""
        display_name = entry.hf_id or entry.name

        # 1) 先尝试标准 tokenizer.json
        try:
            tokenizer_path = self.resolve_tokenizer_path(entry)
        except TokenizerNotFoundError:
            return self._count_token_fallback(entry, text, display_name)
        except Exception as e:
            return Result(model_name=display_name, error=str(e))

        # 2) 标准方式：用 tokenizers 库
        try:
            from tokenizers import Tokenizer
            tok = Tokenizer.from_file(tokenizer_path)
            enc = tok.encode(text)
            return Result(
                model_name=display_name,
                token_count=len(enc.ids),
                tokens=enc.tokens,
            )
        except Exception as e:
            return Result(
                model_name=display_name,
                error=f"分词失败: {e}",
            )

    def _count_token_fallback(self, entry: ModelEntry, text: str, display_name: str) -> Result:
        """备用路径：处理没有 tokenizer.json 的仓库（如 TikToken 模型）"""
        download_id = entry.hf_id or entry.name
        cached = tokenizer_cache_path(self.cache_dir, download_id)
        cached.parent.mkdir(parents=True, exist_ok=True)

        # 检查是否已缓存 tiktoken 模型
        tiktoken_model = cached.parent / "tiktoken.model"
        if tiktoken_model.exists():
            return self._load_cached_tiktoken(download_id, display_name, text, cached)

        # 1) 尝试 TikToken（tiktoken.model）
        try:
            return self._count_with_tiktoken(download_id, display_name, text, cached)
        except Exception as e:
            last_err = e

        # 2) 尝试 tokenizers.from_pretrained（标准 HF 格式但无 tokenizer.json）
        try:
            return self._count_with_pretrained(download_id, display_name, text, cached)
        except Exception:
            pass

        err_str = str(last_err)

        hint = f"无法加载分词器 ({download_id}): {last_err}\n"

        if "401" in err_str:
            hint += _load_hint(
                "401.txt",
                mid=download_id,
                cache=str(cached),
            )
        elif "tiktoken.model" in err_str or "tokenizer_config.json" in err_str:
            hint += _load_hint(
                "tiktoken.txt",
                mid=download_id,
                cache_dir=str(cached.parent),
            )
        else:
            hint += _load_hint(
                "offline.txt",
                mid=download_id,
                cache=str(cached),
            )

        return Result(
            model_name=display_name,
            error=hint,
        )
    def _load_cached_tiktoken(
        self, download_id: str, display_name: str, text: str, cached: Path
    ) -> Result:
        """从缓存加载 tiktoken 模型"""
        import tiktoken
        from tiktoken.load import load_tiktoken_bpe
        import json

        model_file = cached.parent / "tiktoken.model"
        config_file = cached.parent / "tokenizer_config.json"

        mergeable_ranks = load_tiktoken_bpe(str(model_file))
        with open(config_file, "r") as f:
            config = json.load(f)

        special_tokens = {}
        for token_id_str, token_info in config.get("added_tokens_decoder", {}).items():
            special_tokens[token_info["content"]] = int(token_id_str)

        pat_str = "|".join([
            r"""[\p{Han}]+""",
            r"""[^
\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}&&[^\p{Han}]]*[\p{Ll}\p{Lm}\p{Lo}\p{M}&&[^\p{Han}]]+(?i:'s|'t|'re|'ve|'m|'ll|'d)?""",
            r"""[^
\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}&&[^\p{Han}]]+[\p{Ll}\p{Lm}\p{Lo}\p{M}&&[^\p{Han}]]*(?i:'s|'t|'re|'ve|'m|'ll|'d)?""",
            r"""\p{N}{1,3}""",
            r""" ?[^\s\p{L}\p{N}]+[
]*""",
            r"""\s*[
]+""",
            r"""\s+(?!\S)""",
            r"""\s+""",
        ])

        enc = tiktoken.Encoding(
            name=download_id.replace("/", "--"),
            pat_str=pat_str,
            mergeable_ranks=mergeable_ranks,
            special_tokens=special_tokens,
        )

        token_ids = enc.encode(text)
        tokens = []
        for tid in token_ids[:1000]:
            try:
                tok_bytes = enc.decode_single_token_bytes(tid)
                tokens.append(tok_bytes.decode("utf-8", errors="replace"))
            except Exception:
                tokens.append(f"<{tid}>")

        return Result(
            model_name=display_name,
            token_count=len(token_ids),
            tokens=tokens,
        )

    def _count_with_tiktoken(
        self, download_id: str, display_name: str, text: str, cached: Path
    ) -> Result:
        """使用 tiktoken 库加载 TikToken 模型"""
        import tiktoken
        from tiktoken.load import load_tiktoken_bpe
        import json

        print(f"正在下载 {display_name} 的 tiktoken.model...", file=sys.stderr)

        # 下载 tiktoken.model
        tiktoken_url = f"{get_endpoint()}/{download_id}/resolve/main/tiktoken.model"
        model_file = cached.parent / "tiktoken.model"
        try:
            download_file_with_retry(tiktoken_url, str(model_file), self.proxy_list)
        except Exception:
            # 下载失败时清理不完整文件
            if model_file.exists():
                model_file.unlink()
            raise

        # 下载 tokenizer_config.json
        config_url = f"{get_endpoint()}/{download_id}/resolve/main/tokenizer_config.json"
        config_file = cached.parent / "tokenizer_config.json"
        try:
            download_file_with_retry(config_url, str(config_file), self.proxy_list)
        except Exception:
            # 下载失败时清理两个文件（tiktoken.model 可能已下载）
            if model_file.exists():
                model_file.unlink()
            if config_file.exists():
                config_file.unlink()
            raise

        # 加载 BPE 模型
        mergeable_ranks = load_tiktoken_bpe(str(model_file))

        # 解析配置
        with open(config_file, "r") as f:
            config = json.load(f)

        # 构建 special tokens
        added_tokens = config.get("added_tokens_decoder", {})
        special_tokens: dict[str, int] = {}
        for token_id_str, token_info in added_tokens.items():
            token_id = int(token_id_str)
            content = token_info["content"]
            special_tokens[content] = token_id

        # 从 tokenization_kimi.py 提取的 pat_str（同时支持 Kimi-K2.5/K2.7）
        pat_str = "|".join([
            r"""[\p{Han}]+""",
            r"""[^
\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}&&[^\p{Han}]]*[\p{Ll}\p{Lm}\p{Lo}\p{M}&&[^\p{Han}]]+(?i:'s|'t|'re|'ve|'m|'ll|'d)?""",
            r"""[^
\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}&&[^\p{Han}]]+[\p{Ll}\p{Lm}\p{Lo}\p{M}&&[^\p{Han}]]*(?i:'s|'t|'re|'ve|'m|'ll|'d)?""",
            r"""\p{N}{1,3}""",
            r""" ?[^\s\p{L}\p{N}]+[
]*""",
            r"""\s*[
]+""",
            r"""\s+(?!\S)""",
            r"""\s+""",
        ])

        # 创建 encoding
        enc = tiktoken.Encoding(
            name=download_id.replace("/", "--"),
            pat_str=pat_str,
            mergeable_ranks=mergeable_ranks,
            special_tokens=special_tokens,
        )

        # 编码
        token_ids = enc.encode(text)

        # 获取 token 字符串列表（用于 --show-tokens）
        tokens: list[str] = []
        for tid in token_ids[:1000]:  # 最多 1000 个
            try:
                tok_bytes = enc.decode_single_token_bytes(tid)
                tokens.append(tok_bytes.decode("utf-8", errors="replace"))
            except Exception:
                tokens.append(f"<{tid}>")



        return Result(
            model_name=display_name,
            token_count=len(token_ids),
            tokens=tokens,
        )


    def _count_with_pretrained(
        self, download_id: str, display_name: str, text: str, cached: Path
    ) -> Result:
        """使用 tokenizers.Tokenizer.from_pretrained 加载"""
        from tokenizers import Tokenizer

        print(f"  -> 尝试 from_pretrained 加载...", file=sys.stderr)

        # 设置环境变量
        old_http = os.environ.get("HTTP_PROXY")
        old_https = os.environ.get("HTTPS_PROXY")
        old_hf = os.environ.get("HF_ENDPOINT")
        env_changed = False

        try:
            endpoint = get_endpoint()
            if endpoint != "https://huggingface.co":
                os.environ["HF_ENDPOINT"] = endpoint
                env_changed = True
            if self.proxy_list:
                os.environ["HTTP_PROXY"] = self.proxy_list[0]
                os.environ["HTTPS_PROXY"] = self.proxy_list[0]
                env_changed = True

            tok = Tokenizer.from_pretrained(download_id)
            tok.save(str(cached))
            enc = tok.encode(text)
            return Result(
                model_name=display_name,
                token_count=len(enc.ids),
                tokens=enc.tokens,
            )
        finally:
            if env_changed:
                for key, old_val in [("HTTP_PROXY", old_http), ("HTTPS_PROXY", old_https), ("HF_ENDPOINT", old_hf)]:
                    if old_val:
                        os.environ[key] = old_val
                    else:
                        os.environ.pop(key, None)

    # ── 多模型计数 ────────────────────────────────────────

    def count_all(self, models: list[ModelEntry], text: str) -> list[Result]:
        """对配置中的所有模型进行 token 计数（支持并发）"""
        # 去重
        seen: set[tuple[str, str]] = set()
        unique: list[ModelEntry] = []
        for m in models:
            key = (m.name, m.local_path)
            if key not in seen:
                seen.add(key)
                unique.append(m)

        if self.jobs <= 1:
            return [self.count_token(m, text) for m in unique]

        # 并发
        results: list[Result] = []
        with ThreadPoolExecutor(max_workers=self.jobs) as pool:
            fut_map = {pool.submit(self.count_token, m, text): m for m in unique}
            for fut in as_completed(fut_map):
                results.append(fut.result())

        return results

    # ── 缓存管理 ──────────────────────────────────────────

    def clean_cache(self) -> None:
        """清理所有缓存"""
        if self.cache_dir.exists():
            import shutil
            shutil.rmtree(self.cache_dir)
            print("缓存已清理", file=sys.stderr)

    def list_cache(self) -> list[dict]:
        """列出缓存中的模型及其大小"""
        if not self.cache_dir.exists():
            return []

        entries: list[dict] = []
        for child in sorted(self.cache_dir.iterdir()):
            if child.is_dir() and child.name.startswith("models--"):
                # models--author--model 或 models--model-only
                rest = child.name[len("models--"):]  # "author--model" 或 "model-only"
                # 只替换第一个 "--" 为 "/"
                if "--" in rest:
                    author, _, model = rest.partition("--")
                    model_id = f"{author}/{model}"
                else:
                    model_id = rest
                tok_file = child / "tokenizer.json"
                size = tok_file.stat().st_size if tok_file.exists() else 0
                entries.append({
                    "model_id": model_id,
                    "size": size,
                    "size_str": self._format_size(size),
                })
        return entries

    def cache_info(self) -> dict:
        """缓存统计信息"""
        entries = self.list_cache()
        total = sum(e["size"] for e in entries)
        return {
            "count": len(entries),
            "total_size": total,
            "total_size_str": self._format_size(total),
            "entries": entries,
        }

    @staticmethod
    def _format_size(n: int) -> str:
        for unit in ("B", "KB", "MB", "GB"):
            if n < 1024:
                return f"{n:.1f} {unit}"
            n /= 1024
        return f"{n:.1f} TB"


# ── 排序与统计 ────────────────────────────────────────────

def sort_results(results: list[Result], ascending: bool = True, by: str = "count"):
    """排序（就地）"""
    def key_func(r: Result):
        has_err = r.error and r.error != "OK"
        if has_err:
            return (1, 0) if ascending else (-1, 0)
        return (0, r.token_count) if ascending else (0, -r.token_count)

    if by == "name":
        def key_func(r: Result):
            has_err = r.error and r.error != "OK"
            if has_err:
                return (1, "") if ascending else (-1, "")
            return (0, r.model_name) if ascending else (0, r.model_name)

    results.sort(key=key_func)


def compute_stats(results: list[Result]) -> Stats:
    """计算统计信息"""
    stats = Stats()
    total = 0
    count = 0
    for r in results:
        if r.error and r.error != "OK":
            stats.error_count += 1
            continue
        if count == 0 or r.token_count < stats.min_count:
            stats.min_count = r.token_count
        if count == 0 or r.token_count > stats.max_count:
            stats.max_count = r.token_count
        total += r.token_count
        count += 1

    stats.total_models = count
    stats.avg_count = total / count if count > 0 else 0.0
    return stats
