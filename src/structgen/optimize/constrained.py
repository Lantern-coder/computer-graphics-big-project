"""约束式多轮修改（P1）：在保持载荷与目标安全系数的前提下改腿截面。

两个关键点，缺一个就会出笑话：

1. 方向由指令决定，绝不写死。"腿粗一点"必须变粗，"腿细一点"才变细。
2. 判据用**腿自身**的安全系数（轴压 + 欧拉屈曲），不能用全局 min——
   桌/椅的座面板往往主导全局应力，用它做判据会让腿无论多细都"通过检查"。
"""

from __future__ import annotations

from typing import Any, Literal

from structgen.analysis.beam import analyze, column_check
from structgen.materials import get_material
from structgen.schema import LIMITS, ChairSpec, ShelfSpec, SpecModel, TableSpec

Direction = Literal["thicker", "thinner", "auto"]


def _leg_params(spec: SpecModel) -> tuple[int, float] | None:
    """返回（腿数, 腿高 mm）；没有腿的结构返回 None。"""
    if isinstance(spec, TableSpec):
        return spec.leg_count, spec.height_mm
    if isinstance(spec, ChairSpec):
        return 4, spec.seat_height_mm
    return None


def _bounds(spec: SpecModel) -> tuple[float, float, str]:
    """腿截面的可用区间：先取 schema 硬限，再用几何常识收窄上限。"""
    lo, hi = LIMITS[spec.type]["leg_section_mm"]
    cap_reason = ""
    if isinstance(spec, TableSpec):
        geometric = 0.28 * min(spec.span_mm, spec.depth_mm)
        if geometric < hi:
            hi, cap_reason = geometric, f"受跨距/进深限制，最粗只能到 {geometric:.1f} mm"
    elif isinstance(spec, ChairSpec):
        geometric = 0.28 * min(spec.seat_width_mm, spec.seat_depth_mm)
        if geometric < hi:
            hi, cap_reason = geometric, f"受座面尺寸限制，最粗只能到 {geometric:.1f} mm"
    return lo, hi, cap_reason


def leg_safety(spec: SpecModel, material, section_mm: float) -> dict[str, float]:
    """**腿自身**的安全系数：轴压应力与屈曲两者取小。"""
    params = _leg_params(spec)
    if params is None:
        raise ValueError("该结构没有腿截面参数")
    count, height = params
    load_n = spec.load_kg * 9.81
    col = column_check(load_n / max(count, 1), height, section_mm, material.E_mpa)
    stress_safety = material.sigma_allow_mpa / max(col["sigma_mpa"], 1e-9)
    return {
        "safety": min(stress_safety, col["buckling_safety"]),
        "stress_safety": stress_safety,
        "buckling_safety": col["buckling_safety"],
        "sigma_mpa": col["sigma_mpa"],
        "pcr_n": col["pcr_n"],
    }


def resize_legs(
    spec: SpecModel,
    direction: Direction,
    amount: float = 0.25,
    unit: Literal["ratio", "mm", "abs"] = "ratio",
    steps: int = 8,
) -> dict[str, Any]:
    """按方向增减腿截面。

    direction="thicker" 变粗（受几何上限约束）；
    direction="thinner" 变细（受目标安全系数约束，细到刚好压线为止）。
    unit="ratio" 按比例（0.25 = ±25%），"mm" 按增量，'abs' 直接给目标截面。
    """
    if _leg_params(spec) is None:
        return {"ok": False, "reason": "该结构没有腿截面参数（桥/架暂不支持按腿微调）"}
    if unit != "abs" and direction not in ("thicker", "thinner"):
        return {"ok": False, "reason": f"未知方向：{direction}"}

    material = get_material(spec.material.value)
    current = float(spec.leg_section_mm)
    lo, hi, cap_reason = _bounds(spec)
    target_safety = float(spec.safety_factor)

    # 1) 先算目标截面
    if unit == "abs":
        raw_target = float(amount)
        direction = "thicker" if raw_target >= current else "thinner"
    elif unit == "mm":
        sign = 1.0 if direction == "thicker" else -1.0
        raw_target = current + sign * float(amount)
    else:
        factor = 1.0 + float(amount) if direction == "thicker" else 1.0 - float(amount)
        raw_target = current * factor

    target = min(max(raw_target, lo), hi)
    clamped = abs(target - raw_target) > 1e-9

    # 2) 朝目标逐步试探，全程用腿自身安全系数判据
    before = leg_safety(spec, material, current)
    history: list[dict[str, Any]] = []
    best = current
    best_info = before
    for i in range(1, steps + 1):
        candidate = round(current + (target - current) * i / steps, 1)
        info = leg_safety(spec, material, candidate)
        passed = info["safety"] >= target_safety
        history.append(
            {
                "leg_section_mm": candidate,
                "safety": round(info["safety"], 2),
                "passed": passed,
            }
        )
        if passed:
            best, best_info = candidate, info
        else:
            break

    data = spec.model_dump()
    data["leg_section_mm"] = round(best, 1)
    updated = type(spec).model_validate(data)
    overall = analyze(updated, material)

    changed = abs(best - current) > 1e-9
    pct = (best - current) / current * 100.0
    if direction == "thicker":
        note = (
            f"腿 {current:g} → {best:g} mm（+{pct:.0f}%），载荷仍 {spec.load_kg:g} kg；"
            f"腿部安全系数 {before['safety']:.1f} → {best_info['safety']:.1f}"
        )
        if not changed:
            note = f"腿已经是当前允许的最粗截面（{current:g} mm），无法继续加粗"
    else:
        note = (
            f"腿 {current:g} → {best:g} mm（{pct:.0f}%），载荷仍 {spec.load_kg:g} kg；"
            f"腿部安全系数 {before['safety']:.1f} → {best_info['safety']:.1f}（目标 {target_safety:g}）"
        )
        if not changed:
            note = f"腿已经到安全系数下限（{current:g} mm），再细就压线了"
    if clamped and cap_reason:
        note += f"；{cap_reason}"

    return {
        "ok": True,
        "changed": changed,
        "param": "leg_section_mm",
        "direction": direction,
        "unit": unit,
        "amount": amount,
        "from_mm": current,
        "to_mm": best,
        "target_mm": target,
        "clamped": clamped,
        "cap_reason": cap_reason,
        "kept_load_kg": spec.load_kg,
        "safety_at_best": best_info["safety"],
        "safety_before": before["safety"],
        "overall_safety_at_best": overall["safety_factor"],
        "limiting_component": overall["limiting_component"],
        "target_safety": target_safety,
        "history": history,
        "spec": updated.model_dump(),
        "note": note,
    }


def thin_legs(spec: SpecModel, target_ratio: float = 0.75, steps: int = 8) -> dict[str, Any]:
    """兼容旧接口：等价于"变细到原截面的 target_ratio"。新代码请用 resize_legs。"""
    return resize_legs(spec, "thinner", amount=1.0 - target_ratio, unit="ratio", steps=steps)


def _shelf_eval(spec: ShelfSpec, material, board_mm: float) -> dict[str, Any]:
    """按层板厚度重算整架，返回分析结果与更新后的 spec。"""
    data = spec.model_dump()
    data["board_thickness_mm"] = round(float(board_mm), 1)
    updated = ShelfSpec.model_validate(data)
    return {"spec": updated, "analysis": analyze(updated, material)}


def resize_shelf_board(
    spec: SpecModel,
    direction: Direction,
    amount: float = 0.25,
    unit: Literal["ratio", "mm", "abs"] = "ratio",
    steps: int = 60,
) -> dict[str, Any]:
    """置物架专用微调：改 board_thickness_mm（同时带动侧板厚度）。

    置物架没有腿。用整架安全系数/挠度做判据：
    - 当前不达标时，「粗一点」自动找到满足目标安全系数的最小厚度；
    - 当前已达标时，「粗一点」按请求幅度加厚；
    - 不达标时禁止减薄，避免把已经不够的架子做得更薄。
    """
    if not isinstance(spec, ShelfSpec):
        return {"ok": False, "reason": "该结构不是置物架，不能用层板厚度微调"}
    if unit != "abs" and direction not in ("thicker", "thinner"):
        return {"ok": False, "reason": f"未知方向：{direction}"}

    material = get_material(spec.material.value)
    current = float(spec.board_thickness_mm)
    lo, hi = LIMITS["shelf"]["board_thickness_mm"]
    cap_reason = ""
    geometric = max(18.0, 0.12 * spec.height_mm)
    if geometric < hi:
        hi = max(lo, geometric)
        cap_reason = f"受架高限制，层板最厚 {hi:.1f} mm"

    target_safety = float(spec.safety_factor)
    current_result = _shelf_eval(spec, material, current)
    current_ok = bool(
        current_result["analysis"]["safety_factor"] >= target_safety
        and current_result["analysis"]["max_deflection_mm"]
        <= current_result["analysis"]["allowable_deflection_mm"]
    )

    if unit == "abs":
        raw_target = float(amount)
        direction = "thicker" if raw_target >= current else "thinner"
    elif unit == "mm":
        sign = 1.0 if direction == "thicker" else -1.0
        raw_target = current + sign * float(amount)
    else:
        factor = 1.0 + float(amount) if direction == "thicker" else 1.0 - float(amount)
        raw_target = current * factor
    target = min(max(raw_target, lo), hi)
    clamped = abs(target - raw_target) > 1e-9

    history: list[dict[str, Any]] = []
    best = current
    best_result = current_result
    reason = ""

    if direction == "thicker":
        if current_ok:
            candidates = [target]
        else:
            # 当前已经不合格：向上找第一个满足目标的最小厚度，不再只做名义 +25%。
            candidates = [min(current + step, hi) for step in range(1, steps + 1)]
            if candidates and candidates[-1] < hi:
                candidates.append(hi)
        for candidate in candidates:
            result = _shelf_eval(spec, material, candidate)
            ana = result["analysis"]
            passed = bool(
                ana["safety_factor"] >= target_safety
                and ana["max_deflection_mm"] <= ana["allowable_deflection_mm"]
            )
            history.append(
                {
                    "board_thickness_mm": round(candidate, 1),
                    "safety": round(float(ana["safety_factor"]), 2),
                    "deflection_mm": round(float(ana["max_deflection_mm"]), 3),
                    "passed": passed,
                }
            )
            best, best_result = candidate, result
            if passed:
                break
    else:
        if not current_ok:
            reason = (
                f"当前层板 {current:g} mm 的整架安全系数 "
                f"{current_result['analysis']['safety_factor']:.2f} 已低于目标 {target_safety:g}，"
                "不能再减薄；应先加厚层板/侧板"
            )
        else:
            candidates = [max(target, lo + step) for step in range(0, steps + 1)]
            candidates = sorted({min(c, current) for c in candidates}, reverse=True)
            for candidate in candidates:
                result = _shelf_eval(spec, material, candidate)
                ana = result["analysis"]
                passed = bool(
                    ana["safety_factor"] >= target_safety
                    and ana["max_deflection_mm"] <= ana["allowable_deflection_mm"]
                )
                history.append(
                    {
                        "board_thickness_mm": round(candidate, 1),
                        "safety": round(float(ana["safety_factor"]), 2),
                        "deflection_mm": round(float(ana["max_deflection_mm"]), 3),
                        "passed": passed,
                    }
                )
                if passed:
                    best, best_result = candidate, result
                else:
                    break

    ana_best = best_result["analysis"]
    updated = best_result["spec"]
    changed = abs(best - current) > 1e-9
    pct = (best - current) / current * 100.0
    if direction == "thicker":
        if not changed:
            note = f"层板已经是当前允许的最厚厚度（{current:g} mm），无法继续加厚"
        elif ana_best["safety_factor"] >= target_safety:
            note = (
                f"层板/侧板 {current:g} → {best:g} mm（{pct:+.1f}%），"
                f"整架安全系数 {current_result['analysis']['safety_factor']:.2f} → "
                f"{ana_best['safety_factor']:.2f}（目标 {target_safety:g}）"
            )
        else:
            note = (
                f"层板/侧板 {current:g} → {best:g} mm（{pct:+.1f}%），"
                f"整架安全系数 {ana_best['safety_factor']:.2f} 仍未达到目标 {target_safety:g}；"
                "已到当前允许的最厚上限"
            )
    else:
        if not changed:
            note = reason or f"层板已经到安全系数下限（{current:g} mm），再薄就压线了"
        else:
            note = (
                f"层板/侧板 {current:g} → {best:g} mm（{pct:+.1f}%），"
                f"整架安全系数 {current_result['analysis']['safety_factor']:.2f} → "
                f"{ana_best['safety_factor']:.2f}（目标 {target_safety:g}）"
            )
    if clamped and cap_reason:
        note += f"；{cap_reason}"

    return {
        "ok": True,
        "changed": changed,
        "param": "board_thickness_mm",
        "direction": direction,
        "unit": unit,
        "amount": amount,
        "from_mm": current,
        "to_mm": best,
        "target_mm": target,
        "clamped": clamped,
        "cap_reason": cap_reason,
        "kept_load_kg": spec.load_kg,
        "safety_at_best": float(ana_best["safety_factor"]),
        "safety_before": float(current_result["analysis"]["safety_factor"]),
        "overall_safety_at_best": float(ana_best["safety_factor"]),
        "limiting_component": ana_best.get("limiting_component"),
        "target_safety": target_safety,
        "history": history,
        "spec": updated.model_dump(),
        "note": note,
    }
