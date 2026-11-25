"""2.5D 优化：面板平面 SIMP → 阈值 → 按厚度挤出 → 减重与刚度对照。

对外结论只报两组数：质量下降比例、最大挠度变化比例。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from structgen import load_config
from structgen.materials import get_material
from structgen.optimize.simp2d import simp
from structgen.schema import BridgeSpec, ChairSpec, ShelfSpec, SpecModel, TableSpec


def panel_of(spec: SpecModel) -> tuple[float, float, float, str]:
    """取"承载面板"的平面尺寸与厚度。"""
    if isinstance(spec, TableSpec):
        return spec.span_mm, spec.depth_mm, spec.top_thickness_mm, "桌面板"
    if isinstance(spec, ChairSpec):
        return spec.seat_width_mm, spec.seat_depth_mm, spec.seat_thickness_mm, "座面板"
    if isinstance(spec, BridgeSpec):
        return spec.span_mm, spec.width_mm, spec.deck_thickness_mm, "桥面板"
    if isinstance(spec, ShelfSpec):
        return spec.width_mm, spec.depth_mm, spec.board_thickness_mm, "层板"
    return 1000.0, 500.0, 20.0, "面板"


def _save_density_png(density: np.ndarray, path: Path, title: str) -> str:
    import matplotlib

    matplotlib.use("Agg")
    matplotlib.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]
    matplotlib.rcParams["axes.unicode_minus"] = False
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7.2, 3.6), dpi=120)
    im = ax.imshow(density, origin="lower", cmap="gray_r", aspect="auto")
    ax.set_title(title)
    ax.set_xlabel("x / 单元")
    ax.set_ylabel("y / 单元")
    fig.colorbar(im, ax=ax, label="材料密度")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return str(path)


def _row_runs(density: np.ndarray, threshold: float) -> list[tuple[float, float, float, float]]:
    """把阈值化后的密度场按"行内连续段"合并成矩形块，返回 (cx, cy, len_x, len_y)（单位：格）。"""
    ny, nx = density.shape
    runs: list[tuple[float, float, float, float]] = []
    for j in range(ny):
        row = density[j] > threshold
        i = 0
        while i < nx:
            if not row[i]:
                i += 1
                continue
            k = i
            while k + 1 < nx and row[k + 1]:
                k += 1
            runs.append((i + (k - i + 1) / 2.0, j + 0.5, float(k - i + 1), 1.0))
            i = k + 1
    return runs


def _export_optimized_panel(
    density: np.ndarray, a: float, b: float, t_after: float, out: Path, threshold: float
) -> dict[str, Any]:
    """把 2.5D 优化结果挤出成网格，导出 STL / GLB，供预览器切换显示优化件。"""
    import trimesh

    ny, nx = density.shape
    dx, dy = a / nx, b / ny
    runs = _row_runs(density, threshold)
    boxes = []
    for cx, cy, lx, ly in runs:
        box = trimesh.creation.box(extents=(lx * dx, ly * dy, t_after))
        box.apply_translation((cx * dx - a / 2.0, cy * dy - b / 2.0, t_after / 2.0))
        boxes.append(box)
    # 行段数量通常 100~600，先拼接；能并集且规模不大时再做布尔并集（更干净的水密网格）
    mesh = trimesh.util.concatenate(boxes)
    if len(boxes) <= 400:
        try:
            merged = trimesh.boolean.union(boxes, engine="manifold")
            if merged is not None and len(merged.faces) > 0:
                mesh = merged
        except Exception:  # noqa: BLE001 - 布尔失败就退回拼接，不影响主流程
            pass
    mesh.merge_vertices()

    filled_cells = sum(lx * ly for _, _, lx, ly in runs)
    volume = float(filled_cells * dx * dy * t_after)
    stl_path = out / "optimized_panel.stl"
    glb_path = out / "optimized_panel.glb"
    mesh.export(stl_path)
    try:
        mesh.export(glb_path)
    except Exception:  # noqa: BLE001 - GLB 导出失败不影响 STL
        glb_path = None
    return {
        "optimized_stl": str(stl_path),
        "optimized_glb": str(glb_path) if glb_path else None,
        "mesh_volume_mm3": round(volume, 1),
        "mesh_triangles": int(len(mesh.faces)),
        "mesh_watertight": bool(mesh.is_watertight),
        "mesh_self_intersections": _self_intersections(mesh),
        "mesh_filled_fraction": round(filled_cells / (nx * ny), 3),
        "mesh_boxes": len(boxes),
    }


def _self_intersections(mesh: Any) -> int | None:
    """优化件也过一遍自相交检测；面数超限返回 None（由调用方标注跳过）。"""
    try:
        from structgen.geometry.selfcheck import count_self_intersections

        return count_self_intersections(mesh)
    except Exception:  # noqa: BLE001 - 检测失败不影响导出
        return None


def optimize(
    spec: SpecModel,
    analysis: dict[str, Any],
    out_dir: Path | str,
    mass_total_g: float = 0.0,
) -> dict[str, Any]:
    cfg = load_config().get("optimize", {})
    nelx = int(cfg.get("nelx", 80))
    nely = int(cfg.get("nely", 40))
    volfrac = float(cfg.get("volume_fraction", 0.5))
    iters = int(cfg.get("iterations", 30))
    penal = float(cfg.get("penal", 3.0))
    rmin = float(cfg.get("filter_radius", 1.5))
    target_ratio = float(cfg.get("deflection_target", 1.06))
    scale_max = float(cfg.get("thickness_scale_max", 1.35))
    mesh_thr = float(cfg.get("mesh_threshold", 0.5))
    export_mesh = bool(cfg.get("export_mesh", True))

    a, b, t, label = panel_of(spec)
    rho = get_material(spec.material.value).rho_g_mm3
    panel_volume = a * b * t
    panel_mass = panel_volume * rho

    base = simp(nelx, nely, volfrac=1.0, penal=penal, rmin=rmin, maxiter=1)
    opt = simp(nelx, nely, volfrac=volfrac, penal=penal, rmin=rmin, maxiter=iters)

    disp0 = max(base["max_disp"], 1e-12)
    disp1 = opt["max_disp"]
    ratio = disp1 / disp0

    # 挤出厚度是可调设计变量：板弯曲刚度 ∝ t³，
    # 因此按 (ratio / 目标增幅)^(1/3) 加厚，把挠度守回目标以内（默认 +6%，低于验收线 +10%）。
    lambda_t = 1.0 if ratio <= target_ratio else min((ratio / target_ratio) ** (1.0 / 3.0), scale_max)
    thickness_after = t * lambda_t
    residual_ratio = ratio / lambda_t ** 3

    mass_after_panel = panel_mass * opt["volume_fraction_actual"] * lambda_t
    mass_reduction = 1.0 - mass_after_panel / max(panel_mass, 1e-12)
    delta_before = float(analysis.get("max_deflection_mm", 0.0))
    delta_after = delta_before * residual_ratio if delta_before > 0 else 0.0
    total_after = mass_total_g - (panel_mass - mass_after_panel)

    out = Path(out_dir) / "optimize"
    out.mkdir(parents=True, exist_ok=True)
    png = _save_density_png(opt["density"], out / "density.png", f"{label} SIMP 材料分布（体积分数 {volfrac:.2f}）")

    mesh_info: dict[str, Any] = {}
    if export_mesh:
        try:
            mesh_info = _export_optimized_panel(opt["density"], a, b, thickness_after, out, mesh_thr)
            mesh_info["mesh_mass_g"] = round(mesh_info["mesh_volume_mm3"] * rho, 1)
        except Exception as exc:  # noqa: BLE001 - 网格导出失败不影响指标与主流程
            mesh_info = {"mesh_error": f"{type(exc).__name__}: {exc}"}

    thr = mesh_thr
    filled = float((opt["density"] > thr).mean())
    return {
        "backend": "simp25d",
        "panel": label,
        "domain_mm": [a, b],
        "thickness_mm": t,
        "thickness_after_mm": round(thickness_after, 1),
        "thickness_scale": round(lambda_t, 3),
        "nelx": nelx,
        "nely": nely,
        "iterations": iters,
        "volume_fraction_target": volfrac,
        "volume_fraction_actual": opt["volume_fraction_actual"],
        "coverage_after_threshold": filled,
        "mass_panel_before_g": panel_mass,
        "mass_panel_after_g": mass_after_panel,
        "mass_total_before_g": mass_total_g,
        "mass_total_after_g": total_after,
        "mass_reduction_pct": mass_reduction * 100.0,
        "relative_stiffness_disp_ratio": ratio,
        "deflection_before_mm": delta_before,
        "deflection_after_mm": delta_after,
        "deflection_change_pct": (residual_ratio - 1.0) * 100.0,
        "compliance_history": opt["compliance_history"],
        "density_png": png,
        **mesh_info,
        "passes_mass": mass_reduction >= 0.20,
        "passes_deflection": (residual_ratio - 1.0) <= 0.1001,
        "note": (
            f"平面 SIMP 体积分数 {opt['volume_fraction_actual']:.2f}；挤出厚度 {t:.1f}→{thickness_after:.1f} mm（×{lambda_t:.2f}）"
            "，按板弯曲刚度 ∝ t³ 守回挠度约束。挠度为模型折算，非三维重分析，报告中需注明"
        ),
    }
