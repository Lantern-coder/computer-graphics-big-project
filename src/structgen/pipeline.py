"""端到端编排：一句话 → 参数 → 几何 → 校验（失败回灌重试）→ 力学 → 优化 → RunBundle。

每次运行的产物全部落在 runs/<run_id>/ 下，UI / 报告 / 评测读同一份数据。
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from structgen import load_config
from structgen.analysis.beam import analyze
from structgen.analysis.colormap import save_field_png
from structgen.geometry.builder import build
from structgen.geometry.checks import check_geometry
from structgen.llm.orchestrator import Interpretation, Interpreter
from structgen.materials import get_material
from structgen.metrics import Timer
from structgen.optimize.heuristic import optimize_heuristic
from structgen.optimize.simp25d import optimize as optimize_simp
from structgen.render.offline import offline_views
from structgen.schema import describe

STATUS_LABEL = {
    "ok": "完成",
    "clarify": "需要澄清",
    "reject": "参数不成立",
    "build_failed": "几何校验未通过",
}


@dataclass
class RunBundle:
    run_id: str
    dir: Path
    prompt: str
    status: str = "ok"
    params: dict[str, Any] = field(default_factory=dict)
    params_human: str = ""
    report: dict[str, Any] = field(default_factory=dict)
    files: dict[str, str] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)
    timing: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "status": self.status,
            "status_label": STATUS_LABEL.get(self.status, self.status),
            "prompt": self.prompt,
            "params": self.params,
            "params_human": self.params_human,
            "files": self.files,
            "timing": self.timing,
            "events": self.events,
            "report": self.report,
        }


def _slug(prompt: str, limit: int = 16) -> str:
    cleaned = re.sub(r"[^\w\u4e00-\u9fa5]+", "-", prompt).strip("-")
    return cleaned[:limit] or "run"


def run(
    prompt: str,
    out_root: Path | str | None = None,
    interpreter: Interpreter | None = None,
    do_optimize: bool = True,
    backend: str | None = None,
    spec_override: Any = None,
    optimize_options: Any = None,
) -> RunBundle:
    cfg = load_config().get("run", {})
    root = Path(out_root or cfg.get("root", "runs"))
    run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + _slug(prompt)
    out = root / run_id
    suffix = 1
    while out.exists():
        suffix += 1
        out = root / f"{run_id}-{suffix}"
        run_id = f"{run_id}-{suffix}"
    out.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    timer = Timer()
    events: list[dict[str, Any]] = []
    bundle = RunBundle(run_id=run_id, dir=out, prompt=prompt)

    def emit(step: str, status: str, detail: str = "") -> None:
        events.append({"t_s": round(time.perf_counter() - t0, 2), "step": step, "status": status, "detail": detail})

    interp = interpreter or Interpreter.from_env()
    max_rounds = int(load_config().get("llm", {}).get("max_repair_rounds", 3))

    # 1) 解析
    emit("parse", "start", f"mode={interp.mode}")
    if spec_override is not None:
        from structgen.schema import ParseResult

        parsed = Interpretation(result=ParseResult(status="ok", spec=spec_override), mode="override", attempt=1)
    else:
        with timer.stage("parse"):
            parsed = interp.interpret(prompt, attempt=1)
    result = parsed.result
    bundle.params_human = describe(result.spec) if result.spec else ""
    emit("parse", result.status, f"mode={parsed.mode}")

    if result.status != "ok" or result.spec is None:
        bundle.status = result.status
        bundle.params = result.spec.model_dump(mode="json") if result.spec else {}
        _finish(bundle, timer, events, parsed, do_optimize)
        return bundle

    spec = result.spec
    bundle.params = spec.model_dump(mode="json")
    _write_json(out / "params.json", bundle.params)

    # 2) 建模 + 校验 + 回灌重试
    attempts = 0
    build_res = None
    check = None
    while attempts < max_rounds:
        attempts += 1
        emit("build", "start", f"attempt={attempts}")
        with timer.stage(f"build_{attempts}"):
            build_res = build(spec, out, backend=backend)
        emit("build", "ok" if build_res.ok else "fail", f"backend={build_res.backend} mass={build_res.mass_g:.0f}g")

        with timer.stage(f"check_{attempts}"):
            check = check_geometry(build_res.to_dict(), spec)
        emit("check", "ok" if check.ok else "fail", " | ".join(check.failures())[:300])
        if check.ok:
            break

        errors = check.failures() + ([build_res.error] if build_res.error else [])
        if attempts >= max_rounds:
            break
        prev = spec.model_dump(mode="json")
        with timer.stage(f"repair_{attempts}"):
            repair = interp.interpret(prompt, errors=errors, previous=prev, attempt=attempts + 1)
        if repair.result.status != "ok" or repair.result.spec is None:
            result = repair.result
            bundle.status = result.status
            emit("repair", result.status, "；".join(result.clarify_questions)[:300])
            _finish(bundle, timer, events, parsed, do_optimize)
            return bundle
        new_spec = repair.result.spec
        if new_spec.model_dump(mode="json") == prev:
            emit("repair", "noop", "参数未变化，停止重试（规则模式无法自修复）")
            break
        spec = new_spec
        bundle.params = spec.model_dump(mode="json")
        _write_json(out / "params.json", bundle.params)
        bundle.params_human = describe(spec)

    analysis: dict[str, Any] = {}
    optimize_result: dict[str, Any] = {}
    png = ""
    if build_res and check and check.ok:
        emit("analysis", "start")
        with timer.stage("analysis"):
            analysis = analyze(spec, get_material(spec.material.value), mass_g=build_res.mass_g)
            if analysis.get("field"):
                png = save_field_png(analysis["field"], out / "stress.png", "最大挠度分布")
        emit("analysis", "ok", f"δ={analysis['max_deflection_mm']:.3f} mm, σ={analysis['max_stress_mpa']:.2f} MPa")

        if do_optimize:
            emit("optimize", "start")
            with timer.stage("optimize"):
                try:
                    optimize_result = optimize_simp(
                        spec,
                        analysis,
                        out,
                        mass_total_g=build_res.mass_g,
                        boundary=optimize_options,
                    )
                    emit("optimize", "ok", f"质量 {optimize_result['mass_reduction_pct']:.1f}%↓")
                except Exception as exc:  # noqa: BLE001
                    optimize_result = optimize_heuristic(spec, analysis, mass_total_g=build_res.mass_g)
                    optimize_result["fallback_reason"] = str(exc)[:200]
                    emit("optimize", "degraded", optimize_result["fallback_reason"])

    try:
        with timer.stage("render"):
            views_png = offline_views(out / "model.stl", out / "views.png", spec.type)
            bundle.files["views"] = views_png
    except Exception:  # noqa: BLE001
        pass

    bundle.status = "ok" if (build_res and check and check.ok) else "build_failed"
    first_try = bool(check and check.ok and attempts == 1)
    bundle.report = {
        "attempts": attempts,
        "first_try_success": first_try,
        "retry": {
            "max_rounds": max_rounds,
            "attempts": attempts,
            "first_try_success": first_try,
            "success_within_max_rounds": bool(check and check.ok),
        },
        "build": {k: v for k, v in (build_res.to_dict() if build_res else {}).items() if k not in {"code", "layout"}},
        "check": check.to_dict() if check else {},
        "analysis": {k: v for k, v in analysis.items() if k != "field"},
        "optimize": optimize_result,
        "stress_png": png,
        "note": "力学为工程近似，用于方案比较，不作为设计定案",
    }
    _finish(bundle, timer, events, parsed, do_optimize)
    return bundle


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _finish(
    bundle: RunBundle,
    timer: Timer,
    events: list[dict[str, Any]],
    parsed: Interpretation,
    do_optimize: bool,
) -> None:
    out = bundle.dir
    bundle.events = events
    bundle.timing = timer.to_dict()
    bundle.report.setdefault("status", bundle.status)
    bundle.report.setdefault("prompt", bundle.prompt)
    bundle.report.setdefault("params_human", bundle.params_human)
    bundle.report.setdefault("parse", parsed.to_dict())
    bundle.report.setdefault("check", {})
    bundle.report.setdefault("analysis", {})
    bundle.report["timing_ms"] = bundle.timing
    bundle.report["events"] = events

    _write_json(out / "report.json", bundle.report)
    with (out / "trace.jsonl").open("w", encoding="utf-8") as fh:
        for ev in events:
            fh.write(json.dumps(ev, ensure_ascii=False) + "\n")

    bundle.files = {
        name: str(p)
        for name, p in {
            "stl": out / "model.stl",
            "step": out / "model.step",
            "glb": out / "model.glb",
            "code": out / "model_code.py",
            "params": out / "params.json",
            "report": out / "report.json",
            "trace": out / "trace.jsonl",
            "stress": out / "stress.png",
            "views": bundle.files.get("views", ""),
            "density": Path(bundle.report.get("optimize", {}).get("density_png", "")) if bundle.report.get("optimize") else None,
        }.items()
        if p and Path(str(p)).exists()
    }
