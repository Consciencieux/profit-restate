# 仓库布局

本页是本仓库各目录用途的开发者地图：目录职责表 + 仓库布局树。

产品主张、硬性约定与怎么跑出底稿，见 [overview.md](overview.md)。模块边界、数据源与测试约定，见 [工程文档](../engineering/README.md)。本页只说明文件放在哪里。


### 目录职责

| 路径 | 职责 | 读者 | 语言 |
| --- | --- | --- | --- |
| `README.md` | 一句话定位与最快上手 | 任何人 | 中文 |
| `AGENTS.md` | 编程 Agent 阅读顺序与硬禁止 | 编程 Agent | 中文 |
| `CONTRIBUTING.md` | 环境、测试门禁、提交与改动落点 | 贡献者 | 中文 |
| `CHANGELOG.md` | 版本变更记录 | 所有人 | 中文 |
| `pyproject.toml` / `uv.lock` | 包元数据、入口脚本与依赖锁定 | 开发者 / 安装工具 | 配置 |
| `.env.example` | 可选接口密钥模板（真实 `.env` 不入库） | 开发者 | 配置 |
| `profit_restate/` | Python 包：命令行、本地网页、流水线、数据源、工具、核对、调整、底稿导出 | 开发者 | 代码（英文标识符） |
| `docs/` | 需要展开写的说明（产品 / 工程） | 见子目录 | 中文 |
| `docs/product/` | 使用者视角：主张、底稿怎么读、案例验收 | 审查 / 评委 / 答辩 | 中文 |
| `docs/engineering/` | 开发者视角：模块边界、数据源、核对与测试 | 开发者 | 中文 |
| `tests/` | 回归与金标准用例（选定样本后补齐） | 开发者 / CI | 代码 |
| `data/` | 运行期输入与缓存根目录 | 程序 | — |
| `data/cache/` | 年报 PDF 与分页文本缓存（不入库） | 程序 | — |
| `data/raw/` | 预留原始材料目录（不入库） | 程序 | — |
| `out/` | 导出的审查底稿 Markdown / JSON（不入库） | 使用者 / 程序 | 生成物 |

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
├── .env.example              # 可选 API 密钥模板（复制为 .env，勿提交）
├── .gitignore                # 忽略 .venv、.env、data/cache、data/raw、out 等
│
├── profit_restate/           # 主包
│   ├── __init__.py           # 包版本
│   ├── __main__.py           # python -m profit_restate → cli
│   ├── cli.py                # 命令行：run / show
│   ├── web.py                # 本地 Gradio 网页：运行 / 查看已有底稿
│   ├── pipeline.py           # 单公司单年份端到端编排
│   ├── paths.py              # ROOT / data / cache / out 路径
│   ├── checker.py            # 程序核对（缺数、两套补助差异等）
│   ├── restate.py            # 固定利润调整计算（不经大模型）
│   ├── workpaper.py          # 写出一页底稿（.md + .json）
│   ├── sources/              # 数据源适配
│   │   ├── fetch.py          # 巨潮年报下载与本地缓存
│   │   ├── pdf.py            # 按页抽取年报文字
│   │   └── xbrl.py           # 读取利润/收入/费用化研发合计（当前优先东财表格，非标准 XBRL）
│   ├── tools/                # 供智能体调用的工具
│   │   ├── locate.py         # 按关键词定位附注页码
│   │   └── table.py          # 按页读回文字并就近取金额
│   └── agent/
│       └── loop.py           # 有密钥则请模型选用工具；否则固定办法取数
│
├── docs/
│   ├── README.md             # 文档地图（根 README / product / engineering 分工）
│   ├── product/              # 产品文档
│   │   ├── README.md         # 产品文档入口
│   │   ├── overview.md       # 仓库简介：步骤、约定、用法、不做什么
│   │   └── architecture.md   # 本页：目录职责 + 仓库布局
│   └── engineering/
│       └── README.md         # 工程文档入口（模块与数据源摘要；单篇待补）
│
├── tests/                    # pytest 用例目录（当前尚无源文件，选定样本后补金标准）
│
├── data/                     # 运行期数据（目录可存在；内容多不入库）
│   ├── cache/                # 年报 PDF、.pages.json 等缓存 —— 不入库
│   └── raw/                  # 预留 —— 不入库
│
└── out/                      # 底稿输出 <CODE>_<YEAR>_workpaper.{md,json} —— 不入库
```

`.venv/`、`.pytest_cache/`、`__pycache__/`、真实 `.env` 为本地环境或缓存，故不列入上方树。`data/cache/`、`data/raw/`、`out/` 由程序写入，已在 `.gitignore` 中排除。
