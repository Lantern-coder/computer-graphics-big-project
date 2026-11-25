"""三角网格自相交检测（P0-3 的独立检查）。

不依赖 rtree / open3d：先做 AABB 粗筛，再对候选三角面对做
Möller–Trumbore 线段-三角求交；共面候选另做 2D SAT 重叠判定。
输出相交三角面对的数量，0 表示未发现自相交。
"""

from __future__ import annotations

from typing import Any

import numpy as np

_EPS = 1e-7
_MAX_FACES = 8000


def _triangles(mesh: Any) -> tuple[np.ndarray, np.ndarray]:
    vertices = np.asarray(mesh.vertices, dtype=np.float64)
    faces = np.asarray(mesh.faces, dtype=np.int64)
    return vertices[faces], faces


def _candidate_pairs(tri: np.ndarray, faces: np.ndarray, eps: float = _EPS) -> tuple[np.ndarray, np.ndarray]:
    """AABB 粗筛，返回 (i, j) 且 i<j；跳过共享顶点的相邻面。"""
    lo = tri.min(axis=1) - eps
    hi = tri.max(axis=1) + eps
    n = len(tri)
    ii: list[np.ndarray] = []
    jj: list[np.ndarray] = []
    for i in range(n - 1):
        cand = np.nonzero(np.all(hi[i] >= lo[i + 1 :], axis=1) & np.all(hi[i + 1 :] >= lo[i], axis=1))[0]
        if cand.size == 0:
            continue
        js = cand + i + 1
        # 共享任一顶点即视为相邻面，不算自相交
        shared = np.isin(faces[js], faces[i]).any(axis=1)
        js = js[~shared]
        if js.size:
            ii.append(np.full(js.size, i, dtype=np.int64))
            jj.append(js.astype(np.int64))
    if not ii:
        return np.empty(0, dtype=np.int64), np.empty(0, dtype=np.int64)
    return np.concatenate(ii), np.concatenate(jj)


def _seg_hits_tri(p0: np.ndarray, p1: np.ndarray, a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    """批量线段-三角求交，返回是否命中（含边界，容差 1e-7）。"""
    direction = p1 - p0
    e1 = b - a
    e2 = c - a
    h = np.cross(direction, e2)
    det = np.einsum("ij,ij->i", e1, h)
    parallel = np.abs(det) < _EPS
    safe_det = np.where(parallel, 1.0, det)
    inv = 1.0 / safe_det
    s = p0 - a
    u = inv * np.einsum("ij,ij->i", s, h)
    q = np.cross(s, e1)
    v = inv * np.einsum("ij,ij->i", direction, q)
    t = inv * np.einsum("ij,ij->i", e2, q)
    tol = 1e-6
    return (
        (~parallel)
        & (u >= -tol)
        & (u <= 1 + tol)
        & (v >= -tol)
        & (u + v <= 1 + tol)
        & (t >= -tol)
        & (t <= 1 + tol)
    )


def _coplanar_overlap(a0: np.ndarray, a1: np.ndarray, a2: np.ndarray, b0: np.ndarray, b1: np.ndarray, b2: np.ndarray) -> np.ndarray:
    """共面三角对的 2D SAT 重叠判定，仅在平面重合且法向平行时调用。"""
    n = np.cross(a1 - a0, a2 - a0)
    norm = np.linalg.norm(n, axis=1)
    norm = np.where(norm < _EPS, 1.0, norm)
    n = n / norm[:, None]

    # 投影到法向最大的坐标平面
    axis = np.argmax(np.abs(n), axis=1)
    pts_a = np.stack([a0, a1, a2], axis=1)
    pts_b = np.stack([b0, b1, b2], axis=1)
    keep_idx = np.stack([(axis + 1) % 3, (axis + 2) % 3], axis=1)
    keep_idx = np.repeat(keep_idx[:, None, :], 3, axis=1)
    ax = np.take_along_axis(pts_a, keep_idx, axis=2)
    bx = np.take_along_axis(pts_b, keep_idx, axis=2)

    def edges(p: np.ndarray) -> np.ndarray:
        return np.stack([p[:, 1] - p[:, 0], p[:, 2] - p[:, 1], p[:, 0] - p[:, 2]], axis=1)

    ea = edges(ax)
    eb = edges(bx)
    axes = np.concatenate([ea, eb], axis=1)  # (k,6,2)
    # 边法向
    axes = np.stack([-axes[..., 1], axes[..., 0]], axis=-1)

    overlap = np.ones(len(ax), dtype=bool)
    margin = 1e-4  # mm，仅接触不算重叠
    for e in range(6):
        ax2 = axes[:, e, :]
        na = np.linalg.norm(ax2, axis=1)
        na = np.where(na < _EPS, 1.0, na)
        ax2 = ax2 / na[:, None]
        pa = np.einsum("kij,kj->ki", ax, ax2)
        pb = np.einsum("kij,kj->ki", bx, ax2)
        amin, amax = pa.min(axis=1), pa.max(axis=1)
        bmin, bmax = pb.min(axis=1), pb.max(axis=1)
        sep = (amax < bmin + margin) | (bmax < amin + margin)
        overlap &= ~sep
    return overlap


def count_self_intersections(mesh: Any, max_faces: int = _MAX_FACES) -> int | None:
    """返回相交三角面对数量；面数超过上限时返回 None（调用方标注跳过）。"""
    tri, faces = _triangles(mesh)
    if len(tri) > max_faces:
        return None

    i, j = _candidate_pairs(tri, faces)
    if i.size == 0:
        return 0

    a = tri[i]
    b = tri[j]
    hit = np.zeros(i.size, dtype=bool)

    # A 的三条边、B 的三条边分别对另一三角求交
    for k in range(3):
        hit |= _seg_hits_tri(a[:, k], a[:, (k + 1) % 3], b[:, 0], b[:, 1], b[:, 2])
        hit |= _seg_hits_tri(b[:, k], b[:, (k + 1) % 3], a[:, 0], a[:, 1], a[:, 2])

    # 法向、共面判定
    na = np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0])
    nb = np.cross(b[:, 1] - b[:, 0], b[:, 2] - b[:, 0])
    la = np.linalg.norm(na, axis=1)
    lb = np.linalg.norm(nb, axis=1)
    la = np.where(la < _EPS, 1.0, la)
    lb = np.where(lb < _EPS, 1.0, lb)
    na = na / la[:, None]
    nb = nb / lb[:, None]
    cross = np.linalg.norm(np.cross(na, nb), axis=1)
    plane_dist = np.abs(np.einsum("ij,ij->i", na, b[:, 0] - a[:, 0]))
    coplanar = (cross < 1e-3) & (plane_dist < 1e-4)

    # 非共面时只保留“真正穿透”：两块三角面必须各自跨在对方平面的两侧。
    # 仅共边/T 形接点（例如桥墩顶面与桥面底面相贴）不算自相交。
    da = np.einsum("ij,ij->i", np.repeat(nb[:, None, :], 3, axis=1).reshape(-1, 3), (a - b[:, 0, :][:, None, :]).reshape(-1, 3)).reshape(-1, 3)
    db = np.einsum("ij,ij->i", np.repeat(na[:, None, :], 3, axis=1).reshape(-1, 3), (b - a[:, 0, :][:, None, :]).reshape(-1, 3)).reshape(-1, 3)
    straddle_a = (da > _EPS).any(axis=1) & (da < -_EPS).any(axis=1)
    straddle_b = (db > _EPS).any(axis=1) & (db < -_EPS).any(axis=1)
    proper = straddle_a & straddle_b & ~coplanar
    hit = (hit & proper)

    # 共面情况：平面重合且法向平行，再做 2D 重叠（仅接触不算）
    if coplanar.any():
        hit[coplanar] |= _coplanar_overlap(
            a[coplanar, 0], a[coplanar, 1], a[coplanar, 2],
            b[coplanar, 0], b[coplanar, 1], b[coplanar, 2],
        )

    return int(hit.sum())
