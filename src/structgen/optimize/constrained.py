"""约束式多轮修改（P1）：在保持载荷与安全系数的前提下改尺寸。

例："腿细一点但承重不能降" —— 逐步减小腿截面，直到安全系数刚好压线。
"""

from __future__ import annotations

from typing import Any

from structgen.analysis.beam import analyze
from structgen.materials import get_material
from structgen.schema import SpecModel


def thin_legs(spec: SpecModel, target_ratio: float = 0.75, steps: int = 8) -> dict[str, Any]:
    """把腿截面按 target_ratio 缩，找到仍满足安全系数的最小截面。"""
    if not hasattr(spec, "leg_section_mm"):
        return {"ok": False, "reason": "该结构没有腿截面参数"}

    current = float(spec.leg_section_mm)
    target = current * target_ratio
    best = current
    best_safety = 0.0
    history: list[dict[str, float]] = []
    mat = get_material(spec.material.value)

    for i in range(1, steps + 1):
        candidate = current - (current - target) * i / steps
        data = spec.model_dump()
        data["leg_section_mm"] = round(candidate, 1)
        probe = type(spec).model_validate(data)
        res = analyze(probe, mat, mass_g=0.0)
        history.append({"leg_section_mm": candidate, "safety": res["safety_factor"]})
        if res["safety_factor"] >= spec.safety_factor:
            best = candidate
            best_safety = res["safety_factor"]
        else:
            break

    data = spec.model_dump()
    data["leg_section_mm"] = round(best, 1)
    updated = type(spec).model_validate(data)
    return {
        "ok": True,
        "from_mm": current,
        "to_mm": best,
        "target_mm": target,
        "safety_at_best": best_safety,
        "target_safety": spec.safety_factor,
        "kept_load_kg": spec.load_kg,
        "history": history,
        "spec": updated.model_dump(),
        "note": "载荷不变，牺牲的是截面而非承载能力；安全系数仍 ≥ 目标值",
    }
