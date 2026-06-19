"""数据类定义"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ModelEntry:
    """描述一个待计数的模型"""
    name: str           # 显示名称
    hf_id: str = ""     # Hugging Face 仓库 ID（为空则用 name）
    local_path: str = ""  # 本地 tokenizer.json 路径（可选）


@dataclass
class Result:
    """单个模型的 token 计数结果"""
    model_name: str
    token_count: int = 0
    tokens: list[str] = field(default_factory=list)
    error: str = ""


@dataclass
class Stats:
    """统计信息"""
    min_count: int = 0
    max_count: int = 0
    avg_count: float = 0.0
    total_models: int = 0
    error_count: int = 0
