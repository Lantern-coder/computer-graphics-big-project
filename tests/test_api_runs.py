"""模型库列表接口的轻量测试：不启动服务，直接读临时 run 目录。"""

from __future__ import annotations

import json
import os

from structgen.api import routes


def _make_run(
    root,
    name: str,
    *,
    mtime: float,
    mass_g: float,
    optimized: bool,
    opt3d: bool = False,
) -> None:
    run_dir = root / name
    run_dir.mkdir()
    report = {
        "status": "ok",
        "prompt": f"prompt-{name}",
        "build": {"mass_g": mass_g},
        "analysis": {},
        "optimize": (
            {"optimized_stl": "optimize/optimized_panel.stl", "mass_reduction_pct": 37.0}
            if optimized
            else {}
        ),
    }
    if opt3d:
        report["optimize3d"] = {
            "status": "done",
            "optimized_stl": "optimize3d/optimized_3d.stl",
            "mass_change_pct": 9.55,
        }
    (run_dir / "report.json").write_text(json.dumps(report), encoding="utf-8")
    (run_dir / "params.json").write_text(
        json.dumps({"type": "table", "material": "pine", "load_kg": 30}),
        encoding="utf-8",
    )
    os.utime(run_dir / "report.json", (mtime, mtime))


def test_list_runs_reads_latest_and_marks_optimize(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(routes, "RUNS_DIR", tmp_path)
    _make_run(tmp_path, "20260101-old", mtime=1_700_000_000, mass_g=13_008, optimized=False)
    _make_run(tmp_path, "20260102-new", mtime=1_700_000_100, mass_g=9_012, optimized=True)

    result = routes.list_runs(limit=2)

    assert [item["run_id"] for item in result["items"]] == ["20260102-new", "20260101-old"]
    latest = result["items"][0]
    assert latest["has_optimize"] is True
    assert latest["mass_reduction_pct"] == 37.0
    assert latest["mass_kg"] == 9.01
    assert latest["type"] == "table"
    assert latest["material"] == "pine"
    assert latest["load_kg"] == 30


def test_list_runs_marks_optimize3d(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(routes, "RUNS_DIR", tmp_path)
    _make_run(tmp_path, "20260101-2d", mtime=1_700_000_000, mass_g=13_008, optimized=True)
    _make_run(
        tmp_path,
        "20260102-3d",
        mtime=1_700_000_100,
        mass_g=13_008,
        optimized=True,
        opt3d=True,
    )

    result = routes.list_runs(limit=2)

    latest = result["items"][0]
    assert latest["has_optimize3d"] is True
    assert latest["mass_change_3d_pct"] == 9.55
    assert result["items"][1]["has_optimize3d"] is False
    assert result["items"][1]["mass_change_3d_pct"] is None


def test_list_runs_skips_broken_report_and_respects_limit(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(routes, "RUNS_DIR", tmp_path)
    _make_run(tmp_path, "20260101-good", mtime=1_700_000_000, mass_g=13_008, optimized=False)
    broken = tmp_path / "20260102-broken"
    broken.mkdir()
    (broken / "report.json").write_text("{not json", encoding="utf-8")

    result = routes.list_runs(limit=1)

    assert len(result["items"]) == 1
    assert result["items"][0]["run_id"] == "20260101-good"


def test_list_runs_missing_directory_returns_empty(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(routes, "RUNS_DIR", tmp_path / "missing")

    assert routes.list_runs() == {"items": []}
