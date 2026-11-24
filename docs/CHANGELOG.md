# CHANGELOG

按里程碑标签归档，每次合并到 `main` 追加一条。

## v0.1.0 — 骨架（2026-11-24，标签 `d1-env`）

### 新增

- 参数契约 `schema.py`：四类结构、范围常量、冲突检测、JSON Schema 导出、人话描述
- 几何层：四类模板（桌/椅/桥/架）、基元布局 IR、CadQuery 代码生成、沙箱执行、STL/STEP/GLB 导出、四项网格校验
- 语言层：OpenAI 协议客户端、容错 JSON 解析、单位归一、3 轮报错回灌、规则兜底（无 key 可跑）
- 力学层：板/梁/柱近似、挠度云图、标准算例手算对照（闭式解 vs 有限差分）
- 优化层：SIMP 2D（numpy 改写）、2.5D 挤出 + 厚度补偿、启发式镂空降级、约束式减腿
- 编排：端到端状态机、RunBundle 落盘、`trace.jsonl`
- 接口：FastAPI（/generate、/runs、/modify、/health）
- 前端：three.js 视口 + 对话 + 参数面板 + 云图切换
- 评测：20 条提示词（13 正常 / 5 模糊 / 2 矛盾）+ 成功率/时延统计
- 工程化：GitHub Actions（lint / 轻量测试 / 几何测试）、PR 模板、回退脚本、密钥扫描
