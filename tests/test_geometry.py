"""几何测试：需要 cadquery（CI 单独 job，本地用 markers 过滤）。"""

from __future__ import annotations

import pytest

from structgen.geometry.builder import build, cadquery_available
from structgen.geometry.checks import check_geometry
from structgen.geometry.registry import build_layout
from structgen.schema import BridgeSpec, ChairSpec, ShelfSpec, TableSpec

pytestmark = pytest.mark.geom


@pytest.mark.skipif(not cadquery_available(), reason="未安装 cadquery")
def test_table_build_watertight_and_bbox(tmp_path):
    spec = TableSpec(span_mm=1200, depth_mm=600, height_mm=720, leg_count=4)
    artifact = build(spec, tmp_path, backend="cadquery")
    assert artifact.ok, artifact.error
    assert artifact.backend == "cadquery"
    report = check_geometry(artifact.to_dict(), spec)
    assert report.ok, report.failures()
    bbox = artifact.bbox_mm
    assert bbox[0] == pytest.approx(1200, abs=2)
    assert bbox[1] == pytest.approx(600, abs=2)
    assert bbox[2] == pytest.approx(720, abs=2)
    assert artifact.mass_g > 0


def test_layout_bbox_matches_params():
    spec = ShelfSpec(width_mm=800, depth_mm=300, height_mm=1500, levels=4)
    layout = build_layout(spec)
    assert layout.bbox() == pytest.approx((800, 300, 1500), abs=1)
    assert len(layout.prims) == 2 + 4


def test_chair_without_back_has_one_less_primitive():
    with_back = build_layout(ChairSpec(back_height_mm=400))
    no_back = build_layout(ChairSpec(back_height_mm=0))
    assert len(with_back.prims) == len(no_back.prims) + 1


def test_bridge_pier_count_changes_geometry():
    two = build_layout(BridgeSpec(span_mm=1200, pier_count=2, truss=False))
    four = build_layout(BridgeSpec(span_mm=1200, pier_count=4, truss=False))
    assert len(four.prims) == len(two.prims) + 2
