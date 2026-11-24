"""椅/凳：座面板 + 四条腿 + 可选靠背。"""

from __future__ import annotations

from structgen.geometry.layout import Layout, box
from structgen.schema import ChairSpec


def layout(spec: ChairSpec) -> Layout:
    w, d = spec.seat_width_mm, spec.seat_depth_mm
    h = spec.seat_height_mm
    t = spec.seat_thickness_mm
    leg_w = spec.leg_section_mm
    inset = min(leg_w / 2 + 25.0, min(w, d) / 4)

    lay = Layout()
    lay.add(box((w, d, t), (0.0, 0.0, h - t / 2)))
    for x in (-(w / 2 - inset), w / 2 - inset):
        for y in (-(d / 2 - inset), d / 2 - inset):
            lay.add(box((leg_w, leg_w, h), (x, y, h / 2)))

    if spec.back_height_mm > 0:
        back_t = max(t, 16.0)
        lay.add(
            box(
                (w, back_t, spec.back_height_mm),
                (0.0, -(d / 2 - back_t / 2), h + spec.back_height_mm / 2),
            )
        )
    return lay
