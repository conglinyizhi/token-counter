"""国际化支持：从 TOML 文件加载翻译，自动识别用户语言"""

from __future__ import annotations
import os
from pathlib import Path

_I18N_DIR = Path(__file__).parent
_cache: dict[str, dict[str, str]] | None = None


def _get_locale() -> str:
    """从环境变量获取用户语言，默认英文"""
    lang = (
        os.environ.get("LANGUAGE")
        or os.environ.get("LC_ALL")
        or os.environ.get("LANG")
        or ""
    ).lower()
    # zh_CN.UTF-8, zh-Hans-CN, zh 等
    if lang.startswith("zh"):
        return "zh_CN"
    return "en"


def _load() -> dict[str, dict[str, str]]:
    """加载所有语言的翻译表"""
    global _cache
    if _cache is not None:
        return _cache

    _cache = {}
    for fpath in sorted(_I18N_DIR.glob("*.toml")):
        locale = fpath.stem  # zh_CN, en
        data = _load_toml(fpath)
        _cache[locale] = data
    return _cache


def _load_toml(path: Path) -> dict[str, str]:
    """加载单个 TOML 文件"""
    import tomllib

    with open(path, "rb") as f:
        return tomllib.load(f)


def _norm_locale(locale: str) -> str:
    """规范化 locale 标识"""
    m = locale.lower().replace("-", "_")
    # zh_CN, zh_HK, zh_TW → zh_CN（暂不区分）
    if m.startswith("zh"):
        return "zh_CN"
    return "en"


def get(key: str, **kwargs: str) -> str:
    """获取当前语言的翻译文本

    查找链：当前 locale → en → "key not found"
    """
    locale = _norm_locale(_get_locale())
    table = _load()
    text = table.get(locale, {}).get(key)

    if text is None:
        # fallback 到英文
        text = table.get("en", {}).get(key)

    if text is None:
        return f"[{key} not found]"

    if kwargs:
        try:
            text = text.format(**kwargs)
        except KeyError as e:
            text = f"[翻译键缺失: {e}]"
    return text
