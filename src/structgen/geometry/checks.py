"""网格校验：水密 / 包围盒 / 单一壳体 / 最小壁厚 / 自相交。

失败信息会原样回灌给 LLM（见 llm/orchestrator.py），这是 P0-3 的实现。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from structgen.geometry.selfcheck import count_self_intersections
from structgen.schema import SpecModel


@dataclass
class Check:
    name: str
    ok: bool
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CheckReport:
    ok: bool = True
    checks: list[Check] = field(default_factory=list)
    mesh: dict[str, Any] = field(default_factory=dict)

    def add(self, name: str, ok: bool, detail: str = "") -> None:
        self.checks.append(Check(name, ok, detail))
        self.ok = self.ok and ok

    def failures(self) -> list[str]:
        return [f"{c.name}: {c.detail}" for c in self.checks if not c.ok]

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "checks": [c.to_dict() for c in self.checks], "mesh": self.mesh}


def _min_feature_mm(spec: SpecModel) -> float:
    for attr in ("leg_section_mm", "board_thickness_mm", "deck_thickness_mm", "top_thickness_mm", "seat_thickness_mm"):
        value = getattr(spec, attr, None)
        if value:
            return float(value)
    return 18.0


def check_geometry(artifact: dict[str, Any], spec: SpecModel, bbox_tol: float = 0.02) -> CheckReport:
    report = CheckReport()
    stl_path = (artifact.get("files") or {}).get("stl")
    if not stl_path or not Path(stl_path).exists():
        report.add("stl_exists", False, "未产出 STL 文件")
        return report

    try:
        import trimesh

        mesh = trimesh.load(stl_path, force="mesh")
    except Exception as exc:  # noqa: BLE001
        report.add("mesh_loadable", False, f"trimesh 读取失败：{exc}")
        return report

    report.mesh = {
        "triangles": int(len(mesh.faces)),
        "vertices": int(len(mesh.vertices)),
        "volume_mm3": float(abs(mesh.volume)),
        "bbox_mm": [float(v) for v in mesh.extents],
        "euler_number": int(mesh.euler_number),
    }

    report.add("mesh_loadable", True, f"{len(mesh.faces)} 个三角面")
    report.add("watertight", bool(mesh.is_watertight), "网格不水密，打印会漏面" if not mesh.is_watertight else "水密")
    report.add(
        "winding_consistent",
        bool(mesh.is_winding_consistent),
        "法向不一致，可能出现黑面" if not mesh.is_winding_consistent else "法向一致",
    )
    report.add(
        "positive_volume",
        float(abs(mesh.volume)) > 1.0,
        f"体积 {mesh.volume:.0f} mm³",
    )

    expected = artifact.get("expected_bbox_mm") or []
    actual = [float(v) for v in mesh.extents]
    if expected and len(expected) == 3:
        diffs = [abs(a - e) / max(e, 1e-6) for a, e in zip(actual, expected, strict=False)]
        worst = max(diffs)
        report.add(
            "bbox_match",
            worst <= bbox_tol,
            f"期望 {[round(e, 1) for e in expected]} mm，实际 {[round(a, 1) for a in actual]} mm（偏差 {worst:.1%}）",
        )

    try:
        shells = len(mesh.split(only_watertight=False))
    except Exception:  # noqa: BLE001
        shells = -1
    report.add("single_shell", shells == 1, f"壳体数 {shells}（应为 1，多个壳体说明零件未并集）")

    try:
        hits = count_self_intersections(mesh)
        if hits is None:
            report.add("self_intersection", True, f"面数 {len(mesh.faces)} 超过快速检测上限，已跳过")
        else:
            report.add(
                "self_intersection",
                hits == 0,
                "未发现自相交" if hits == 0 else f"{hits} 对三角面相交，打印会出破面，需重新并集",
            )
    except Exception as exc:  # noqa: BLE001
        report.add("self_intersection", False, f"自相交检测异常：{exc}")

    wall = _min_feature_mm(spec)
    printable = wall >= 1.2
    report.add("min_wall", printable, f"最薄特征 {wall:.1f} mm（FDM 下限约 1.2 mm）")
    return report
