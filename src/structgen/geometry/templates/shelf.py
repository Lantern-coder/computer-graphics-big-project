"""置物架：两块侧板 + N 层层板。"""

from __future__ import annotations

from structgen.geometry.layout import Layout, box
from structgen.schema import ShelfSpec


def layout(spec: ShelfSpec) -> Layout:
    w, d, h = spec.width_mm, spec.depth_mm, spec.height_mm
    bt = spec.board_thickness_mm
    side_t = max(bt, 18.0)

    lay = Layout()
    for x in (-(w / 2 - side_t / 2), w / 2 - side_t / 2):
        lay.add(box((side_t, d, h), (x, 0.0, h / 2)))

    levels = max(spec.levels, 1)
    # 层板与侧板等宽，重叠 side_t，保证并集成单一实体
    spacing = (h - bt) / max(levels - 1, 1) if levels > 1 else 0.0
    for i in range(levels):
        z = bt / 2 + i * spacing
        lay.add(box((w, d, bt), (0.0, 0.0, z)))
    return lay
