"""HTTP 接口：生成、查询运行产物、约束式修改。"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from structgen import load_config
from structgen.geometry.builder import cadquery_available
from structgen.llm.client import LLMConfig
from structgen.optimize.constrained import thin_legs
from structgen.pipeline import run
from structgen.schema import validate_payload

router = APIRouter()
RUNS_DIR = Path(load_config().get("run", {}).get("root", "runs")).resolve()

ALLOWED_FILES = {
    "model.stl",
    "model.step",
    "model.glb",
    "model_code.py",
    "params.json",
    "report.json",
    "stress.png",
    "views.png",
    "density.png",
}


class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=600)
    optimize: bool = True


class ModifyRequest(BaseModel):
    run_id: str
    instruction: str = "腿细一点但承重不能降"


@router.get("/health")
def health() -> dict:
    cfg = LLMConfig.from_env()
    return {
        "ok": True,
        "llm": "configured" if cfg else "mock(rules)",
        "llm_model": cfg.model if cfg else None,
        "geometry": "cadquery" if cadquery_available() else "trimesh",
        "runs_dir": str(RUNS_DIR),
    }


@router.get("/examples")
def examples() -> dict:
    return {
        "items": [
            "做一张 1.2 米长、0.6 米深、承重 30 公斤、四条腿、极简风原木餐桌",
            "做一个 0.45 米座高、能坐 80 公斤的椅子，原木风，带靠背",
            "架一座 1.5 米跨度、宽 0.3 米的桥，桥面能站 100 公斤",
        ]
    }


@router.post("/generate")
def generate(req: GenerateRequest) -> dict:
    bundle = run(req.prompt, out_root=RUNS_DIR, do_optimize=req.optimize)
    return bundle.to_dict()


@router.get("/runs")
def list_runs(limit: int = 30) -> dict:
    """最近生成记录，供界面「模型库」使用。只读 report/params，不加载网格。"""
    items: list[dict] = []
    limit = max(1, min(limit, 100))
    if RUNS_DIR.exists():
        dirs = sorted(
            (p for p in RUNS_DIR.iterdir() if p.is_dir() and (p / "report.json").exists()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for path in dirs:
            if len(items) >= limit:
                break
            try:
                report = json.loads((path / "report.json").read_text(encoding="utf-8"))
                params = (
                    json.loads((path / "params.json").read_text(encoding="utf-8"))
                    if (path / "params.json").exists()
                    else {}
                )
            except (OSError, json.JSONDecodeError):
                continue
            opt = report.get("optimize") or {}
            ana = report.get("analysis") or {}
            build = report.get("build") or {}
            items.append(
                {
                    "run_id": path.name,
                    "prompt": report.get("prompt") or path.name,
                    "status": report.get("status", "ok"),
                    "type": params.get("type"),
                    "material": params.get("material"),
                    "load_kg": params.get("load_kg"),
                    "mass_kg": round((build.get("mass_g") or ana.get("mass_g") or 0) / 1000, 2),
                    "has_optimize": bool(opt.get("optimized_stl")),
                    "mass_reduction_pct": opt.get("mass_reduction_pct"),
                    "mtime": path.stat().st_mtime,
                }
            )
    return {"items": items}


@router.get("/runs/{run_id}")
def get_run(run_id: str) -> dict:
    path = RUNS_DIR / run_id / "report.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="run 不存在")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/runs/{run_id}/files/{filename}")
def get_file(run_id: str, filename: str) -> FileResponse:
    if filename not in ALLOWED_FILES:
        raise HTTPException(status_code=403, detail="不允许访问该文件")
    path = (RUNS_DIR / run_id / filename).resolve()
    if not path.exists():
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(path)


@router.post("/modify")
def modify(req: ModifyRequest) -> dict:
    """约束式多轮修改：先算"能细到多少"，再按新参数完整重跑一遍。"""
    params_path = RUNS_DIR / req.run_id / "params.json"
    if not params_path.exists():
        raise HTTPException(status_code=404, detail="run 不存在或没有参数")
    params = json.loads(params_path.read_text(encoding="utf-8"))
    spec = validate_payload(params)

    plan = thin_legs(spec)
    if not plan.get("ok"):
        raise HTTPException(status_code=400, detail=plan.get("reason", "无法修改"))

    new_spec = validate_payload(plan["spec"])
    prompt = req.instruction
    report_path = RUNS_DIR / req.run_id / "report.json"
    if report_path.exists():
        prompt = json.loads(report_path.read_text(encoding="utf-8")).get("prompt", prompt)
    bundle = run(f"{prompt}｜调整：{req.instruction}", out_root=RUNS_DIR, spec_override=new_spec)
    meta = {
        "base_run_id": req.run_id,
        "instruction": req.instruction,
        "from_mm": plan["from_mm"],
        "to_mm": plan["to_mm"],
        "kept_load_kg": plan["kept_load_kg"],
        "safety_at_best": plan["safety_at_best"],
        "target_safety": plan.get("target_safety"),
        "history": plan.get("history", []),
        "note": plan.get("note", ""),
    }
    bundle.report["modify"] = meta
    (bundle.dir / "report.json").write_text(
        json.dumps(bundle.report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    payload = bundle.to_dict()
    payload["report"] = bundle.report
    payload["modify_plan"] = {k: v for k, v in plan.items() if k != "spec"}
    return payload
