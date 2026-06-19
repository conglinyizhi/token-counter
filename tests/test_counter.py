"""测试计数器核心逻辑"""

import pytest
from pathlib import Path
from token_counter.counter import TokenCounter, compute_stats, sort_results
from token_counter.models import ModelEntry, Result


class TestComputeStats:
    """统计计算"""

    def test_normal(self):
        results = [
            Result(model_name="a", token_count=10, error="OK"),
            Result(model_name="b", token_count=20, error="OK"),
            Result(model_name="c", token_count=30, error="OK"),
        ]
        stats = compute_stats(results)
        assert stats.min_count == 10
        assert stats.max_count == 30
        assert stats.avg_count == 20.0
        assert stats.total_models == 3
        assert stats.error_count == 0

    def test_with_errors(self):
        results = [
            Result(model_name="a", token_count=10, error="OK"),
            Result(model_name="b", token_count=0, error="下载失败"),
        ]
        stats = compute_stats(results)
        assert stats.min_count == 10
        assert stats.max_count == 10
        assert stats.avg_count == 10.0
        assert stats.total_models == 1
        assert stats.error_count == 1

    def test_all_errors(self):
        results = [
            Result(model_name="a", token_count=0, error="失败"),
            Result(model_name="b", token_count=0, error="失败"),
        ]
        stats = compute_stats(results)
        assert stats.min_count == 0
        assert stats.max_count == 0
        assert stats.avg_count == 0.0
        assert stats.total_models == 0
        assert stats.error_count == 2

    def test_empty(self):
        stats = compute_stats([])
        assert stats.min_count == 0
        assert stats.max_count == 0
        assert stats.avg_count == 0.0
        assert stats.total_models == 0
        assert stats.error_count == 0


class TestSortResults:
    """结果排序"""

    def test_sort_by_count_asc(self):
        results = [
            Result(model_name="b", token_count=20, error="OK"),
            Result(model_name="a", token_count=10, error="OK"),
        ]
        sort_results(results, ascending=True, by="count")
        assert results[0].model_name == "a"
        assert results[1].model_name == "b"

    def test_sort_by_count_desc(self):
        results = [
            Result(model_name="a", token_count=10, error="OK"),
            Result(model_name="b", token_count=20, error="OK"),
        ]
        sort_results(results, ascending=False, by="count")
        assert results[0].model_name == "b"
        assert results[1].model_name == "a"

    def test_sort_by_name(self):
        results = [
            Result(model_name="z", token_count=10, error="OK"),
            Result(model_name="a", token_count=20, error="OK"),
        ]
        sort_results(results, ascending=True, by="name")
        assert results[0].model_name == "a"
        assert results[1].model_name == "z"

    def test_errors_last(self):
        results = [
            Result(model_name="ok", token_count=10, error="OK"),
            Result(model_name="bad", token_count=0, error="失败"),
        ]
        sort_results(results, ascending=True, by="count")
        assert results[0].model_name == "ok"
        assert results[1].error == "失败"

    def test_empty_list(self):
        sort_results([])

    def test_single(self):
        results = [Result(model_name="a", token_count=5, error="OK")]
        sort_results(results, ascending=True, by="count")
        assert len(results) == 1

    def test_asc_desc_consistency(self):
        results = [
            Result(model_name="a", token_count=3, error="OK"),
            Result(model_name="b", token_count=1, error="OK"),
            Result(model_name="c", token_count=2, error="OK"),
        ]
        sort_results(results, ascending=True, by="count")
        assert results[0].token_count == 1
        assert results[1].token_count == 2
        assert results[2].token_count == 3

        sort_results(results, ascending=False, by="count")
        assert results[0].token_count == 3
        assert results[1].token_count == 2
        assert results[2].token_count == 1


class TestTokenizerPath:
    """tokenizer 路径解析"""

    def test_local_path_exists(self, tmp_path):
        model_file = tmp_path / "model.json"
        model_file.write_text('{"model_type": "gpt2"}')
        ct = TokenCounter(cache_dir=str(tmp_path / "cache"))
        entry = ModelEntry(name="local", local_path=str(model_file))
        result = ct.resolve_tokenizer_path(entry)
        assert result == str(model_file)

    def test_local_path_not_exists(self):
        ct = TokenCounter(cache_dir="/tmp/cache")
        entry = ModelEntry(name="local", local_path="/tmp/nonexist_model.json")
        with pytest.raises(FileNotFoundError, match="本地 tokenizer 文件不存在"):
            ct.resolve_tokenizer_path(entry)


class TestCountFallback:
    """TikToken 回退路径测试"""

    def test_unknown_model_fallback(self):
        """不存在的模型应给出错误而非崩溃（mock 网络请求避免卡顿）"""
        from unittest.mock import patch

        with patch("token_counter.counter.download_file_with_retry") as mock_dl:
            mock_dl.side_effect = RuntimeError("连接超时")
            ct = TokenCounter(cache_dir="/tmp/cache")
            entry = ModelEntry(name="nonexistent-model")
            results = ct.count_all([entry], "hello")
            assert len(results) == 1
            assert results[0].error != "OK"
            assert results[0].token_count == 0
