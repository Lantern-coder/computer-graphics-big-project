from pathlib import Path

import pytest
import trimesh

from structgen.optimize.simp25d import _panel_placements, optimize
from structgen.schema import ShelfSpec, TableSpec


def test_optimized_table_exports_complete_assembly_with_consistent_mass(tmp_path: Path):
    spec = TableSpec(span_mm=1200, depth_mm=600)
    result = optimize(
        spec,
        {"max_deflection_mm": 0.5},
        mass_total_g=13008.0,
        out_dir=tmp_path,
    )

    panel_path = Path(result["optimized_panel_stl"])
    assembly_path = Path(result["optimized_assembly_stl"])
    assert panel_path.name == "optimized_panel.stl"
    assert assembly_path.name == "optimized_assembly.stl"
    assert Path(result["optimized_stl"]) == assembly_path
    assert panel_path.exists() and assembly_path.exists()

    panel = trimesh.load(panel_path, force="mesh")
    assembly = trimesh.load(assembly_path, force="mesh")
    assert len(assembly.faces) > len(panel.faces)
    assert assembly.is_watertight
    assert assembly.body_count == 1
    assert result["assembly_self_intersections"] == 0
    assert result["assembly_bbox_mm"][2] == pytest.approx(spec.height_mm, abs=0.1)
    assert result["assembly_mass_g"] == pytest.approx(result["mass_total_after_g"])
    expected_reduction = (1 - result["mass_total_after_g"] / result["mass_total_before_g"]) * 100
    assert result["mass_reduction_pct"] == pytest.approx(expected_reduction)
    assert result["mass_reduction_pct"] >= 20
    assert result["panel_mass_reduction_pct"] > result["mass_reduction_pct"]


def test_shelf_assembly_replaces_every_layer_and_keeps_side_panels():
    spec = ShelfSpec(levels=4)
    supports, panel_tops = _panel_placements(spec)
    assert len(supports) == 2
    assert len(panel_tops) == 4
    assert panel_tops == sorted(panel_tops)
    assert panel_tops[-1] == spec.height_mm
