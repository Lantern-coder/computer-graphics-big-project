"""优化层：SIMP 2.5D（主）/ 启发式镂空（降级）/ 约束式修改（P1）。"""

from structgen.optimize.heuristic import optimize_heuristic
from structgen.optimize.simp2d import element_stiffness, simp
from structgen.optimize.simp25d import optimize, panel_of

__all__ = ["element_stiffness", "optimize", "optimize_heuristic", "panel_of", "simp"]
