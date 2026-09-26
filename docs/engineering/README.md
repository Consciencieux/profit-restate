# 工程文档

面向**开发者**：本仓怎么实现方案书里的链路，以及改代码时要注意什么。

## 职责

- 模块边界：`sources` / `tools` / `agent` / `checker` / `restate` / `workpaper`
- 数据源：巨潮 PDF、分页文本、东财表格直读（非真 XBRL）与回退解析
- 核对器规则、「待人工」与 `blocked` 语义
- 测试与验收：金标准用例待补（公司列表为空，待重新选定后再写回归）
- 本地工程约定：uv、Python 3.12、`.env`、OpenAI 兼容 API

## 不放这里

- 赛题创新点、四象限业务叙事 → 方案书仓；使用者读法 → [`../product/`](../product/README.md)
- 提交 / PR 流程 → [`../../CONTRIBUTING.md`](../../CONTRIBUTING.md)
- Agent 一页纸硬禁止 → [`../../AGENTS.md`](../../AGENTS.md)（可在此展开，但根文件保持短）

## 与方案书架构的对齐（摘要）

1. 合计直读，不经模型（本仓文件：`sources/totals.py`；东财表格 + 年报正文，非标准 XBRL；来源字段 `eastmoney_tabular` 须在底稿标明）。
2. Agent 只编排附注层工具；页码来自工具。须配置接口密钥；无密钥 / 失败直接报错，不退回关键词或确定性抽取（该退路函数已删除）。
3. 核对是代码闸门；两套补助口径并列不凑平。
4. 还原公式照抄方案书 `main.tex`（`restate.py`）。
5. $C$ 来自研发投入表 / 附注，不是合计直读字段。

## 索引

| 文档 | 状态 | 说明 |
| --- | --- | --- |
| （本文） | 现用 | 工程文档入口与边界摘要 |
| `architecture.md` | 待补 | 本仓模块图与数据流 |
| `data-sources.md` | 待补 | PDF / 东财表格直读 / 真 XBRL 缺口 |
| `testing.md` | 待补 | 金标准与回归策略 |

安装与命令见根 [README](../../README.md) 与 [CONTRIBUTING](../../CONTRIBUTING.md)。
