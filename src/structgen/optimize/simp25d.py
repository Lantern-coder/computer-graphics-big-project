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
from structgen.optimize.boundary import BoundaryOptions, resolve_boundary
from structgen.optimize.simp2d import evaluate_density, simp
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


def _save_stress_field(
    stress: np.ndarray,
    a: float,
    b: float,
    thickness_mm: float,
    out: Path,
) -> dict[str, Any]:
    """导出 2D 面板的相对 von Mises 应力场（uint8 + JSON + 预览图）。

    应力来自单位载荷、单位厚度的平面应力模型，因此这里只保存归一化后的
    相对场；绝对 MPa 需要调用方另行做量纲还原，不能直接使用本字段。
    """
    import json

    import matplotlib

    matplotlib.use("Agg")
    matplotlib.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]
    matplotlib.rcParams["axes.unicode_minus"] = False
    import matplotlib.pyplot as plt

    arr = np.asarray(stress, dtype=np.float64)
    peak = float(np.max(arr)) if arr.size else 0.0
    # 四角支承/集中载荷会在角点产生离散奇异，直接按 max 归一化会把中间场压成全黑。
    # 用 P99 截断显示范围，角点饱和为红色，内部梯度仍然可见；峰值单独保留。
    clip = float(np.percentile(arr, 99)) if arr.size else 0.0
    clip = max(clip, 1e-12)
    normalized = np.clip(arr / clip, 0.0, 1.0)
    frames = np.clip(np.rint(normalized * 255.0), 0, 255).astype(np.uint8)

    bin_path = out / "stress_field.bin"
    json_path = out / "stress_field.json"
    png_path = out / "stress_field.png"
    frames.tofile(bin_path)
    meta = {
        "file": bin_path.name,
        "dtype": "uint8",
        "shape": [int(arr.shape[0]), int(arr.shape[1])],
        "order": "C",
        "scale": 255.0,
        "normalized": True,
        "unit": "relative_von_mises",
        "min": 0.0,
        "max": 1.0,
        "peak_relative": round(peak, 6),
        "clip_relative": round(clip, 6),
        "clip_percentile": 99,
        "domain_mm": [float(a), float(b)],
        "thickness_mm": round(float(thickness_mm), 3),
        "note": "2D 单位载荷平面应力模型的相对 Mises 场；P99 截断显示，非 MPa 绝对应力",
    }
    json_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    fig, ax = plt.subplots(figsize=(7.2, 3.6), dpi=120)
    im = ax.imshow(normalized, origin="lower", cmap="inferno", aspect="auto", vmin=0.0, vmax=1.0)
    ax.set_title("面板相对 Mises 应力场（P99 截断）")
    ax.set_xlabel("x / 单元")
    ax.set_ylabel("y / 单元")
    fig.colorbar(im, ax=ax, label="相对应力")
    fig.tight_layout()
    fig.savefig(png_path)
    plt.close(fig)

    return {
        "stress_field_bin": str(bin_path),
        "stress_field_json": str(json_path),
        "stress_field_png": str(png_path),
        "stress_field_shape": [int(arr.shape[0]), int(arr.shape[1])],
        "stress_field_peak_relative": round(peak, 6),
        "stress_field_clip_relative": round(clip, 6),
        "stress_field_note": meta["note"],
    }


def _row_runs(density: np.ndarray, threshold: float) -> list[tuple[float, float, float, float]]:
    """把阈值化后的密度场按"行内连续段"合并成矩形块，返回 (cx, cy, len_x, len_y)（单位：格）。

    保留此函数用于兼容旧报告/对照；新的面板网格走 `_contour_polygons()` 的等值线重建。
    """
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


def _contour_polygons(
    density: np.ndarray, a: float, b: float, threshold: float
) -> list[Any]:
    """用 marching squares 从密度场提取等值线，返回以 mm 为单位的 shapely 多边形。

    密度值是单元中心采样。先在外圈补一圈 0，等值线在补边内闭合，材料贴到
    设计域边界时不会被"削掉"半格；再把格坐标映射到 [-a/2, a/2] × [-b/2, b/2]。
    """
    import contourpy
    from shapely.geometry import Polygon
    from shapely.validation import make_valid

    ny, nx = density.shape
    dx, dy = a / nx, b / ny
    z = np.pad(np.asarray(density, dtype=np.float64), 1, mode="constant", constant_values=0.0)
    cg = contourpy.contour_generator(
        z=z,
        line_type=contourpy.LineType.Separate,
        fill_type=contourpy.FillType.OuterCode,
    )
    upper = max(1.0, threshold + 1e-6)
    points, codes = cg.filled(float(threshold), upper)

    polygons: list[Any] = []
    for path, code in zip(points, codes, strict=False):
        if path is None or len(path) < 3:
            continue
        # contourpy 的 OuterCode 把"外环 + 若干孔"放进同一条路径，用 MOVETO 切分。
        starts = np.flatnonzero(np.asarray(code) == 1)
        if len(starts) == 0:
            starts = np.array([0])
        starts = np.sort(starts)
        rings: list[np.ndarray] = []
        for idx, start in enumerate(starts):
            end = int(starts[idx + 1]) if idx + 1 < len(starts) else len(path)
            ring = np.asarray(path[start:end], dtype=np.float64)
            if len(ring) < 3:
                continue
            if not np.allclose(ring[0], ring[-1]):
                ring = np.vstack([ring, ring[0]])
            rings.append(ring)
        if not rings:
            continue

        outer = np.column_stack(((rings[0][:, 0] - 0.5) * dx - a / 2.0, (rings[0][:, 1] - 0.5) * dy - b / 2.0))
        holes = [
            np.column_stack(((r[:, 0] - 0.5) * dx - a / 2.0, (r[:, 1] - 0.5) * dy - b / 2.0))
            for r in rings[1:]
        ]
        poly = Polygon(outer, holes)
        if not poly.is_valid:
            poly = make_valid(poly)
        if poly.is_empty:
            continue
        parts = [poly] if poly.geom_type == "Polygon" else [
            g for g in poly.geoms if g.geom_type == "Polygon"
        ]
        for part in parts:
            if part.is_empty or part.area <= 0.25 * dx * dy:
                continue
            # 轻微简化，去掉等值线在单元边界上的冗余共线点；tol 小于半格，保留拓扑。
            simplified = part.simplify(0.3 * min(dx, dy), preserve_topology=True)
            polygons.append(simplified if not simplified.is_empty else part)
    return polygons


def _polygon_parts(geom: Any) -> list[Any]:
    if geom is None or geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [geom]
    return [g for g in geom.geoms if g.geom_type == "Polygon" and not g.is_empty]


def _apply_min_feature(
    polygons: list[Any], min_feature_mm: float
) -> tuple[list[Any], float, bool]:
    """对等值线做形态学开运算，去掉小于最小打印特征的细杆。

    返回（处理后的多边形，面积损失比例，是否真正应用）。如果开运算把
    材料掏掉太多或全部掏空，就保留原轮廓并标记未应用，避免"为了可打印
    把承重结构删没"。
    """
    if min_feature_mm <= 0:
        return polygons, 0.0, False
    radius = float(min_feature_mm) / 2.0
    original_area = sum(float(p.area) for p in polygons)
    opened: list[Any] = []
    for poly in polygons:
        try:
            shrunk = poly.buffer(-radius, join_style=2)
            grown = shrunk.buffer(radius, join_style=2)
        except Exception:  # noqa: BLE001 - 单个多边形开运算失败就保留原形
            return polygons, 0.0, False
        opened.extend(_polygon_parts(grown))
    if not opened:
        return polygons, 0.0, False
    new_area = sum(float(p.area) for p in opened)
    removed_pct = 100.0 * max(0.0, 1.0 - new_area / max(original_area, 1e-12))
    if removed_pct <= 0.01:
        # 开运算没有删掉任何细杆时，保留原轮廓，避免无意义的顶点增密。
        return polygons, 0.0, False
    if new_area <= 0.01 * max(original_area, 1e-12) or removed_pct > 25.0:
        return polygons, removed_pct, False
    return opened, removed_pct, True


def _verify_reconstruction(
    polygons: list[Any],
    density: np.ndarray,
    a: float,
    b: float,
    lambda_t: float,
    delta_before: float,
    nelx: int,
    nely: int,
    supports: str,
    support_positions: tuple[float, ...],
    load_case: str,
    load_region: float,
    load_offset: tuple[float, float],
    tolerance_pct: float,
) -> dict[str, Any]:
    """把等值线轮廓投影回 FE 网格，做一次独立的 2D 平面应力校核。

    这不是 3D 重分析：它只回答"marching squares 重建后的二值面板，在同一
    边界/载荷下是否还接近 SIMP 预测的柔度"。空单元给 1% 弱材料、线性插值，
    避免离散后的孤立小块让刚度矩阵奇异，也避免 1e-6 材料造成条件数爆炸。
    """
    import shapely
    from shapely.ops import unary_union

    union = unary_union(polygons)
    xs = -a / 2.0 + (np.arange(nelx) + 0.5) * (a / nelx)
    ys = -b / 2.0 + (np.arange(nely) + 0.5) * (b / nely)
    xx, yy = np.meshgrid(xs, ys)
    inside = shapely.contains_xy(union, xx, yy)
    # 二值重建的"空"单元给 1% 弱材料，并用线性插值（penal=1）求解。
    # 若用 SIMP 的 penal=3，1% 会变成 1e-6，稀疏矩阵条件数过大，柔度会失真。
    rho_reconstructed = np.where(inside, 1.0, 0.01)

    kwargs_base = {
        "nelx": nelx,
        "nely": nely,
        "supports": supports,
        "support_positions": support_positions,
        "load_case": load_case,
        "load_region": load_region,
        "load_offset": load_offset,
        "penal": 3.0,
    }
    c_base = evaluate_density(np.ones((nely, nelx)), **kwargs_base)
    c_simp = evaluate_density(density, **kwargs_base)
    kwargs_binary = {**kwargs_base, "penal": 1.0}
    c_reconstructed = evaluate_density(rho_reconstructed, **kwargs_binary)
    if c_base["max_disp"] <= 0:
        return {"reanalysis_error": "基线位移为 0，无法校核"}

    ratio_simp = c_simp["max_disp"] / c_base["max_disp"]
    ratio_reconstructed = c_reconstructed["max_disp"] / c_base["max_disp"]
    error_pct = (ratio_reconstructed / max(ratio_simp, 1e-12) - 1.0) * 100.0
    simp_deflection_change = (ratio_simp / lambda_t ** 3 - 1.0) * 100.0
    reconstructed_deflection_change = (ratio_reconstructed / lambda_t ** 3 - 1.0) * 100.0
    return {
        "reanalysis_method": "contour_binary_2d_fe",
        "reanalysis_base_compliance": round(float(c_base["compliance"]), 6),
        "reanalysis_simp_compliance": round(float(c_simp["compliance"]), 6),
        "reanalysis_contour_compliance": round(float(c_reconstructed["compliance"]), 6),
        "reanalysis_simp_deflection_change_pct": round(simp_deflection_change, 3),
        "reanalysis_deflection_change_pct": round(reconstructed_deflection_change, 3),
        "reanalysis_error_pct": round(error_pct, 3),
        "reanalysis_tolerance_pct": round(tolerance_pct, 3),
        "reanalysis_pass": bool(abs(error_pct) <= tolerance_pct),
        "reanalysis_contour_filled_fraction": round(float(inside.mean()), 4),
        "reanalysis_deflection_mm": round(delta_before * ratio_reconstructed / lambda_t ** 3, 5),
        "reanalysis_note": "等值线二值面板的独立 2D 平面应力校核，不是 3D 重分析",
    }


def _export_optimized_panel(
    density: np.ndarray,
    a: float,
    b: float,
    t_after: float,
    out: Path,
    threshold: float,
    min_feature_mm: float = 0.0,
    return_polygons: bool = False,
) -> dict[str, Any]:
    """把 2.5D 优化结果用 marching squares 等值线挤出成网格。"""
    import trimesh

    raw_polygons = _contour_polygons(density, a, b, threshold)
    if not raw_polygons:
        raise ValueError("等值线重建没有得到任何闭合多边形，请检查密度阈值")
    polygons, removed_pct, min_feature_applied = _apply_min_feature(raw_polygons, min_feature_mm)
    if not polygons:
        raise ValueError("最小特征过滤后没有剩余材料")

    pieces = []
    for poly in polygons:
        piece = trimesh.creation.extrude_polygon(poly, height=t_after)
        if len(piece.faces) > 0:
            pieces.append(piece)
    if not pieces:
        raise ValueError("等值线多边形三角化失败")

    mesh = trimesh.util.concatenate(pieces)
    mesh.merge_vertices()

    volume = float(abs(mesh.volume))
    threshold_area = float((np.asarray(density) > threshold).mean() * a * b)
    contour_area = float(sum(float(p.area) for p in polygons))
    area_error_pct = 100.0 * (contour_area / max(threshold_area, 1e-12) - 1.0)
    stl_path = out / "optimized_panel.stl"
    glb_path = out / "optimized_panel.glb"
    mesh.export(stl_path)
    try:
        mesh.export(glb_path)
    except Exception:  # noqa: BLE001 - GLB 导出失败不影响 STL
        glb_path = None
    info = {
        "optimized_stl": str(stl_path),
        "optimized_glb": str(glb_path) if glb_path else None,
        "mesh_volume_mm3": round(volume, 1),
        "mesh_triangles": int(len(mesh.faces)),
        "mesh_watertight": bool(mesh.is_watertight),
        "mesh_self_intersections": _self_intersections(mesh),
        "mesh_filled_fraction": round(volume / max(a * b * t_after, 1e-12), 3),
        "mesh_boxes": 0,
        "mesh_method": "marching_squares",
        "mesh_contours": len(polygons),
        "mesh_contour_rings": int(sum(1 + len(p.interiors) for p in polygons)),
        "mesh_islands": int(mesh.body_count),
        "mesh_contour_area_mm2": round(contour_area, 1),
        "mesh_threshold_area_mm2": round(threshold_area, 1),
        "mesh_contour_area_error_pct": round(area_error_pct, 2),
        "mesh_min_feature_mm": round(float(min_feature_mm), 2),
        "mesh_min_feature_removed_pct": round(float(removed_pct), 2),
        "mesh_min_feature_applied": bool(min_feature_applied),
    }
    if return_polygons:
        info["_polygons"] = polygons
    return info


def _save_density_history(
    opt: dict[str, Any],
    out: Path,
    a: float,
    b: float,
    t_after: float,
    threshold: float,
    boundary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """导出 SIMP 迭代密度快照：uint8 二进制 + JSON 元数据 + npz 原始浮点数据。"""
    import json

    history = np.stack(opt["density_history"], axis=0).astype(np.float32)
    frames = np.clip(np.rint(history * 255.0), 0, 255).astype(np.uint8)
    bin_path = out / "density_hist.bin"
    json_path = out / "density_hist.json"
    npz_path = out / "density_hist.npz"
    frames.tofile(bin_path)
    np.savez_compressed(
        npz_path,
        density=history,
        iterations=np.asarray(opt["density_history_iters"], dtype=np.int32),
    )
    meta = {
        "file": bin_path.name,
        "dtype": "uint8",
        "shape": [int(frames.shape[0]), int(frames.shape[1]), int(frames.shape[2])],
        "order": "C",
        "scale": 255.0,
        "iterations": [int(v) for v in opt["density_history_iters"]],
        "compliance_history": [float(v) for v in opt["compliance_history"]],
        "threshold": float(threshold),
        "nelx": int(opt["nelx"]),
        "nely": int(opt["nely"]),
        "domain_mm": [float(a), float(b)],
        "thickness_after_mm": round(float(t_after), 2),
        **({"boundary_conditions": boundary} if boundary else {}),
    }
    json_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "density_hist_bin": str(bin_path),
        "density_hist_json": str(json_path),
        "density_hist_npz": str(npz_path),
        "density_history_frames": int(frames.shape[0]),
        "density_history_shape": [int(frames.shape[0]), int(frames.shape[1]), int(frames.shape[2])],
        "density_history_iters": [int(v) for v in opt["density_history_iters"]],
        "density_history_threshold": float(threshold),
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
    boundary: BoundaryOptions | dict | None = None,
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
    snapshot_every = int(cfg.get("snapshot_every", 5))
    export_mesh = bool(cfg.get("export_mesh", True))
    min_feature_mm = float(cfg.get("min_feature_mm", 6.0))
    reanalysis_tolerance_pct = float(cfg.get("reanalysis_tolerance_pct", 15.0))

    a, b, t, label = panel_of(spec)
    rho = get_material(spec.material.value).rho_g_mm3
    panel_volume = a * b * t
    panel_mass = panel_volume * rho

    bc = resolve_boundary(spec, boundary)
    fe_kwargs = {
        "nelx": nelx,
        "nely": nely,
        "supports": bc.supports,
        "support_positions": bc.support_positions,
        "load_case": bc.load,
        "load_region": bc.load_region,
        "load_offset": bc.load_offset,
        "penal": penal,
    }
    base = evaluate_density(np.ones((nely, nelx)), **fe_kwargs)
    opt = simp(
        volfrac=volfrac,
        rmin=rmin,
        maxiter=iters,
        snapshot_every=snapshot_every,
        **fe_kwargs,
    )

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
    boundary_report = bc.to_report(a, b, t, thickness_after)

    out = Path(out_dir) / "optimize"
    out.mkdir(parents=True, exist_ok=True)
    png = _save_density_png(
        opt["density"], out / "density.png", f"{label} SIMP 材料分布（体积分数 {volfrac:.2f}）"
    )
    history_info = _save_density_history(
        opt, out, a, b, thickness_after, mesh_thr, boundary=boundary_report
    )
    stress_info = _save_stress_field(opt["stress_field"], a, b, thickness_after, out)

    mesh_info: dict[str, Any] = {}
    assembly_info: dict[str, Any] = {}
    verification: dict[str, Any] = {}
    if export_mesh:
        try:
            mesh_info = _export_optimized_panel(
                opt["density"],
                a,
                b,
                thickness_after,
                out,
                mesh_thr,
                min_feature_mm=min_feature_mm,
                return_polygons=True,
            )
            polygons = mesh_info.pop("_polygons", [])
            mesh_info["mesh_mass_g"] = round(mesh_info["mesh_volume_mm3"] * rho, 1)
            min_feature_ok = min_feature_mm <= 0 or float(
                mesh_info.get("mesh_min_feature_removed_pct", 0.0)
            ) <= 15.0
            mesh_info["mesh_min_feature_ok"] = bool(min_feature_ok)
            mesh_info["mesh_printability_pass"] = bool(
                mesh_info.get("mesh_watertight")
                and mesh_info.get("mesh_self_intersections") == 0
                and mesh_info.get("mesh_islands", 0) <= 1
                and min_feature_ok
            )
            assembly_info = _export_optimized_assembly(
                Path(mesh_info["optimized_stl"]), spec, thickness_after, rho, out
            )
            if polygons:
                verification = _verify_reconstruction(
                    polygons,
                    opt["density"],
                    a,
                    b,
                    lambda_t,
                    delta_before,
                    nelx,
                    nely,
                    bc.supports,
                    bc.support_positions,
                    bc.load,
                    bc.load_region,
                    bc.load_offset,
                    reanalysis_tolerance_pct,
                )
                mesh_info.update(verification)
        except Exception as exc:  # noqa: BLE001 - 网格导出失败不影响指标与主流程
            mesh_info = {**mesh_info, "mesh_error": f"{type(exc).__name__}: {exc}"}

    # 有完整装配网格时以网格实测体积为准；没有时退回参数化体积估算。
    total_after = float(assembly_info.get("assembly_mass_g", total_after_est))
    mass_reduction_total = 1.0 - total_after / max(mass_total_g, 1e-12)
    filled = float((opt["density"] > mesh_thr).mean())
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
        "supports": bc.supports,
        "load": bc.load,
        "load_region": bc.load_region,
        "load_direction": "down",
        "load_offset_normalized": list(bc.load_offset),
        "boundary_conditions": boundary_report,
        "verification": verification,
        **history_info,
        **stress_info,
        **mesh_info,
        **assembly_info,
        "passes_mass": mass_reduction_total >= 0.20,
        "passes_deflection": (residual_ratio - 1.0) <= 0.1001,
        "note": (
            f"平面 SIMP 体积分数 {opt['volume_fraction_actual']:.2f}；"
            f"挤出厚度 {t:.1f}→{thickness_after:.1f} mm（×{lambda_t:.2f}），"
            "按板弯曲刚度 ∝ t³ 守回挠度约束。优化面板已与原支撑合成完整装配件；"
            "整件减重按装配网格体积计算，挠度仍为模型折算，非三维重分析。"
            "reanalysis 是对等值线二值面板的独立 2D 校核，不是 3D 重分析。"
        ),
    }
    result["optimized_panel_stl"] = mesh_info.get("optimized_stl")
    result["optimized_panel_glb"] = mesh_info.get("optimized_glb")
    if assembly_info.get("optimized_assembly_stl"):
        # 新 run 的默认优化件是完整装配；面板文件保留作诊断与单独打印。
        result["optimized_stl"] = assembly_info["optimized_assembly_stl"]
        result["optimized_glb"] = assembly_info.get("optimized_assembly_glb")
    return result
