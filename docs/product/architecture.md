# 仓库布局

本页是本仓库各目录用途的开发者地图：目录职责表 + 仓库布局树。

产品主张、硬性约定与怎么跑出底稿，见 [overview.md](overview.md)。模块边界、数据源与测试约定，见 [工程文档](../engineering/README.md)。本页只说明文件放在哪里。

### 仓库布局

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
│   │   ├── summary.py        # 结果摘要短文
│   │   └── app.py            # Gradio 布局与事件
│   ├── pipeline.py           # 单公司单年份端到端编排
│   ├── paths.py              # ROOT / data / cache / out 路径
│   ├── checker.py            # 程序核对（缺数、两套补助差异、摊销采信等）
│   ├── restate.py            # 固定利润调整计算（不经大模型）
│   ├── workpaper.py          # 写出一页底稿（.md + .json）
│   ├── sources/              # 数据源适配
│   │   ├── fetch.py          # 巨潮年报下载、证券简称与本地缓存
│   │   ├── pdf.py            # 按页抽取年报文字
│   │   └── totals.py         # 读取利润/收入/费用化研发合计（东财表格 + 年报正文，非标准 XBRL）
│   ├── tools/                # 供智能体调用的工具
│   │   ├── locate.py         # 按关键词定位附注页码
│   │   └── table.py          # 按页读回文字并就近取金额
│   └── agent/
│       ├── loop.py           # 附注智能体主路径（须密钥；含 submit 与工具返回对账）
│       └── synthesis.py      # 表下综合判断、文末盈利质量审查（模型生成，数字对不上则回退模板）
│
├── docs/
│   ├── README.md             # 文档地图（根 README / product / engineering 分工）
│   ├── product/              # 产品文档
│   │   ├── README.md         # 产品文档入口
│   │   ├── overview.md       # 仓库简介：步骤、约定、用法
│   │   └── architecture.md   # 本页：目录职责 + 仓库布局
│   └── engineering/
│       ├── README.md         # 工程文档入口
│       ├── architecture.md   # 预期架构：模块、数据流、代码须保证的约定
│       └── roadmap.md        # 路线图：已完成与待办
│
├── tests/                    # 单元测试（见 tests/README.md）；金标准年报片段仍待补
│
├── data/                     # 运行期数据（目录可存在；内容多不入库）
│   └── cache/                # 年报 PDF、.pages.json 等缓存 —— 不入库
│
└── out/                      # 底稿输出 <CODE>_<YEAR>_workpaper.{md,json} —— 不入库
```

`.venv/`、`.pytest_cache/`、`__pycache__/`、真实 `.env` 为本地环境或缓存，故不列入上方树。`data/cache/`、`out/` 由程序写入，已在 `.gitignore` 中排除。
