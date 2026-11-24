"""命令行入口：structgen run / serve / handcalc / verify。"""

from __future__ import annotations

import argparse
import json
import sys


def _print_summary(bundle) -> None:
    print(f"[状态] {bundle.status}")
    if bundle.params_human:
        print("[参数] " + bundle.params_human.replace("\n", " | "))
    rep = bundle.report or {}
    build = rep.get("build") or {}
    if build:
        print(
            f"[几何] {build.get('backend')} | 体积 {build.get('volume_mm3', 0):.0f} mm³"
            f" | 质量 {build.get('mass_g', 0):.0f} g | {build.get('elapsed_s', 0):.1f} s"
        )
    check = rep.get("check") or {}
    if check:
        bad = [c for c in check.get("checks", []) if not c["ok"]]
        print(f"[校验] {'全部通过' if not bad else '失败: ' + '; '.join(c['name'] for c in bad)}（{len(check.get('checks', []))} 项）")
    ana = rep.get("analysis") or {}
    if ana:
        print(
            f"[力学] δmax {ana.get('max_deflection_mm', 0):.2f} mm | σmax {ana.get('max_stress_mpa', 0):.2f} MPa"
            f" | 安全系数 {ana.get('safety_factor', 0):.2f}（目标 {ana.get('target_safety', 0):.1f}）"
        )
    opt = rep.get("optimize") or {}
    if opt:
        print(
            f"[优化] 质量 -{opt.get('mass_reduction_pct', 0):.1f}% | 挠度 {opt.get('deflection_change_pct', 0):+.1f}%"
            f"（{opt.get('backend')}）"
        )
    print(f"[产物] {bundle.dir}")
    for name, path in bundle.files.items():
        print(f"       - {name}: {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="structgen", description="一句话生成承重结构")
    sub = parser.add_subparsers(dest="cmd", required=True)

    run_p = sub.add_parser("run", help="一句话 → 结构（端到端）")
    run_p.add_argument("prompt", help="中文提示词")
    run_p.add_argument("--out", default=None, help="产物目录（默认 runs/）")
    run_p.add_argument("--no-optimize", action="store_true", help="跳过拓扑优化")
    run_p.add_argument("--backend", default=None, choices=["auto", "cadquery", "trimesh"])
    run_p.add_argument("--json", action="store_true", help="输出完整 JSON")

    serve_p = sub.add_parser("serve", help="启动后端 + 前端")
    serve_p.add_argument("--host", default="127.0.0.1")
    serve_p.add_argument("--port", type=int, default=8000)
    serve_p.add_argument("--reload", action="store_true")

    sub.add_parser("handcalc", help="标准算例手算对照")

    verify_p = sub.add_parser("verify", help="环境自检")
    verify_p.add_argument("--skip-cadquery", action="store_true")

    args = parser.parse_args(argv)

    if args.cmd == "run":
        from structgen import load_dotenv_if_present
        from structgen.llm.orchestrator import Interpreter
        from structgen.pipeline import run

        load_dotenv_if_present()
        interp = Interpreter.from_env()
        print(f"[解析模式] {'LLM ' + (interp.client.config.model if interp.client else '') if interp.mode == 'llm' else '规则兜底（未配置 LLM_API_KEY）'}")
        bundle = run(args.prompt, out_root=args.out, interpreter=interp, do_optimize=not args.no_optimize, backend=args.backend)
        if args.json:
            print(json.dumps(bundle.to_dict(), ensure_ascii=False, indent=2))
        else:
            _print_summary(bundle)
        return 0 if bundle.status == "ok" else 2

    if args.cmd == "serve":
        import uvicorn

        uvicorn.run("structgen.api.app:app", host=args.host, port=args.port, reload=args.reload)
        return 0

    if args.cmd == "handcalc":
        from structgen.analysis.handcalc import standard_case

        case = standard_case()
        for key, value in case.items():
            print(f"  {key}: {value}")
        return 0

    if args.cmd == "verify":

        from structgen import PROJECT_ROOT

        script = PROJECT_ROOT / "scripts" / "verify_env.py"
        sys.path.insert(0, str(PROJECT_ROOT / "src"))
        import runpy

        runpy.run_path(str(script), run_name="__main__")
        return 0
    return 1
