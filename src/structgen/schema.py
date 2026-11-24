"""参数契约：全系统唯一真源。

一处定义，同时供 Pydantic 校验、LLM 的 JSON Schema、前端参数面板、冲突检测使用。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from structgen.materials import get_material


class Material(StrEnum):
    pine = "pine"
    oak = "oak"
    pla = "pla"
    aluminum = "aluminum"


class StructureType(StrEnum):
    table = "table"
    chair = "chair"
    bridge = "bridge"
    shelf = "shelf"


TYPE_LABEL = {"table": "桌", "chair": "椅/凳", "bridge": "桥", "shelf": "置物架"}

LIMITS: dict[str, dict[str, tuple[float, float]]] = {
    "table": {
        "span_mm": (150, 6000),
        "depth_mm": (120, 2000),
        "height_mm": (250, 1400),
        "top_thickness_mm": (4, 120),
        "leg_section_mm": (8, 150),
        "leg_count": (2, 8),
    },
    "chair": {
        "seat_height_mm": (250, 900),
        "seat_width_mm": (200, 1200),
        "seat_depth_mm": (180, 1000),
        "seat_thickness_mm": (4, 80),
        "back_height_mm": (0, 900),
        "leg_section_mm": (8, 120),
    },
    "bridge": {
        "span_mm": (300, 8000),
        "width_mm": (80, 2000),
        "height_mm": (100, 2000),
        "deck_thickness_mm": (4, 120),
        "pier_count": (1, 6),
    },
    "shelf": {
        "width_mm": (200, 2400),
        "depth_mm": (100, 900),
        "height_mm": (200, 2400),
        "levels": (1, 8),
        "board_thickness_mm": (4, 80),
    },
}

SUPPORTED_LEG_COUNTS = {"table": (4, 6), "chair": (4,), "bridge": None, "shelf": None}


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    load_kg: float = Field(30.0, gt=0, le=2000, description="设计载荷（公斤）")
    material: Material = Field(Material.pine, description="材料")
    style_tags: list[str] = Field(default_factory=list, description="风格关键词，如 极简/原木风")
    safety_factor: float = Field(2.0, ge=1.0, le=6.0, description="目标安全系数")


class TableSpec(_Base):
    type: Literal["table"] = "table"
    span_mm: float = Field(..., ge=150, le=6000)
    depth_mm: float = Field(..., ge=120, le=2000)
    height_mm: float = Field(720, ge=250, le=1400)
    top_thickness_mm: float = Field(30, ge=4, le=120)
    leg_section_mm: float = Field(40, ge=8, le=150)
    leg_count: int = Field(4, ge=2, le=8)
    stretcher: bool = Field(False, description="是否加横撑")


class ChairSpec(_Base):
    type: Literal["chair"] = "chair"
    seat_height_mm: float = Field(430, ge=250, le=900)
    seat_width_mm: float = Field(420, ge=200, le=1200)
    seat_depth_mm: float = Field(420, ge=180, le=1000)
    seat_thickness_mm: float = Field(18, ge=4, le=80)
    back_height_mm: float = Field(400, ge=0, le=900)
    leg_section_mm: float = Field(30, ge=8, le=120)


class BridgeSpec(_Base):
    type: Literal["bridge"] = "bridge"
    span_mm: float = Field(1200, ge=300, le=8000)
    width_mm: float = Field(300, ge=80, le=2000)
    height_mm: float = Field(300, ge=100, le=2000)
    deck_thickness_mm: float = Field(25, ge=4, le=120)
    pier_count: int = Field(2, ge=1, le=6)
    truss: bool = Field(True, description="是否加侧梁/桁架杆")


class ShelfSpec(_Base):
    type: Literal["shelf"] = "shelf"
    width_mm: float = Field(800, ge=200, le=2400)
    depth_mm: float = Field(300, ge=100, le=900)
    height_mm: float = Field(1500, ge=200, le=2400)
    levels: int = Field(4, ge=1, le=8)
    board_thickness_mm: float = Field(18, ge=4, le=80)


Spec = Annotated[TableSpec | ChairSpec | BridgeSpec | ShelfSpec, Field(discriminator="type")]
SpecAdapter: TypeAdapter[Any] = TypeAdapter(Spec)
SpecModel = TableSpec | ChairSpec | BridgeSpec | ShelfSpec


class ParseResult(BaseModel):
    """LLM 解析结果：要么给参数，要么给问题，要么拒绝。"""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok", "clarify", "reject"] = "ok"
    spec: Spec | None = None
    clarify_questions: list[str] = Field(default_factory=list)
    reject_reason: str | None = None
    assumptions: list[str] = Field(default_factory=list)


def schema_for_llm() -> dict[str, Any]:
    return SpecAdapter.json_schema()


def validate_payload(payload: Any) -> SpecModel:
    return SpecAdapter.validate_python(payload)


def format_validation_error(err: ValidationError) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for item in err.errors():
        loc = ".".join(str(p) for p in item["loc"])
        out.append({"path": loc, "expected": str(item["type"]), "got": str(item.get("input"))[:120]})
    return out


@dataclass
class Issue:
    level: Literal["clarify", "reject", "warn"]
    field: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"level": self.level, "field": self.field, "message": self.message}


def utilization(spec: SpecModel) -> tuple[float, str]:
    """粗略利用率与最危险构件：判断这组参数到底扛不扛得住。"""
    mat = get_material(spec.material.value)
    load_n = spec.load_kg * 9.81

    def leg_util(count: int, section: float, height: float) -> float:
        area = max(section ** 2, 1e-9)
        sigma = load_n / max(count, 1) / area
        inertia = section ** 4 / 12.0
        pcr = math.pi ** 2 * mat.E_mpa * inertia / (0.7 * height) ** 2
        p_leg = load_n / max(count, 1)
        return max(sigma / mat.sigma_allow_mpa, p_leg / max(pcr, 1e-9))

    if isinstance(spec, TableSpec):
        u_leg = leg_util(spec.leg_count, spec.leg_section_mm, spec.height_mm)
        q = load_n / (spec.span_mm * spec.depth_mm)
        b = min(spec.span_mm, spec.depth_mm)
        u_plate = 0.61 * q * b ** 2 / spec.top_thickness_mm ** 2 / mat.sigma_allow_mpa
        return max(u_leg, u_plate), ("桌腿" if u_leg >= u_plate else "桌面板")

    if isinstance(spec, ChairSpec):
        u_leg = leg_util(4, spec.leg_section_mm, spec.seat_height_mm)
        q = load_n / (spec.seat_width_mm * spec.seat_depth_mm)
        b = min(spec.seat_width_mm, spec.seat_depth_mm)
        u_plate = 0.61 * q * b ** 2 / spec.seat_thickness_mm ** 2 / mat.sigma_allow_mpa
        return max(u_leg, u_plate), ("椅腿" if u_leg >= u_plate else "座面板")

    if isinstance(spec, BridgeSpec):
        w = load_n / spec.span_mm + mat.rho_g_mm3 * spec.width_mm * spec.deck_thickness_mm * 9.81 / 1000.0
        section_modulus = spec.width_mm * spec.deck_thickness_mm ** 2 / 6.0
        sigma = (w * spec.span_mm ** 2 / 8.0) / max(section_modulus, 1e-9)
        return sigma / mat.sigma_allow_mpa, "桥面梁"

    if isinstance(spec, ShelfSpec):
        per_level = load_n / max(spec.levels, 1)
        w = per_level / spec.width_mm
        section_modulus = spec.depth_mm * spec.board_thickness_mm ** 2 / 6.0
        sigma = (w * spec.width_mm ** 2 / 8.0) / max(section_modulus, 1e-9)
        return sigma / mat.sigma_allow_mpa, "层板"

    return 0.0, "未知"


def conflicts(spec: SpecModel) -> list[Issue]:
    """参数级冲突：需要澄清或直接拒绝的情况。矛盾提示绝不静默编造。"""
    issues: list[Issue] = []
    mat = get_material(spec.material.value)

    supported = SUPPORTED_LEG_COUNTS.get(spec.type)
    leg_count = getattr(spec, "leg_count", None)
    if supported and leg_count is not None and leg_count not in supported:
        issues.append(
            Issue(
                "clarify",
                "leg_count",
                f"{TYPE_LABEL[spec.type]}类结构当前支持 {supported} 条腿，你给了 {leg_count} 条。"
                f"{leg_count} 点支撑的重心投影不稳，是否改为 {supported[0]} 条或 {supported[-1]} 条？",
            )
        )

    if isinstance(spec, BridgeSpec) and spec.pier_count not in (2, 4):
        issues.append(
            Issue(
                "clarify",
                "pier_count",
                f"{spec.pier_count} 个桥墩无法形成稳定支承，建议 2 个（两端）或 4 个。确认按 {spec.pier_count} 个建模吗？",
            )
        )

    u, comp = utilization(spec)
    if u > 1.5:
        issues.append(
            Issue(
                "clarify",
                "load_kg",
                f"按当前参数，{comp}利用率约 {u:.2f}，超过许用应力的 1.5 倍。"
                f"要么加大截面/厚度，要么换更硬的材料（当前 {mat.label}）。你倾向哪一种？",
            )
        )

    if spec.load_kg > 300 and mat.key in {"pine", "oak", "pla"}:
        issues.append(
            Issue(
                "clarify",
                "material",
                f"{spec.load_kg:g} kg 载荷用 {mat.label} 做承重件不合理，是否改用铝合金？",
            )
        )

    if isinstance(spec, TableSpec) and spec.height_mm - spec.top_thickness_mm < 200:
        issues.append(Issue("reject", "height_mm", "桌面以下净空不足 200 mm，桌腿无法成立。"))

    tags = " ".join(spec.style_tags)
    if any(k in tags for k in ("极稳", "超稳", "稳固")) and leg_count in (2, 3):
        issues.append(
            Issue(
                "clarify",
                "style_tags",
                f"你要求「{tags}」，但 {leg_count} 条腿的支撑面小于重心投影，静力学上无法稳固。请二选一：加腿，或放弃极稳要求。",
            )
        )

    return issues


def describe(spec: SpecModel) -> str:
    """人话参数（前端参数面板 / 报告截图用）。"""
    mat = get_material(spec.material.value)
    head = f"{TYPE_LABEL[spec.type]}｜载荷 {spec.load_kg:g} kg｜材料 {mat.label}"
    if isinstance(spec, TableSpec):
        body = (
            f"跨距 {spec.span_mm:g} mm｜进深 {spec.depth_mm:g} mm｜高 {spec.height_mm:g} mm｜"
            f"面板 {spec.top_thickness_mm:g} mm｜{spec.leg_count} 腿 × {spec.leg_section_mm:g} mm"
        )
    elif isinstance(spec, ChairSpec):
        body = (
            f"座高 {spec.seat_height_mm:g} mm｜座面 {spec.seat_width_mm:g}×{spec.seat_depth_mm:g} mm｜"
            f"背高 {spec.back_height_mm:g} mm｜腿 {spec.leg_section_mm:g} mm"
        )
    elif isinstance(spec, BridgeSpec):
        body = (
            f"跨度 {spec.span_mm:g} mm｜宽 {spec.width_mm:g} mm｜高 {spec.height_mm:g} mm｜"
            f"桥面 {spec.deck_thickness_mm:g} mm｜{spec.pier_count} 墩"
        )
    else:
        body = (
            f"宽 {spec.width_mm:g} mm｜深 {spec.depth_mm:g} mm｜高 {spec.height_mm:g} mm｜"
            f"{spec.levels} 层 × {spec.board_thickness_mm:g} mm"
        )
    style = "｜" + "、".join(spec.style_tags) if spec.style_tags else ""
    return f"{head}\n{body}{style}"


def finalize(result: ParseResult, spec: SpecModel) -> ParseResult:
    """把冲突检测结果合并进 ParseResult（clarify/reject 优先）。"""
    issues = conflicts(spec)
    blocking = [i for i in issues if i.level in ("clarify", "reject")]
    warns = [i for i in issues if i.level == "warn"]
    result.spec = spec
    result.assumptions.extend(i.message for i in warns)
    if blocking:
        result.status = "reject" if any(i.level == "reject" for i in blocking) else "clarify"
        result.clarify_questions.extend(i.message for i in blocking)
        if result.status == "reject":
            result.reject_reason = "；".join(i.message for i in blocking if i.level == "reject")
    return result

