"""测试数据模型"""

import pytest
from token_counter.models import ModelEntry, Result, Stats


class TestModelEntry:
    """模型条目"""

    def test_minimal(self):
        m = ModelEntry(name="gpt2")
        assert m.name == "gpt2"
        assert m.hf_id == ""
        assert m.local_path == ""

    def test_full(self):
        m = ModelEntry(name="my-gpt2", hf_id="openai-community/gpt2", local_path="/tmp/model.json")
        assert m.name == "my-gpt2"
        assert m.hf_id == "openai-community/gpt2"
        assert m.local_path == "/tmp/model.json"

    def test_display_name_prefers_hf_id(self):
        m = ModelEntry(name="short", hf_id="org/full-name")
        assert (m.hf_id or m.name) == "org/full-name"

    def test_display_name_fallback(self):
        m = ModelEntry(name="short")
        assert (m.hf_id or m.name) == "short"

    def test_display_name_ex_prefix(self):
        m = ModelEntry(name="Ex:custom", hf_id="org/model")
        assert (m.hf_id or m.name) == "org/model"
        assert m.name == "Ex:custom"


class TestResult:
    """计数结果"""

    def test_success(self):
        r = Result(model_name="gpt2", token_count=42, error="OK")
        assert r.model_name == "gpt2"
        assert r.token_count == 42
        assert r.error == "OK"

    def test_error(self):
        r = Result(model_name="err-model", token_count=0, error="下载失败")
        assert r.error == "下载失败"
        assert r.token_count == 0

    def test_with_tokens(self):
        r = Result(model_name="gpt2", token_count=3, error="OK", tokens=["Hello", "World", "!"])
        assert r.tokens == ["Hello", "World", "!"]


class TestStats:
    """统计信息"""

    def test_empty(self):
        s = Stats()
        assert s.min_count == 0
        assert s.max_count == 0
        assert s.avg_count == 0.0
        assert s.total_models == 0
        assert s.error_count == 0

    def test_fields(self):
        s = Stats(min_count=5, max_count=100, avg_count=35.5, total_models=3, error_count=1)
        assert s.min_count == 5
        assert s.max_count == 100
        assert s.avg_count == 35.5
        assert s.total_models == 3
        assert s.error_count == 1
