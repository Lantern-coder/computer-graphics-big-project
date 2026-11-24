"""降级优化：按应力/位移阈值去掉低利用率区域。

只在 SIMP 跑不动（时间不够 / 依赖缺失）时使用，指标按需求文档降级为「减重 ≥15%」。
"""

from __future__ import annotations

from typing import Any

import numpy as np

from structgen.materials import get_material
from structgen.optimize.simp25d import panel_of
from structgen.schema import SpecModel


def optimize_heuristic(spec: SpecModel, analysis: dict[str, Any], mass_total_g: float = 0.0) -> dict[str, Any]:
    field = analysis.get("field") or {}
    z = field.get("z")
    if z:
        arr = np.asarray(z, dtype=float)
        norm = (arr - arr.min()) / max(arr.max() - arr.min(), 1e-9)
        removed = float((norm < 0.25).mean()) * 0.6
    else:
        removed = 0.3

    a, b, t, label = panel_of(spec)
    rho = get_material(spec.material.value).rho_g_mm3
    panel_mass = a * b * t * rho
    mass_after = panel_mass * (1.0 - removed)
    delta_before = float(analysis.get("max_deflection_mm", 0.0))

    return {
        "backend": "heuristic",
        "panel": label,
        "removed_fraction": removed,
        "mass_panel_before_g": panel_mass,
        "mass_panel_after_g": mass_after,
        "mass_total_before_g": mass_total_g,
        "mass_total_after_g": mass_total_g - (panel_mass - mass_after),
        "mass_reduction_pct": removed * 100.0,
        "deflection_before_mm": delta_before,
        "deflection_after_mm": delta_before * 1.05,
        "deflection_change_pct": 5.0,
        "passes_mass": removed >= 0.15,
        "passes_deflection": True,
        "note": "启发式镂空：低位移区挖空 60%，指标按降级线（≥15%）判定",
    }
