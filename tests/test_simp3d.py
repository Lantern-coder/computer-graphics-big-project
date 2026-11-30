"""3D SIMP 的轻量单元级与导出测试。"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from structgen.api import optimize3d_jobs
from structgen.optimize.simp3d import hex8_stiffness, optimize3d
from structgen.schema import ChairSpec, TableSpec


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
    assert result["mesh_volume_mm3"] > 0
    assert result["mass_after_g"] > 0
    assert Path(result["density_png"]).exists()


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
    assert "椅腿按四条腿位各取一列" in result["note"]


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


def test_job_progress_hides_internal_request_keys() -> None:
    job = optimize3d_jobs.Job(job_id="x", run_id="r")
    job.progress = {"_voxel_mm": 50.0, "_iterations": 20, "iter": 3}
    public = job.to_dict()["progress"]
    assert public == {"iter": 3}
