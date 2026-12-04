"""2.5D 面板的边界与载荷配置。

边界条件不跟随界面写死，而是按结构类型给出物理上合理的默认值：
- 桌 / 椅 / 置物架：四角支承；
- 桥：按桥墩位置在桥面板上布支承线；
- 载荷：家具默认中心集中载荷，桥面默认跨中集中载荷（全板均布可显式选择）。

前端 / API 可以覆盖默认值；`simp2d` 只接收归一化后的原始参数，避免和
Pydantic 契约耦合。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from structgen.schema import BridgeSpec, SpecModel

SupportKind = Literal["auto", "corners", "ends", "piers"]
LoadKind = Literal["auto", "center", "uniform", "offset"]

SUPPORT_LABELS = {
    "corners": "四角固支",
    "ends": "两端固支",
    "piers": "桥墩支承",
}
LOAD_LABELS = {
    "center": "中心集中载荷",
    "uniform": "全板均布载荷",
    "offset": "偏置集中载荷",
}


class BoundaryOptions(BaseModel):
    """前端/API 可提交的边界覆盖项；默认 auto 跟随结构类型。"""

    model_config = ConfigDict(extra="forbid")

    supports: SupportKind = "auto"
    load: LoadKind = "auto"
    load_region: float = Field(0.3, ge=0.05, le=0.9)
    load_offset_x: float = Field(0.0, ge=-0.45, le=0.45)
    load_offset_y: float = Field(0.0, ge=-0.45, le=0.45)
    support_positions: list[float] | None = Field(
        default=None,
        description="桥墩支承的归一化 x 位置（0..1）；仅 supports=piers 时使用",
    )


@dataclass(frozen=True)
class ResolvedBoundary:
    supports: str
    support_positions: tuple[float, ...]
    load: str
    load_region: float
    load_offset: tuple[float, float]

    def to_report(self, a_mm: float, b_mm: float, t_mm: float, t_after_mm: float) -> dict:
        if self.supports == "corners":
            support_points = [[0.0, 0.0], [0.0, 1.0], [1.0, 0.0], [1.0, 1.0]]
            support_x_mm: list[float] = []
        elif self.supports == "ends":
            support_points = [[0.0, 0.0], [0.0, 1.0], [1.0, 0.0], [1.0, 1.0]]
            support_x_mm = [round(-a_mm / 2.0, 2), round(a_mm / 2.0, 2)]
        else:
            support_points = [[x, 0.0] for x in self.support_positions] + [
                [x, 1.0] for x in self.support_positions
            ]
            support_x_mm = [round((x - 0.5) * a_mm, 2) for x in self.support_positions]
        load_center_mm = [
            round(self.load_offset[0] * a_mm, 2),
            round(self.load_offset[1] * b_mm, 2),
        ]
        return {
            "supports": self.supports,
            "support_label": SUPPORT_LABELS[self.supports],
            "support_positions_normalized": [round(x, 4) for x in self.support_positions],
            "support_positions_mm": support_x_mm,
            "support_points_normalized": support_points,
            "load": self.load,
            "load_label": LOAD_LABELS[self.load],
            "load_region": round(self.load_region, 3),
            "load_offset_normalized": [round(v, 4) for v in self.load_offset],
            "load_center_mm": load_center_mm,
            "load_direction": "down",
            "design_domain_mm": [round(a_mm, 2), round(b_mm, 2)],
            "thickness_mm": round(t_mm, 2),
            "thickness_after_mm": round(t_after_mm, 2),
        }


def _clamp_positions(values: list[float]) -> tuple[float, ...]:
    cleaned = sorted({round(min(1.0, max(0.0, float(v))), 4) for v in values})
    if not cleaned:
        raise ValueError("桥墩支承位置为空")
    return tuple(cleaned)


def _bridge_pier_positions(spec: BridgeSpec) -> tuple[float, ...]:
    """按 bridge 模板的桥墩排布，换算成面板归一化 x 位置。

    与 `geometry/templates/bridge.py` 的 pier_t / 4 墩 / n 墩公式保持一致；
    2.5D 面板的支承线跟着桥墩中心走，而不是无条件四角固支。
    """
    span = spec.span_mm
    pier_t = min(max(40.0, span * 0.03), 140.0)
    if spec.pier_count == 4:
        inset = pier_t / 2.0 + 10.0
        xs = [-(span / 2.0 - inset), span / 2.0 - inset]
    else:
        n = max(spec.pier_count, 1)
        step = (span - pier_t) / max(n - 1, 1) if n > 1 else 0.0
        xs = [-span / 2.0 + pier_t / 2.0 + i * step for i in range(n)]
    return _clamp_positions([x / span + 0.5 for x in xs])


def resolve_boundary(spec: SpecModel, options: BoundaryOptions | dict | None = None) -> ResolvedBoundary:
    """把结构类型 + 用户覆盖项解析成 `simp2d` 可直接使用的边界参数。"""
    if options is None:
        options = BoundaryOptions()
    elif isinstance(options, dict):
        options = BoundaryOptions.model_validate(options)

    is_bridge = isinstance(spec, BridgeSpec)
    supports = options.supports
    if supports == "auto":
        supports = "piers" if is_bridge else "corners"

    if supports == "piers":
        if not is_bridge:
            raise ValueError("只有桥结构支持桥墩支承；请改用 corners 或 ends")
        positions = options.support_positions
        if positions is None:
            positions = list(_bridge_pier_positions(spec))
        support_positions = _clamp_positions(positions)
    elif supports == "ends":
        support_positions = (0.0, 1.0)
    else:
        support_positions = ()

    load = options.load
    if load == "auto":
        # 桥面默认按跨中集中载荷（最不利轮压）；需要整跨均布时前端可选 uniform。
        load = "center"

    # 家具的集中载荷围绕中心；桥的均布载荷不需要偏移。
    load_region = options.load_region
    offset = (0.0, 0.0)
    if load == "offset":
        offset = (options.load_offset_x, options.load_offset_y)
        if abs(offset[0]) + load_region / 2.0 > 0.5 or abs(offset[1]) + load_region / 2.0 > 0.5:
            raise ValueError("偏置载荷超出设计域；请减小 load_region 或 offset")
    return ResolvedBoundary(
        supports=supports,
        support_positions=support_positions,
        load=load,
        load_region=load_region,
        load_offset=offset,
    )


__all__ = [
    "BoundaryOptions",
    "LOAD_LABELS",
    "ResolvedBoundary",
    "SUPPORT_LABELS",
    "resolve_boundary",
]
