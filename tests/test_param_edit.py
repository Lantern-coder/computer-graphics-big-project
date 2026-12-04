import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from structgen.api import routes
from structgen.schema import TableSpec


def _make_base_run(run_dir: Path) -> TableSpec:
    spec = TableSpec(span_mm=1200, depth_mm=600)
    run_dir.mkdir(parents=True)
    (run_dir / "params.json").write_text(
        json.dumps(spec.model_dump(mode="json"), ensure_ascii=False), encoding="utf-8"
    )
    (run_dir / "report.json").write_text(
        json.dumps({"prompt": "原测试桌", "status": "ok"}, ensure_ascii=False), encoding="utf-8"
    )
    return spec


def test_param_edit_reruns_with_override_and_preserves_base(tmp_path: Path, monkeypatch):
    base_dir = tmp_path / "base-run"
    spec = _make_base_run(base_dir)
    new_dir = tmp_path / "new-run"
    new_dir.mkdir()
    captured = {}

    def fake_run(prompt, out_root, spec_override, do_optimize):
        captured.update(prompt=prompt, spec=spec_override, optimize=do_optimize)
        report = {"run_id": "new-run", "status": "ok", "prompt": prompt}
        return SimpleNamespace(
            dir=new_dir,
            report=report,
            to_dict=lambda: {"run_id": "new-run", "status": "ok"},
        )

    monkeypatch.setattr(routes, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(routes, "run", fake_run)
    edited = spec.model_copy(update={"span_mm": 1400.0, "leg_count": 6})
    payload = routes.edit_params(
        "base-run", routes.ParamEditRequest(params=edited.model_dump(mode="json"), optimize=False)
    )

    assert captured["spec"].span_mm == 1400
    assert captured["spec"].leg_count == 6
    assert captured["optimize"] is False
    assert payload["param_edit"]["base_run_id"] == "base-run"
    assert set(payload["param_edit"]["changed_fields"]) == {"span_mm", "leg_count"}
    assert payload["param_edit"]["kept_load_kg"] == spec.load_kg
    saved = json.loads((base_dir / "params.json").read_text(encoding="utf-8"))
    assert saved["span_mm"] == 1200
    assert "param_edit" in json.loads((new_dir / "report.json").read_text(encoding="utf-8"))


def test_param_edit_rejects_out_of_range_value(tmp_path: Path, monkeypatch):
    _make_base_run(tmp_path / "base-run")
    monkeypatch.setattr(routes, "RUNS_DIR", tmp_path)
    params = TableSpec(span_mm=1200, depth_mm=600).model_dump(mode="json")
    params["span_mm"] = 10
    with pytest.raises(HTTPException) as exc:
        routes.edit_params("base-run", routes.ParamEditRequest(params=params))
    assert exc.value.status_code == 422
    assert exc.value.detail["errors"]


def test_param_edit_rejects_conflicting_leg_count(tmp_path: Path, monkeypatch):
    _make_base_run(tmp_path / "base-run")
    monkeypatch.setattr(routes, "RUNS_DIR", tmp_path)
    params = TableSpec(span_mm=1200, depth_mm=600).model_dump(mode="json")
    params["leg_count"] = 3
    with pytest.raises(HTTPException) as exc:
        routes.edit_params("base-run", routes.ParamEditRequest(params=params))
    assert exc.value.status_code == 400
    assert "4 条或 6 条" in exc.value.detail


def test_param_edit_requires_an_actual_change(tmp_path: Path, monkeypatch):
    spec = _make_base_run(tmp_path / "base-run")
    monkeypatch.setattr(routes, "RUNS_DIR", tmp_path)
    with pytest.raises(HTTPException) as exc:
        routes.edit_params(
            "base-run", routes.ParamEditRequest(params=spec.model_dump(mode="json"))
        )
    assert exc.value.status_code == 400
    assert "没有变化" in exc.value.detail
