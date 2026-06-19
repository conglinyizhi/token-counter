"""工具函数：代理解析、HTTP 下载、缓存管理"""

from __future__ import annotations
import os
import ssl
import sys
import urllib.request
import urllib.error
from pathlib import Path
from typing import Optional


# ── 代理语法糖 ────────────────────────────────────────────

def resolve_proxy_candidates(input_str: str) -> list[str]:
    """处理代理地址语法糖：
    - 纯数字（如 "7890"）→ ["http://127.0.0.1:7890", "http://localhost:7890"]
    - "host:port" → "http://host:port"
    - 完整 URL → 原样返回
    """
    s = input_str.strip()
    if not s:
        return []

    # 纯数字 → 端口号
    if s.isdigit():
        port = s
        return [
            f"http://127.0.0.1:{port}",
            f"http://localhost:{port}",
        ]

    # 不含协议 → 补 http://
    if not s.startswith(("http://", "https://")):
        s = "http://" + s

    return [s]


# ── HTTP 下载（支持代理） ─────────────────────────────────

def download_file(url: str, dest: str, proxy: str | None = None) -> None:
    """下载文件，可选代理（30 秒超时）"""
    proxy = proxy or os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")

    # 构建 opener
    handlers: list = []

    if proxy:
        from urllib.request import ProxyHandler
        # 确保 proxy 有协议前缀
        p = proxy.strip().rstrip("/")
        if not p.startswith(("http://", "https://")):
            p = "http://" + p
        proxy_support = ProxyHandler({
            "http": p,
            "https": p,
        })
        handlers.append(proxy_support)

    # 添加 HTTPS 上下文（不验证证书，兼容代理证书问题）
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    https_handler = urllib.request.HTTPSHandler(context=ctx)

    handlers.append(https_handler)
    opener = urllib.request.build_opener(*handlers)

    # 超时设置
    import socket
    socket.setdefaulttimeout(30)

    try:
        with opener.open(url) as resp:
            status = resp.status
            if status != 200:
                msg = {
                    401: "HTTP 401 (模型可能不存在或需要登录)",
                    403: "HTTP 403 (禁止访问)",
                    404: "HTTP 404 (模型可能不存在)",
                }.get(status, f"HTTP {status}")
                raise RuntimeError(msg)

            with open(dest, "wb") as f:
                f.write(resp.read())
    except urllib.error.HTTPError as e:
        msg = {
            401: "HTTP 401 — 需登录 HuggingFace 并签署模型协议后才能下载，详见 README 离线部署章节",
            403: "HTTP 403 (禁止访问)",
            404: "HTTP 404 (模型可能不存在)",
        }.get(e.code, f"HTTP {e.code}")
        raise RuntimeError(msg) from e


def download_file_with_retry(
    url: str,
    dest: str,
    proxy_list: list[str] | None = None,
) -> None:
    """使用多个代理按顺序尝试下载"""
    candidates = proxy_list or []

    if not candidates:
        # 无指定代理 → 直连（可能走环境变量）
        download_file(url, dest, proxy=None)
        return

    errors: list[str] = []
    for proxy in candidates:
        try:
            download_file(url, dest, proxy=proxy)
            return
        except Exception as e:
            errors.append(f"  [{proxy}] {e}")
            continue

    raise RuntimeError(
        "所有代理均无法连接：\n" + "\n".join(errors)
    )


# ── 缓存管理 ─────────────────────────────────────────────

def get_cache_dir(custom: str | None = None) -> Path:
    """获取缓存目录路径"""
    if custom:
        return Path(custom)
    return Path.home() / ".cache" / "token-counter"


def tokenizer_cache_path(cache_dir: Path, model_id: str) -> Path:
    """根据 model_id 计算缓存文件路径"""
    safe = model_id.replace("/", "--").replace(":", "--")
    return cache_dir / ("models--" + safe) / "tokenizer.json"


def get_endpoint() -> str:
    """获取 Hugging Face 镜像站地址"""
    return (os.environ.get("HF_ENDPOINT") or "https://huggingface.co").rstrip("/")


def format_size(n_bytes: int) -> str:
    """人性化显示文件大小"""
    for unit in ("B", "KB", "MB", "GB"):
        if n_bytes < 1024:
            return f"{n_bytes:.1f} {unit}"
        n_bytes /= 1024
    return f"{n_bytes:.1f} TB"


# ── 图片检测 ──────────────────────────────────────────────

_IMAGE_MAGIC: list[tuple[bytes, str]] = [
    (b"\x89PNG\r\n\x1a\n", "PNG"),
    (b"\xff\xd8\xff", "JPEG"),
    (b"GIF87a", "GIF"),
    (b"GIF89a", "GIF"),
    (b"BM", "BMP"),
    (b"\x00\x00\x01\x00", "ICO"),
    (b"II\x2a\x00", "TIFF"),
    (b"MM\x00\x2a", "TIFF"),
]


def _check_magic(path) -> str | None:
    """读取文件头 magic bytes，返回图片格式名或 None"""
    try:
        with open(path, "rb") as f:
            header = f.read(12)
    except Exception:
        return None

    for magic, fmt in _IMAGE_MAGIC:
        if header.startswith(magic):
            return fmt

    # WebP: RIFF + 4 bytes + WEBP
    if header.startswith(b"RIFF") and len(header) >= 12 and header[8:12] == b"WEBP":
        return "WebP"

    # AVIF / HEIC: ftyp box
    if len(header) >= 12 and header[4:8] == b"ftyp":
        brand = header[8:12]
        if brand in (b"avif", b"avis", b"av02"):
            return "AVIF"
        if brand in (b"heic", b"heix", b"hevc", b"hevx"):
            return "HEIC"

    return None


def is_image_file(path: Path | str) -> bool:
    """检测文件是否为图片（基于 magic bytes + 扩展名双重检查）"""
    p = Path(path)
    if not p.is_file():
        return False

    # 扩展名快速筛选
    ext = p.suffix.lower()
    image_exts = {
        ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp",
        ".ico", ".tiff", ".tif", ".avif", ".heic", ".heif",
        ".svg", ".raw", ".psd", ".ai",
    }
    ext_match = ext in image_exts

    # magic bytes 检测
    magic = _check_magic(p)
    if magic:
        return True

    # 扩展名匹配但 magic 未识别 → 仍可能是图片
    if ext_match:
        return True

    return False


def check_not_image(path: Path | str) -> None:
    """检查文件是否为图片，是则抛出 ValueError"""
    if is_image_file(path):
        fmt = _check_magic(path) or Path(path).suffix[1:].upper() or "图片"
        msg = (
            f"不支持图片文件（{fmt}），仅支持纯文本文件。"
            f"请使用 .txt 或源代码文件。"
        )
        raise ValueError(msg)
