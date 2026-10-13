# 仓库布局

模块划分、数据流与代码须保证的约定见 [architecture.md](architecture.md)。产品主张与结果说明读法见 [product/overview.md](../product/overview.md)。

```
profit-restate/
├── README.md                 # 定位 + 快速开始
├── AGENTS.md                 # Agent 短约定与硬禁止
├── CONTRIBUTING.md           # 环境、测试、提交约定
├── CHANGELOG.md              # 版本变更
├── start-web.sh              # macOS / Linux 启动网页
├── start-web.bat             # Windows 启动网页
├── pyproject.toml            # 包名、入口（CLI / 网页）
├── uv.lock                   # uv 依赖锁定
├── .env.example              # API 密钥模板（复制为 .env，勿提交）
├── .gitignore
│
├── profit_restate/           # 主包
│   ├── __init__.py
│   ├── __main__.py           # python -m profit_restate → cli
│   ├── cli.py                # 命令行入口
│   ├── web/                  # 本地 Gradio 网页
│   │   ├── results.py
│   │   ├── summary.py
│   │   └── app.py
│   ├── pipeline.py           # 端到端编排
│   ├── paths.py              # 路径常量
│   ├── checker/              # 程序核对（amort/grant/totals…）
│   ├── restate.py            # 固定利润调整
│   ├── judgment/             # 审查判断（core 枚举 + text 文案）
│   ├── workpaper/            # 结果说明导出（export + sections）
│   ├── sources/              # 数据源适配
│   │   ├── fetch.py
│   │   ├── pdf.py
│   │   ├── totals.py
│   │   └── statement.py      # 调用方给定的合计与附注金额（不下载）
│   ├── tools/                # 供智能体调用的工具
│   │   ├── locate.py
│   │   └── table.py
│   └── agent/
│       ├── loop.py           # 附注智能体主路径
│       ├── tool_runtime.py   # 工具表、派发与消息序列化
│       ├── submit_check.py   # submit 对账与 citations 兜底
│       └── synthesis.py      # 综合判断模板
│
├── docs/
│   ├── README.md             # 文档地图
│   ├── product/              # 产品文档
│   └── engineering/          # 工程文档
│
├── tests/                    # 单元测试（见 tests/README.md）
│
├── data/                     # 运行期数据（内容多不入库）
│   └── cache/                # 年报缓存 —— 不入库
│
└── out/                      # 结果说明输出 —— 不入库
```

`.venv/`、`.pytest_cache/`、`__pycache__/`、真实 `.env` 为本地环境或缓存；`data/cache/`、`out/` 已在 `.gitignore` 中排除。安装与密钥见根 README。
