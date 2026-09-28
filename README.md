# profit-restate

科创企业政府补助与研发资本化的**利润还原**实现：主路径为须配置接口密钥的智能体附注抽取，经程序核对与固定步骤调整后导出一页完整结果说明。

- 方案书：[Gitee](https://gitee.com/Hackintosh_HD/gonghang-cup) · [GitHub](https://github.com/Consciencieux/gonghang-cup)
- 演示样本 → [docs/product/overview.md](docs/product/overview.md)（摘要见方案书 4.2；`test_golden_demo` 仅内部回归）

**产品说明（仓库简介、结果说明怎么用）→ [docs/product/](docs/product/README.md)**（建议先读 [overview.md](docs/product/overview.md)）

## 快速开始

附注抽取**必须**配置接口密钥；命令行与本地网页都是本地调用方式，无密钥时不会改走关键词取数。

```bash
uv sync --python 3.12 --extra dev
cp .env.example .env          # 必须；填写 OPENAI_API_KEY 后才能运行智能体抽取
# 例如：uv run profit-restate run 600196 2025
uv run pytest -q              # 单元测试（含内部回归 test_golden_demo）
```

运行前必须在 `.env` 中填写 `OPENAI_API_KEY`；如使用 OpenAI 兼容接口，还需配置对应的 `OPENAI_BASE_URL`。未配置或认证失败（如 401）时会提示填密钥并结束。

本地网页演示（可选依赖；与命令行调用同一条主路径）：

```bash
uv sync --python 3.12 --extra web
uv run profit-restate-web
```

说明：若只执行 `uv sync --extra web`，会卸掉仅在 `--extra dev` 下的 pytest。日常开发与 `./start-web.sh` / `start-web.bat` 使用 `uv sync --python 3.12 --extra web --extra dev`，网页与测试依赖一并保留。

也可以使用仓库根目录的跨平台启动脚本：
- macOS / Linux：在仓库根目录终端运行 `./start-web.sh`。
- Windows（双击）：在文件管理器中双击 `start-web.bat`（须保持 CRLF；依赖同步或启动失败时会 pause，避免窗口闪退）。
- Windows（终端）：在仓库根目录运行 `start-web.bat`。

网页分区与结果区用法见 [docs/product/overview.md](docs/product/overview.md)。结果保存为 `out/代码_年份_workpaper.md`（及同名 `.json`）；年报缓存在 `data/cache/`（均不入库）。

## 读哪里

| 文件 / 目录 | 职责 |
| --- | --- |
| **本 README** | 一句话定位 + 最快上手 |
| [docs/product/](docs/product/README.md) | **产品文档**（简介、主张、结果说明、案例） |
| [docs/engineering/](docs/engineering/README.md) | 工程文档（模块、数据源、测试） |
| [docs/README.md](docs/README.md) | 文档地图 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 如何改代码、测试、提交 |
| [AGENTS.md](AGENTS.md) | 编程 Agent 硬约定 |
| [CHANGELOG.md](CHANGELOG.md) | 版本变更 |
