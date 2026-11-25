# 评测摘要

- 模式：llm
- 条目：22
- 期望命中率：100.0%（正常出模型 / 模糊与矛盾必须澄清）
- 首次成功率：100.0%
- 三轮内成功率：100.0%
- 时延 p50 / p95：13.9s / 17.1s
- 平均减重：37.0%（最低 37.0%）
- 分类覆盖：table 6/6，chair 3/3，bridge 3/3，shelf 3/3

| id | 类别 | 期望 | 实际 | 命中 | 首次 | 用时(s) |
| --- | --- | --- | --- | --- | --- | --- |
| T01 | normal | ok | ok | ✓ | ✓ | 19.21 |
| T02 | normal | ok | ok | ✓ | ✓ | 14.77 |
| T03 | normal | ok | ok | ✓ | ✓ | 17.09 |
| T04 | normal | ok | ok | ✓ | ✓ | 13.76 |
| T05 | normal | ok | ok | ✓ | ✓ | 15.45 |
| T06 | normal | ok | ok | ✓ | ✓ | 14.71 |
| T07 | normal | ok | ok | ✓ | ✓ | 14.21 |
| T08 | normal | ok | ok | ✓ | ✓ | 13.99 |
| T09 | normal | ok | ok | ✓ | ✓ | 14.29 |
| T10 | normal | ok | ok | ✓ | ✓ | 14.38 |
| T11 | normal | ok | ok | ✓ | ✓ | 13.79 |
| T12 | normal | ok | ok | ✓ | ✓ | 13.39 |
| T13 | normal | ok | ok | ✓ | ✓ | 14.76 |
| T14 | normal | ok | ok | ✓ | ✓ | 16.33 |
| T15 | normal | ok | ok | ✓ | ✓ | 13.3 |
| V01 | vague | clarify | clarify | ✓ | ✗ | 1.74 |
| V02 | vague | clarify | clarify | ✓ | ✗ | 1.78 |
| V03 | vague | clarify | clarify | ✓ | ✗ | 2.02 |
| V04 | vague | clarify | clarify | ✓ | ✗ | 2.41 |
| V05 | vague | clarify | clarify | ✓ | ✗ | 1.19 |
| C01 | contradictory | clarify | clarify | ✓ | ✗ | 2.97 |
| C02 | contradictory | clarify | clarify | ✓ | ✗ | 3.57 |
