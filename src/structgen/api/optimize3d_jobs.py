"""按需 3D SIMP 的后台任务：同一 run 只允许一个任务，进度通过内存注册表轮询。"""

from __future__ import annotations

import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from structgen.optimize.simp3d import optimize3d
from structgen.schema import validate_payload

_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="simp3d")
_LOCK = threading.Lock()
_JOBS: dict[str, Job] = {}
_RUN_JOBS: dict[str, str] = {}


@dataclass
class Job:
    job_id: str
    run_id: str
    status: str = "queued"
    progress: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: str | None = None
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None

    def to_dict(self) -> dict[str, Any]:
        # 以 _ 开头的键是任务启动前的内部参数，不能出现在前端轮询里。
        public_progress = {k: v for k, v in self.progress.items() if not k.startswith("_")}
        return {
            "job_id": self.job_id,
            "run_id": self.run_id,
            "status": self.status,
            "progress": public_progress,
            "result": self.result,
            "error": self.error,
            "elapsed_s": round((self.finished_at or time.time()) - self.started_at, 1),
        }


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _worker(job: Job, run_dir: Path) -> None:
    try:
        params = _load_json(run_dir / "params.json")
        spec = validate_payload(params)
        report_path = run_dir / "report.json"
        report = _load_json(report_path)
        build = report.get("build") or {}
        analysis = report.get("analysis") or {}
        mass_g = float(build.get("mass_g") or analysis.get("mass_g") or 0.0)
        volume = float(build.get("volume_mm3") or 0.0)

        def progress(payload: dict[str, Any]) -> None:
            with _LOCK:
                job.progress = dict(payload)

        with _LOCK:
            job.status = "running"
        result = optimize3d(
            spec,
            analysis,
            run_dir,
            mass_total_g=mass_g,
            model_volume_mm3=volume,
            voxel_mm=job.progress.pop("_voxel_mm", None),
            volume_fraction=job.progress.pop("_volume_fraction", None),
            iterations=job.progress.pop("_iterations", None),
            progress=progress,
        )
        result["status"] = "done"
        result["finished_at"] = time.time()
        report["optimize3d"] = result
        _write_json(report_path, report)
        with _LOCK:
            job.result = result
            job.status = "done"
            job.finished_at = time.time()
    except Exception as exc:  # noqa: BLE001 - 后台任务失败要回报，而不是吞掉
        with _LOCK:
            job.status = "error"
            job.error = f"{type(exc).__name__}: {exc}"
            job.finished_at = time.time()


def start(
    run_dir: Path,
    report: dict[str, Any],
    *,
    voxel_mm: float | None = None,
    volume_fraction: float | None = None,
    iterations: int | None = None,
    force: bool = False,
) -> Job | None:
    """启动任务；已有同 run 的运行中任务时返回 None（由调用方返回现有任务）。"""
    run_id = run_dir.name
    existing = (report.get("optimize3d") or {})
    if not force and existing.get("status") == "done" and existing.get("optimized_stl"):
        job = Job(job_id=f"{run_id}-done", run_id=run_id, status="done", result=existing)
        job.finished_at = job.started_at
        return job

    with _LOCK:
        active_id = _RUN_JOBS.get(run_id)
        active = _JOBS.get(active_id) if active_id else None
        if active and active.status in {"queued", "running"}:
            return None
        job_id = uuid.uuid4().hex[:12]
        job = Job(job_id=job_id, run_id=run_id)
        # 把请求参数暂存在 progress，worker 启动前不会被轮询误读
        job.progress["_voxel_mm"] = voxel_mm
        job.progress["_volume_fraction"] = volume_fraction
        job.progress["_iterations"] = iterations
        _JOBS[job_id] = job
        _RUN_JOBS[run_id] = job_id
    _EXECUTOR.submit(_worker, job, run_dir)
    return job


def get(job_id: str) -> Job | None:
    with _LOCK:
        return _JOBS.get(job_id)


def active_for_run(run_id: str) -> Job | None:
    with _LOCK:
        job_id = _RUN_JOBS.get(run_id)
        job = _JOBS.get(job_id) if job_id else None
        return job if job and job.status in {"queued", "running"} else None


def public(job: Job) -> dict[str, Any]:
    return job.to_dict()
