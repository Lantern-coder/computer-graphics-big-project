"""模板注册表：结构类型 → 布局函数。"""

from __future__ import annotations

from collections.abc import Callable

from structgen.geometry.layout import Layout
from structgen.geometry.templates import bridge, chair, shelf, table
from structgen.schema import SpecModel

BUILDERS: dict[str, Callable[[SpecModel], Layout]] = {
    "table": table.layout,
    "chair": chair.layout,
    "bridge": bridge.layout,
    "shelf": shelf.layout,
}


def build_layout(spec: SpecModel) -> Layout:
    try:
        builder = BUILDERS[spec.type]
    except KeyError as exc:
        raise ValueError(f"未注册的结构类型：{spec.type}") from exc
    return builder(spec)
