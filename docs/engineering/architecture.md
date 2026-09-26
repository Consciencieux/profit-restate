# 预期架构

本文描述本仓库**按产品设计应建成的软件结构**：模块怎么分、数据怎么流、哪些规则必须由代码保证。产品主张与写作用图见方案书仓库 `gonghang-cup` 的 `docs/design.md`。尚未完成的事项见 [roadmap.md](roadmap.md)。硬禁止见根目录 [AGENTS.md](../../AGENTS.md)。

## 运行入口

真正调用 `pipeline.run` 的本地入口有两个：命令行与网页。启动脚本只负责拉起网页，不直接进编排。

| 入口 | 说明 |
| --- | --- |
| 命令行 | `profit-restate`（`cli.py`）；亦可 `python -m profit_restate` |
| 本地网页 | `profit-restate-web`（`profit_restate/web/`） |
| 启动脚本 | `start-web.sh` / `start-web.bat`：安装依赖并启动上述网页，不单独走流水线 |

安装、密钥与具体命令见根目录 [README.md](../../README.md)；贡献流程见 [CONTRIBUTING.md](../../CONTRIBUTING.md)。

## 目标形态

一条处理过程，两个本地入口（命令行 `cli.py`、网页 `web/`），共享同一套编排：

1. 取得年报并按页取出文字；写入巨潮证券简称（无则用证券代码）
2. 程序读取合计（不经大模型改写）：利润与营业收入优先东财利润表接口，取不到再解析年报；费用化研发始终从年报正文读取
3. 智能体只处理附注：调用工具定位章节、抽取明细、带回页码；`submit` 金额与页码须与本次工具返回对账
4. 程序核对：加总、来源、页码、摊销采信；失败则不得写成「已核对通过」
5. 按固定规则做两项调整（补助扣除、资本化改回费用及摊销）；摊销未采信则还原不加回
6. 写出一页结果说明（Markdown + JSON；章节顺序见下表「导出」）；表下综合判断与文末盈利质量审查可选用模型，数字须与给定值一致

附注抽取须配置有效接口密钥；无密钥或认证失败时提示配置，**不得**改走关键词固定取数。

## 模块与代码位置

```mermaid
flowchart TB
  CLI["cli / web 入口"] --> PIPE["pipeline 编排"]
  PIPE --> FETCH["sources/fetch 下载年报"]
  PIPE --> PDF["sources/pdf 按页取字"]
  PIPE --> TOT["sources/totals 合计直读"]
  PIPE --> AG["agent/loop 附注智能体"]
  AG --> LOC["tools/locate"]
  AG --> TAB["tools/table"]
  PIPE --> CHK["checker 程序核对 / 摊销采信"]
  PIPE --> RST["restate 固定计算"]
  PIPE --> SYN["agent/synthesis 综合判断"]
  PIPE --> WP["workpaper 结果说明"]
```

| 模块 | 代码 | 预期职责 |
| --- | --- | --- |
| 入口 | `cli.py`、`web/` | 调用同一编排；网页：`results.py` 结果文件、`summary.py` 摘要、`app.py` Gradio |
| 编排 | `pipeline.py` | 按证券代码与年份串起各步；附注只走智能体；串联核对、还原与综合判断 |
| 数据源 | `sources/fetch.py`、`pdf.py`、`totals.py` | 巨潮年报与证券简称、分页文字、合计读取；利润与营业收入优先东财利润表接口（非标准 XBRL），取不到再解析年报；费用化研发始终从年报正文读取；来源须写入结果说明 |
| 智能体 | `agent/loop.py` | 选用工具提交附注字段；页码只允许来自工具返回值；`submit` 与工具返回对账；不得改已读入的合计 |
| 工具 | `tools/locate.py`、`table.py` | 找页、就近取金额、回显原文；计入损益补助合计优先「计入当期损益」表两行加总，避开负债转入表 |
| 核对 | `checker.py` | 缺数、明细与合计、两套补助是否一致、页码、摊销采信等；待核验区分「年报口径」与「抽取未完成」；无项目级补助清单不进待核验；失败则停止「可通过」结论 |
| 调整 | `restate.py` | 仅两项固定计算；规则不写在提示词里临时改 |
| 综合判断 | `agent/synthesis.py` | 表下综合判断与文末盈利质量审查；模型输出数字须与给定值一致，否则回退模板段落 |
| 导出 | `workpaper.py` | 一页结果说明（文件标题仍可为「审查底稿」）；`out/<代码>_<年份>_workpaper.{md,json}`；章节顺序：调整前 → 调整项（主表三项，备查表下）→ 项目级补助 → 调整后（表下综合判断）→ 待人工核验 → 资本化依据 → 问询 → 出处 → 盈利质量审查 |

## 必须由代码保证的约定

实现侧硬禁止清单见 [AGENTS.md](../../AGENTS.md)。下列为架构层补充：

- 两套政府补助不宜硬凑成同一数时，结果说明并列列出，模型不得改数；结论降级为试算。
- **摊销采信**：由 `decide_amortization` 判定。抽出数保留展示；未采信时计入还原的摊销为 0（不加回）。开发支出本期减少两栏为空可按已披露 0 采信。禁止用假数凑成 ready。
- **submit 对账**：`reconcile_submit` 比对提交金额、页码与本次 `find_*` / 工具返回；计入损益合计认本次任一相符的 `find_pl_grant_total`（含两行加总），不一致则写入待人工并结论降级，不得改数凑平。

仓库目录用途与布局树见 [layout.md](layout.md)。
