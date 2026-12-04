import pytest

from structgen.optimize.boundary import BoundaryOptions, resolve_boundary
from structgen.optimize.simp2d import simp
from structgen.optimize.simp25d import _apply_min_feature
from structgen.schema import BridgeSpec, TableSpec


def test_default_boundary_is_structure_aware():
    table = resolve_boundary(TableSpec(span_mm=1200, depth_mm=600))
    assert table.supports == "corners"
    assert table.load == "center"

    bridge = resolve_boundary(BridgeSpec(span_mm=1500, width_mm=300, pier_count=2))
    assert bridge.supports == "piers"
    assert bridge.load == "center"
    assert len(bridge.support_positions) == 2
    assert bridge.support_positions[0] < 0.05
    assert bridge.support_positions[1] > 0.95


def test_bridge_four_piers_use_two_support_lines():
    bridge = resolve_boundary(BridgeSpec(span_mm=1500, width_mm=300, pier_count=4))
    assert bridge.supports == "piers"
    assert len(bridge.support_positions) == 2
    assert bridge.support_positions[0] == pytest.approx(0.0217, abs=0.01)
    assert bridge.support_positions[1] == pytest.approx(0.9783, abs=0.01)


def test_boundary_override_and_offset_validation():
    bridge = resolve_boundary(
        BridgeSpec(span_mm=1500, width_mm=300),
        BoundaryOptions(supports="ends", load="uniform"),
    )
    assert bridge.supports == "ends"
    assert bridge.load == "uniform"

    offset = resolve_boundary(
        TableSpec(span_mm=1200, depth_mm=600),
        BoundaryOptions(load="offset", load_offset_x=0.1, load_offset_y=-0.1, load_region=0.2),
    )
    assert offset.load == "offset"
    assert offset.load_offset == (0.1, -0.1)

    with pytest.raises(ValueError, match="偏置载荷超出设计域"):
        resolve_boundary(
            TableSpec(span_mm=1200, depth_mm=600),
            BoundaryOptions(load="offset", load_offset_x=0.4, load_region=0.3),
        )


def test_piers_are_only_valid_for_bridge():
    with pytest.raises(ValueError, match="只有桥结构"):
        resolve_boundary(
            TableSpec(span_mm=1200, depth_mm=600),
            BoundaryOptions(supports="piers"),
        )


def test_simp_accepts_ends_uniform_and_offset():
    ends = simp(nelx=24, nely=12, maxiter=3, supports="ends", load_case="uniform", snapshot_every=1)
    assert ends["boundary"]["supports"] == "ends"
    assert ends["boundary"]["load"] == "uniform"
    assert len(ends["compliance_history"]) == 3

    offset = simp(
        nelx=24,
        nely=12,
        maxiter=3,
        supports="corners",
        load_case="offset",
        load_offset=(0.1, -0.1),
        load_region=0.2,
        snapshot_every=1,
    )
    assert offset["boundary"]["load"] == "offset"
    assert offset["boundary"]["load_offset"] == [0.1, -0.1]


def test_min_feature_opening_removes_thin_bar():
    pytest.importorskip("shapely")
    from shapely.geometry import box

    polygons = [box(0, 0, 100, 100).union(box(100, 45, 120, 55))]
    kept, removed_pct, applied = _apply_min_feature(polygons, 12.0)
    assert applied
    assert removed_pct > 0
    assert kept
    assert sum(p.area for p in kept) < 100 * 100 + 20 * 10
