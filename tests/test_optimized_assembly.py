from pathlib import Path

import numpy as np
import pytest
import trimesh

from structgen.optimize.simp2d import simp
from structgen.optimize.simp25d import (
    _export_optimized_panel,
    _panel_placements,
    _save_density_history,
    optimize,
)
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
    assert result["mesh_method"] == "marching_squares"
    assert result["mesh_boxes"] == 0
    assert result["mesh_contours"] >= 1
    assert result["mesh_triangles"] < 1000
    assert result["boundary_conditions"]["supports"] == "corners"
    assert result["boundary_conditions"]["load"] == "center"
    assert result["mesh_min_feature_mm"] == pytest.approx(6.0)
    assert result["mesh_printability_pass"] is True
    assert result["reanalysis_pass"] is True
    assert result["density_history_frames"] >= 2
    assert result["density_history_iters"][0] == 0
    assert result["stress_field_shape"] == [40, 80]
    assert Path(result["stress_field_bin"]).stat().st_size == 40 * 80
    assert Path(result["stress_field_json"]).exists()
    assert Path(result["stress_field_png"]).exists()
    assert result["stress_field_peak_relative"] > 0
    assert "相对" in result["stress_field_note"]
    assert result["mass_reduction_pct"] >= 20
    assert result["panel_mass_reduction_pct"] > result["mass_reduction_pct"]


def test_contour_mesh_keeps_a_hole_and_exports_history(tmp_path: Path):
    density = np.zeros((20, 40), dtype=np.float64)
    yy, xx = np.mgrid[0:20, 0:40]
    density[((xx - 20) ** 2 / 100 + (yy - 10) ** 2 / 25) < 1] = 1.0
    density[((xx - 20) ** 2 / 16 + (yy - 10) ** 2 / 4) < 1] = 0.0
    info = _export_optimized_panel(density, 400.0, 200.0, 20.0, tmp_path, 0.5)
    assert info["mesh_method"] == "marching_squares"
    assert info["mesh_contour_rings"] == 2
    assert info["mesh_watertight"]
    assert info["mesh_islands"] == 1
    mesh = trimesh.load(info["optimized_stl"], force="mesh")
    assert mesh.is_watertight
    assert 0 < mesh.volume < 400.0 * 200.0 * 20.0

    opt = simp(nelx=16, nely=8, maxiter=4, snapshot_every=2)
    history = _save_density_history(opt, tmp_path, 160.0, 80.0, 20.0, 0.5)
    assert len(opt["density_history"]) == 3
    assert history["density_history_iters"] == [0, 2, 4]
    assert Path(history["density_hist_bin"]).stat().st_size == 3 * 8 * 16


def test_shelf_assembly_replaces_every_layer_and_keeps_side_panels():
    spec = ShelfSpec(levels=4)
    supports, panel_tops = _panel_placements(spec)
    assert len(supports) == 2
    assert len(panel_tops) == 4
    assert panel_tops == sorted(panel_tops)
    assert panel_tops[-1] == spec.height_mm


def test_bridge_uses_pier_supports_and_center_load(tmp_path: Path):
    from structgen.schema import BridgeSpec

    spec = BridgeSpec(span_mm=1500, width_mm=300, pier_count=2)
    result = optimize(spec, {"max_deflection_mm": 0.5}, tmp_path, mass_total_g=50000.0)
    assert result["supports"] == "piers"
    assert result["load"] == "center"
    assert len(result["boundary_conditions"]["support_positions_normalized"]) == 2
    assert result["boundary_conditions"]["support_label"] == "桥墩支承"
    assert result["boundary_conditions"]["load_label"] == "中心集中载荷"
