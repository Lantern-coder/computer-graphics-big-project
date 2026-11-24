"""structgen：一句话生成承重结构。

模块边界（见 docs/00-架构与建仓方案.md）：
    schema      参数契约（唯一真源）
    llm         自然语言 → 结构化参数 + 报错回灌
    geometry    参数 → 模板 → CadQuery 代码 → STL/STEP → 校验
    sandbox     模板代码的受限执行
    analysis    梁-板近似 + 云图
    optimize    SIMP 2.5D / 启发式镂空
    render      GLB 预览 / 离线出图
    pipeline    端到端编排，产出 RunBundle
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

__version__ = "0.1.0"

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "configs"


@lru_cache(maxsize=1)
def load_config(path: str | None = None) -> dict[str, Any]:
    """读取 configs/default.yaml；缺失时返回空字典（各模块有内置默认）。"""
    import yaml

    target = Path(path) if path else CONFIG_DIR / "default.yaml"
    if not target.exists():
        return {}
    with target.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def load_dotenv_if_present() -> None:
    """加载项目根目录 .env（不覆盖已存在的环境变量）。"""
    dotenv_path = PROJECT_ROOT / ".env"
    if not dotenv_path.exists():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(dotenv_path, override=False)
    except ImportError:  # 允许最小依赖下运行
        pass
