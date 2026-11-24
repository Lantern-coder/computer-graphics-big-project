"""桥：桥面 + 桥墩 + 侧梁/桁架杆。"""

from __future__ import annotations

from structgen.geometry.layout import Layout, box
from structgen.schema import BridgeSpec


def layout(spec: BridgeSpec) -> Layout:
    span, width, height = spec.span_mm, spec.width_mm, spec.height_mm
    t = spec.deck_thickness_mm
    pier_t = min(max(40.0, span * 0.03), 140.0)

    lay = Layout()
    lay.add(box((span, width, t), (0.0, 0.0, height - t / 2)))

    if spec.pier_count == 4:
        inset = pier_t / 2 + 10
        for x in (-(span / 2 - inset), span / 2 - inset):
            for y in (-(width / 2 - inset), width / 2 - inset):
                lay.add(box((pier_t, pier_t, height), (x, y, height / 2)))
    else:
        n = max(spec.pier_count, 1)
        step = (span - pier_t) / max(n - 1, 1) if n > 1 else 0.0
        for i in range(n):
            x = -span / 2 + pier_t / 2 + i * step
            lay.add(box((pier_t, width, height), (x, 0.0, height / 2)))

    if spec.truss:
        beam_h = min(max(height * 0.2, 30.0), 90.0)
        for y in (-(width / 2 - 12.0), width / 2 - 12.0):
            lay.add(box((span, 24.0, beam_h), (0.0, y, height - t - beam_h / 2)))
        n_post = max(int(span // 200), 3)
        post_w = max(16.0, pier_t * 0.25)
        for i in range(n_post + 1):
            x = -span / 2 + post_w / 2 + i * (span - post_w) / max(n_post, 1)
            lay.add(box((post_w, post_w, height - t), (x, 0.0, (height - t) / 2)))
    return lay
