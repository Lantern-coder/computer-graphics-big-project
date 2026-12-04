"""端到端测试：规则模式跑完整链路（无 LLM key 也能绿）。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from structgen.llm.orchestrator import Interpreter
from structgen.pipeline import run


@pytest.fixture(scope="module")
def interp() -> Interpreter:
    return Interpreter(client=None)


def test_pipeline_generates_bundle(tmp_path, interp):
    bundle = run(
        "做一张 1.2 米长、0.6 米深、承重 30 公斤、四条腿、极简风原木餐桌",
        out_root=tmp_path,
        interpreter=interp,
        do_optimize=False,
    )
    assert bundle.status == "ok", bundle.report
    assert (bundle.dir / "params.json").exists()
    assert (bundle.dir / "report.json").exists()
    assert (bundle.dir / "trace.jsonl").exists()
    assert bundle.files.get("stl")
    report = json.loads((bundle.dir / "report.json").read_text(encoding="utf-8"))
    assert report["check"]["ok"] is True
    assert report["analysis"]["max_deflection_mm"] > 0
    assert report["retry"]["max_rounds"] == 3
    assert any(c["name"] == "self_intersection" and c["ok"] for c in report["check"]["checks"])


def test_pipeline_clarify_returns_questions(tmp_path, interp):
    bundle = run("帮我做一张桌子", out_root=tmp_path, interpreter=interp, do_optimize=False)
    assert bundle.status == "clarify"
    assert bundle.report["parse"]["clarify_questions"]


def test_three_runs_do_not_crash(tmp_path, interp):
    prompts = [
        "做一个 0.45 米座高、承重 80 公斤的椅子",
        "架一座 1.5 米跨度、宽 0.3 米的桥，承重 100 公斤",
        "做一个 0.8 米宽、1.5 米高、4 层、承重 40 公斤的置物架",
    ]
    for i, prompt in enumerate(prompts):
        bundle = run(prompt, out_root=tmp_path / f"run{i}", interpreter=interp, do_optimize=False)
        assert bundle.status == "ok", (prompt, bundle.report)


@pytest.mark.slow
def test_pipeline_with_optimize(tmp_path, interp):
    bundle = run(
        "做一张 1.2 米长、0.6 米深、承重 30 公斤、四条腿的餐桌",
        out_root=tmp_path,
        interpreter=interp,
        do_optimize=True,
    )
    assert bundle.status == "ok"
    opt = bundle.report["optimize"]
    assert opt["backend"] in {"simp25d", "heuristic"}
    assert opt["mass_reduction_pct"] > 0
    assert Path(opt["density_png"]).exists()
    if opt["backend"] == "simp25d":
        # 验收线：减重 ≥20%，挠度增幅 ≤10%（默认目标 6%，留余量）
        assert opt["mass_reduction_pct"] >= 20.0
        assert opt["deflection_change_pct"] <= 10.0
        assert opt["passes_mass"] and opt["passes_deflection"]
        # 面板诊断文件保持原边界；默认优化件另存为完整装配。
        stl = Path(opt["optimized_panel_stl"])
        assert stl.exists() and stl.stat().st_size > 10_000
        a, b = opt["domain_mm"]
        import trimesh

        mesh = trimesh.load(stl)
        bounds = mesh.bounds
        assert abs((bounds[1][0] - bounds[0][0]) - a) < max(2.0, a * 0.02)
        assert abs((bounds[1][1] - bounds[0][1]) - b) < max(2.0, b * 0.02)
        assert abs(bounds[0][2]) < 0.5
        assert abs((bounds[1][2] - bounds[0][2]) - opt["thickness_after_mm"]) < 1.0

        assembly = trimesh.load(Path(opt["optimized_stl"]))
        assert assembly.bounds[0][2] == pytest.approx(0, abs=0.5)
        assert assembly.is_watertight
        assert opt["assembly_self_intersections"] == 0
