"""环境自检：依赖 → 建模 → 导出 → 校验 → 手算对照。全 PASS 才算 D1 完成。

用法：
    python scripts/verify_env.py
"""

from __future__ import annotations

import importlib
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

CHECKS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, ok, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}  {detail}")


def main() -> int:
    print("== 1. 依赖 ==")
    for mod in ("numpy", "scipy", "pydantic", "trimesh", "matplotlib", "fastapi", "yaml"):
        try:
            m = importlib.import_module(mod)
            check(f"import {mod}", True, getattr(m, "__version__", ""))
        except Exception as exc:  # noqa: BLE001
            check(f"import {mod}", False, str(exc)[:80])
    try:
        import cadquery

        check("import cadquery", True, f"版本 {cadquery.__version__}")
        backend = "cadquery"
    except Exception as exc:  # noqa: BLE001
        check("import cadquery", False, f"{exc} → 将使用 trimesh 兜底")
        backend = "trimesh"

    print("== 2. 建模 → 导出 ==")
    from structgen.geometry.builder import build
    from structgen.geometry.checks import check_geometry
    from structgen.schema import TableSpec

    spec = TableSpec(span_mm=1200, depth_mm=600, height_mm=720, leg_count=4)
    out = ROOT / "runs" / "_verify"
    t0 = time.perf_counter()
    artifact = build(spec, out, backend=backend)
    elapsed = time.perf_counter() - t0
    check("STL 产出", artifact.ok and Path(artifact.files.get("stl", "")).exists(), f"{elapsed:.1f}s / {artifact.backend}")
    check("体积 > 0", artifact.volume_mm3 > 0, f"{artifact.volume_mm3:.0f} mm³")
    check("质量估算", artifact.mass_g > 0, f"{artifact.mass_g:.0f} g")

    print("== 3. 网格校验 ==")
    report = check_geometry(artifact.to_dict(), spec)
    for c in report.checks:
        check(c.name, c.ok, c.detail[:70])

    print("== 4. 手算对照 ==")
    from structgen.analysis.handcalc import standard_case

    case = standard_case()
    check("闭式解 vs 有限差分 ≤15%", case["err_fd_vs_closed"] <= 0.15, f"{case['err_fd_vs_closed']:.2%}")
    check("模块公式 vs 闭式解 ≤15%", case["err_module_vs_closed"] <= 0.15, f"{case['err_module_vs_closed']:.2%}")

    print("== 5. 优化器 ==")
    try:
        from structgen.optimize.simp2d import simp

        t0 = time.perf_counter()
        res = simp(40, 20, volfrac=0.5, maxiter=5)
        check("SIMP 可运行", res["volume_fraction_actual"] > 0.3, f"{time.perf_counter() - t0:.1f}s")
    except Exception as exc:  # noqa: BLE001
        check("SIMP 可运行", False, str(exc)[:80])

    failed = [c for c in CHECKS if not c[1]]
    print()
    print(f"== 结果：{len(CHECKS) - len(failed)}/{len(CHECKS)} 通过，后端 {backend} ==")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
