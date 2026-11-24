"""静力学近似：板 + 梁 + 柱屈曲。

精度声明：工程近似，用于方案比较，不作为设计定案。与手算/有限差分对照见
analysis/handcalc.py 与 docs/method.md。
"""

from __future__ import annotations

import math
from typing import Any

from structgen.materials import Material
from structgen.schema import BridgeSpec, ChairSpec, ShelfSpec, SpecModel, TableSpec

# 四边简支矩形板、均布载荷：δ = α q b⁴ / (E t³)，σ = β q b² / t²（b 为短边）
_PLATE_COEFF: list[tuple[float, tuple[float, float]]] = [
    (1.0, (0.0444, 0.2874)),
    (1.2, (0.0616, 0.3761)),
    (1.4, (0.0770, 0.4536)),
    (1.6, (0.0902, 0.5175)),
    (1.8, (0.1017, 0.5719)),
    (2.0, (0.1110, 0.6109)),
    (2.5, (0.1280, 0.6810)),
    (3.0, (0.1377, 0.7134)),
]


def _plate_coeff(ratio: float) -> tuple[float, float]:
    ratio = max(1.0, min(ratio, 3.0))
    for i in range(len(_PLATE_COEFF) - 1):
        r0, c0 = _PLATE_COEFF[i]
        r1, c1 = _PLATE_COEFF[i + 1]
        if ratio <= r1:
            k = (ratio - r0) / (r1 - r0)
            return (c0[0] + k * (c1[0] - c0[0]), c0[1] + k * (c1[1] - c0[1]))
    return _PLATE_COEFF[-1][1]


def plate_uniform(a_mm: float, b_mm: float, q_mpa: float, E_mpa: float, t_mm: float) -> dict[str, float]:
    """四边简支板，均布载荷 q (N/mm²)。返回最大挠度与最大弯曲应力。"""
    short, long = sorted((a_mm, b_mm))
    alpha, beta = _plate_coeff(long / short)
    delta = alpha * q_mpa * short ** 4 / (E_mpa * t_mm ** 3)
    sigma = beta * q_mpa * short ** 2 / t_mm ** 2
    return {"delta_mm": delta, "sigma_mpa": sigma, "alpha": alpha, "beta": beta}


def beam_uniform(L_mm: float, w_n_per_mm: float, E_mpa: float, I_mm4: float, c_mm: float) -> dict[str, float]:
    """简支梁均布载荷：δ = 5wL⁴/(384EI)，M = wL²/8。"""
    delta = 5.0 * w_n_per_mm * L_mm ** 4 / (384.0 * E_mpa * I_mm4)
    moment = w_n_per_mm * L_mm ** 2 / 8.0
    sigma = moment * c_mm / I_mm4
    return {"delta_mm": delta, "sigma_mpa": sigma, "moment_nmm": moment}


def column_check(load_n: float, height_mm: float, section_mm: float, E_mpa: float, k_factor: float = 0.7) -> dict[str, float]:
    """轴压 + 欧拉屈曲。k_factor=0.7（近似固定-铰）。"""
    area = section_mm ** 2
    sigma = load_n / area
    inertia = section_mm ** 4 / 12.0
    pcr = math.pi ** 2 * E_mpa * inertia / (k_factor * height_mm) ** 2
    return {
        "sigma_mpa": sigma,
        "pcr_n": pcr,
        "buckling_safety": pcr / max(load_n, 1e-9),
        "shortening_mm": load_n * height_mm / (E_mpa * area),
    }


def _field_plate(a_mm: float, b_mm: float, delta_max: float, nx: int = 81, ny: int = 41) -> dict[str, Any]:
    """位移场近似形状（双正弦），用于云图定位最危险区域。"""
    xs = [(-a_mm / 2) + a_mm * i / (nx - 1) for i in range(nx)]
    ys = [(-b_mm / 2) + b_mm * j / (ny - 1) for j in range(ny)]
    grid = []
    for y in ys:
        row = [
            delta_max * math.sin(math.pi * (x / a_mm + 0.5)) * math.sin(math.pi * (y / b_mm + 0.5))
            for x in xs
        ]
        grid.append(row)
    return {"x_mm": xs, "y_mm": ys, "z": grid, "quantity": "deflection", "unit": "mm"}


def analyze(spec: SpecModel, material: Material, mass_g: float = 0.0) -> dict[str, Any]:
    load_n = spec.load_kg * 9.81
    components: list[dict[str, Any]] = []
    delta_max = 0.0
    sigma_max = 0.0
    buckling_min = float("inf")
    field: dict[str, Any] | None = None
    span_for_service = 1000.0

    if isinstance(spec, TableSpec):
        span, depth = spec.span_mm, spec.depth_mm
        span_for_service = span
        plate_load = load_n + (mass_g / 1000.0) * 9.81 * 0.5  # 自重按一半加到面板
        q = plate_load / (span * depth)
        pl = plate_uniform(span, depth, q, material.E_mpa, spec.top_thickness_mm)
        components.append(
            {
                "name": "桌面板",
                "model": "四边简支板（均布）",
                "delta_mm": pl["delta_mm"],
                "sigma_mpa": pl["sigma_mpa"],
                "detail": f"q={q:.2e} N/mm²，α={pl['alpha']:.4f}，β={pl['beta']:.4f}",
            }
        )
        delta_max = max(delta_max, pl["delta_mm"])
        sigma_max = max(sigma_max, pl["sigma_mpa"])
        field = _field_plate(span, depth, pl["delta_mm"])

        col = column_check(load_n / max(spec.leg_count, 1), spec.height_mm, spec.leg_section_mm, material.E_mpa)
        components.append(
            {
                "name": f"桌腿 ×{spec.leg_count}",
                "model": "轴压 + 欧拉屈曲",
                "delta_mm": col["shortening_mm"],
                "sigma_mpa": col["sigma_mpa"],
                "detail": f"Pcr={col['pcr_n']:.0f} N，屈曲安全系数 {col['buckling_safety']:.2f}",
            }
        )
        sigma_max = max(sigma_max, col["sigma_mpa"])
        buckling_min = min(buckling_min, col["buckling_safety"])
        delta_max = max(delta_max, pl["delta_mm"] + col["shortening_mm"])

    elif isinstance(spec, ChairSpec):
        span_for_service = spec.seat_width_mm
        q = load_n / (spec.seat_width_mm * spec.seat_depth_mm)
        pl = plate_uniform(spec.seat_width_mm, spec.seat_depth_mm, q, material.E_mpa, spec.seat_thickness_mm)
        components.append({"name": "座面板", "model": "四边简支板（均布）", "delta_mm": pl["delta_mm"], "sigma_mpa": pl["sigma_mpa"], "detail": f"q={q:.2e} N/mm²"})
        sigma_max = max(sigma_max, pl["sigma_mpa"])
        field = _field_plate(spec.seat_width_mm, spec.seat_depth_mm, pl["delta_mm"])

        col = column_check(load_n / 4, spec.seat_height_mm, spec.leg_section_mm, material.E_mpa)
        components.append({"name": "椅腿 ×4", "model": "轴压 + 屈曲", "delta_mm": col["shortening_mm"], "sigma_mpa": col["sigma_mpa"], "detail": f"屈曲安全系数 {col['buckling_safety']:.2f}"})
        sigma_max = max(sigma_max, col["sigma_mpa"])
        buckling_min = min(buckling_min, col["buckling_safety"])

        if spec.back_height_mm > 0:
            back_t = max(spec.seat_thickness_mm, 16.0)
            f_side = 200.0  # 靠背水平推力（人体后靠经验值）
            moment = f_side * spec.back_height_mm
            inertia = spec.seat_width_mm * back_t ** 3 / 12.0
            sigma_b = moment * (back_t / 2) / inertia
            components.append({"name": "靠背", "model": "悬臂弯曲", "delta_mm": 0.0, "sigma_mpa": sigma_b, "detail": f"水平推力 {f_side:.0f} N @ {spec.back_height_mm:.0f} mm"})
            sigma_max = max(sigma_max, sigma_b)

        delta_max = max(pl["delta_mm"] + col["shortening_mm"], delta_max)

    elif isinstance(spec, BridgeSpec):
        span, width, t = spec.span_mm, spec.width_mm, spec.deck_thickness_mm
        span_for_service = span
        w = load_n / span + material.rho_g_mm3 * width * t * 9.81 / 1000.0
        inertia = width * t ** 3 / 12.0
        bm = beam_uniform(span, w, material.E_mpa, inertia, t / 2)
        components.append({"name": "桥面梁", "model": "简支梁（均布）", "delta_mm": bm["delta_mm"], "sigma_mpa": bm["sigma_mpa"], "detail": f"M={bm['moment_nmm']:.0f} N·mm"})
        delta_max = bm["delta_mm"]
        sigma_max = bm["sigma_mpa"]
        field = _field_plate(span, width, bm["delta_mm"])

        pier_load = load_n / max(spec.pier_count, 1) + (mass_g / 1000.0) * 9.81 / max(spec.pier_count, 1) * 0.6
        pier_section = max(spec.span_mm * 0.03, 40.0)
        col = column_check(pier_load, max(spec.height_mm - t, 50.0), pier_section, material.E_mpa)
        components.append({"name": f"桥墩 ×{spec.pier_count}", "model": "轴压 + 屈曲", "delta_mm": col["shortening_mm"], "sigma_mpa": col["sigma_mpa"], "detail": f"屈曲安全系数 {col['buckling_safety']:.2f}"})
        buckling_min = min(buckling_min, col["buckling_safety"])

    elif isinstance(spec, ShelfSpec):
        span_for_service = spec.width_mm
        side_t = max(spec.board_thickness_mm, 18.0)
        clear = max(spec.width_mm - 2 * side_t, 50.0)
        per_level = load_n / max(spec.levels, 1)
        w = per_level / clear
        inertia = spec.depth_mm * spec.board_thickness_mm ** 3 / 12.0
        bm = beam_uniform(clear, w, material.E_mpa, inertia, spec.board_thickness_mm / 2)
        components.append({"name": "层板", "model": "简支梁（均布）", "delta_mm": bm["delta_mm"], "sigma_mpa": bm["sigma_mpa"], "detail": f"净跨 {clear:.0f} mm"})
        delta_max = bm["delta_mm"]
        sigma_max = bm["sigma_mpa"]
        field = _field_plate(clear, spec.depth_mm, bm["delta_mm"])

        col = column_check(load_n, spec.height_mm, side_t, material.E_mpa)
        components.append({"name": "侧板", "model": "轴压 + 屈曲", "delta_mm": col["shortening_mm"], "sigma_mpa": col["sigma_mpa"], "detail": f"屈曲安全系数 {col['buckling_safety']:.2f}"})
        sigma_max = max(sigma_max, col["sigma_mpa"])
        buckling_min = min(buckling_min, col["buckling_safety"])

    safety_stress = material.sigma_allow_mpa / max(sigma_max, 1e-9)
    safety = min(safety_stress, buckling_min if buckling_min < float("inf") else 99.0)
    allowable = span_for_service / 250.0
    limiting = max(components, key=lambda c: c["sigma_mpa"])["name"] if components else "未知"

    return {
        "max_deflection_mm": delta_max,
        "allowable_deflection_mm": allowable,
        "max_stress_mpa": sigma_max,
        "sigma_allow_mpa": material.sigma_allow_mpa,
        "safety_factor": safety,
        "target_safety": spec.safety_factor,
        "passes": bool(safety >= spec.safety_factor and delta_max <= allowable),
        "limiting_component": limiting,
        "components": components,
        "field": field,
        "mass_g": mass_g,
        "note": "工程近似：用于方案比较，不作为设计定案",
    }
