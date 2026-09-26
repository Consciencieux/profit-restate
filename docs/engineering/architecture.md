# 预期架构

本文描述本仓库**按产品设计应建成的软件结构**：模块怎么分、数据怎么流、哪些规则必须由代码保证。产品主张与写作用图见方案书仓库 `gonghang-cup` 的 `docs/design.md`。目录树与文件落点见 [`../product/architecture.md`](../product/architecture.md)。尚未完成的事项见 [roadmap.md](roadmap.md)。

## 目标形态

一条处理过程，两个本地入口（命令行 `cli.py`、网页 `web.py`），共享同一套编排：

1. 取得年报并按页取出文字  
2. 程序读取利润、营业收入、费用化研发等合计（不经大模型改写）  
3. 智能体只处理附注：调用工具定位章节、抽取明细、带回页码  
4. 程序核对：加总、来源、页码；失败则不得写成「已核对通过」  
5. 按固定规则做两项调整（补助扣除、资本化改回费用及摊销）  
6. 写出一页结果说明（Markdown + JSON）；可选简要参考意见仅依据已核对事实  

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
  PIPE --> CHK["checker 程序核对"]
  PIPE --> RST["restate 固定计算"]
  PIPE --> WP["workpaper 结果说明"]
```

| 模块 | 代码 | 预期职责 |
| --- | --- | --- |
| 入口 | `cli.py`、`web.py` | 调用同一编排；网页可开始分析、查看与管理 `out/`，查看不与长任务挤同一等待队列 |
| 编排 | `pipeline.py` | 按证券代码与年份串起各步；附注只走智能体 |
| 数据源 | `sources/fetch.py`、`pdf.py`、`totals.py` | 巨潮年报、分页文字、合计读取；合计来源须写入结果说明 |
| 智能体 | `agent/loop.py` | 选用工具提交附注字段；页码只允许来自工具返回值；不得改已读入的合计 |
| 工具 | `tools/locate.py`、`table.py` | 找页、就近取金额、回显原文 |
| 核对 | `checker.py` | 缺数、明细与合计、两套补助是否一致、页码等；失败则停止「可通过」结论 |
| 调整 | `restate.py` | 仅两项固定计算；规则不写在提示词里临时改 |
| 导出 | `workpaper.py` | 一页结果说明；文件名现为 `out/<代码>_<年份>_workpaper.{md,json}` |

## 必须由代码保证的约定

- 合计（利润 / 收入 / 费用化研发）不经模型改写。  
- 两套政府补助不宜硬凑成同一数时，结果说明并列列出，模型不得改数；结论降级为试算。  
- 明细与合计不一致、或金额无页码时，不得写成已核对通过。  
- 摊销取不到时标注待人工并结论降级；开发支出减少栏为空可按已披露 0 采信。禁止用假数凑成 ready。  
- 不输出信用分、不自动授信、不替代人工评级。  

## 运行与配置（摘要）

- Python 3.12，`uv` 管理依赖；可选网页依赖见根 `README`。  
- `.env`：`OPENAI_API_KEY`；兼容接口另需 `OPENAI_BASE_URL`。  
- 缓存与输出：`data/cache/`、`out/`（均不入库）。  

更细的安装与贡献流程见根目录 `README.md`、`CONTRIBUTING.md`。
