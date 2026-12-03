# 架构说明

## 一句话

`一句话 → 参数（LLM/规则） → 模板布局 → CadQuery 代码 → 沙箱执行 → 网格校验 →（失败回灌重试）→ 力学近似 → 2.5D 拓扑优化（等值线重建 + 过程快照） → RunBundle → 界面/报告；可选按需 3D 概念优化（粗体素，不进入默认生成流程）`

## 模块边界

| 目录 | 职责 | 不做什么 |
| --- | --- | --- |
| `schema.py` | 参数契约、范围常量、冲突检测、JSON Schema | 不碰几何、不调用 LLM |
| `llm/` | 解析、澄清判定、报错回灌、规则兜底 | 不生成建模代码 |
| `geometry/` | 四类模板、布局 IR、代码生成、导出、校验 | 不做受力计算 |
| `sandbox/` | 子进程执行模板代码（超时 + 环境白名单） | 不信任任何外部输入 |
| `analysis/` | 板/梁/柱近似、云图、手算对照 | 不做三维有限元 |
| `optimize/` | `boundary.py` 解析结构支承/载荷；SIMP 2.5D、marching squares 等值线重建、最小特征开运算、独立 2D 重建校核、密度过程快照、启发式镂空、约束式修改；`simp3d.py` 按需粗体素 3D SIMP，桌/椅/桥按腿位/墩位取支撑列并补齐到地面与面板下缘，置物架保留层板并只优化四角连续支撑，四类都输出单件连通、落地概念件；体素表面 STL 不可制造，不进入默认生成链路 | 不负责渲染 |
| `render/` | GLB 预览、离线三视角出图 | 不做交互 |
| `pipeline.py` | 端到端状态机、RunBundle 落盘 | 不写业务规则 |
| `api/` | HTTP 接口 | 不做前端布局 |
| `web/` | three.js 界面：对话 / 3D 视口 / 参数面板 / 2.5D 优化件切换 / 按需 3D 概念与密度体 / X-Ray 体视化 | 不做计算 |

## 关键设计决策

1. **schema 唯一真源**。参数范围、默认值、冲突规则都在这一个文件；Pydantic 校验、LLM 的 JSON Schema、前端字段、评测断言全部由它派生。改一处，五处同步。
2. **LLM 只填参数，不写代码**。模板库产出「基元列表」，再渲染成可读的 CadQuery 代码并执行。原因：可控、可校验、可复现（报告问题 1 的答案）。副作用是沙箱只需防模板 bug，不必防任意代码。
3. **每次运行一个 RunBundle**。`params.json / model.stl / model.step / model.glb / model_code.py / check.json（在 report 内）/ report.json / trace.jsonl / stress.png / optimize/density.png / optimize/density_hist.bin+.json+.npz / optimize/optimized_panel.stl / optimize/optimized_assembly.stl`。UI、评测、报告截图都读同一份产物。2.5D 报告额外带 `boundary_conditions`、`verification`、`reanalysis_*`、`mesh_min_feature_*`、`mesh_printability_pass`，前端过程面板直接读这些字段。按需 3D 概念优化额外写 `optimize3d/optimized_3d.stl`、`optimized_3d_support.stl`、`optimized_3d_panels.stl`、`density_3d.bin/.json/.npy` 与 `density_3d.png`，不进入默认评测口径。
4. **降级写在接口层**。几何：cadquery → trimesh；优化：SIMP → 启发式；分析：梁-板 → 体素 → 仅云图。配置切换，不改上层。
5. **分析与渲染解耦**。`analysis` 只吃 `(网格, 材料, 载荷, 支承)`，不 import cadquery；`web` 只吃 STL/PNG。

## 运行状态机

```
parse ──clarify/reject──► 直接返回问题（不建模）
  │ ok
  ▼
build(attempt 1) → check ──ok──► analyze → optimize(SIMP 2.5D + 等值线 + 最小特征 + 2D 校核) → bundle
                                              └─(可选，后台) optimize3d(粗体素 3D SIMP) → optimize3d/*
  │ fail
  ▼
repair(LLM 带错误回灌) → build(attempt 2) → check … 最多 3 轮
```

`trace.jsonl` 记录每一步的时间戳、状态、细节，是「可信度」的证据链。

## 与三人分工的对应

- A（几何与执行）：`geometry/`、`sandbox/`
- B（语言与闭环）：`schema.py`、`llm/`、`eval/`
- C（力学与呈现）：`analysis/`、`optimize/`、`render/`、`web/`
