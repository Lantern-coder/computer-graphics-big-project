"""评测：跑 20 条提示词，出成功率、澄清命中率、耗时分布、减重指标。

用法：
    python eval/run_eval.py --limit 5
    python eval/run_eval.py --optimize      # 含拓扑优化（较慢）
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import time
from pathlib import Path

from structgen import PROJECT_ROOT, load_dotenv_if_present
from structgen.llm.orchestrator import Interpreter
from structgen.metrics import success_rate
from structgen.pipeline import run

PROMPTS = Path(__file__).parent / "prompts_20.jsonl"
DEFAULT_OUT = Path(__file__).parent / "report"


def load_items(limit: int | None = None) -> list[dict]:
    items = [json.loads(line) for line in PROMPTS.read_text(encoding="utf-8").splitlines() if line.strip()]
    return items[:limit] if limit else items


def _rel(path: Path | str) -> str:
    """落盘时用仓库内相对路径，避免把本机绝对路径写进公开仓库。"""
    try:
        return Path(path).resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return Path(path).name


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--optimize", action="store_true", help="包含拓扑优化（慢）")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--runs", default=str(PROJECT_ROOT / "runs" / "eval"))
    args = parser.parse_args()

    load_dotenv_if_present()
    interp = Interpreter.from_env()
    print(f"[评测模式] {'LLM' if interp.mode == 'llm' else '规则兜底'}，条目 {len(load_items(args.limit))}")

    rows: list[dict] = []
    for item in load_items(args.limit):
        t0 = time.perf_counter()
        bundle = run(item["prompt"], out_root=args.runs, interpreter=interp, do_optimize=args.optimize)
        elapsed = time.perf_counter() - t0
        expect = item["expect"]
        if expect == "ok":
            matched = bundle.status == "ok"
        else:
            matched = bundle.status in {"clarify", "reject"}
        opt = (bundle.report or {}).get("optimize") or {}
        rows.append(
            {
                "id": item["id"],
                "category": item["category"],
                "family": item.get("family", ""),
                "expect": expect,
                "status": bundle.status,
                "matched": int(matched),
                "attempts": (bundle.report or {}).get("attempts", 0),
                "first_try": int(bool((bundle.report or {}).get("first_try_success"))),
                "elapsed_s": round(elapsed, 2),
                "total_ms": (bundle.timing or {}).get("total", 0),
                "mass_reduction_pct": round(opt.get("mass_reduction_pct", 0), 2),
                "deflection_change_pct": round(opt.get("deflection_change_pct", 0), 2),
                "run_dir": _rel(bundle.dir),
            }
        )
        print(f"  {item['id']} {bundle.status:<10} matched={matched} {elapsed:5.1f}s")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "rows.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    latencies = sorted(r["elapsed_s"] for r in rows)
    gen_rows = [r for r in rows if r["expect"] == "ok"] or rows
    families: dict[str, dict[str, int]] = {}
    for r in gen_rows:
        fam = r.get("family") or "other"
        stat = families.setdefault(fam, {"n": 0, "ok": 0})
        stat["n"] += 1
        stat["ok"] += int(r["status"] == "ok")
    summary = {
        "mode": interp.mode,
        "n": len(rows),
        "match_rate": sum(r["matched"] for r in rows) / len(rows),
        "generate_success_rate": sum(1 for r in gen_rows if r["status"] == "ok") / len(gen_rows),
        "first_try_rate": sum(r["first_try"] for r in gen_rows) / len(gen_rows),
        "within_3_rate": sum(1 for r in gen_rows if r["status"] == "ok" and r["attempts"] <= 3) / len(gen_rows),
        "families": families,
        "latency_p50_s": statistics.median(latencies),
        "latency_p95_s": latencies[min(len(latencies) - 1, int(0.95 * len(latencies)))]
        if len(latencies) > 1
        else latencies[0],
        "avg_mass_reduction_pct": statistics.mean([r["mass_reduction_pct"] for r in rows if r["mass_reduction_pct"] > 0])
        if any(r["mass_reduction_pct"] > 0 for r in rows)
        else 0,
        "min_mass_reduction_pct": min([r["mass_reduction_pct"] for r in rows if r["mass_reduction_pct"] > 0], default=0),
        "success": success_rate(
            [{"status": r["status"], "success_first_try": r["first_try"]} for r in gen_rows]
        ),
    }
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    family_line = "，".join(f"{k} {v['ok']}/{v['n']}" for k, v in families.items())

    md = [
        "# 评测摘要",
        "",
        f"- 模式：{summary['mode']}",
        f"- 条目：{summary['n']}",
        f"- 期望命中率：{summary['match_rate']:.1%}（正常出模型 / 模糊与矛盾必须澄清）",
        f"- 首次成功率：{summary['first_try_rate']:.1%}",
        f"- 三轮内成功率：{summary['within_3_rate']:.1%}",
        f"- 时延 p50 / p95：{summary['latency_p50_s']:.1f}s / {summary['latency_p95_s']:.1f}s",
        f"- 平均减重：{summary['avg_mass_reduction_pct']:.1f}%",
        f"- 分类覆盖：{family_line}",
        "",
        "| id | 类别 | 期望 | 实际 | 命中 | 首次 | 用时(s) |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        md.append(
            f"| {r['id']} | {r['category']} | {r['expect']} | {r['status']} | "
            f"{'✓' if r['matched'] else '✗'} | {'✓' if r['first_try'] else '✗'} | {r['elapsed_s']} |"
        )
    (out / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["match_rate"] >= 0.9 else 2


if __name__ == "__main__":
    raise SystemExit(main())
