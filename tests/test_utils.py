"""测试工具函数：代理解析、图片检测、缓存管理等"""

from pathlib import Path
import pytest
from token_counter.utils import (
    resolve_proxy_candidates,
    get_cache_dir,
    tokenizer_cache_path,
    get_endpoint,
    format_size,
    is_image_file,
    check_not_image,
)


class TestResolveProxy:
    """代理解析语法糖"""

    def test_pure_digit(self):
        """纯数字 → 127.0.0.1 + localhost"""
        result = resolve_proxy_candidates("7890")
        assert result == [
            "http://127.0.0.1:7890",
            "http://localhost:7890",
        ]

    def test_host_port(self):
        """host:port → 自动补 http://"""
        result = resolve_proxy_candidates("192.168.1.1:8080")
        assert result == ["http://192.168.1.1:8080"]

    def test_http_url(self):
        """完整 http URL 原样返回"""
        result = resolve_proxy_candidates("http://proxy.example.com:3128")
        assert result == ["http://proxy.example.com:3128"]

    def test_https_url(self):
        result = resolve_proxy_candidates("https://proxy.example.com:443")
        assert result == ["https://proxy.example.com:443"]

    def test_socks_url(self):
        """非 http 协议也会被补 http://，当前已知行为"""
        result = resolve_proxy_candidates("socks5://127.0.0.1:1080")
        # 当前实现会补 http:// 前缀
        assert result == ["http://socks5://127.0.0.1:1080"]

    def test_empty_string(self):
        assert resolve_proxy_candidates("") == []
        assert resolve_proxy_candidates("   ") == []

    def test_explicit_http(self):
        result = resolve_proxy_candidates("http://localhost:8080")
        assert result == ["http://localhost:8080"]


class TestGetCacheDir:
    """缓存目录"""

    def test_default(self, monkeypatch):
        monkeypatch.setattr(Path, "home", lambda: Path("/home/user"))
        assert get_cache_dir(None) == Path("/home/user/.cache/token-counter")

    def test_custom(self):
        assert get_cache_dir("/tmp/cache") == Path("/tmp/cache")


class TestTokenizerCachePath:
    """缓存路径计算"""

    def test_replace_slash(self):
        path = tokenizer_cache_path(Path("/cache"), "deepseek-ai/DeepSeek-V3")
        assert str(path) == "/cache/models--deepseek-ai--DeepSeek-V3/tokenizer.json"

    def test_no_slash(self):
        path = tokenizer_cache_path(Path("/cache"), "gpt2")
        assert str(path) == "/cache/models--gpt2/tokenizer.json"


class TestGetEndpoint:
    """镜像站地址"""

    def test_default(self, monkeypatch):
        monkeypatch.delenv("HF_ENDPOINT", raising=False)
        assert get_endpoint() == "https://huggingface.co"

    def test_mirror(self, monkeypatch):
        monkeypatch.setenv("HF_ENDPOINT", "https://hf-mirror.com")
        assert get_endpoint() == "https://hf-mirror.com"

    def test_mirror_strip(self, monkeypatch):
        monkeypatch.setenv("HF_ENDPOINT", "https://hf-mirror.com/")
        assert get_endpoint() == "https://hf-mirror.com"


class TestFormatSize:
    """文件大小格式化"""

    def test_bytes(self):
        assert format_size(500) == "500.0 B"

    def test_kb(self):
        assert format_size(1500) == "1.5 KB"

    def test_mb(self):
        assert format_size(2 * 1024 * 1024) == "2.0 MB"

    def test_gb(self):
        val = 3.5 * 1024 * 1024 * 1024
        assert format_size(int(val)) == "3.5 GB"


class TestImageDetection:
    """图片文件检测"""

    def test_png_magic(self, tmp_path):
        f = tmp_path / "evil.txt"
        f.write_bytes(b"\x89PNG\r\n\x1a\n" + b"padding")
        assert is_image_file(f) is True
        with pytest.raises(ValueError, match="不支持图片文件.*PNG"):
            check_not_image(f)

    def test_jpeg_magic(self, tmp_path):
        f = tmp_path / "data.bin"
        f.write_bytes(b"\xff\xd8\xff\xe0" + b"JFIF")
        assert is_image_file(f) is True

    def test_gif_magic(self, tmp_path):
        f = tmp_path / "test.gif"
        f.write_bytes(b"GIF89a" + b"data")
        assert is_image_file(f) is True

    def test_bmp_magic(self, tmp_path):
        f = tmp_path / "f.bmp"
        f.write_bytes(b"BM" + b"\x00" * 10)
        assert is_image_file(f) is True

    def test_webp_magic(self, tmp_path):
        f = tmp_path / "f.webp"
        f.write_bytes(b"RIFF\x00\x00\x00\x00WEBP" + b"data")
        assert is_image_file(f) is True

    def test_ico_magic(self, tmp_path):
        f = tmp_path / "f.ico"
        f.write_bytes(b"\x00\x00\x01\x00" + b"data")
        assert is_image_file(f) is True

    def test_tiff_le(self, tmp_path):
        f = tmp_path / "f.tiff"
        f.write_bytes(b"II\x2a\x00" + b"data")
        assert is_image_file(f) is True

    def test_tiff_be(self, tmp_path):
        f = tmp_path / "f.tif"
        f.write_bytes(b"MM\x00\x2a" + b"data")
        assert is_image_file(f) is True

    def test_avif_magic(self, tmp_path):
        f = tmp_path / "f.avif"
        f.write_bytes(b"\x00\x00\x00\x1cftypavif" + b"data")
        assert is_image_file(f) is True

    def test_heic_magic(self, tmp_path):
        f = tmp_path / "f.heic"
        f.write_bytes(b"\x00\x00\x00\x1cftypheic" + b"data")
        assert is_image_file(f) is True

    def test_extension_only(self, tmp_path):
        """仅有图片扩展名但 magic 不对，也判定为图片"""
        f = tmp_path / "fake.png"
        f.write_text("this is not a real png")
        assert is_image_file(f) is True

    def test_text_file_not_image(self, tmp_path):
        f = tmp_path / "readme.txt"
        f.write_text("hello world")
        assert is_image_file(f) is False

    def test_no_such_file(self, tmp_path):
        f = tmp_path / "nonexist.png"
        assert is_image_file(f) is False

    def test_check_not_image_ok(self, tmp_path):
        f = tmp_path / "code.py"
        f.write_text("print('hello')")
        check_not_image(f)  # should not raise

    def test_check_not_image_raises(self, tmp_path):
        f = tmp_path / "img.png"
        f.write_bytes(b"\x89PNG\r\n\x1a\n" + b"data")
        with pytest.raises(ValueError) as exc:
            check_not_image(f)
        assert "不支持图片文件" in str(exc.value)
        assert "PNG" in str(exc.value)
