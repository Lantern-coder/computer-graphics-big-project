"""3D SIMP 的轻量单元级与导出测试。"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import trimesh

from structgen.api import optimize3d_jobs
from structgen.optimize.simp3d import _save_density_volume, hex8_stiffness, optimize3d
from structgen.schema import BridgeSpec, ChairSpec, ShelfSpec, TableSpec


def test_hex8_stiffness_has_six_rigid_modes() -> None:
    ke = hex8_stiffness(1.0, 0.3, 10.0, 10.0, 10.0)
    assert ke.shape == (24, 24)
    assert np.allclose(ke, ke.T)
    eig = np.linalg.eigvalsh(ke)
    assert np.sum(np.abs(eig) < 1e-8) >= 6
    assert eig.min() > -1e-7


def test_optimize3d_small_table_exports_mesh(tmp_path: Path) -> None:
    spec = TableSpec(
        span_mm=300,
        depth_mm=200,
        height_mm=300,
        top_thickness_mm=12,
        leg_section_mm=20,
        leg_count=4,
        load_kg=30,
    )
    result = optimize3d(
        spec,
        {},
        tmp_path,
        mass_total_g=1000,
        model_volume_mm3=4_000_000,
        voxel_mm=60,
        iterations=5,
    )
    assert result["backend"] == "simp3d"
    assert result["preserved_panels"] == 1
    stl = Path(result["optimized_stl"])
    assert stl.exists() and stl.stat().st_size > 1000
    support_stl = Path(result["support_stl"])
    assert support_stl.exists()
    support = trimesh.load(support_stl)
    assert support.volume > 0
    panel_stl = Path(result["panel_stl"])
    assert panel_stl.exists()
    assert trimesh.load(panel_stl).volume > 0
    assert result["mesh_lower_volume_mm3"] > 0
    assert result["mass_after_g"] > 0
    assert result["mesh_connected"] is True
    assert result["mesh_grounded"] is True
    assert result["mesh_body_count"] == 1
    assert Path(result["density_png"]).exists()
    volume = result["density_volume"]
    assert Path(volume["bin"]).exists()
    assert Path(volume["meta"]).exists()
    assert Path(volume["npy"]).exists()
    assert volume["byte_length"] == int(np.prod(result["grid"]))


def test_density_volume_is_x_fastest_r8(tmp_path: Path) -> None:
    density = np.zeros((2, 3, 4), dtype=np.float32)
    density[1, 0, 0] = 1.0
    volume = _save_density_volume(density, (20.0, 30.0, 40.0), 0.3, tmp_path)
    raw = np.fromfile(volume["bin"], dtype=np.uint8)
    assert raw.size == 2 * 3 * 4
    assert raw[1] == 255  # x=1, y=0, z=0 → index 1
    meta = json.loads(Path(volume["meta"]).read_text(encoding="utf-8"))
    assert meta["shape"] == [2, 3, 4]
    assert meta["voxel_mm"] == [10.0, 10.0, 10.0]
    assert meta["threshold"] == 0.3


def test_optimize3d_chair_fills_leg_columns(tmp_path: Path) -> None:
    spec = ChairSpec(
        seat_height_mm=430,
        seat_width_mm=420,
        seat_depth_mm=420,
        seat_thickness_mm=18,
        back_height_mm=300,
        leg_section_mm=30,
        load_kg=80,
    )
    result = optimize3d(
        spec,
        {},
        tmp_path,
        mass_total_g=4000,
        model_volume_mm3=6_300_000,
        voxel_mm=40,
        iterations=5,
    )
    assert result["mesh_column_fill"] is True
    nz = result["grid"][2]
    assert result["mesh_active_voxels"] == 4 * nz
    assert "椅腿按四条腿位" in result["note"]
    assert result["mesh_connected"] is True
    assert result["mesh_grounded"] is True


def test_optimize3d_bridge_fills_piers_to_ground_and_deck(tmp_path: Path) -> None:
    spec = BridgeSpec(
        span_mm=600,
        width_mm=300,
        height_mm=300,
        deck_thickness_mm=25,
        pier_count=2,
        truss=False,
        load_kg=100,
    )
    result = optimize3d(
        spec,
        {},
        tmp_path,
        mass_total_g=3000,
        model_volume_mm3=6_000_000,
        voxel_mm=60,
        iterations=5,
    )
    assert result["mesh_column_fill"] is True
    ny, nz = result["grid"][1], result["grid"][2]
    assert result["mesh_active_voxels"] == 2 * ny * nz
    assert result["mesh_connected"] is True
    assert result["mesh_grounded"] is True
    assert "桥墩按墩位取整宽列" in result["note"]


def test_optimize3d_shelf_preserves_boards_and_continuous_posts(tmp_path: Path) -> None:
    spec = ShelfSpec(
        width_mm=300,
        depth_mm=200,
        height_mm=400,
        levels=2,
        board_thickness_mm=12,
    )
    result = optimize3d(
        spec,
        {},
        tmp_path,
        mass_total_g=1000,
        model_volume_mm3=4_000_000,
        voxel_mm=60,
        iterations=5,
    )
    assert result["preserved_panels"] == 2
    assert "保留 2 层板" in result["note"]
    assert "四角连续支撑" in result["note"]
    assert "不保留层板" not in result["note"]
    assert result["mesh_column_fill"] is True
    assert result["mesh_active_voxels"] == 4 * result["grid"][2]
    assert result["mesh_union_volume_mm3"] is not None
    assert result["mesh_union_volume_mm3"] < result["mesh_lower_volume_mm3"] + result["mesh_panel_volume_mm3"]
    assert result["mesh_connected"] is True
    assert result["mesh_grounded"] is True
    panel_stl = Path(result["panel_stl"])
    assert panel_stl.exists()
    assert trimesh.load(panel_stl).volume > 0


def test_start_reuses_existing_done_result(tmp_path: Path) -> None:
    run_dir = tmp_path / "run-with-3d"
    run_dir.mkdir()
    report = {
        "optimize3d": {
            "status": "done",
            "optimized_stl": "optimize3d/optimized_3d.stl",
            "mass_change_pct": 9.55,
        }
    }
    job = optimize3d_jobs.start(run_dir, report)
    assert job is not None
    assert job.status == "done"
    assert job.to_dict()["result"]["mass_change_pct"] == 9.55
    assert job.job_id.endswith("-done")


def test_start_force_ignores_existing_done_result(tmp_path: Path) -> None:
    run_dir = tmp_path / "run-force-3d"
    run_dir.mkdir()
    (run_dir / "params.json").write_text("{}", encoding="utf-8")
    (run_dir / "report.json").write_text(
        json.dumps(
            {
                "status": "ok",
                "optimize3d": {"status": "done", "optimized_stl": "optimize3d/optimized_3d.stl"},
            }
        ),
        encoding="utf-8",
    )
    report = {"optimize3d": {"status": "done", "optimized_stl": "optimize3d/optimized_3d.stl"}}
    job = optimize3d_jobs.start(run_dir, report, force=True)
    assert job is not None
    assert job.status in {"queued", "running", "error"}
    assert not job.job_id.endswith("-done")


def test_job_progress_hides_internal_request_keys() -> None:
    job = optimize3d_jobs.Job(job_id="x", run_id="r")
    job.progress = {"_voxel_mm": 50.0, "_iterations": 20, "iter": 3}
    public = job.to_dict()["progress"]
    assert public == {"iter": 3}
