"""几何构建：参数 → 模板布局 → CadQuery 代码 → 沙箱执行 → STL/STEP。

降级链：cadquery（首选）→ trimesh + manifold3d（兜底）。
"""

from __future__ import annotations

import importlib.util
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from structgen import load_config
from structgen.geometry.layout import Layout, emit_cadquery_code
from structgen.geometry.registry import build_layout
from structgen.materials import get_material
from structgen.sandbox.runner import run_model_code
from structgen.schema import SpecModel


@dataclass
class BuildResult:
    ok: bool
    backend: str = "none"
    files: dict[str, str] = field(default_factory=dict)
    volume_mm3: float = 0.0
    bbox_mm: list[float] = field(default_factory=list)
    expected_bbox_mm: list[float] = field(default_factory=list)
    mass_g: float = 0.0
    code: str = ""
    code_path: str = ""
    layout: dict[str, Any] = field(default_factory=dict)
    logs: dict[str, str] = field(default_factory=dict)
    error: str | None = None
    elapsed_s: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def cadquery_available() -> bool:
    return importlib.util.find_spec("cadquery") is not None


def _write(path: Path, text: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return str(path)


def build(spec: SpecModel, out_dir: Path | str, backend: str | None = None) -> BuildResult:
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    cfg = load_config().get("geometry", {})
    requested = (backend or cfg.get("backend") or "auto").lower()
    timeout_s = float(cfg.get("sandbox_timeout_s", 45))

    t0 = time.perf_counter()
    layout = build_layout(spec)
    expected = list(layout.bbox())
    code = emit_cadquery_code(
        layout,
        tolerance=float(cfg.get("stl_tolerance_mm", 0.15)),
        angular=float(cfg.get("stl_angular_tolerance", 0.2)),
    )
    code_path = _write(out / "model_code.py", code)

    result = BuildResult(
        ok=False,
        expected_bbox_mm=expected,
        code=code,
        code_path=code_path,
        layout=layout.to_dict(),
    )

    use_cadquery = requested in {"auto", "cadquery"} and cadquery_available()
    if use_cadquery:
        res = run_model_code(code, out, timeout_s=timeout_s)
        result.logs = {"stdout": res.get("stdout", "")[-4000:], "stderr": res.get("stderr", "")[-4000:]}
        if res["ok"] and (out / "model.stl").exists():
            result.ok = True
            result.backend = "cadquery"
            result.volume_mm3 = float(res["payload"].get("volume_mm3", 0.0))
            result.bbox_mm = [float(v) for v in res["payload"].get("bbox", expected)]
        else:
            result.error = res.get("error") or "cadquery 执行失败"
            if requested == "cadquery":
                result.elapsed_s = time.perf_counter() - t0
                return result

    if not result.ok:  # 兜底：trimesh 直接拼装
        try:
            result.volume_mm3, result.bbox_mm = _build_trimesh(layout, out)
            result.ok = True
            result.backend = "trimesh"
            result.error = None if requested == "auto" else result.error
        except Exception as exc:  # noqa: BLE001
            result.error = f"{result.error or ''} | trimesh 兜底失败：{exc}"

    mat = get_material(spec.material.value)
    if result.volume_mm3 > 0:
        result.mass_g = result.volume_mm3 * mat.rho_g_mm3
    if result.ok and not (out / "model.glb").exists() and (out / "model.stl").exists():
        try:
            _stl_to_glb(out / "model.stl", out / "model.glb")
        except Exception:  # noqa: BLE001 —— 预览文件失败不影响主产物
            pass
    result.files = {
        k: str(v)
        for k, v in {"stl": out / "model.stl", "step": out / "model.step", "glb": out / "model.glb"}.items()
        if v.exists()
    }
    result.elapsed_s = time.perf_counter() - t0
    return result


def _stl_to_glb(stl: Path, glb: Path) -> None:
    import trimesh

    mesh = trimesh.load(stl, force="mesh")
    mesh.export(glb)


def _build_trimesh(layout: Layout, out: Path) -> tuple[float, list[float]]:
    import trimesh

    meshes = []
    for p in layout.prims:
        cx, cy, cz = p["center"]
        if p["kind"] == "box":
            mesh = trimesh.creation.box(extents=p["size"])
        else:
            mesh = trimesh.creation.cylinder(radius=p["radius"], height=p["height"], sections=48)
        mesh.apply_translation((cx, cy, cz))
        meshes.append(mesh)

    try:
        fused = trimesh.boolean.union(meshes)
    except Exception:  # manifold3d 缺失或布尔失败
        fused = trimesh.util.concatenate(meshes)

    fused.export(out / "model.stl")
    fused.export(out / "model.glb")
    bbox = list(fused.extents)
    return float(abs(fused.volume)), [float(v) for v in bbox]
