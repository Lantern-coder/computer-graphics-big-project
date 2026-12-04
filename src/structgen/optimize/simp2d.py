"""SIMP 拓扑优化（2D 平面，Sigmund 99 行代码的 numpy 改写）。

用途：2.5D —— 在"面板平面"上优化材料分布，再按板厚挤出，
      得到"镂空桁架"效果与减重指标。

边界与载荷由调用方以归一化参数传入，默认保持四角固支 + 中心集中载荷。
"""

from __future__ import annotations

from collections.abc import Sequence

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


def _mesh_data(nelx: int, nely: int) -> dict:
    """结构化 Q4 网格的节点自由度、单元自由度和稀疏装配索引。"""
    ne = nelx * nely
    ndof = 2 * (nelx + 1) * (nely + 1)
    i_idx, j_idx = np.meshgrid(np.arange(nelx), np.arange(nely), indexing="xy")
    n1 = (j_idx * (nelx + 1) + i_idx).ravel()
    n2 = n1 + 1
    n3 = n2 + (nelx + 1)
    n4 = n1 + (nelx + 1)
    edof = np.stack(
        [2 * n1, 2 * n1 + 1, 2 * n2, 2 * n2 + 1, 2 * n3, 2 * n3 + 1, 2 * n4, 2 * n4 + 1],
        axis=1,
    )
    return {
        "ne": ne,
        "ndof": ndof,
        "edof": edof,
        "iK": np.repeat(edof, 8, axis=1).ravel(),
        "jK": np.tile(edof, (1, 8)).ravel(),
    }


def _fixed_dofs(
    nelx: int,
    nely: int,
    supports: str = "corners",
    support_positions: Sequence[float] | None = None,
) -> np.ndarray:
    """返回固定节点自由度。

    supports:
    - corners：四角固支（桌子/椅子/置物架）；
    - ends：左右两条边全高固支（桥的两端）；
    - piers：按归一化 x 位置设置的桥墩支承线，贯通整个宽度。
    """
    fixed: list[int] = []
    if supports == "corners":
        for nj, ni in ((0, 0), (0, nelx), (nely, 0), (nely, nelx)):
            node = nj * (nelx + 1) + ni
            fixed += [2 * node, 2 * node + 1]
    elif supports == "ends":
        for nj in range(nely + 1):
            for ni in (0, nelx):
                node = nj * (nelx + 1) + ni
                fixed += [2 * node, 2 * node + 1]
    elif supports == "piers":
        if not support_positions:
            raise ValueError("supports=piers 时必须提供 support_positions")
        for pos in support_positions:
            ni = int(round(min(1.0, max(0.0, float(pos))) * nelx))
            for nj in range(nely + 1):
                node = nj * (nelx + 1) + ni
                fixed += [2 * node, 2 * node + 1]
    else:
        raise ValueError(f"未知支承类型：{supports}")

    fixed_arr = np.array(sorted(set(fixed)), dtype=int)
    if fixed_arr.size == 0:
        raise ValueError("边界条件没有固定节点，刚度矩阵会奇异")
    return fixed_arr


def _node_window(nodes: int, center: float, region: float) -> range:
    """返回中心站位附近、宽度约为 region 的节点索引窗口（至少 1 个节点）。

    用 int(下限) / int(上限) 的半开区间，与旧版中心载荷窗口保持一致，
    避免修复边界时无意改变已有 run 的载荷离散。
    """
    lo = int(nodes * (min(1.0, max(0.0, center)) - max(0.01, region) / 2.0))
    hi = int(nodes * (min(1.0, max(0.0, center)) + max(0.01, region) / 2.0))
    lo = max(0, min(nodes, lo))
    hi = max(lo + 1, min(nodes, hi))
    return range(lo, hi)


def _load_vector(
    nelx: int,
    nely: int,
    load_case: str = "center",
    load_region: float = 0.3,
    load_offset: tuple[float, float] = (0.0, 0.0),
) -> np.ndarray:
    """总合力为 1 的向下（-y）载荷向量。"""
    F = np.zeros(2 * (nelx + 1) * (nely + 1))
    if load_case == "uniform":
        load_nodes = [
            nj * (nelx + 1) + ni
            for nj in range(nely + 1)
            for ni in range(nelx + 1)
        ]
    elif load_case in {"center", "offset"}:
        cx = 0.5 + (load_offset[0] if load_case == "offset" else 0.0)
        cy = 0.5 + (load_offset[1] if load_case == "offset" else 0.0)
        cx_range = _node_window(nelx, cx, load_region)
        cy_range = _node_window(nely, cy, load_region)
        load_nodes = [
            nj * (nelx + 1) + ni
            for nj in cy_range
            for ni in cx_range
        ]
    else:
        raise ValueError(f"未知载荷类型：{load_case}")

    if not load_nodes:
        raise ValueError("载荷窗口为空")
    for node in load_nodes:
        F[2 * node + 1] -= 1.0 / len(load_nodes)
    return F


def _system(
    nelx: int,
    nely: int,
    supports: str,
    support_positions: Sequence[float] | None,
    load_case: str,
    load_region: float,
    load_offset: tuple[float, float],
) -> dict:
    mesh = _mesh_data(nelx, nely)
    fixed = _fixed_dofs(nelx, nely, supports, support_positions)
    free = np.setdiff1d(np.arange(mesh["ndof"]), fixed)
    F = _load_vector(nelx, nely, load_case, load_region, load_offset)
    return {**mesh, "fixed": fixed, "free": free, "F": F}


def _stiffness(system: dict, density: np.ndarray, penal: float, thickness: float = 1.0) -> sp.csc_matrix:
    xp = np.maximum(np.asarray(density, dtype=np.float64).ravel(), 1e-6) ** penal
    KE = element_stiffness(thickness=thickness)
    return sp.coo_matrix(
        ((xp[:, None, None] * KE[None, :, :]).ravel(), (system["iK"], system["jK"])),
        shape=(system["ndof"], system["ndof"]),
    ).tocsc()


def _solve_density(
    system: dict,
    density: np.ndarray,
    penal: float,
    thickness: float = 1.0,
) -> dict:
    K = _stiffness(system, density, penal, thickness)
    free = system["free"]
    u = np.zeros(system["ndof"])
    try:
        u[free] = spsolve(K[free][:, free], system["F"][free])
    except Exception as exc:  # noqa: BLE001 - 转成更可读的边界/网格错误
        raise ValueError(f"2D 求解失败，检查支承与载荷是否让结构失去约束：{exc}") from exc
    compliance = float(system["F"] @ u)
    return {
        "compliance": compliance,
        "max_disp": float(np.max(np.abs(u))),
        "disp_field": u,
    }


def evaluate_density(
    density: np.ndarray,
    nelx: int,
    nely: int,
    supports: str = "corners",
    support_positions: Sequence[float] | None = None,
    load_case: str = "center",
    load_region: float = 0.3,
    load_offset: tuple[float, float] = (0.0, 0.0),
    penal: float = 3.0,
    thickness: float = 1.0,
) -> dict:
    """对给定密度场做一次固定密度求解，用于基线 / 重建几何校核。"""
    density_arr = np.asarray(density, dtype=np.float64)
    if density_arr.shape != (nely, nelx):
        raise ValueError(f"密度场尺寸应为 ({nely}, {nelx})，实际为 {density_arr.shape}")
    system = _system(nelx, nely, supports, support_positions, load_case, load_region, load_offset)
    return _solve_density(system, density_arr, penal, thickness)


def element_stress_field(
    density: np.ndarray,
    disp_field: np.ndarray,
    nelx: int,
    nely: int,
    penal: float = 3.0,
    nu: float = 0.3,
) -> np.ndarray:
    """按 Q4 单元中心应变计算 von Mises 应力场。

    输入位移来自单位载荷、单位厚度的 2D 平面应力模型，因此返回值是
    **相对应力**（同一模型内可比较），不是可直接标注 MPa 的物理应力。
    需要绝对 MPa 时，调用方必须用实际载荷与板厚做量纲还原。
    """
    density_arr = np.asarray(density, dtype=np.float64)
    if density_arr.shape != (nely, nelx):
        raise ValueError(f"密度场尺寸应为 ({nely}, {nelx})，实际为 {density_arr.shape}")
    disp = np.asarray(disp_field, dtype=np.float64).ravel()
    system = _mesh_data(nelx, nely)
    if disp.size != system["ndof"]:
        raise ValueError(f"位移场长度应为 {system['ndof']}，实际为 {disp.size}")

    # 单位正方形 Q4 单元中心处的应变-位移矩阵。
    B = np.zeros((3, 8))
    B[0, 0::2] = (-0.5, 0.5, 0.5, -0.5)
    B[1, 1::2] = (-0.5, -0.5, 0.5, 0.5)
    B[2, 0::2] = (-0.5, -0.5, 0.5, 0.5)
    B[2, 1::2] = (-0.5, 0.5, 0.5, -0.5)

    ue = disp[system["edof"]]
    ex = ue @ B[0]
    ey = ue @ B[1]
    gxy = ue @ B[2]

    # D(ρ) = ρ^p D0，E0=1；只比较相对大小，所以不引入材料 E。
    rho = np.maximum(density_arr.ravel(), 1e-6) ** penal
    c = rho / (1.0 - nu ** 2)
    sx = c * (ex + nu * ey)
    sy = c * (nu * ex + ey)
    txy = c * ((1.0 - nu) / 2.0) * gxy
    vm = np.sqrt(np.maximum(sx ** 2 - sx * sy + sy ** 2 + 3.0 * txy ** 2, 0.0))
    return np.nan_to_num(vm, nan=0.0, posinf=0.0).reshape(nely, nelx)


def simp(
    nelx: int = 80,
    nely: int = 40,
    volfrac: float = 0.5,
    penal: float = 3.0,
    rmin: float = 1.5,
    maxiter: int = 30,
    supports: str = "corners",
    support_positions: Sequence[float] | None = None,
    load_case: str = "center",
    load_region: float = 0.3,
    load_offset: tuple[float, float] = (0.0, 0.0),
    move: float = 0.2,
    snapshot_every: int = 5,
    thickness: float = 1.0,
) -> dict:
    """返回密度场、柔度历史、位移场。

    snapshot_every 控制密度快照频率，用于前端回放优化过程；首帧固定为
    均匀初始密度（第 0 次迭代），便于展示"从满料到的拓扑演化"。
    """
    system = _system(nelx, nely, supports, support_positions, load_case, load_region, load_offset)
    ne = system["ne"]
    ndof = system["ndof"]
    free = system["free"]
    F = system["F"]
    edof = system["edof"]
    KE = element_stiffness(thickness=thickness)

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
        K = sp.coo_matrix((data, (system["iK"], system["jK"])), shape=(ndof, ndof)).tocsc()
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
                0.001,
                np.maximum(
                    x - move,
                    np.minimum(1.0, np.minimum(x + move, x * np.sqrt(np.maximum(-dc, 0) / lmid))),
                ),
            )
            if xnew.sum() > volfrac * ne:
                l1 = lmid
            else:
                l2 = lmid
        x = xnew

        if (it + 1) % snapshot_every == 0 or it == maxiter - 1:
            density_history.append(x.reshape(nely, nelx).astype(np.float32).copy())
            density_history_iters.append(it + 1)

    final = _solve_density(system, x.reshape(nely, nelx), penal, thickness)
    return {
        "density": x.reshape(nely, nelx),
        "nelx": nelx,
        "nely": nely,
        "volume_fraction_actual": float(x.mean()),
        "compliance_history": history,
        "compliance": final["compliance"],
        "density_history": density_history,
        "density_history_iters": density_history_iters,
        "snapshot_every": snapshot_every,
        "max_disp": final["max_disp"],
        "disp_field": final["disp_field"],
        "stress_field": element_stress_field(x.reshape(nely, nelx), final["disp_field"], nelx, nely, penal),
        "boundary": {
            "supports": supports,
            "support_positions": list(support_positions or []),
            "load": load_case,
            "load_region": load_region,
            "load_offset": list(load_offset),
        },
    }
