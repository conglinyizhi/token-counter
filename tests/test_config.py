"""测试配置加载"""

import json
import pytest
from pathlib import Path
from token_counter.config import load, save_default


class TestConfig:
    """配置加载"""

    def test_load_json(self, tmp_path):
        cfg = tmp_path / "config.json"
        cfg.write_text(json.dumps({
            "models": [
                {"name": "gpt2", "hf_id": "openai-community/gpt2"},
            ],
            "proxy": "7890",
        }))
        models, proxy = load(str(cfg))
        assert len(models) == 1
        assert models[0].name == "gpt2"
        assert models[0].hf_id == "openai-community/gpt2"
        # proxy 字段当前不被 load 读取
        assert proxy == ""

    def test_config_not_found(self, tmp_path):
        """不存在的配置文件返回空列表，proxy 为错误提示"""
        path = str(tmp_path / "nonexist.json")
        models, proxy = load(path)
        assert models == []
        assert "配置文件不存在" in proxy

    def test_invalid_json(self, tmp_path):
        """无效 JSON 返回错误信息而非抛出异常"""
        cfg = tmp_path / "bad.json"
        cfg.write_text("{invalid json}")
        models, proxy = load(str(cfg))
        assert models == []
        assert "JSON 格式错误" in proxy

    def test_save_default_creates_file(self, tmp_path):
        cfg_path = str(tmp_path / "new_config.json")
        result = save_default(cfg_path)
        # save_default 返回 None，但文件已创建
        assert result is None or result == cfg_path
        content = Path(cfg_path).read_text()
        assert "models" in content
        # 默认配置不包含顶级 proxy 字段

    def test_save_default_existing(self, tmp_path):
        cfg_path = tmp_path / "existing.json"
        cfg_path.write_text('{"models":[],"proxy":""}')
        result = save_default(str(cfg_path))
        assert "文件已存在" in result
        assert "请先删除" in result
