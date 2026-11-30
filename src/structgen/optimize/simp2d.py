"""SIMP 拓扑优化（2D 平面，Sigmund 99 行代码的 numpy 改写）。

用途：2.5D —— 在"面板平面"上优化材料分布，再按板厚挤出，
      得到"镂空桁架"效果与减重指标。
"""

from __future__ import annotations

import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import spsolve


def element_stiffness(E: float = 1.0, nu: float = 0.3, thickness: float = 1.0) -> np.ndarray:
    """Q4 平面应力单元刚度矩阵（单位正方形，2×2 高斯积分）。"""
    D = E / (1 - nu ** 2) * np.array([[1.0, nu, 0.0], [nu, 1.0, 0.0], [0.0, 0.0, (1 - nu) / 2]])
    gp = 1.0 / np.sqrt(3.0)
    points = [(-gp, -gp), (gp, -gp), (gp, gp), (-gp, gp)]
    KE = np.zeros((8, 8))
    for xi, eta in points:
        dN_dxi = 0.25 * np.array([-(1 - eta), (1 - eta), (1 + eta), -(1 + eta)])
        dN_deta = 0.25 * np.array([-(1 - xi), -(1 + xi), (1 + xi), (1 - xi)])
        # 单位正方形：dN/dx = 2 dN/dξ
        dN_dx = dN_dxi * 2.0
        dN_dy = dN_deta * 2.0
        B = np.zeros((3, 8))
        B[0, 0::2] = dN_dx
        B[1, 1::2] = dN_dy
        B[2, 0::2] = dN_dy
        B[2, 1::2] = dN_dx
        KE += B.T @ D @ B * thickness * 0.25  # detJ = 1/4
    return KE


def _filter_matrix(nelx: int, nely: int, rmin: float) -> sp.csr_matrix:
    ne = nelx * nely
    rows: list[int] = []
    cols: list[int] = []
    vals: list[float] = []
    r = int(np.ceil(rmin))
    for ej in range(nely):
        for ei in range(nelx):
            idx = ej * nelx + ei
            for dj in range(-r, r + 1):
                for di in range(-r, r + 1):
                    nj, ni = ej + dj, ei + di
                    if 0 <= nj < nely and 0 <= ni < nelx:
                        dist = np.hypot(di, dj)
                        if dist <= rmin:
                            rows.append(idx)
                            cols.append(nj * nelx + ni)
                            vals.append(rmin - dist)
    return sp.csr_matrix((vals, (rows, cols)), shape=(ne, ne))


def simp(
    nelx: int = 80,
    nely: int = 40,
    volfrac: float = 0.5,
    penal: float = 3.0,
    rmin: float = 1.5,
    maxiter: int = 30,
    supports: str = "corners",
    load_region: float = 0.3,
    move: float = 0.2,
    snapshot_every: int = 5,
) -> dict:
    """返回密度场、柔度历史、位移场。supports='corners' 表示四角固支。

    snapshot_every 控制密度快照频率，用于前端回放优化过程；首帧固定为
    均匀初始密度（第 0 次迭代），便于展示"从满料到的拓扑演化"。
    """
    ne = nelx * nely
    ndof = 2 * (nelx + 1) * (nely + 1)
    KE = element_stiffness()

    i_idx, j_idx = np.meshgrid(np.arange(nelx), np.arange(nely), indexing="xy")
    n1 = (j_idx * (nelx + 1) + i_idx).ravel()
    n2 = n1 + 1
    n3 = n2 + (nelx + 1)
    n4 = n1 + (nelx + 1)
    edof = np.stack([2 * n1, 2 * n1 + 1, 2 * n2, 2 * n2 + 1, 2 * n3, 2 * n3 + 1, 2 * n4, 2 * n4 + 1], axis=1)
    iK = np.repeat(edof, 8, axis=1).ravel()
    jK = np.tile(edof, (1, 8)).ravel()

    # 边界条件
    fixed: list[int] = []
    if supports == "corners":
        for nj, ni in ((0, 0), (0, nelx), (nely, 0), (nely, nelx)):
            node = nj * (nelx + 1) + ni
            fixed += [2 * node, 2 * node + 1]
    fixed_arr = np.array(sorted(set(fixed)), dtype=int)
    free = np.setdiff1d(np.arange(ndof), fixed_arr)

    # 载荷：中心区域向下（-y）
    F = np.zeros(ndof)
    cy0, cy1 = int(nely * (0.5 - load_region / 2)), int(nely * (0.5 + load_region / 2))
    cx0, cx1 = int(nelx * (0.5 - load_region / 2)), int(nelx * (0.5 + load_region / 2))
    load_nodes = [
        nj * (nelx + 1) + ni for nj in range(cy0, max(cy1, cy0 + 1)) for ni in range(cx0, max(cx1, cx0 + 1))
    ]
    for node in load_nodes:
        F[2 * node + 1] -= 1.0 / len(load_nodes)

    H = _filter_matrix(nelx, nely, rmin)
    Hs = np.asarray(H.sum(axis=1)).ravel()
    x = np.full(ne, volfrac)
    history: list[float] = []
    density_history: list[np.ndarray] = [x.reshape(nely, nelx).astype(np.float32).copy()]
    density_history_iters: list[int] = [0]
    u = np.zeros(ndof)
    dc = np.zeros(ne)

    snapshot_every = max(1, int(snapshot_every))
    for it in range(maxiter):
        xp = x ** penal
        data = (xp[:, None, None] * KE[None, :, :]).ravel()
        K = sp.coo_matrix((data, (iK, jK)), shape=(ndof, ndof)).tocsc()
        u = np.zeros(ndof)
        u[free] = spsolve(K[free][:, free], F[free])

        ue = u[edof]
        ce = np.einsum("ei,ij,ej->e", ue, KE, ue)
        dc = -0.5 * xp * ce
        history.append(float(F @ u))

        # 灵敏度过滤
        dc = np.asarray(H @ (x * dc)).ravel() / np.maximum(x * Hs, 1e-12)

        # OC 更新
        l1, l2 = 1e-9, 1e9
        while (l2 - l1) / (l1 + l2) > 1e-3:
            lmid = 0.5 * (l2 + l1)
            xnew = np.maximum(
                0.001, np.maximum(x - move, np.minimum(1.0, np.minimum(x + move, x * np.sqrt(np.maximum(-dc, 0) / lmid))))
            )
            if xnew.sum() > volfrac * ne:
                l1 = lmid
            else:
                l2 = lmid
        x = xnew

        if (it + 1) % snapshot_every == 0 or it == maxiter - 1:
            density_history.append(x.reshape(nely, nelx).astype(np.float32).copy())
            density_history_iters.append(it + 1)

    u_final = np.zeros(ndof)
    xp = x ** penal
    data = (xp[:, None, None] * KE[None, :, :]).ravel()
    K = sp.coo_matrix((data, (iK, jK)), shape=(ndof, ndof)).tocsc()
    u_final[free] = spsolve(K[free][:, free], F[free])

    density = x.reshape(nely, nelx)
    return {
        "density": density,
        "nelx": nelx,
        "nely": nely,
        "volume_fraction_actual": float(x.mean()),
        "compliance_history": history,
        "density_history": density_history,
        "density_history_iters": density_history_iters,
        "snapshot_every": snapshot_every,
        "max_disp": float(np.max(np.abs(u_final))),
        "disp_field": u_final,
    }
