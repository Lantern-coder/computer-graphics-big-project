"""HTTP 接口：生成、查询运行产物、约束式修改。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError

from structgen import load_config
from structgen.api import optimize3d_jobs
from structgen.geometry.builder import cadquery_available
from structgen.llm.client import LLMConfig
from structgen.optimize.boundary import BoundaryOptions
from structgen.optimize.constrained import resize_legs, resize_shelf_board
from structgen.optimize.intent import MATERIAL_LABELS, MaterialIntent, parse_modify_intent
from structgen.optimize.simp25d import optimize as optimize_simp
from structgen.pipeline import run
from structgen.schema import ShelfSpec, conflicts, format_validation_error, validate_payload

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
    boundary: BoundaryOptions | None = None


class ModifyRequest(BaseModel):
    run_id: str
    instruction: str = "腿细一点但承重不能降"


class ParamEditRequest(BaseModel):
    """参数卡直接编辑：提交完整参数，另存为新 run，不覆盖历史。"""

    params: dict[str, Any]
    optimize: bool = True
    boundary: BoundaryOptions | None = None


class ReoptimizeRequest(BaseModel):
    """在已有 run 上只重跑 2.5D 优化，不重建几何。"""

    boundary: BoundaryOptions = Field(default_factory=BoundaryOptions)


class Optimize3DRequest(BaseModel):
    voxel_mm: float | None = Field(None, ge=10, le=120)
    volume_fraction: float | None = Field(None, ge=0.005, le=0.6)
    iterations: int | None = Field(None, ge=5, le=80)
    force: bool = False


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
            "做一个 1.8 米高、0.8 米宽、0.3 米深、五层的原木柜子，板厚 24 毫米，每层承重 30 公斤",
        ]
    }


@router.post("/generate")
def generate(req: GenerateRequest) -> dict:
    bundle = run(
        req.prompt,
        out_root=RUNS_DIR,
        do_optimize=req.optimize,
        optimize_options=req.boundary,
    )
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
            opt3d = report.get("optimize3d") or {}
            ana = report.get("analysis") or {}
            build = report.get("build") or {}
            mass_before = opt.get("mass_total_before_g")
            mass_after = opt.get("mass_total_after_g")
            reduction = opt.get("mass_reduction_pct")
            if isinstance(mass_before, (int, float)) and isinstance(mass_after, (int, float)) and mass_before > 0:
                # 旧记录可能把“面板减重”写进 mass_reduction_pct；有前后总质量时以总质量为准。
                reduction = (1.0 - mass_after / mass_before) * 100.0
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
                    "mass_reduction_pct": reduction,
                    "has_optimize3d": bool(opt3d.get("optimized_stl") and opt3d.get("status") == "done"),
                    "mass_change_3d_pct": opt3d.get("mass_change_pct"),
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


@router.post("/runs/{run_id}/reoptimize")
def reoptimize(run_id: str, req: ReoptimizeRequest) -> dict:
    """在已有模型上改边界/载荷并重跑 2.5D 优化，不重新生成几何。

    也用于未优化 run 的一键补跑：参数与力学结果都从该 run 读取，
    不需要重新解析提示词或勾选优化。
    """
    run_dir = RUNS_DIR / run_id
    report_path = run_dir / "report.json"
    params_path = run_dir / "params.json"
    if not report_path.exists() or not params_path.exists():
        raise HTTPException(status_code=404, detail="run 不存在或缺少参数")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report.get("status") != "ok":
        raise HTTPException(status_code=400, detail="该 run 没有可优化的模型")
    try:
        spec = validate_payload(json.loads(params_path.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise HTTPException(status_code=400, detail="run 参数损坏") from exc
    analysis = report.get("analysis") or {}
    if not analysis or "max_deflection_mm" not in analysis:
        raise HTTPException(status_code=400, detail="该 run 缺少力学结果，请重新生成")
    mass_g = float((report.get("build") or {}).get("mass_g") or analysis.get("mass_g") or 0.0)

    try:
        result = optimize_simp(
            spec,
            analysis,
            run_dir,
            mass_total_g=mass_g,
            boundary=req.boundary,
        )
    except Exception as exc:  # noqa: BLE001 - 参数/求解错误返回 422，前端可展示原因
        raise HTTPException(status_code=422, detail=f"重新优化失败：{exc}") from exc

    report["optimize"] = result
    report["reoptimize"] = {
        "boundary": req.boundary.model_dump(mode="json"),
        "note": "只重跑 2.5D 优化；几何与力学结果不变",
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"run_id": run_id, "report": report}


@router.post("/runs/{run_id}/optimize3d")
def start_optimize3d(run_id: str, req: Optimize3DRequest | None = None) -> dict:
    """按需启动整件 3D SIMP；立即返回 job，前端轮询进度。"""
    run_dir = RUNS_DIR / run_id
    report_path = run_dir / "report.json"
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="run 不存在")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report.get("status") != "ok":
        raise HTTPException(status_code=400, detail="该 run 没有可优化的模型")
    if not (run_dir / "params.json").exists():
        raise HTTPException(status_code=400, detail="该 run 缺少参数")

    req = req or Optimize3DRequest()
    job = optimize3d_jobs.start(
        run_dir,
        report,
        voxel_mm=req.voxel_mm,
        volume_fraction=req.volume_fraction,
        iterations=req.iterations,
        force=req.force,
    )
    if job is None:
        active = optimize3d_jobs.active_for_run(run_id)
        if active is None:
            raise HTTPException(status_code=409, detail="任务状态冲突，请重试")
        return optimize3d_jobs.public(active)
    return optimize3d_jobs.public(job)


@router.get("/optimize3d/{job_id}")
def get_optimize3d_job(job_id: str) -> dict:
    job = optimize3d_jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="任务不存在或服务已重启")
    return optimize3d_jobs.public(job)


@router.get("/runs/{run_id}/optimize3d")
def get_optimize3d_run(run_id: str) -> dict:
    report_path = RUNS_DIR / run_id / "report.json"
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="run 不存在")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    opt3d = report.get("optimize3d") or {}
    if opt3d.get("status") == "done":
        return {"status": "done", "result": opt3d}
    active = optimize3d_jobs.active_for_run(run_id)
    if active is not None:
        return optimize3d_jobs.public(active)
    return {"status": "idle", "result": None}


@router.get("/runs/{run_id}/files/{filename}")
def get_file(run_id: str, filename: str) -> FileResponse:
    if filename not in ALLOWED_FILES:
        raise HTTPException(status_code=403, detail="不允许访问该文件")
    path = (RUNS_DIR / run_id / filename).resolve()
    if not path.exists():
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(path)


@router.post("/runs/{run_id}/params")
def edit_params(run_id: str, req: ParamEditRequest) -> dict:
    """按参数卡修改值完整重跑；结构类型不变，原 run 保留可追溯。"""
    base_dir = RUNS_DIR / run_id
    params_path = base_dir / "params.json"
    if not params_path.exists():
        raise HTTPException(status_code=404, detail="run 不存在或没有参数")
    try:
        base_spec = validate_payload(json.loads(params_path.read_text(encoding="utf-8")))
        new_spec = validate_payload(req.params)
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"message": "参数校验失败，请检查输入范围", "errors": format_validation_error(exc)},
        ) from exc
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="原 run 的参数文件损坏") from exc

    if new_spec.type != base_spec.type:
        raise HTTPException(status_code=400, detail="参数编辑不改变结构类型；需要换类型时请重新输入一句话生成")
    blocking = [i for i in conflicts(new_spec) if i.level in {"clarify", "reject"}]
    if blocking:
        raise HTTPException(status_code=400, detail="；".join(i.message for i in blocking))

    before = base_spec.model_dump(mode="json")
    after = new_spec.model_dump(mode="json")
    changes = {
        key: {"from": before.get(key), "to": value}
        for key, value in after.items()
        if before.get(key) != value
    }
    if not changes:
        raise HTTPException(status_code=400, detail="参数没有变化，无需重新计算")

    report_path = base_dir / "report.json"
    prompt = f"参数卡编辑 {base_spec.type}"
    if report_path.exists():
        prompt = json.loads(report_path.read_text(encoding="utf-8")).get("prompt", prompt)
    run_kwargs: dict[str, Any] = {
        "out_root": RUNS_DIR,
        "spec_override": new_spec,
        "do_optimize": req.optimize,
    }
    if req.boundary is not None:
        run_kwargs["optimize_options"] = req.boundary
    bundle = run(f"{prompt}｜参数卡编辑", **run_kwargs)
    meta = {
        "base_run_id": run_id,
        "instruction": "参数卡直接编辑",
        "changes": changes,
        "changed_fields": list(changes),
        "kept_load_kg": base_spec.load_kg if base_spec.load_kg == new_spec.load_kg else None,
        "load_before_kg": base_spec.load_kg,
        "load_after_kg": new_spec.load_kg,
    }
    bundle.report["param_edit"] = meta
    (bundle.dir / "report.json").write_text(
        json.dumps(bundle.report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    payload = bundle.to_dict()
    payload["report"] = bundle.report
    payload["param_edit"] = meta
    return payload


@router.post("/modify")
def modify(req: ModifyRequest) -> dict:
    """约束式多轮修改：先解析指令方向（粗/细、增量/目标），再按新参数完整重跑。

    解析不出方向就反问，绝不默认朝某个方向走——历史上这里写死过「缩到 75%」，
    导致用户说「腿粗一点」腿却越来越细。
    """
    params_path = RUNS_DIR / req.run_id / "params.json"
    if not params_path.exists():
        raise HTTPException(status_code=404, detail="run 不存在或没有参数")
    params = json.loads(params_path.read_text(encoding="utf-8"))
    spec = validate_payload(params)

    intent = parse_modify_intent(req.instruction, spec)
    if intent is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "没听懂要改什么：可以说「腿加粗 / 腿变细」（例如「腿加粗 5 mm」），"
                "也可以说「换成金属 / 改成树脂 / 改用橡木」"
            ),
        )

    if isinstance(intent, MaterialIntent):
        if spec.material.value == intent.material:
            raise HTTPException(
                status_code=400, detail=f"材料已经是{MATERIAL_LABELS[intent.material]}，无需更换"
            )
        data = spec.model_dump()
        data["material"] = intent.material
        new_spec = validate_payload(data)
        plan = {
            "ok": True,
            "changed": True,
            "param": "material",
            "direction": "auto",
            "amount": None,
            "unit": None,
            "kept_load_kg": spec.load_kg,
            "from_material": spec.material.value,
            "to_material": intent.material,
            "history": [],
            "understood": intent.echo(),
            "note": (
                f"材料 {MATERIAL_LABELS[spec.material.value]} → {MATERIAL_LABELS[intent.material]}，"
                "质量、挠度与安全系数已按新材料重算"
            ),
        }
    else:
        if getattr(intent, "param", None) == "board_thickness_mm" and isinstance(spec, ShelfSpec):
            plan = resize_shelf_board(spec, intent.direction, intent.amount, intent.unit)
        else:
            plan = resize_legs(spec, intent.direction, intent.amount, intent.unit)
        if not plan.get("ok"):
            raise HTTPException(status_code=400, detail=plan.get("reason", "无法修改"))
        if not plan.get("changed"):
            raise HTTPException(status_code=400, detail=plan.get("note", "截面已到边界，无法继续调整"))
        new_spec = validate_payload(plan["spec"])
        plan["understood"] = intent.echo()

    prompt = req.instruction
    report_path = RUNS_DIR / req.run_id / "report.json"
    if report_path.exists():
        prompt = json.loads(report_path.read_text(encoding="utf-8")).get("prompt", prompt)
    bundle = run(f"{prompt}｜调整：{req.instruction}", out_root=RUNS_DIR, spec_override=new_spec)

    plan_public = {k: v for k, v in plan.items() if k != "spec"}
    meta = {"base_run_id": req.run_id, "instruction": req.instruction}
    meta.update(plan_public)
    bundle.report["modify"] = meta
    (bundle.dir / "report.json").write_text(
        json.dumps(bundle.report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    payload = bundle.to_dict()
    payload["report"] = bundle.report
    payload["modify_plan"] = plan_public
    return payload
