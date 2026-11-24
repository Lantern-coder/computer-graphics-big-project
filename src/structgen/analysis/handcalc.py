"""标准算例与手算对照：闭式解 vs 有限差分，验证梁模型本身的误差。

验收要求「1.2 m 跨度的矩形截面梁，与手算误差 ≤ 15%」。
这里用两套互相独立的算法互相校验，把误差写进 eval/report/handcalc.csv。
"""

from __future__ import annotations

import numpy as np

from structgen.analysis.beam import beam_uniform


def closed_form(L_mm: float, w_n_per_mm: float, E_mpa: float, I_mm4: float) -> float:
    """均布载荷简支梁：δ = 5wL⁴/(384EI)。"""
    return 5.0 * w_n_per_mm * L_mm ** 4 / (384.0 * E_mpa * I_mm4)


def fd_deflection(L_mm: float, w_n_per_mm: float, E_mpa: float, I_mm4: float, n: int = 200) -> float:
    """有限差分求解 y'''' = w/(EI)，简支边界 y(0)=y(L)=0、y''=0。

    内部节点用五点差分；边界节点用 ghost 节点 y_{-1} = -y_1（由 y''(0)=0 推出），
    于是首尾两行对角项由 6 变为 5。
    """
    h = L_mm / n
    f = w_n_per_mm / (E_mpa * I_mm4)
    m = n - 1
    A = np.zeros((m, m))
    b = np.full(m, f * h ** 4)

    for i in range(1, n):
        r = i - 1
        A[r, r] = 6.0
        if r - 1 >= 0:
            A[r, r - 1] = -4.0
        if r - 2 >= 0:
            A[r, r - 2] = 1.0
        if r + 1 < m:
            A[r, r + 1] = -4.0
        if r + 2 < m:
            A[r, r + 2] = 1.0
    A[0, 0] = 5.0
    A[m - 1, m - 1] = 5.0

    y = np.linalg.solve(A, b)
    return float(np.max(np.abs(y)))


def standard_case(
    L_mm: float = 1200.0, b_mm: float = 60.0, h_mm: float = 120.0, load_kg: float = 100.0
) -> dict:
    E = 10000.0  # 松木
    inertia = b_mm * h_mm ** 3 / 12.0
    w = load_kg * 9.81 / L_mm
    closed = closed_form(L_mm, w, E, inertia)
    fd = fd_deflection(L_mm, w, E, inertia, n=200)
    module = beam_uniform(L_mm, w, E, inertia, h_mm / 2)
    return {
        "case": f"{L_mm:.0f} mm 简支梁，{b_mm:.0f}×{h_mm:.0f} mm 截面，{load_kg:.0f} kg 均布",
        "E_mpa": E,
        "I_mm4": inertia,
        "w_n_per_mm": w,
        "closed_form_mm": closed,
        "fd_mm": fd,
        "module_mm": module["delta_mm"],
        "err_fd_vs_closed": abs(fd - closed) / closed,
        "err_module_vs_closed": abs(module["delta_mm"] - closed) / closed,
        "sigma_mpa": module["sigma_mpa"],
        "within_15pct": abs(fd - closed) / closed <= 0.15 and abs(module["delta_mm"] - closed) / closed <= 0.15,
    }
