"""兜底界面：只有 Gradio、没有前端构建时用。

    pip install gradio
    python ui/gradio_app.py
"""

from __future__ import annotations

import json
from pathlib import Path

import gradio as gr

from structgen import load_dotenv_if_present
from structgen.llm.orchestrator import Interpreter
from structgen.pipeline import run


def generate(prompt: str, optimize: bool):
    load_dotenv_if_present()
    bundle = run(prompt, interpreter=Interpreter.from_env(), do_optimize=optimize)
    rep = bundle.report or {}
    ana = rep.get("analysis") or {}
    opt = rep.get("optimize") or {}

    if bundle.status != "ok":
        questions = (rep.get("parse") or {}).get("clarify_questions") or []
        return "\n".join(["需要补充信息："] + [f"- {q}" for q in questions]), None, None, json.dumps(bundle.to_dict(), ensure_ascii=False, indent=2)

    summary = [
        bundle.params_human,
        f"δmax {ana.get('max_deflection_mm', 0):.3f} mm / σmax {ana.get('max_stress_mpa', 0):.2f} MPa",
        f"安全系数 {ana.get('safety_factor', 0):.2f}（目标 {ana.get('target_safety', 0):.1f}）",
        f"减重 {opt.get('mass_reduction_pct', 0):.1f}% / 挠度 {opt.get('deflection_change_pct', 0):+.1f}%",
    ]
    model = bundle.files.get("stl")
    stress = bundle.files.get("stress")
    return "\n".join(summary), model, stress, json.dumps(bundle.to_dict(), ensure_ascii=False, indent=2)


with gr.Blocks(title="structgen") as demo:
    gr.Markdown("# 说一句，长出一个承重结构")
    with gr.Row():
        prompt = gr.Textbox(lines=2, label="提示词", value="做一张 1.2 米长、0.6 米深、承重 30 公斤的餐桌")
        optimize = gr.Checkbox(value=True, label="拓扑优化")
    btn = gr.Button("生成")
    with gr.Row():
        summary = gr.Textbox(label="结论", lines=6)
        model = gr.Model3D(label="模型")
    stress = gr.Image(label="挠度云图")
    raw = gr.Code(label="完整报告", language="json")
    btn.click(generate, [prompt, optimize], [summary, model, stress, raw])

if __name__ == "__main__":
    Path("runs").mkdir(exist_ok=True)
    demo.launch()
