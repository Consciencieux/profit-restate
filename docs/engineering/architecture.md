# 预期架构

本文描述本仓库**按产品设计应建成的软件结构**：模块怎么分、数据怎么流、哪些规则必须由代码保证。产品主张与写作用图见方案书仓库 `gonghang-cup` 的 `docs/design.md`。尚未完成的事项见 [roadmap.md](roadmap.md)。硬禁止见根目录 [AGENTS.md](../../AGENTS.md)。

## 运行入口

三条入口共用 `pipeline.run`：

| 入口 | 说明 |
| --- | --- |
| 命令行 | `profit-restate`（`cli.py`）；亦可 `python -m profit_restate` |
| 本地网页 | `profit-restate-web`（`profit_restate/web/`） |
| 启动脚本 | `start-web.sh` / `start-web.bat` |

安装、密钥与具体命令见根目录 [README.md](../../README.md)；贡献流程见 [CONTRIBUTING.md](../../CONTRIBUTING.md)。

## 目标形态

一条处理过程，两个本地入口（命令行 `cli.py`、网页 `web/`），共享同一套编排：

1. 取得年报并按页取出文字；写入巨潮证券简称（无则用证券代码）
2. 程序读取利润、营业收入、费用化研发等合计（不经大模型改写）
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
| 数据源 | `sources/fetch.py`、`pdf.py`、`totals.py` | 巨潮年报与证券简称、分页文字、合计读取；合计优先东财利润表接口（非标准 XBRL），取不到再解析年报正文；来源须写入结果说明 |
| 智能体 | `agent/loop.py` | 选用工具提交附注字段；页码只允许来自工具返回值；`submit` 与工具返回对账；不得改已读入的合计 |
| 工具 | `tools/locate.py`、`table.py` | 找页、就近取金额、回显原文 |
| 核对 | `checker.py` | 缺数、明细与合计、两套补助是否一致、页码、摊销采信等；待核验区分「年报口径」与「抽取未完成」；无项目级补助清单不进待核验；失败则停止「可通过」结论 |
| 调整 | `restate.py` | 仅两项固定计算；规则不写在提示词里临时改 |
| 综合判断 | `agent/synthesis.py` | 表下综合判断与文末盈利质量审查；模型输出数字须与给定值一致，否则回退模板段落 |
| 导出 | `workpaper.py` | 一页结果说明（文件标题仍可为「审查底稿」）；`out/<代码>_<年份>_workpaper.{md,json}`；章节顺序：调整前 → 调整项（主表三项，备查表下）→ 项目级补助 → 调整后（表下综合判断）→ 待人工核验 → 资本化依据 → 问询 → 出处 → 盈利质量审查 |

## 必须由代码保证的约定

实现侧硬禁止清单见 [AGENTS.md](../../AGENTS.md)。下列为架构层补充：

- 两套政府补助不宜硬凑成同一数时，结果说明并列列出，模型不得改数；结论降级为试算。
- **摊销采信**：由 `decide_amortization` 判定。抽出数保留展示；未采信时计入还原的摊销为 0（不加回）。开发支出本期减少两栏为空可按已披露 0 采信。禁止用假数凑成 ready。
- **submit 对账**：`reconcile_submit` 比对提交金额、页码与本次 `find_*` / 工具返回；不一致则写入待人工并结论降级，不得改数凑平。

## 仓库布局

本页是各目录用途的开发者地图（目录职责 + 布局树）。产品主张与结果说明读法见 [product/overview.md](../product/overview.md)。

```
profit-restate/
├── README.md                 # 定位 + 快速开始
├── AGENTS.md                 # Agent 短约定与硬禁止
├── CONTRIBUTING.md           # 环境、测试、提交约定
├── CHANGELOG.md              # 版本变更
├── start-web.sh              # macOS / Linux 一键同步网页依赖并启动
├── start-web.bat             # Windows 一键同步网页依赖并启动
├── pyproject.toml            # 包名 profit-restate、入口 CLI / 网页（optional web）
├── uv.lock                   # uv 依赖锁定
├── .env.example              # 必填 API 密钥模板（复制为 .env，勿提交）
├── .gitignore                # 忽略 .venv、.env、data/cache、out 等
│
├── profit_restate/           # 主包
│   ├── __init__.py           # 包版本
│   ├── __main__.py           # python -m profit_restate → cli
│   ├── cli.py                # 命令行：run / show
│   ├── web/                  # 本地 Gradio 网页
│   │   ├── results.py        # out/ 配对、列表、删除、输入校验
│   │   ├── summary.py        # 结果摘要短文（待人工核验；不展示 D_S/κ/ρ）
│   │   └── app.py            # Gradio 布局与事件
│   ├── pipeline.py           # 单公司单年份端到端编排
│   ├── paths.py              # ROOT / data / cache / out 路径
│   ├── checker.py            # 程序核对（缺数、两套补助差异、摊销采信等）
│   ├── restate.py            # 固定利润调整计算（不经大模型）
│   ├── workpaper.py          # 写出一页结果说明（.md + .json；章节顺序见上文「导出」）
│   ├── sources/              # 数据源适配
│   │   ├── fetch.py          # 巨潮年报下载、证券简称与本地缓存
│   │   ├── pdf.py            # 按页抽取年报文字
│   │   └── totals.py         # 读取利润/收入/费用化研发合计（东财表格 + 年报正文）
│   ├── tools/                # 供智能体调用的工具
│   │   ├── locate.py         # 按关键词定位附注页码
│   │   └── table.py          # 按页读回文字并就近取金额
│   └── agent/
│       ├── loop.py           # 附注智能体主路径（须密钥；含 submit 与工具返回对账）
│       └── synthesis.py      # 表下综合判断、文末盈利质量审查（模型生成，数字对不上则回退模板）
│
├── docs/
│   ├── README.md             # 文档地图
│   ├── product/              # 产品文档（主张、结果说明读法）
│   └── engineering/          # 工程文档（本页、路线图）
│
├── tests/                    # 单元测试（见 tests/README.md）；金标准年报片段仍待补
│
├── data/                     # 运行期数据（目录可存在；内容多不入库）
│   └── cache/                # 年报 PDF、.pages.json 等缓存 —— 不入库
│
└── out/                      # 结果说明输出 <CODE>_<YEAR>_workpaper.{md,json} —— 不入库
```

`.venv/`、`.pytest_cache/`、`__pycache__/`、真实 `.env` 为本地环境或缓存，故不列入上方树。`data/cache/`、`out/` 由程序写入，已在 `.gitignore` 中排除。缓存与输出路径约定见上；安装与密钥见根 README。
