"""自相交检测器单测（不依赖 cadquery）。"""

from __future__ import annotations

import trimesh

from structgen.geometry.checks import check_geometry
from structgen.geometry.selfcheck import count_self_intersections
from structgen.schema import TableSpec


def _box(extents=(10, 10, 10), offset=(0, 0, 0)):
    mesh = trimesh.creation.box(extents=extents)
    mesh.apply_translation(offset)
    return mesh


def test_single_box_is_clean():
    assert count_self_intersections(_box()) == 0


def test_overlapping_boxes_are_detected():
    a = _box()
    b = _box(offset=(5, 0, 0))
    combined = trimesh.util.concatenate([a, b])
    assert count_self_intersections(combined) > 0


def test_separate_boxes_are_clean():
    a = _box()
    b = _box(offset=(20, 0, 0))
    combined = trimesh.util.concatenate([a, b])
    assert count_self_intersections(combined) == 0


def test_geometry_check_surfaces_self_intersection(tmp_path):
    bad = trimesh.util.concatenate([_box(), _box(offset=(5, 0, 0))])
    stl = tmp_path / "bad.stl"
    bad.export(stl)
    report = check_geometry(
        {"files": {"stl": str(stl)}, "expected_bbox_mm": [10, 10, 10]},
        TableSpec(span_mm=1000, depth_mm=600),
    )
    check = next(c for c in report.checks if c.name == "self_intersection")
    assert check.ok is False
    assert "相交" in check.detail
