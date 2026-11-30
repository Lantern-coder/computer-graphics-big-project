"""2.5D 优化：面板平面 SIMP → 阈值 → 按厚度挤出 → 减重与刚度对照。

对外结论只报两组数：质量下降比例、最大挠度变化比例。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from structgen import load_config
from structgen.geometry.registry import build_layout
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


def _panel_placements(spec: SpecModel) -> tuple[list[dict[str, Any]], list[float]]:
    """返回不参与 2.5D 优化的支撑基元，以及优化面板的原顶面高度。

    桌/桥替换第一块面板；椅保留腿与靠背；置物架对每一层应用同一层板优化结果。
    新面板顶面与原面板顶面对齐，厚度向下增加，整体外形高度不变。
    """
    prims = build_layout(spec).prims
    if isinstance(spec, TableSpec):
        return prims[1:], [spec.height_mm]
    if isinstance(spec, ChairSpec):
        return prims[1:], [spec.seat_height_mm]
    if isinstance(spec, BridgeSpec):
        return prims[1:], [spec.height_mm]
    if isinstance(spec, ShelfSpec):
        # 模板前两项是两块侧板，其余每项是一层层板。
        return prims[:2], [p["center"][2] + p["size"][2] / 2.0 for p in prims[2:]]
    return prims[1:], [700.0]


def _prim_mesh(prim: dict[str, Any]) -> Any:
    import trimesh

    if prim["kind"] == "box":
        mesh = trimesh.creation.box(extents=prim["size"])
    else:
        mesh = trimesh.creation.cylinder(radius=prim["radius"], height=prim["height"], sections=48)
    mesh.apply_translation(prim["center"])
    return mesh


def _export_optimized_assembly(
    panel_stl: Path,
    spec: SpecModel,
    thickness_after: float,
    rho: float,
    out: Path,
) -> dict[str, Any]:
    """把优化面板放回原顶面位置，与原支撑合成可预览/可打印的完整优化件。"""
    import trimesh

    support_prims, panel_tops = _panel_placements(spec)
    source = trimesh.load(panel_stl, force="mesh")
    pieces = [_prim_mesh(p) for p in support_prims]
    for top_z in panel_tops:
        panel = source.copy()
        # 面板 STL 自身位于 z=0..t_after；顶面对齐，厚度向下增长。
        panel.apply_translation((0.0, 0.0, top_z - thickness_after))
        pieces.append(panel)

    mesh = trimesh.util.concatenate(pieces)
    export_mode = "concatenate"
    try:
        fused = trimesh.boolean.union(pieces, engine="manifold")
        if fused is not None and len(fused.faces) > 0:
            mesh = fused
            export_mode = "manifold_union"
    except Exception:  # noqa: BLE001 - 布尔失败仍保留完整装配，不让主流程失败
        pass
    mesh.merge_vertices()
    stl_path = out / "optimized_assembly.stl"
    glb_path = out / "optimized_assembly.glb"
    mesh.export(stl_path)
    try:
        mesh.export(glb_path)
    except Exception:  # noqa: BLE001
        glb_path = None
    volume = float(abs(mesh.volume))
    return {
        "optimized_assembly_stl": str(stl_path),
        "optimized_assembly_glb": str(glb_path) if glb_path else None,
        "assembly_export_mode": export_mode,
        "assembly_panel_count": len(panel_tops),
        "assembly_support_prims": len(support_prims),
        "assembly_volume_mm3": round(volume, 1),
        "assembly_mass_g": round(volume * rho, 1),
        "assembly_triangles": int(len(mesh.faces)),
        "assembly_watertight": bool(mesh.is_watertight),
        "assembly_single_shell": int(mesh.body_count) == 1,
        "assembly_bbox_mm": [round(float(v), 2) for v in mesh.extents],
        "assembly_self_intersections": _self_intersections(mesh),
        "assembly_bounds": [[round(float(v), 3) for v in row] for row in mesh.bounds],
    }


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

    _, panel_tops = _panel_placements(spec)
    panel_count = len(panel_tops)
    panel_mass_before = panel_mass * panel_count
    mass_after_panel = panel_mass_before * opt["volume_fraction_actual"] * lambda_t
    mass_reduction_panel = 1.0 - mass_after_panel / max(panel_mass_before, 1e-12)
    delta_before = float(analysis.get("max_deflection_mm", 0.0))
    delta_after = delta_before * residual_ratio if delta_before > 0 else 0.0
    total_after_est = mass_total_g - (panel_mass_before - mass_after_panel)

    out = Path(out_dir) / "optimize"
    out.mkdir(parents=True, exist_ok=True)
    png = _save_density_png(opt["density"], out / "density.png", f"{label} SIMP 材料分布（体积分数 {volfrac:.2f}）")

    mesh_info: dict[str, Any] = {}
    assembly_info: dict[str, Any] = {}
    if export_mesh:
        try:
            mesh_info = _export_optimized_panel(opt["density"], a, b, thickness_after, out, mesh_thr)
            mesh_info["mesh_mass_g"] = round(mesh_info["mesh_volume_mm3"] * rho, 1)
            assembly_info = _export_optimized_assembly(
                Path(mesh_info["optimized_stl"]), spec, thickness_after, rho, out
            )
        except Exception as exc:  # noqa: BLE001 - 网格导出失败不影响指标与主流程
            mesh_info = {**mesh_info, "mesh_error": f"{type(exc).__name__}: {exc}"}

    # 有完整装配网格时以网格实测体积为准；没有时退回参数化体积估算。
    total_after = float(assembly_info.get("assembly_mass_g", total_after_est))
    mass_reduction_total = 1.0 - total_after / max(mass_total_g, 1e-12)
    thr = mesh_thr
    filled = float((opt["density"] > thr).mean())
    result = {
        "backend": "simp25d",
        "panel": label,
        "panel_count": panel_count,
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
        "mass_panel_each_before_g": panel_mass,
        "mass_panel_before_g": panel_mass_before,
        "mass_panel_after_g": mass_after_panel,
        "mass_total_before_g": mass_total_g,
        "mass_total_after_est_g": total_after_est,
        "mass_total_after_g": total_after,
        "mass_reduction_pct": mass_reduction_total * 100.0,
        "panel_mass_reduction_pct": mass_reduction_panel * 100.0,
        "relative_stiffness_disp_ratio": ratio,
        "deflection_before_mm": delta_before,
        "deflection_after_mm": delta_after,
        "deflection_change_pct": (residual_ratio - 1.0) * 100.0,
        "compliance_history": opt["compliance_history"],
        "density_png": png,
        **mesh_info,
        **assembly_info,
        "passes_mass": mass_reduction_total >= 0.20,
        "passes_deflection": (residual_ratio - 1.0) <= 0.1001,
        "note": (
            f"平面 SIMP 体积分数 {opt['volume_fraction_actual']:.2f}；挤出厚度 {t:.1f}→{thickness_after:.1f} mm（×{lambda_t:.2f}）"
            "，按板弯曲刚度 ∝ t³ 守回挠度约束。优化面板已与原支撑合成完整装配件；"
            "整件减重按装配网格体积计算，挠度仍为模型折算，非三维重分析"
        ),
    }
    result["optimized_panel_stl"] = mesh_info.get("optimized_stl")
    result["optimized_panel_glb"] = mesh_info.get("optimized_glb")
    if assembly_info.get("optimized_assembly_stl"):
        # 新 run 的默认优化件是完整装配；面板文件保留作诊断与单独打印。
        result["optimized_stl"] = assembly_info["optimized_assembly_stl"]
        result["optimized_glb"] = assembly_info.get("optimized_assembly_glb")
    return result
