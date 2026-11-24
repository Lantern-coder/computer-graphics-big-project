"""盒体/柱体基元的参数化布局：几何中间表示（IR）。

设计意图：
    模板只产出"基元列表"（axis-aligned box / cylinder），再由后端渲染成
    CadQuery 代码（沙箱执行）或 trimesh 网格（兜底）。
    这样几何层不依赖 LLM，也不把整段代码交给模型生成。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

Prim = dict[str, Any]


def box(size: tuple[float, float, float], center: tuple[float, float, float]) -> Prim:
    return {"kind": "box", "size": [float(v) for v in size], "center": [float(v) for v in center]}


def cyl(radius: float, height: float, center: tuple[float, float, float]) -> Prim:
    """center 为几何中心；生成时用 center_z - h/2 作底面。"""
    return {"kind": "cylinder", "radius": float(radius), "height": float(height), "center": [float(v) for v in center]}


@dataclass
class Layout:
    prims: list[Prim] = field(default_factory=list)

    def add(self, p: Prim) -> Layout:
        self.prims.append(p)
        return self

    def bbox(self) -> tuple[float, float, float]:
        xs: list[float] = []
        ys: list[float] = []
        zs: list[float] = []
        for p in self.prims:
            cx, cy, cz = p["center"]
            if p["kind"] == "box":
                dx, w, h = p["size"]
            else:
                dx = w = 2 * p["radius"]
                h = p["height"]
            xs += [cx - dx / 2, cx + dx / 2]
            ys += [cy - w / 2, cy + w / 2]
            zs += [cz - h / 2, cz + h / 2]
        if not xs:
            return (0.0, 0.0, 0.0)
        return (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))

    def volume_estimate_mm3(self) -> float:
        """各基元体积之和（未扣重叠，只作为参考；真实体积以 OCC/网格为准）。"""
        total = 0.0
        for p in self.prims:
            if p["kind"] == "box":
                dx, w, h = p["size"]
                total += dx * w * h
            else:
                total += 3.141592653589793 * p["radius"] ** 2 * p["height"]
        return total

    def to_dict(self) -> dict[str, Any]:
        return {"prims": self.prims, "count": len(self.prims), "bbox_mm": list(self.bbox())}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Layout:
        return cls(prims=[dict(p) for p in data["prims"]])


def emit_cadquery_code(layout: Layout, tolerance: float = 0.15, angular: float = 0.2) -> str:
    """生成可读的 CadQuery 代码（前端"生成了什么代码"面板直接展示这段）。"""
    parts = json.dumps(layout.prims, ensure_ascii=False, indent=0)
    return f'''"""由 structgen 模板生成（非 LLM 生成），在受限沙箱中执行。"""
import json
import cadquery as cq

PARTS = {parts}

parts = []
for p in PARTS:
    cx, cy, cz = p["center"]
    if p["kind"] == "box":
        dx, w, h = p["size"]
        parts.append(cq.Solid.makeBox(dx, w, h, cq.Vector(cx - dx / 2, cy - w / 2, cz - h / 2)))
    else:
        r, h = p["radius"], p["height"]
        parts.append(cq.Solid.makeCylinder(r, h, cq.Vector(cx, cy, cz - h / 2)))

shape = parts[0]
for s in parts[1:]:
    shape = shape.fuse(s)
shape = shape.clean()

bb = shape.BoundingBox()
vol = shape.Volume()

cq.exporters.export(shape, "model.stl", tolerance={tolerance}, angularTolerance={angular})
cq.exporters.export(shape, "model.step")

with open("result.json", "w", encoding="utf-8") as fh:
    json.dump({{"ok": True, "volume_mm3": vol, "bbox": [bb.xlen, bb.ylen, bb.zlen],
               "solids": len(shape.Solids())}}, fh)
'''

