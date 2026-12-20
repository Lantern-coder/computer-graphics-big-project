# 承语 StructGen · 说一句，长出一个承重结构

> 计算机图形学（2026 秋）期末大项目
> 方向：LLM 对话式参数化 CAD（主题 1）× 个性化结构设计 / 拓扑优化（主题 2）

[![CI](https://github.com/Lantern-coder/computer-graphics-big-project/actions/workflows/ci.yml/badge.svg)](https://github.com/Lantern-coder/computer-graphics-big-project/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**别人生成的是模型，我们生成的是结构。**

一句话（中文）→ 结构化参数 → 模板化 CadQuery 代码 → 沙箱执行出 STL → 网格校验（8 项，失败自动回灌重试）→ 梁-板力学近似 + 2D 面板相对 Mises 应力场（P99 截断）→ SIMP 2.5D 拓扑优化 → marching squares 等值线重建 → 最小特征开运算 + 独立 2D 二次校核 → 浏览器里看模型、看应力场、看参数，切换材质/剖切自动扫描/技术图纸/悬停探针/环境光预设/导出 STL。生成时跑秒级 2.5D；另提供按需的 **3D 概念优化**（粗体素，桌/椅/桥保留面板，桌腿/椅腿/桥墩按真实位置取列并补齐到地面与面板下缘；置物架保留各层层板、四角连续支撑；四类都输出单件连通、落地的概念件，仅用于探索，不可制造，不进入默认生成流程）。边界按结构类型生成：桌/椅/置物架四角固支，桥按桥墩位置布支承线；前端可改边界/载荷并只重跑优化。

---

## 10 分钟装好

```bash
git clone git@github.com:Lantern-coder/computer-graphics-big-project.git
cd computer-graphics-big-project
```

```bash
# 1) 环境（Python 3.11，cadquery 需要；3.13 的轮子未验证）
conda env create -f environment.yml
conda activate computer-graphics-big-project

# 或者手动：
# conda create -n computer-graphics-big-project python=3.11 -c conda-forge
# conda activate computer-graphics-big-project
# pip install -r requirements.txt
# pip install -e . --no-deps

# 2) 自检（全 PASS 才算装好）
python scripts/verify_env.py

# 3) 配置 LLM（可选；不配就自动走规则解析，流程照样跑完）
copy .env.example .env      # Windows
# cp .env.example .env      # macOS / Linux
# 编辑 .env：LLM_BASE_URL / LLM_API_KEY / LLM_MODEL
```

`.env` 已被 `.gitignore` 忽略，不会进仓库。任何 OpenAI 协议的服务都能接（DeepSeek、通义、Moonshot、本地 vLLM）。

### 跑一条

```bash
python -m structgen run "做一张 1.2 米长、0.6 米深、承重 30 公斤、四条腿、极简风原木餐桌"
```

产物在 `runs/<时间>-<提示词>/`：`model.stl` `model.step` `model.glb` `model_code.py` `params.json` `report.json` `trace.jsonl` `stress.png` `views.png` `optimize/density.png` `optimize/density_hist.bin/.json/.npz`（迭代过程帧 + 边界快照）`optimize/stress_field.bin/.json/.png`（2D 面板相对 Mises 场）`optimize/optimized_assembly.stl`（完整装配）`optimize/optimized_panel.stl`（SIMP 面板诊断件）。

### 开界面

`web/dist` 不入库，新克隆必须先构建一次前端；需要 Node.js 18+ / npm。

```bash
cd web
npm install
npm run build
cd ..

python -m structgen serve          # 单进程：API + 已构建的前端，都在 8000
# 浏览器打开 http://127.0.0.1:8000
```

Windows 也可以用 `.\scripts\dev.ps1 -BuildFront`，它会构建前端并启动单进程后端。改前端才需要热更新：`cd web && npm run dev`（5173 代理到 8000）。

组员/助教从零运行、常见问题与验收清单：见 `docs/run-guide.md`。

![承语三栏工作台：左对话、中 3D 视口（3D 概念密度体 + X-Ray）、右参数与代码、底部指标](docs/assets/ui-chengyu.jpg)

**第一次生成会慢（20–50 秒）**，那是 cadquery/OCCT 首次加载；之后每次 10–18 秒。演示前先随便生成一条预热。

---

## 演示视频（2:46，字幕 + 男声旁白）

[docs/demo.mp4](docs/demo.mp4) · 一镜到底录屏，覆盖：一句话生成 → 参数与代码 → 8 项校验 → 挠度/材料分布 → 2.5D 与完整装配对比 → 优化过程回放 → 3D 概念密度体与 X-Ray 三套色带 → 工程图 → 矛盾澄清 → 约束式微调（含微调溯源）。画面自带中文字幕，另配男声旁白（-16 LUFS 归一）；字幕文件在 [docs/demo.srt](docs/demo.srt)，可自行改词重配。

## 示例提示词

| 类型 | 提示词 |
| --- | --- |
| 桌 | 做一张 1.2 米长、0.6 米深、承重 30 公斤、四条腿、极简风原木餐桌 |
| 桌（六腿） | 做一张 1.8 米长、0.8 米深、六条腿、承重 60 公斤的餐桌 |
| 椅 | 做一把 0.45 米座高、座面 0.42 米见方、带 0.5 米靠背、承重 100 公斤的餐椅 |
| 桥 | 架一座 1.5 米跨度、0.3 米宽、承重 100 公斤的桥 |
| 架 | 做一个 0.8 米宽、0.3 米深、1.5 米高、4 层、承重 60 公斤的置物架 |
| 架（柜子，答辩主线） | 做一个 1.8 米高、0.8 米宽、0.3 米深、五层的原木柜子，板厚 24 毫米，每层承重 30 公斤 |
| 矛盾（应澄清） | 做一张 1.2 米长、三条腿但要极稳的餐桌 |
| 模糊（应提问） | 帮我做个能承重的东西 |

## 图形学核心代码地图

[docs/图形学核心代码.md](docs/图形学核心代码.md) · 8 段核心代码（参数化几何 / 网格校验 / SIMP 拓扑优化 / 等值线重建 / 形态学开运算 / 应力场着色 / 剖面补面 / 体渲染），每段配一张"有这步 / 没这步"的前后对比图，代码块带 VS Code 跳转链接。

[docs/图形学核心代码地图.html](docs/图形学核心代码地图.html) · 同一份内容的单文件网页版，浏览器直接打开，左侧导航、代码可复制。

---

## 目录

```
src/structgen/   schema(参数契约) llm(解析/修复) geometry(模板/代码/校验) sandbox(受限执行)
                 analysis(梁-板/云图) optimize(SIMP) render api pipeline cli
web/             Vite + three.js：承语三栏工作台（对话 / 3D 视口 / 参数+代码）
tests/           schema / parser / analysis / sandbox / pipeline / geometry / API
eval/            22 条提示词 + 成功率/时延统计
scripts/         verify_env / dev / rollback / secret_check
docs/            选题需求、架构、方法（误差声明）、演示脚本/视频、项目报告、打印指南、排期、ADR、CHANGELOG
configs/         默认配置、材料库、提示词版本
```

---

## 现在达到哪一步

| 验收项 | 状态 | 证据 |
| --- | --- | --- |
| 一句话 → 参数 → 模型 | ✅ | `python -m structgen run …` |
| 八项校验（水密/包围盒/单壳体/壁厚/自相交…） | ✅ | `report.json → check.checks` |
| 报错回灌重试（≤3 轮） | ✅ 真实 LLM 已接，22 条评测一次成功率 100% | `trace.jsonl`、`report.retry` |
| 力学近似 + 云图 | ✅ | `stress.png`，`docs/method.md` 误差声明 |
| 手算对照 ≤15% | ✅（实测 0.00%） | `python -m structgen handcalc` |
| SIMP 2.5D 优化 + 完整装配 | ✅ 等值线重建（marching squares）；完整装配 13.01→8.86 kg（−31.9%）、面板本身 −37.0%、挠度 +6.0% | `optimize/optimized_assembly.stl`、`optimize/optimized_panel.stl` |
| 3D 概念优化（按需） | ✅ 粗体素 3D SIMP；桌/椅/桥保留面板，桌腿/椅腿/桥墩按真实位置取列并补齐到地面与面板下缘；置物架保留各层层板、四角连续支撑；四类都输出单件连通、落地的概念件；质量变化可能正或负，**只作概念分布，不作减重结论** | `optimize3d/optimized_3d.stl`、`density_3d.bin/.json`、`density_3d.png` |
| 结构相关边界 + 可配置载荷 | ✅ 桌/椅/架四角、桥桥墩支承线；中心/均布/偏置载荷；前端「应用并重算」 | `report.optimize.boundary_conditions`、`/api/runs/{id}/reoptimize` |
| 优化过程回放 + 边界/载荷叠加 | ✅ 7 帧密度快照、滑块/播放、设计域线框 + 支承线/角点 + 载荷箭头 | `optimize/density_hist.bin/.json`、工具条「优化过程」 |
| 重建二次校核 + 最小特征 | ✅ 等值线二值面板独立 2D 校核（默认 15% 容差）；6 mm 开运算 + 可打印性指标 | `report.optimize.reanalysis_*`、`mesh_min_feature_*` |
| 22 条评测（LLM 模式 v4-flash，含优化） | ✅ match 100%、一次/三轮内 100%、平均面板减重 37.0%、p50 13.9s | `eval/report/summary.md` |
| 界面同屏 | ✅ 承语三栏：对话 / 3D 视口 / 参数+代码 / 底部指标；模型库、原模型无应力场提示、原模型 ↔ 2.5D 面板 ↔ 3D 概念切换 | `web/` |
| P1 约束式微调（保持载荷） | ✅ 腿 40→30 mm，`report.modify` 可溯源 | `/api/modify`、界面「微调」 |
| P1 参数卡直接编辑 | ✅ 数值/下拉项直接改，提交后另存新 run；`report.param_edit` 记录逐字段前后值 | `/api/runs/{id}/params`、右栏「编辑参数」 |
| P1 材质与光照 | ✅ 原木 / 金属 / 树脂 + 阴影 | 工具条「外观」 |
| P1 一键导出 STL | ✅ 当前视图（原模型或优化件） | 工具条「导出 STL」 |
| 演示视频（3–5 分钟一镜到底） | ✅ 2:46 字幕 + 男声旁白 | `docs/demo.mp4` |
| 加分：3D 打印样件 | ⬜ 未打印；1:5 打印件已备好 | `docs/print-guide.md` |
| 单测 | ✅ **94 条全绿**（含等值线带孔网格、边界/载荷、应力场、二次校核、最小特征、密度历史导出、4 条 cadquery 几何、2 条完整装配） | `pytest` |

**重要声明**：力学模型是工程近似，用于方案比较，不作为设计定案。详见 `docs/method.md`。

### v0.3.0 图形学增强

- **真实应力场**：`element_stress_field()` 用 Q4 单元中心 B 矩阵从位移场求 `εx/εy/γxy`，按 `D(ρ)=ρ³D0` 算 `σx/σy/τxy` 与 von Mises；后端导出 `stress_field.bin/json/png`，前端用 `DataTexture` 贴到 2.5D 面板，图例显示相对值而非伪 MPa。
- **显示口径**：2D 单位载荷、单位厚度平面应力模型，P99 截断（`clip_percentile: 99`）避免四角奇异把内部场压黑；`peak_relative` 单独保留，`unit=relative_von_mises`。**不是整椅 3D FEM，也不是 MPa 绝对应力。**
- **PBR / IBL**：`RoomEnvironment` + `PMREMGenerator` 生成环境贴图，ACES Filmic tone mapping，优化件用低饱和蓝灰 tint，避免 IBL 下过曝。
- **程序化木纹**：物体坐标上的 fbm 噪声 + 域扭曲年轮，在 `color_fragment` 调 diffuse、`roughnessmap_fragment` 调粗糙度；STL 先 `computeVertexNormals` 再用 `toCreasedNormals(34°)` 平滑折痕。
- **剖切**：高件沿水平面切（默认在顶面下 5 mm，如桌面），扁平 2.5D 面板沿长度方向竖切；滑杆调位置，只影响显示，不改变导出网格；切口用三角面与剖切面交线实时生成实体封口截面。
- **剖切自动扫描**：剖切面板新增“自动扫描”，`requestAnimationFrame` 让剖切面在有效区间内往复移动（2.5D 面板收窄到 55%–94%，避免整块消失），手动拖滑杆/关闭剖切/切视图/加载新模型时自动停止。
- **工程图 / 技术图纸**：工具条“工程图”切换深蓝网格底 + 浅色实体 + `EdgesGeometry` 青色特征边线；新增正交相机切换、`L/D/H` 尺寸线与 CSS2D 标注、比例尺、标题栏（图名/图号/比例/日期）、隐藏虚线层和顶面中心线；剖切裁剪同样作用于实体、边线与标注。
- **悬停应力探针**：在 2.5D 面板应力视图里用 `Raycaster` 把指针命中点转到局部坐标，按 `domain_mm` 与 `shape=[ny,nx]` 采样 `stress_field.bin` 的 uint8 相对 Mises，指针旁浮层显示百分比；只在真实应力场可用时出现。
- **SSAO / 接触阴影**：独立白色底 SSAO 画布（深度采样，8 方向 × 3 半径），用 `multiply` 叠回主画布，白底不改变透明背景；另加 `CanvasTexture` 径向渐变接触阴影平面，随模型 bbox 自动定位缩放，工程图模式自动隐藏。
- **环境光预设**：`LIGHT_PRESETS` 提供“工作室 / 阴天 / 暖光”三套参数（环境强度、三向灯、曝光、雾色、阴影透明度与舞台背景），侧边工具面板一键切换；工程图模式下也可用。
- **预览背景环境**：环境光面板新增“无 / 室内 / 户外 / 展厅”四套程序化舞台，按模型包围盒生成房间木地板、窗、矮柜与挂画，户外草坪、绿篱、树木与石板，展厅抬升展台与展墙；只影响预览，不参与 STL 导出、剖切和工程图模式。

- **已有模型一键补跑优化**：对没有优化结果的已生成 run，工具条显示“运行拓扑优化”，直接调用 `/api/runs/{id}/reoptimize`，不重新解析提示词或重新生成几何；完成后自动载入新的 2.5D 面板。
- **3D 概念优化（按需）**：工具条“3D 概念”对当前 run 启动粗体素 3D SIMP；桌/椅/桥保留桌面/座面/桥面，桌腿/椅腿/桥墩按真实位置取列、补齐到地面和面板下缘；置物架保留各层层板，只优化四角连续支撑。四类都输出单件连通、落地的概念件；完成后可切“3D 概念”、看 3D 密度体、导出 `optimized_3d.stl`。体渲染支持密度青蓝/热力橙红/木色琥珀三组传递函数、中心差分梯度光照、提前终止，以及“X-Ray”半透明木壳同屏模式；X-Ray 只改显示，不改 STL、质量口径或水密性。质量变化按真实正负显示，质量下降也标注“非减重结论”；结果不可制造，不参与 2.5D 减重口径。
- **范围限制**：真实应力场只覆盖 2.5D 优化面板；原模型/旧 run 不显示应力云图，点「应力云图」会提示先补跑优化并切到 2.5D 面板；3D 概念件没有连续应力云图，体素表面未平滑，不能当制造件。未做 3D 整件连续应力云图或几何倒角。
- **理论总览图**：四类 3D SIMP 的原始构型、密度场、补齐后的概念件与真实质量/网格见 `docs/assets/four_types_3d_theory.png`。

---

## 降级链

| 环节 | 首选 | 兜底 |
| --- | --- | --- |
| 参数化建模 | cadquery（OCC 并集，水密） | trimesh + manifold3d 拼装 |
| LLM | 任意 OpenAI 协议服务 | 规则解析（无 key 可完整跑） |
| 力学 | 板 + 梁 + 屈曲解析 | 体素近似 → 仅云图 |
| 优化 | SIMP 2D + 2.5D 挤出（生成时） | 启发式镂空（减重 ≥15%） |

---

## 协作与版本管理

- `main` 不直推：改动走 PR，CI 三项（lint / 单测 / 几何）先绿
- 分支：`feat/a-geometry` / `feat/b-agent` / `feat/c-analysis` / `feat/ui` / `fix/*` / `docs/*`
- 提交：Conventional Commits，PR squash 合并
- 里程碑标签：`d1-env` `d3-e2e` `d5-eval` `v0.9-p0` `v1.0-demo`

日常几条命令（都走 `gh`，无需开网页）：

```bash
gh repo view --web                    # 看仓库
gh pr list --state all                # 查 PR
gh pr view 3 --comments               # 看某条 PR 的讨论
gh pr checks 3                        # 看 CI 结果
gh run list --limit 5                 # 查最近流水线

git switch -c fix/xxx                 # 开分支改东西
gh pr create --fill --base main       # 开 PR
gh pr merge 3 --squash --delete-branch
```

回退到指定改动（四种语义，默认不重写 main 历史）：

```bash
.\scripts\rollback.ps1 -List                        # 查改到哪一版了
.\scripts\rollback.ps1 -To d5-eval -Mode view        # 只读看旧版本
.\scripts\rollback.ps1 -To <sha> -Mode revert        # 反向提交 → 开 PR（默认）
.\scripts\rollback.ps1 -To <sha> -File src/structgen/schema.py   # 单文件恢复
gh pr revert 3 --squash                              # 直接给某条已合 PR 开回退 PR
```

推送前：`.\scripts\secret_check.ps1`。

---

## 不做的事

不训练/微调模型；不做自由曲面雕刻；不做工业级有限元（无接触、无非线性、无网格划分）；不做多物体场景布局与家具搭配。理由见选题需求说明第九节。
