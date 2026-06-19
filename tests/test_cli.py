"""测试 CLI 参数解析"""

import pytest
from token_counter.cli import build_parser


class TestArgParser:
    """参数解析"""

    @pytest.fixture
    def parser(self):
        return build_parser()

    def test_text(self, parser):
        args = parser.parse_args(["--text", "hello world"])
        assert args.text == "hello world"

    def test_file(self, parser):
        args = parser.parse_args(["--file", "/tmp/test.txt"])
        assert args.file == "/tmp/test.txt"

    def test_files(self, parser):
        args = parser.parse_args(["--files", "a.txt,b.txt,c.txt"])
        assert args.files == "a.txt,b.txt,c.txt"

    def test_models(self, parser):
        args = parser.parse_args(["-m", "gpt2,deepseek-v3"])
        assert args.models == "gpt2,deepseek-v3"

    def test_model_with_local(self, parser):
        args = parser.parse_args(["-m", "gpt2@/path/to/model.json"])
        assert args.models == "gpt2@/path/to/model.json"

    def test_extra_models(self, parser):
        args = parser.parse_args(["-e", "custom@/tmp/m.json"])
        assert args.extra_models == "custom@/tmp/m.json"

    def test_output_json(self, parser):
        args = parser.parse_args(["--text", "hi", "--output", "json"])
        assert args.output == "json"

    def test_output_csv(self, parser):
        args = parser.parse_args(["--output", "csv"])
        assert args.output == "csv"

    def test_server_json(self, parser):
        args = parser.parse_args(["--server-json", "--text", "hi"])
        assert args.server_json is True

    def test_no_color(self, parser):
        args = parser.parse_args(["--no-color", "--text", "hi"])
        assert args.no_color is True

    def test_show_tokens(self, parser):
        args = parser.parse_args(["--show-tokens", "--text", "hi"])
        assert args.show_tokens is True

    def test_desc(self, parser):
        args = parser.parse_args(["--desc", "--text", "hi"])
        assert args.desc is True

    def test_sort_by_name(self, parser):
        args = parser.parse_args(["--sort-by", "name", "--text", "hi"])
        assert args.sort_by == "name"

    def test_proxy(self, parser):
        args = parser.parse_args(["--proxy", "10738"])
        assert args.proxy == "10738"

    def test_jobs(self, parser):
        args = parser.parse_args(["--jobs", "4", "--text", "hi"])
        assert args.jobs == 4

    def test_cache(self, parser):
        args = parser.parse_args(["--cache-info", "--text", "hi"])
        assert args.cache_info is True

    def test_list_models(self, parser):
        args = parser.parse_args(["--list-models"])
        assert args.list_models is True

    def test_version_flag(self, parser):
        """--version 参数应被解析为布尔标志"""
        args = parser.parse_args(["--version"])
        assert args.version is True

    def test_short_text(self, parser):
        args = parser.parse_args(["-t", "hello"])
        assert args.text == "hello"

    def test_short_file(self, parser):
        args = parser.parse_args(["-f", "test.txt"])
        assert args.file == "test.txt"

    def test_short_models(self, parser):
        args = parser.parse_args(["-m", "gpt2"])
        assert args.models == "gpt2"

    def test_short_output(self, parser):
        args = parser.parse_args(["-o", "json", "--text", "hi"])
        assert args.output == "json"

    def test_no_short_proxy(self, parser):
        """-p 不是有效的短参数（proxy 只有 --proxy）"""
        with pytest.raises(SystemExit):
            parser.parse_args(["-p", "7890"])
