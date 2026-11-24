"""几何层：模板 → 布局 IR → CadQuery 代码 → 沙箱执行 → 校验。"""

from structgen.geometry.builder import BuildResult, build, cadquery_available
from structgen.geometry.checks import CheckReport, check_geometry
from structgen.geometry.layout import Layout, box, cyl, emit_cadquery_code
from structgen.geometry.registry import BUILDERS, build_layout

__all__ = [
    "BUILDERS",
    "BuildResult",
    "CheckReport",
    "Layout",
    "box",
    "build",
    "build_layout",
    "cadquery_available",
    "check_geometry",
    "cyl",
    "emit_cadquery_code",
]
