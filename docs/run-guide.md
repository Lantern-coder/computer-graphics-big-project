# 组员运行说明

> 适用版本：`main`（v0.3.3，含 PR #25 品牌更名与 PR #26 验收材料收口）  
> 已验证环境：Windows 11 + conda `computer-graphics-big-project`（Python 3.11.18）+ Node.js 22.23.2 + npm 10.9.8  
> 干净的 GitHub 克隆已按本说明跑通：`verify_env 22/22` → `npm ci && npm run build` → `python -m structgen serve` → 首页加载最新构建。

---

## 1. 先选一种方式

### 方式 A：用我发的交接压缩包（推荐给组员）

压缩包已带：

- 完整源码
- 已构建的 `web/dist`（不需要再装 Node）
- 两条示例 run：置物架（含 3D 密度体，可直接看 X-Ray）与 1.2 米原木餐桌（含 2.5D 面板对比）
- `docs/demo.mp4`（2:46 字幕版）、`docs/report.md` 等交付材料

解压后只需要 Python 环境：

```powershell
conda env create -f environment.yml
conda activate computer-graphics-big-project
python scripts\verify_env.py
python -m structgen serve
```

浏览器打开 `http://127.0.0.1:8000`。

### 方式 B：从 GitHub 源码跑（需要 Node.js）

```bash
git clone git@github.com:Lantern-coder/computer-graphics-big-project.git
cd computer-graphics-big-project

conda env create -f environment.yml
conda activate computer-graphics-big-project
python scripts/verify_env.py          # 应为 22/22 通过

cd web
npm ci
npm run build
cd ..

python -m structgen serve
```

> 默认 `main` 就是最新版本，无需切换分支；`release/*` 是历史上给组员的快照分支。

Windows 也可以直接用现成脚本：

```powershell
.\scripts\dev.ps1 -BuildFront
```

它会构建前端并启动 8000 端口的单进程后端；浏览器仍手动打开 `http://127.0.0.1:8000`。

---

## 2. 前置依赖

| 依赖 | 要求 | 检查命令 |
| --- | --- | --- |
| Git | 任意近期版本 | `git --version` |
| Miniconda / Anaconda | 能创建 Python 3.11 环境 | `conda --version` |
| Python | 3.11（cadquery 需要） | `python --version` |
| Node.js | 18+，仅方式 B 需要 | `node --version` |
| npm | 随 Node 安装 | `npm --version` |

没有 Node 也能用方式 A：因为 `web/dist` 已经构建好。

### LLM 配置（可选）

不配也能跑：系统会自动回退到规则解析。想用真实 LLM：

```powershell
copy .env.example .env
# 编辑 .env：LLM_BASE_URL / LLM_API_KEY / LLM_MODEL
```

`.env` 已被 `.gitignore` 忽略，**不要把真实 key 发到群里或提交到仓库**。

---

## 3. 启动后怎么操作

### 3.1 生成第一件结构

打开首页后，在左侧输入框输入：

```text
做一个 0.8 米宽、0.3 米深、1.5 米高、4 层、承重 60 公斤的置物架
```

等待 10–18 秒，底部出现质量、挠度、减重、耗时，右侧出现参数和 CadQuery 代码。

### 3.2 看 2.5D 优化

- 点模型条上的“2.5D 面板”，看 SIMP 优化后的面板。
- 点“应力云图”，看真实 2D 相对 Mises 应力场；图例会写“P99 截断”。
- 点“优化过程”，拖动迭代滑块，看 7 帧密度回放。
- 工具条可切换“剖切 / 工程图 / 材质 / 线框”。

### 3.3 看 3D 概念与 X-Ray

在同一个 run 的结果页：

1. 点模型条上的“3D 概念”。
2. 首次会启动粗体素 3D SIMP：置物架约 23 秒，餐桌约 73 秒，不要连续重复点。
3. 完成后点“体渲染”，进入 3D 密度体。
4. 右侧面板可切换“密度 / 热力 / 琥珀”，开关“梯度光照”，开关“X-Ray”。

如果压缩包里带了示例 run，也可以直接打开：

```text
http://127.0.0.1:8000/?run=20261130-150104-%E5%81%9A%E4%B8%80%E4%B8%AA-0-8-%E7%B1%B3%E5%AE%BD-0-3-%E7%B1%B3&view=opt3d&tab=volume
```

> 上面的 URL 是编码后的示例；如果打不开，直接从首页打开示例 run 再点“3D 概念”。

演示顺序建议：先看纯密度体，再开 X-Ray，再切热力/琥珀，最后拖阈值。这样老师能看懂“同一份密度场的四种读法”。

---

## 4. 常见问题

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 首页 404 / 空白 | `web/dist` 不存在 | `cd web && npm ci && npm run build`，然后重启后端；浏览器 `Ctrl+F5` |
| `npm: command not found` | 没装 Node.js | 装 Node 18+；或改用方式 A 的压缩包 |
| `conda` 找不到 | 没装 Miniconda / 没初始化 shell | 安装 Miniconda，重开终端 |
| `cadquery` 导入失败 | 用错 Python 或环境没装全 | `conda activate computer-graphics-big-project`，重跑 `python scripts/verify_env.py` |
| 8000 端口被占用 | 已有服务在跑 | `python -m structgen serve --port 8010`，打开 `http://127.0.0.1:8010` |
| 生成很慢 | cadquery/OCCT 首次加载 | 第一次 20–50 秒正常；演示前先生成一条预热 |
| 生成失败 / 一直重试 | LLM 配置或几何校验失败 | 看 `runs/<run>/trace.jsonl`；不配 LLM 时会走规则解析 |
| 3D 概念没有结果 | 还没点按钮，或 run 是旧数据 | 点“3D 概念”等待完成；旧 run 可用 `force` 重算 |
| 新克隆看不到历史 run | `runs/*` 不入库 | 自己生成一条；或用交接压缩包里的示例 run |
| X-Ray 面板看不到 | 当前不是体渲染视图 | 先点“体渲染”，或 URL 加 `view=opt3d&tab=volume` |

---

## 5. 交付前验收清单

- [ ] `python scripts/verify_env.py` 输出 **22/22 通过**
- [ ] `web/dist` 存在；首页不是 404
- [ ] 输入示例提示词，10–18 秒内出模型和底栏指标
- [ ] 2.5D 面板、应力云图、优化过程至少各打开一次
- [ ] 点“3D 概念”能完成；体渲染能打开；X-Ray 能开关
- [ ] 浏览器控制台无 `pageerror` / 红色 error（ANGLE 的 `X3595` 是 warning，可忽略）

---

## 6. 交接包里有什么

- `src/`：后端、几何、力学、SIMP、API
- `web/`：Three.js 前端源码和已构建的 `dist/`
- `docs/`：报告、演示视频、字幕、打印指南
- `runs/20261130-150104-...`：置物架示例 run，含 3D 密度体，方便直接演示 X-Ray
- `runs/20261210-203732-...`：1.2 米原木餐桌示例 run，含 2.5D 面板对比，对应演示视频里的那张桌子
- `.env.example`：LLM 配置模板（不含真实 key）

如果只需要代码仓库，不需要压缩包，按上面的“方式 B”走即可。
