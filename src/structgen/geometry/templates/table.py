"""桌：面板 + 桌腿 + 可选横撑。"""

from __future__ import annotations

from structgen.geometry.layout import Layout, box
from structgen.schema import TableSpec


def leg_positions(count: int, span: float, depth: float, inset: float) -> list[tuple[float, float]]:
    x_edge = [-(span / 2 - inset), span / 2 - inset]
    y_edge = [-(depth / 2 - inset), depth / 2 - inset]
    if count == 3:  # 不稳定拓扑，仅用于可视化演示
        return [(x_edge[0], y_edge[0]), (x_edge[1], y_edge[0]), (0.0, y_edge[1])]
    if count % 2 == 0:
        n_side = max(count // 2, 1)
        if n_side == 2:
            xs = x_edge
        else:
            step = (span - 2 * inset) / (n_side - 1)
            xs = [-span / 2 + inset + i * step for i in range(n_side)]
        return [(x, y) for x in xs for y in y_edge]
    # 奇数且 >3：中间加一条边
    n_front = (count + 1) // 2
    step = (span - 2 * inset) / max(n_front - 1, 1)
    xs = [-span / 2 + inset + i * step for i in range(n_front)]
    front = [(x, y_edge[0]) for x in xs]
    back = [(x, y_edge[1]) for x in xs[:-1]]
    return front + back


def layout(spec: TableSpec) -> Layout:
    span, depth, height = spec.span_mm, spec.depth_mm, spec.height_mm
    top_t, leg_w = spec.top_thickness_mm, spec.leg_section_mm
    inset = min(max(leg_w / 2 + 30.0, leg_w / 2 + 20.0), min(span, depth) / 4)

    lay = Layout()
    # 面板：顶面在 height，厚度向下
    lay.add(box((span, depth, top_t), (0.0, 0.0, height - top_t / 2)))

    # 桌腿：从地面到 height（顶端插入面板，保证布尔并集成单一实体）
    for x, y in leg_positions(spec.leg_count, span, depth, inset):
        lay.add(box((leg_w, leg_w, height), (x, y, height / 2)))

    if spec.stretcher:
        rail_h = max(leg_w * 0.6, 12.0)
        rail_len = span - 2 * inset + leg_w
        z = height * 0.35
        for y in (-(depth / 2 - inset), depth / 2 - inset):
            lay.add(box((rail_len, rail_h, rail_h), (0.0, y, z)))
    return lay
