"""按需 3D SIMP：粗体素六面体 + 真实支承/载荷映射 + 体素表面 STL。

与 2.5D 的区别：
- 2.5D 只在面板平面上求密度，再按板厚挤出；
- 3D 在整件包围盒内求三维密度，能把桌腿、椅腿、桥墩一起纳入优化。

定位：概念性整件材料分布，不是可制造的最终家具。默认粗网格（约 20k 单元以内），
只有用户明确点击“整件 3D 优化”时才计算，避免每次生成都跑大规模求解。
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import scipy.sparse as sp
from scipy import ndimage
from scipy.sparse.linalg import spsolve

from structgen import load_config
from structgen.geometry.templates.table import leg_positions
from structgen.materials import get_material
from structgen.schema import BridgeSpec, ChairSpec, ShelfSpec, SpecModel, TableSpec

Progress = Callable[[dict[str, Any]], None]


def hex8_stiffness(E: float = 1.0, nu: float = 0.3, dx: float = 1.0, dy: float = 1.0, dz: float = 1.0) -> np.ndarray:
    """8 节点六面体单元刚度矩阵，2×2×2 高斯积分。"""
    lam = E * nu / ((1.0 + nu) * (1.0 - 2.0 * nu))
    mu = E / (2.0 * (1.0 + nu))
    D = np.array(
        [
            [lam + 2 * mu, lam, lam, 0, 0, 0],
            [lam, lam + 2 * mu, lam, 0, 0, 0],
            [lam, lam, lam + 2 * mu, 0, 0, 0],
            [0, 0, 0, mu, 0, 0],
            [0, 0, 0, 0, mu, 0],
            [0, 0, 0, 0, 0, mu],
        ],
        dtype=float,
    )
    signs = np.array(
        [
            [-1, -1, -1],
            [1, -1, -1],
            [1, 1, -1],
            [-1, 1, -1],
            [-1, -1, 1],
            [1, -1, 1],
            [1, 1, 1],
            [-1, 1, 1],
        ],
        dtype=float,
    )
    gp = 1.0 / math.sqrt(3.0)
    points = [(xi, eta, zeta) for xi in (-gp, gp) for eta in (-gp, gp) for zeta in (-gp, gp)]
    det_j = dx * dy * dz / 8.0
    KE = np.zeros((24, 24))
    for xi, eta, zeta in points:
        dN = np.zeros((3, 8))
        for n, (sx, sy, sz) in enumerate(signs):
            dN[0, n] = 0.125 * sx * (1 + sy * eta) * (1 + sz * zeta)
            dN[1, n] = 0.125 * (1 + sx * xi) * sy * (1 + sz * zeta)
            dN[2, n] = 0.125 * (1 + sx * xi) * (1 + sy * eta) * sz
        dN[0] *= 2.0 / dx
        dN[1] *= 2.0 / dy
        dN[2] *= 2.0 / dz
        B = np.zeros((6, 24))
        B[0, 0::3] = dN[0]
        B[1, 1::3] = dN[1]
        B[2, 2::3] = dN[2]
        B[3, 0::3] = dN[1]
        B[3, 1::3] = dN[0]
        B[4, 1::3] = dN[2]
        B[4, 2::3] = dN[1]
        B[5, 0::3] = dN[2]
        B[5, 2::3] = dN[0]
        KE += B.T @ D @ B * det_j
    return KE


def _grid(
    a: float, b: float, c: float, voxel_mm: float, max_elements: int, voxel_z_mm: float | None = None
) -> tuple[int, int, int, float, float, float]:
    """按目标体素尺寸取整，并在单元数超限时自动放大体素。支持水平/竖向不同体素。"""
    voxel = max(float(voxel_mm), 5.0)
    voxel_z = max(float(voxel_z_mm if voxel_z_mm is not None else voxel), 5.0)
    while True:
        nx = max(6, int(round(a / voxel)))
        ny = max(5, int(round(b / voxel)))
        nz = max(5, int(round(c / voxel_z)))
        if nx * ny * nz <= max_elements:
            return nx, ny, nz, a / nx, b / ny, c / nz
        voxel *= 1.08
        voxel_z *= 1.08


def _domain(spec: SpecModel) -> tuple[float, float, float, str]:
    if isinstance(spec, TableSpec):
        return spec.span_mm, spec.depth_mm, spec.height_mm, "整桌"
    if isinstance(spec, ChairSpec):
        return spec.seat_width_mm, spec.seat_depth_mm, spec.seat_height_mm + spec.back_height_mm, "整椅"
    if isinstance(spec, BridgeSpec):
        return spec.span_mm, spec.width_mm, spec.height_mm, "整桥"
    if isinstance(spec, ShelfSpec):
        return spec.width_mm, spec.depth_mm, spec.height_mm, "整架"
    return 1000.0, 500.0, 700.0, "整件"


def _design_domain(spec: SpecModel) -> tuple[float, float, float, str, float]:
    """3D 设计域：家具保留面板，只优化面板以下的支持结构；返回 (a,b,c,label,顶面 z)。"""
    if isinstance(spec, TableSpec):
        top_t = min(spec.top_thickness_mm, spec.height_mm * 0.4)
        return spec.span_mm, spec.depth_mm, spec.height_mm - top_t, "整桌支撑", spec.height_mm - top_t
    if isinstance(spec, ChairSpec):
        seat_t = min(spec.seat_thickness_mm, spec.seat_height_mm * 0.4)
        return spec.seat_width_mm, spec.seat_depth_mm, spec.seat_height_mm - seat_t, "整椅支撑", spec.seat_height_mm - seat_t
    if isinstance(spec, BridgeSpec):
        deck_t = min(spec.deck_thickness_mm, spec.height_mm * 0.4)
        return spec.span_mm, spec.width_mm, spec.height_mm - deck_t, "整桥支撑", spec.height_mm - deck_t
    if isinstance(spec, ShelfSpec):
        return spec.width_mm, spec.depth_mm, spec.height_mm, "整架", spec.height_mm
    return 1000.0, 500.0, 700.0, "整件", 700.0


def _original_lower_volume(spec: SpecModel, lower_bbox: float) -> float:
    """面板以下原本的材料体积（用于给 3D 体积分数一个接近原型的起点）。"""
    if isinstance(spec, TableSpec):
        return spec.leg_count * spec.leg_section_mm ** 2 * max(spec.height_mm - spec.top_thickness_mm, 1.0)
    if isinstance(spec, ChairSpec):
        return 4.0 * spec.leg_section_mm ** 2 * max(spec.seat_height_mm - spec.seat_thickness_mm, 1.0)
    if isinstance(spec, BridgeSpec):
        pier_t = min(max(40.0, spec.span_mm * 0.03), 140.0)
        clear = max(spec.height_mm - spec.deck_thickness_mm, 1.0)
        if spec.pier_count == 4:
            return 4.0 * pier_t ** 2 * clear
        return max(spec.pier_count, 1) * pier_t * spec.width_mm * clear
    if isinstance(spec, ShelfSpec):
        return lower_bbox * 0.05
    return lower_bbox * 0.05


def _panel_meshes(spec: SpecModel) -> list[Any]:
    """保留的原始面板网格：桌面、座面+靠背、桥面、置物架各层层板。"""
    import trimesh

    panels: list[Any] = []
    if isinstance(spec, TableSpec):
        panel = trimesh.creation.box(extents=(spec.span_mm, spec.depth_mm, spec.top_thickness_mm))
        panel.apply_translation((0.0, 0.0, spec.height_mm - spec.top_thickness_mm / 2.0))
        panels.append(panel)
    elif isinstance(spec, ChairSpec):
        seat = trimesh.creation.box(extents=(spec.seat_width_mm, spec.seat_depth_mm, spec.seat_thickness_mm))
        seat.apply_translation((0.0, 0.0, spec.seat_height_mm - spec.seat_thickness_mm / 2.0))
        panels.append(seat)
        if spec.back_height_mm > 0:
            back_t = max(spec.seat_thickness_mm, 16.0)
            back = trimesh.creation.box(extents=(spec.seat_width_mm, back_t, spec.back_height_mm))
            back.apply_translation((0.0, -(spec.seat_depth_mm / 2 - back_t / 2), spec.seat_height_mm + spec.back_height_mm / 2))
            panels.append(back)
    elif isinstance(spec, BridgeSpec):
        deck = trimesh.creation.box(extents=(spec.span_mm, spec.width_mm, spec.deck_thickness_mm))
        deck.apply_translation((0.0, 0.0, spec.height_mm - spec.deck_thickness_mm / 2.0))
        panels.append(deck)
    elif isinstance(spec, ShelfSpec):
        levels = max(spec.levels, 1)
        spacing = (spec.height_mm - spec.board_thickness_mm) / max(levels - 1, 1) if levels > 1 else 0.0
        for i in range(levels):
            z = spec.board_thickness_mm / 2.0 + i * spacing
            board = trimesh.creation.box(extents=(spec.width_mm, spec.depth_mm, spec.board_thickness_mm))
            board.apply_translation((0.0, 0.0, z))
            panels.append(board)
    return panels


def _column_block(
    cx: float, cy: float, a: float, b: float, nx: int, ny: int, dx: float, dy: float, span_mm: float
) -> set[tuple[int, int]]:
    """把构件中心映射为 1–3 格见方的体素列，尽量贴近原始截面尺寸。"""
    n = max(1, min(3, int(round(float(span_mm) / max(min(dx, dy), 1e-9)))))
    i0 = min(max(int(round((cx + a / 2) / dx - n / 2.0)), 0), nx - 1)
    j0 = min(max(int(round((cy + b / 2) / dy - n / 2.0)), 0), ny - 1)
    out: set[tuple[int, int]] = set()
    for di in range(n):
        for dj in range(n):
            out.add((min(i0 + di, nx - 1), min(j0 + dj, ny - 1)))
    return out


def _chair_leg_columns(spec: ChairSpec, a: float, b: float, nx: int, ny: int, dx: float, dy: float) -> list[tuple[int, int]]:
    """把四条椅腿的中心映射到体素列；按腿截面取 1–3 格见方，避免粗网格把腿摊成厚板。"""
    w, d, leg_w = spec.seat_width_mm, spec.seat_depth_mm, spec.leg_section_mm
    inset = min(leg_w / 2 + 25.0, min(w, d) / 4)
    out: set[tuple[int, int]] = set()
    for cx in (-(w / 2 - inset), w / 2 - inset):
        for cy in (-(d / 2 - inset), d / 2 - inset):
            out |= _column_block(cx, cy, a, b, nx, ny, dx, dy, leg_w)
    return sorted(out)


def _table_leg_columns(spec: TableSpec, a: float, b: float, nx: int, ny: int, dx: float, dy: float) -> list[tuple[int, int]]:
    """桌腿按真实腿位取体素列；补齐到地面与桌面下缘后再和面板并成单件。"""
    inset = min(max(spec.leg_section_mm / 2 + 30.0, spec.leg_section_mm / 2 + 20.0), min(a, b) / 4)
    out: set[tuple[int, int]] = set()
    for cx, cy in leg_positions(spec.leg_count, spec.span_mm, spec.depth_mm, inset):
        out |= _column_block(cx, cy, a, b, nx, ny, dx, dy, spec.leg_section_mm)
    return sorted(out)


def _bridge_pier_columns(spec: BridgeSpec, a: float, b: float, nx: int, ny: int, dx: float, dy: float) -> list[tuple[int, int]]:
    """桥墩按实际墩位取体素列；两端/整宽桥墩补齐到地面和桥面下缘。"""
    pier_t = min(max(40.0, spec.span_mm * 0.03), 140.0)
    out: set[tuple[int, int]] = set()
    if spec.pier_count == 4:
        inset = pier_t / 2 + 10.0
        for cx in (-(spec.span_mm / 2 - inset), spec.span_mm / 2 - inset):
            for cy in (-(spec.width_mm / 2 - inset), spec.width_mm / 2 - inset):
                out |= _column_block(cx, cy, a, b, nx, ny, dx, dy, pier_t)
    else:
        n = max(spec.pier_count, 1)
        step = (spec.span_mm - pier_t) / max(n - 1, 1) if n > 1 else 0.0
        for idx in range(n):
            cx = -spec.span_mm / 2 + pier_t / 2 + idx * step
            i = min(max(int(round((cx + a / 2) / dx - 0.5)), 0), nx - 1)
            for j in range(ny):
                out.add((i, j))
    return sorted(out)


def _dominant_columns(
    density: np.ndarray, threshold: float, *, count: int = 4, min_ratio: float = 0.4
) -> list[tuple[int, int]]:
    """取沿高度持续出现的主传力列；用于把断续的 3D 支撑规则化为连续柱。"""
    active = density > threshold
    nz = active.shape[2]
    per_column = active.sum(axis=2)
    min_count = max(2, int(math.ceil(nz * min_ratio)))
    candidates = [(int(i), int(j)) for i, j in np.argwhere(per_column >= min_count)]
    if len(candidates) < count:
        return []
    candidates.sort(key=lambda ij: int(per_column[ij[0], ij[1]]), reverse=True)
    return sorted(candidates[:count])


def _shelf_corner_columns(
    spec: ShelfSpec, a: float, b: float, nx: int, ny: int, dx: float, dy: float
) -> list[tuple[int, int]]:
    """置物架四角支撑列的兜底位置。"""
    inset = min(max(spec.board_thickness_mm / 2 + 25.0, 30.0), min(a, b) / 4)
    out: set[tuple[int, int]] = set()
    for cx in (-(spec.width_mm / 2 - inset), spec.width_mm / 2 - inset):
        for cy in (-(spec.depth_mm / 2 - inset), spec.depth_mm / 2 - inset):
            i = min(max(int(round((cx + a / 2) / dx - 0.5)), 0), nx - 1)
            j = min(max(int(round((cy + b / 2) / dy - 0.5)), 0), ny - 1)
            out.add((i, j))
    return sorted(out)


def _shelf_display_density(
    spec: ShelfSpec,
    columns: list[tuple[int, int]],
    shape: tuple[int, int, int],
    dz: float,
) -> np.ndarray:
    """体渲染用的规则化密度：四角连续支撑 + 各层层板，而不是断续的原始 SIMP 柱。"""
    density = np.zeros(shape, dtype=np.float32)
    for i, j in columns:
        density[i, j, :] = 0.80
    levels = max(spec.levels, 1)
    spacing = (spec.height_mm - spec.board_thickness_mm) / max(levels - 1, 1) if levels > 1 else 0.0
    nz = shape[2]
    for i in range(levels):
        z = spec.board_thickness_mm / 2.0 + i * spacing
        k = min(max(int(round(z / dz - 0.5)), 0), nz - 1)
        density[:, :, k] = np.maximum(density[:, :, k], 0.55)
    return density


def _coords(a: float, b: float, c: float, nx: int, ny: int, nz: int, dx: float, dy: float, dz: float) -> np.ndarray:
    """节点坐标，节点编号 i*nyn*nzn + j*nzn + k（x 变化最慢，z 最快）。"""
    x = -a / 2.0 + np.arange(nx + 1) * dx
    y = -b / 2.0 + np.arange(ny + 1) * dy
    z = np.arange(nz + 1) * dz
    ii, jj, kk = np.meshgrid(np.arange(nx + 1), np.arange(ny + 1), np.arange(nz + 1), indexing="ij")
    return np.stack([x[ii], y[jj], z[kk]], axis=-1).reshape(-1, 3)


def _near_nodes(coords: np.ndarray, mask: np.ndarray, fallback_xyz: tuple[float, float, float]) -> np.ndarray:
    ids = np.flatnonzero(mask)
    if ids.size:
        return ids
    p = np.asarray(fallback_xyz, dtype=float)
    return np.array([int(np.argmin(((coords - p) ** 2).sum(axis=1)))], dtype=int)


def _support_nodes(
    spec: SpecModel, coords: np.ndarray, nx: int, ny: int, nz: int, dx: float, dy: float, dz: float
) -> np.ndarray:
    x, y, z = coords[:, 0], coords[:, 1], coords[:, 2]
    groups: list[np.ndarray] = []
    if isinstance(spec, TableSpec):
        inset = min(max(spec.leg_section_mm / 2 + 30.0, spec.leg_section_mm / 2 + 20.0), min(spec.span_mm, spec.depth_mm) / 4)
        r = max(spec.leg_section_mm * 0.8, 2.2 * max(dx, dy))
        for cx, cy in leg_positions(spec.leg_count, spec.span_mm, spec.depth_mm, inset):
            groups.append(_near_nodes(coords, (np.abs(x - cx) <= r) & (np.abs(y - cy) <= r) & (z <= 2.5 * dz), (cx, cy, 0)))
    elif isinstance(spec, ChairSpec):
        w, d, leg_w = spec.seat_width_mm, spec.seat_depth_mm, spec.leg_section_mm
        inset = min(leg_w / 2 + 25.0, min(w, d) / 4)
        r = max(leg_w * 0.8, 2.2 * max(dx, dy))
        for cx in (-(w / 2 - inset), w / 2 - inset):
            for cy in (-(d / 2 - inset), d / 2 - inset):
                groups.append(_near_nodes(coords, (np.abs(x - cx) <= r) & (np.abs(y - cy) <= r) & (z <= 2.5 * dz), (cx, cy, 0)))
    elif isinstance(spec, BridgeSpec):
        pier_t = min(max(40.0, spec.span_mm * 0.03), 140.0)
        if spec.pier_count == 4:
            inset = pier_t / 2 + 10
            for cx in (-(spec.span_mm / 2 - inset), spec.span_mm / 2 - inset):
                for cy in (-(spec.width_mm / 2 - inset), spec.width_mm / 2 - inset):
                    groups.append(_near_nodes(coords, (np.abs(x - cx) <= pier_t * 0.8) & (np.abs(y - cy) <= pier_t * 0.8) & (z <= 2.5 * dz), (cx, cy, 0)))
        else:
            n = max(spec.pier_count, 1)
            step = (spec.span_mm - pier_t) / max(n - 1, 1) if n > 1 else 0.0
            for i in range(n):
                cx = -spec.span_mm / 2 + pier_t / 2 + i * step
                groups.append(_near_nodes(coords, (np.abs(x - cx) <= max(pier_t * 0.6, 2.0 * dx)) & (z <= 2.5 * dz), (cx, 0, 0)))
    elif isinstance(spec, ShelfSpec):
        side_t = max(spec.board_thickness_mm, 18.0)
        groups.append(_near_nodes(coords, (np.abs(np.abs(x) - spec.width_mm / 2) <= side_t / 2 + dx) & (z <= 2.5 * dz), (-spec.width_mm / 2, 0, 0)))
        groups.append(_near_nodes(coords, (np.abs(np.abs(x) - spec.width_mm / 2) <= side_t / 2 + dx) & (z <= 2.5 * dz), (spec.width_mm / 2, 0, 0)))
    return np.unique(np.concatenate(groups)) if groups else np.array([], dtype=int)


def _load_nodes(
    spec: SpecModel, coords: np.ndarray, dx: float, dy: float, dz: float, top_z: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """返回 (节点编号, 每个节点的力向量, 说明)；力向量按总载荷 1 N 归一化。"""
    x, y, z = coords[:, 0], coords[:, 1], coords[:, 2]
    node_groups: list[np.ndarray] = []
    force_groups: list[np.ndarray] = []
    descriptions: list[str] = []
    if isinstance(spec, TableSpec):
        inset = min(max(spec.leg_section_mm / 2 + 30.0, spec.leg_section_mm / 2 + 20.0), min(spec.span_mm, spec.depth_mm) / 4)
        centers = leg_positions(spec.leg_count, spec.span_mm, spec.depth_mm, inset)
        r = max(spec.leg_section_mm * 0.8, 2.2 * max(dx, dy))
        for cx, cy in centers:
            ids = _near_nodes(coords, (np.abs(x - cx) <= r) & (np.abs(y - cy) <= r) & (np.abs(z - top_z) <= 1.5 * dz), (cx, cy, top_z))
            node_groups.append(ids)
            force_groups.append(np.array([0.0, 0.0, -1.0 / len(centers)]))
        descriptions.append("桌面荷载经面板传到各腿顶")
    elif isinstance(spec, ChairSpec):
        w, d, leg_w = spec.seat_width_mm, spec.seat_depth_mm, spec.leg_section_mm
        inset = min(leg_w / 2 + 25.0, min(w, d) / 4)
        r = max(leg_w * 0.8, 2.2 * max(dx, dy))
        for cx in (-(w / 2 - inset), w / 2 - inset):
            for cy in (-(d / 2 - inset), d / 2 - inset):
                ids = _near_nodes(coords, (np.abs(x - cx) <= r) & (np.abs(y - cy) <= r) & (np.abs(z - top_z) <= 1.5 * dz), (cx, cy, top_z))
                node_groups.append(ids)
                force_groups.append(np.array([0.0, 0.0, -0.25]))
        descriptions.append("座面荷载经面板传到四条腿顶")
    elif isinstance(spec, BridgeSpec):
        pier_t = min(max(40.0, spec.span_mm * 0.03), 140.0)
        if spec.pier_count == 4:
            inset = pier_t / 2 + 10
            centers = [(-(spec.span_mm / 2 - inset), cy) for cy in (-(spec.width_mm / 2 - inset), spec.width_mm / 2 - inset)]
            centers += [((spec.span_mm / 2 - inset), cy) for cy in (-(spec.width_mm / 2 - inset), spec.width_mm / 2 - inset)]
        else:
            n = max(spec.pier_count, 1)
            step = (spec.span_mm - pier_t) / max(n - 1, 1) if n > 1 else 0.0
            centers = [(-spec.span_mm / 2 + pier_t / 2 + i * step, 0.0) for i in range(n)]
        for cx, cy in centers:
            ids = _near_nodes(coords, (np.abs(x - cx) <= max(pier_t * 0.6, 2.0 * dx)) & (np.abs(z - top_z) <= 1.5 * dz), (cx, cy, top_z))
            node_groups.append(ids)
            force_groups.append(np.array([0.0, 0.0, -1.0 / len(centers)]))
        descriptions.append("桥面荷载经桥面传到各墩顶")
    elif isinstance(spec, ShelfSpec):
        levels = max(spec.levels, 1)
        spacing = (spec.height_mm - spec.board_thickness_mm) / max(levels - 1, 1) if levels > 1 else 0.0
        for i in range(levels):
            zc = spec.board_thickness_mm / 2 + i * spacing + spec.board_thickness_mm / 2
            ids = _near_nodes(coords, np.abs(z - zc) <= 1.5 * dz, (0, 0, zc))
            node_groups.append(ids)
            force_groups.append(np.array([0.0, 0.0, -1.0 / levels]))
            descriptions.append(f"第 {i + 1} 层竖向载荷")
    return node_groups, force_groups, descriptions


def _boundary_conditions(
    spec: SpecModel,
    ndof: int,
    coords: np.ndarray,
    nx: int,
    ny: int,
    nz: int,
    dx: float,
    dy: float,
    dz: float,
    top_z: float,
) -> tuple[np.ndarray, np.ndarray, list[str]]:
    fixed_nodes = _support_nodes(spec, coords, nx, ny, nz, dx, dy, dz)
    fixed = np.array(sorted({3 * int(n) + d for n in fixed_nodes for d in range(3)}), dtype=int)

    node_groups, force_groups, descriptions = _load_nodes(spec, coords, dx, dy, dz, top_z)
    F = np.zeros(ndof)
    for ids, vec in zip(node_groups, force_groups, strict=True):
        if len(ids) == 0:
            continue
        for node in ids:
            F[3 * int(node) : 3 * int(node) + 3] += vec / len(ids)
    return fixed, F, descriptions


def _filter_kernel(rmin: float) -> np.ndarray:
    r = int(math.ceil(rmin))
    size = 2 * r + 1
    kernel = np.zeros((size, size, size), dtype=float)
    for i in range(size):
        for j in range(size):
            for k in range(size):
                dist = math.sqrt((i - r) ** 2 + (j - r) ** 2 + (k - r) ** 2)
                if dist <= rmin:
                    kernel[i, j, k] = rmin - dist
    return kernel


def simp3d(
    nx: int,
    ny: int,
    nz: int,
    dx: float,
    dy: float,
    dz: float,
    fixed: np.ndarray,
    F: np.ndarray,
    volfrac: float = 0.05,
    penal: float = 3.0,
    rmin: float = 1.5,
    maxiter: int = 20,
    move: float = 0.2,
    progress: Progress | None = None,
) -> dict[str, Any]:
    """三维 SIMP。返回密度场 (nx,ny,nz)、柔度历史与位移场。"""
    ne = nx * ny * nz
    n_nodes = (nx + 1) * (ny + 1) * (nz + 1)
    ndof = 3 * n_nodes
    KE = hex8_stiffness(1.0, 0.3, dx, dy, dz)

    ii, jj, kk = np.meshgrid(np.arange(nx), np.arange(ny), np.arange(nz), indexing="ij")
    sy, sz = ny + 1, nz + 1
    n0 = (ii * sy + jj) * sz + kk
    n1 = n0 + sy * sz
    n2 = n0 + sy * sz + sz
    n3 = n0 + sz
    n4 = n0 + 1
    n5 = n0 + sy * sz + 1
    n6 = n0 + sy * sz + sz + 1
    n7 = n0 + sz + 1
    nodes = np.stack([n0.ravel(), n1.ravel(), n2.ravel(), n3.ravel(), n4.ravel(), n5.ravel(), n6.ravel(), n7.ravel()], axis=1)
    edof = np.stack([3 * nodes + d for d in range(3)], axis=2).reshape(ne, 24)
    iK = np.repeat(edof, 24, axis=1).ravel()
    jK = np.tile(edof, (1, 24)).ravel()

    free = np.setdiff1d(np.arange(ndof), fixed)
    x = np.full(ne, volfrac)
    kernel = _filter_kernel(rmin)
    history: list[float] = []
    u = np.zeros(ndof)
    t0 = time.perf_counter()

    for it in range(maxiter):
        xp = x ** penal
        data = (xp[:, None, None] * KE[None, :, :]).ravel()
        K = sp.coo_matrix((data, (iK, jK)), shape=(ndof, ndof)).tocsc()
        u = np.zeros(ndof)
        u[free] = spsolve(K[free, :][:, free], F[free])

        ue = u[edof]
        ce = np.einsum("ei,ij,ej->e", ue, KE, ue)
        compliance = float(F @ u)
        history.append(compliance)

        dc = -penal * (x ** (penal - 1.0)) * ce
        x3 = x.reshape(nx, ny, nz)
        dc3 = dc.reshape(nx, ny, nz)
        num = ndimage.convolve(x3 * dc3, kernel, mode="constant")
        den = ndimage.convolve(x3, kernel, mode="constant")
        dc = (num / np.maximum(den, 1e-12)).ravel()

        l1, l2 = 1e-9, 1e9
        while (l2 - l1) / (l1 + l2) > 1e-3:
            lmid = 0.5 * (l2 + l1)
            xnew = np.maximum(
                0.001,
                np.maximum(x - move, np.minimum(1.0, np.minimum(x + move, x * np.sqrt(np.maximum(-dc, 0) / lmid)))),
            )
            if xnew.sum() > volfrac * ne:
                l1 = lmid
            else:
                l2 = lmid
        change = float(np.max(np.abs(xnew - x)))
        x = xnew
        if progress:
            progress(
                {
                    "iter": it + 1,
                    "maxiter": maxiter,
                    "compliance": compliance,
                    "change": change,
                    "elapsed_s": round(time.perf_counter() - t0, 1),
                }
            )
        if it >= 5 and change < 0.02:
            break

    xp = x ** penal
    data = (xp[:, None, None] * KE[None, :, :]).ravel()
    K = sp.coo_matrix((data, (iK, jK)), shape=(ndof, ndof)).tocsc()
    u_final = np.zeros(ndof)
    u_final[free] = spsolve(K[free, :][:, free], F[free])

    return {
        "density": x.reshape(nx, ny, nz),
        "nelx": nx,
        "nely": ny,
        "nelz": nz,
        "volume_fraction_actual": float(x.mean()),
        "compliance_history": history,
        "max_disp": float(np.max(np.abs(u_final))),
        "disp_field": u_final,
        "elapsed_s": round(time.perf_counter() - t0, 1),
    }


def _save_density_png(density: np.ndarray, path: Path, title: str) -> str:
    import matplotlib

    matplotlib.use("Agg")
    matplotlib.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]
    matplotlib.rcParams["axes.unicode_minus"] = False
    import matplotlib.pyplot as plt

    projs = [
        (density.max(axis=2), "俯视 max"),
        (density.max(axis=1), "前视 max"),
        (density.max(axis=0), "侧视 max"),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(10.8, 3.4), dpi=120)
    for ax, (arr, name) in zip(axes, projs, strict=True):
        im = ax.imshow(arr.T, origin="lower", cmap="gray_r", vmin=0, vmax=1, aspect="auto")
        ax.set_title(name, fontsize=10)
        ax.set_xlabel("格")
        ax.set_ylabel("格")
    fig.suptitle(title, fontsize=11)
    fig.colorbar(im, ax=axes, shrink=0.75, label="材料密度")
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return str(path)


def _save_density_volume(
    density: np.ndarray,
    domain_mm: tuple[float, float, float],
    threshold: float,
    out: Path,
) -> dict[str, Any]:
    """导出 WebGL2 Data3DTexture 可直接读取的 R8 密度体。

    numpy 里密度数组是 ``(nx, ny, nz)``，C 顺序展开时 z 变化最快；WebGL 3D
    texture 要求 x 变化最快、z 最慢，所以先转置到 ``(nz, ny, nx)`` 再扁平化。
    同时保留一份 float32 ``.npy``，方便离线切片/复算。
    """
    arr = np.asarray(density, dtype=np.float32)
    nx, ny, nz = arr.shape
    clipped = np.clip(arr, 0.0, 1.0)
    # Data3DTexture: x-fastest, then y, then z.
    raw = np.transpose(clipped, (2, 1, 0)).ravel(order="C")
    u8 = np.rint(raw * 255.0).astype(np.uint8)
    bin_path = out / "density_3d.bin"
    u8.tofile(bin_path)
    npy_path = out / "density_3d.npy"
    np.save(npy_path, clipped)

    dx, dy, dz = (float(domain_mm[i]) / arr.shape[i] for i in range(3))
    meta = {
        "format": "r8unorm",
        "dtype": "uint8",
        "layout": "x-fastest",
        "shape": [int(nx), int(ny), int(nz)],
        "domain_mm": [round(float(v), 3) for v in domain_mm],
        "voxel_mm": [round(dx, 3), round(dy, 3), round(dz, 3)],
        "threshold": round(float(threshold), 3),
        "density_min": round(float(clipped.min()), 3),
        "density_max": round(float(clipped.max()), 3),
        "byte_length": int(u8.size),
    }
    meta_path = out / "density_3d.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "bin": str(bin_path),
        "meta": str(meta_path),
        "npy": str(npy_path),
        "shape": meta["shape"],
        "voxel_mm": meta["voxel_mm"],
        "domain_mm": meta["domain_mm"],
        "threshold": meta["threshold"],
        "byte_length": meta["byte_length"],
    }


def _voxel_surface_mesh(
    density: np.ndarray,
    a: float,
    b: float,
    c: float,
    threshold: float,
    out: Path,
    panels: list[Any] | None = None,
    *,
    fill_columns: bool = False,
    support_columns: list[tuple[int, int]] | None = None,
) -> dict[str, Any]:
    """把阈值化体素转成只保留外表面的四边形网格；可与保留面板合并导出。"""
    import trimesh

    nx, ny, nz = density.shape
    dx, dy, dz = a / nx, b / ny, c / nz
    active = density > threshold
    threshold_used = threshold
    if not active.any():
        threshold_used = max(0.15, float(density.max()) * 0.7)
        active = density > threshold_used
    if not active.any():
        idx = np.unravel_index(int(np.argmax(density)), density.shape)
        active[idx] = True
        threshold_used = float(density[idx])
    if support_columns:
        # 椅类：粗网格会把腿摊成一大片，直接选四条腿位各一列并补满 z。
        active = np.zeros_like(active, dtype=bool)
        for i, j in support_columns:
            active[i, j, :] = True
    elif fill_columns:
        # 椅腿在粗网格上容易只在半空选中几格，和座面/地面断开；按已选中的
        # (x,y) 列补满 z，保证从地面到座面的连续支撑。只在椅类启用。
        active = np.broadcast_to(active.any(axis=2)[:, :, None], active.shape).copy()
    vertices: dict[tuple[int, int, int], int] = {}
    verts: list[list[float]] = []
    faces: list[list[int]] = []

    def vid(i: int, j: int, k: int) -> int:
        key = (i, j, k)
        if key not in vertices:
            vertices[key] = len(verts)
            verts.append([-a / 2 + i * dx, -b / 2 + j * dy, k * dz])
        return vertices[key]

    for i, j, k in zip(*np.nonzero(active), strict=True):
        if i == 0 or not active[i - 1, j, k]:
            faces.append([vid(i, j, k), vid(i, j, k + 1), vid(i, j + 1, k + 1), vid(i, j + 1, k)])
        if i == nx - 1 or not active[i + 1, j, k]:
            faces.append([vid(i + 1, j, k), vid(i + 1, j + 1, k), vid(i + 1, j + 1, k + 1), vid(i + 1, j, k + 1)])
        if j == 0 or not active[i, j - 1, k]:
            faces.append([vid(i, j, k), vid(i + 1, j, k), vid(i + 1, j, k + 1), vid(i, j, k + 1)])
        if j == ny - 1 or not active[i, j + 1, k]:
            faces.append([vid(i, j + 1, k), vid(i, j + 1, k + 1), vid(i + 1, j + 1, k + 1), vid(i + 1, j + 1, k)])
        if k == 0 or not active[i, j, k - 1]:
            faces.append([vid(i, j, k), vid(i, j + 1, k), vid(i + 1, j + 1, k), vid(i + 1, j, k)])
        if k == nz - 1 or not active[i, j, k + 1]:
            faces.append([vid(i, j, k + 1), vid(i + 1, j, k + 1), vid(i + 1, j + 1, k + 1), vid(i, j + 1, k + 1)])

    lower = trimesh.Trimesh(vertices=np.asarray(verts, dtype=float), faces=np.asarray(faces, dtype=int), process=True)
    lower.merge_vertices()
    panel_volume = float(sum(float(p.volume) for p in panels)) if panels else 0.0
    union_volume: float | None = None
    if panels:
        try:
            merged = trimesh.boolean.union([lower, *panels], engine="manifold")
            if merged is not None and len(merged.faces) > 0:
                mesh = merged
                try:
                    candidate = abs(float(mesh.volume))
                    if candidate > 0:
                        union_volume = candidate
                except Exception:  # noqa: BLE001 - 并集体积失败时回退到分件体积之和
                    union_volume = None
            else:
                mesh = trimesh.util.concatenate([lower, *panels])
        except Exception:  # noqa: BLE001 - 布尔失败就退回拼接
            mesh = trimesh.util.concatenate([lower, *panels])
    else:
        mesh = lower
    mesh.merge_vertices()
    stl = out / "optimized_3d.stl"
    glb = out / "optimized_3d.glb"
    mesh.export(stl)
    try:
        mesh.export(glb)
    except Exception:  # noqa: BLE001
        glb = None
    support_stl = out / "optimized_3d_support.stl"
    lower.export(support_stl)
    panel_stl = None
    if panels:
        panel_stl = out / "optimized_3d_panels.stl"
        panel_mesh = trimesh.util.concatenate(panels)
        panel_mesh.merge_vertices()
        panel_mesh.export(panel_stl)
    lower_volume = float(active.sum()) * dx * dy * dz
    total_volume = union_volume if union_volume is not None else lower_volume + panel_volume
    try:
        parts = len(mesh.split(only_watertight=False))
    except Exception:  # noqa: BLE001 - 连通性统计失败时只保留 body_count
        parts = int(mesh.body_count)
    mesh_min_z = float(mesh.bounds[0][2])
    return {
        "optimized_stl": str(stl),
        "optimized_glb": str(glb) if glb else None,
        "support_stl": str(support_stl),
        "panel_stl": str(panel_stl) if panel_stl else None,
        "mesh_volume_mm3": round(total_volume, 1),
        "mesh_lower_volume_mm3": round(lower_volume, 1),
        "mesh_panel_volume_mm3": round(panel_volume, 1),
        "mesh_union_volume_mm3": round(union_volume, 1) if union_volume is not None else None,
        "mesh_volume_method": "union" if union_volume is not None else "sum",
        "mesh_triangles": int(len(mesh.faces)),
        "mesh_watertight": bool(mesh.is_watertight),
        "mesh_connected": bool(int(mesh.body_count) == 1),
        "mesh_body_count": int(mesh.body_count),
        "mesh_parts": int(parts),
        "mesh_grounded": bool(mesh_min_z <= max(float(dz) * 0.5, 1.0)),
        "mesh_min_z_mm": round(mesh_min_z, 1),
        "mesh_max_z_mm": round(float(mesh.bounds[1][2]), 1),
        "mesh_filled_fraction": round(float(active.mean()), 3),
        "mesh_active_voxels": int(active.sum()),
        "mesh_column_fill": bool(fill_columns or support_columns),
        "mesh_size_mm": [round(a, 1), round(b, 1), round(c, 1)],
        "mesh_threshold_used": round(float(threshold_used), 3),
        "mesh_regularized": bool(support_columns),
        "support_columns_count": int(len(support_columns)) if support_columns else 0,
    }


def optimize3d(
    spec: SpecModel,
    analysis: dict[str, Any],
    out_dir: Path | str,
    mass_total_g: float = 0.0,
    model_volume_mm3: float = 0.0,
    voxel_mm: float | None = None,
    volume_fraction: float | None = None,
    iterations: int | None = None,
    progress: Progress | None = None,
) -> dict[str, Any]:
    """在整件包围盒内做粗网格 3D SIMP；返回结果与导出文件路径。"""
    cfg = load_config().get("optimize3d", {})
    voxel = float(voxel_mm if voxel_mm is not None else cfg.get("voxel_mm", 50))
    if voxel_mm is None and isinstance(spec, ChairSpec):
        # 椅子腿截面常见 20–30 mm，50 mm 体素连一根腿都占不满；椅类默认细一档。
        voxel = min(voxel, 25.0)
    voxel_z = float(cfg.get("voxel_z_mm", 30))
    max_elements = int(cfg.get("max_elements", 9000))
    iters = int(iterations if iterations is not None else cfg.get("iterations", 20))
    penal = float(cfg.get("penal", 3.0))
    rmin = float(cfg.get("filter_radius", 1.5))
    move = float(cfg.get("solver_move", 0.2))
    threshold = float(cfg.get("mesh_threshold", 0.3))

    a, b, c, label, top_z = _design_domain(spec)
    panels = _panel_meshes(spec)
    nx, ny, nz, dx, dy, dz = _grid(a, b, c, voxel, max_elements, voxel_z)
    support_columns: list[tuple[int, int]] | None = None
    if isinstance(spec, ChairSpec):
        support_columns = _chair_leg_columns(spec, a, b, nx, ny, dx, dy)
    elif isinstance(spec, TableSpec):
        support_columns = _table_leg_columns(spec, a, b, nx, ny, dx, dy)
    elif isinstance(spec, BridgeSpec):
        support_columns = _bridge_pier_columns(spec, a, b, nx, ny, dx, dy)
    coords = _coords(a, b, c, nx, ny, nz, dx, dy, dz)
    fixed, F, load_notes = _boundary_conditions(spec, 3 * len(coords), coords, nx, ny, nz, dx, dy, dz, top_z)

    rho = get_material(spec.material.value).rho_g_mm3
    lower_bbox = a * b * c
    if model_volume_mm3 <= 0 and mass_total_g > 0:
        model_volume_mm3 = mass_total_g / max(rho, 1e-12)
    lower_original = _original_lower_volume(spec, lower_bbox)
    solid_fraction = lower_original / max(lower_bbox, 1e-9)
    if volume_fraction is None:
        volume_fraction = min(max(solid_fraction * 1.15, 0.014), 0.30)
    volfrac = min(max(float(volume_fraction), 0.005), 0.60)

    res = simp3d(
        nx,
        ny,
        nz,
        dx,
        dy,
        dz,
        fixed,
        F,
        volfrac=volfrac,
        penal=penal,
        rmin=rmin,
        maxiter=iters,
        move=move,
        progress=progress,
    )
    if isinstance(spec, ShelfSpec):
        # 置物架保留层板，只把 SIMP 选出的主传力列沿高度补齐为四角连续支撑。
        support_columns = _dominant_columns(res["density"], threshold)
        if not support_columns:
            support_columns = _shelf_corner_columns(spec, a, b, nx, ny, dx, dy)

    out = Path(out_dir) / "optimize3d"
    out.mkdir(parents=True, exist_ok=True)
    display_density = res["density"]
    density_title = f"{label} 3D SIMP 密度投影（体积分数 {volfrac:.2f}）"
    if isinstance(spec, ShelfSpec) and support_columns:
        display_density = _shelf_display_density(spec, support_columns, res["density"].shape, dz)
        density_title = f"{label} 3D 概念展示密度（层板 + 四角支撑）"
    png = _save_density_png(display_density, out / "density_3d.png", density_title)
    mesh_info = _voxel_surface_mesh(
        res["density"],
        a,
        b,
        c,
        threshold,
        out,
        panels=panels,
        support_columns=support_columns,
    )
    volume_info = _save_density_volume(
        display_density,
        (a, b, c),
        float(mesh_info["mesh_threshold_used"]),
        out,
    )

    mass_after = mesh_info["mesh_volume_mm3"] * rho
    mass_before = mass_total_g if mass_total_g > 0 else model_volume_mm3 * rho
    delta_pct = (mass_after / max(mass_before, 1e-9) - 1.0) * 100.0
    covered = mesh_info["mesh_filled_fraction"]
    full_domain = _domain(spec)
    if isinstance(spec, TableSpec):
        note = (
            "整桌粗网格 3D SIMP：保留桌面板，只优化桌腿支撑；"
            "桌腿按腿位取列并沿高度补齐到地面和桌面下缘，支撑与桌面并成单件；"
            "体素表面未做平滑，质量按体素体积估算，不能当可制造最终家具或减重结论。"
        )
    elif isinstance(spec, ChairSpec):
        note = (
            "整椅粗网格 3D SIMP：保留座面/靠背，只优化座面以下的支撑；"
            "椅腿按四条腿位取列并沿高度补齐到地面和座面下缘，支撑与面板并成单件；"
            "体素表面未做平滑，质量按体素体积估算，不能当可制造最终家具或减重结论。"
        )
    elif isinstance(spec, BridgeSpec):
        note = (
            "整桥粗网格 3D SIMP：保留桥面，只优化桥墩/支撑；"
            "桥墩按墩位取整宽列并沿高度补齐到地面和桥面下缘，支撑与桥面并成单件；"
            "体素表面未做平滑，质量按体素体积估算，不能当可制造桥梁或减重结论。"
        )
    elif isinstance(spec, ShelfSpec):
        note = (
            f"整架粗网格 3D SIMP：保留 {len(panels)} 层板，只优化四角连续支撑；"
            "支撑柱由 SIMP 主传力列沿高度补齐，层板保留原始板件；"
            "体素表面未做平滑，质量按体素体积估算，不能当可制造层架或减重结论。"
        )
    else:
        note = (
            "整件粗网格 3D SIMP：保留面板，只优化其下的支撑结构；"
            "体素表面未做平滑，质量按体素体积估算，不能当可制造最终家具或减重结论。"
        )
    if mesh_info.get("mesh_connected") and mesh_info.get("mesh_grounded"):
        note += "概念件为单件连通并落地。"
    elif mesh_info["mesh_column_fill"]:
        if isinstance(spec, ChairSpec):
            note += "椅腿按四条腿位取列并竖向补齐。"
        elif isinstance(spec, ShelfSpec):
            note += "置物架支撑柱按 SIMP 主传力列沿高度补齐，层板保留。"
    return {
        "backend": "simp3d",
        "mode": "whole_object",
        "label": label,
        "domain_mm": [round(full_domain[0], 1), round(full_domain[1], 1), round(full_domain[2], 1)],
        "design_domain_mm": [round(a, 1), round(b, 1), round(c, 1)],
        "grid": [nx, ny, nz],
        "voxel_mm": [round(dx, 2), round(dy, 2), round(dz, 2)],
        "elements": nx * ny * nz,
        "dof": 3 * (nx + 1) * (ny + 1) * (nz + 1),
        "volume_fraction_target": volfrac,
        "volume_fraction_actual": res["volume_fraction_actual"],
        "coverage_after_threshold": covered,
        "iterations": len(res["compliance_history"]),
        "compliance_history": res["compliance_history"],
        "solve_elapsed_s": res["elapsed_s"],
        "mass_before_g": round(mass_before, 1),
        "mass_after_g": round(mass_after, 1),
        "mass_change_pct": round(delta_pct, 2),
        "mass_reduction_pct": round(max(0.0, -delta_pct), 2),
        "density_png": png,
        "density_display": "shelf_regularized" if isinstance(spec, ShelfSpec) and support_columns else "simp_raw",
        "density_volume": volume_info,
        "load_notes": load_notes,
        "preserved_panels": len(panels),
        "note": note,
        **mesh_info,
    }
