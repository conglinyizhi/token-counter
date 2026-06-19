"""配置管理 — 加载/保存 JSON 配置文件，内置默认模型列表"""

from __future__ import annotations
import json
import os
from pathlib import Path
from typing import Optional

from .models import ModelEntry


# ── 默认模型列表 ──────────────────────────────────────────
DEFAULT_MODELS: list[dict] = [
    # 国内模型（用户指定）
    {"name": "deepseekv4-pro", "hf_id": "deepseek-ai/DeepSeek-V4-Pro"},
    {"name": "deepseek-v3",    "hf_id": "deepseek-ai/DeepSeek-V3"},
    {"name": "kimiv2.7code",   "hf_id": "moonshotai/Kimi-K2.7-Code"},
    {"name": "kimi2.5",        "hf_id": "moonshotai/Kimi-K2.5"},
    {"name": "GLM5.1",         "hf_id": "zai-org/GLM-5.1"},
    {"name": "GLM5.2",         "hf_id": "zai-org/GLM-5.2"},
    # 国外知名开源模型
    {"name": "mistralai/Mistral-7B-v0.1"},
    {"name": "microsoft/Phi-3-mini-4k-instruct"},
    {"name": "t5-base"},
    {"name": "Qwen/Qwen3.6-35B-A3B"},
]


def default_models() -> list[ModelEntry]:
    """返回内置默认模型列表"""
    return [_dict_to_entry(d) for d in DEFAULT_MODELS]


def _dict_to_entry(d: dict) -> ModelEntry:
    return ModelEntry(
        name=d["name"],
        hf_id=d.get("hf_id", ""),
        local_path=d.get("local_path", ""),
    )


def load(path: str | Path) -> tuple[list[ModelEntry], str]:
    """加载配置文件，返回 (模型列表, 错误信息)"""
    p = Path(path)
    if not p.exists():
        if str(p) in ("config.json", "./config.json"):
            return [], ""
        return [], f"配置文件不存在: {path}"

    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return [], f"配置文件 JSON 格式错误: {e}"

    models_raw = data.get("models", []) if isinstance(data, dict) else data
    if not isinstance(models_raw, list):
        return [], "配置格式错误：期望 models 为数组"

    models: list[ModelEntry] = []
    for i, item in enumerate(models_raw):
        if not isinstance(item, dict):
            return [], f"配置中第 {i+1} 个模型格式错误"
        name = item.get("name", "")
        if not name and not item.get("local_path"):
            return [], f"配置中第 {i+1} 个模型缺少 name 或 local_path"
        models.append(ModelEntry(
            name=name,
            hf_id=item.get("hf_id", ""),
            local_path=item.get("local_path", ""),
        ))

    return models, ""


def save_default(path: str | Path) -> str | None:
    """生成默认配置文件，存在时返回错误信息"""
    p = Path(path)
    if p.exists():
        return f"文件已存在: {path}（请先删除或指定其他路径）"

    config = {"models": DEFAULT_MODELS}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return None
