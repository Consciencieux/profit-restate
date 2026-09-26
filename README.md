# profit-restate

科创企业政府补助与研发资本化的**利润还原**实现：主路径为须配置接口密钥的智能体附注抽取，经程序核对与固定步骤调整后导出一页底稿。

- 方案书：[Gitee](https://gitee.com/Hackintosh_HD/gonghang-cup) · [GitHub](https://github.com/Consciencieux/gonghang-cup)
- 演示样本：待补（公司列表为空，待重新选定后再写入用例）

**产品说明（仓库简介、硬规则、底稿怎么用）→ [docs/product/](docs/product/README.md)**（建议先读 [overview.md](docs/product/overview.md)）

## 快速开始

附注抽取**必须**配置接口密钥；命令行与本地网页都是本地调用方式，无密钥时不会改走关键词取数。

```bash
uv sync --python 3.12 --extra dev
cp .env.example .env          # 必须；填写 OPENAI_API_KEY 后才能运行智能体抽取
# 选定样本后：uv run profit-restate run <CODE> <YEAR>
uv run pytest -q              # 当前无金标准用例测试
```

运行前必须在 `.env` 中填写 `OPENAI_API_KEY`；如使用 OpenAI 兼容接口，还需配置对应的 `OPENAI_BASE_URL`。未配置或认证失败（如 401）时会提示填密钥并结束。

本地网页演示（可选依赖；与命令行调用同一条主路径）：

```bash
uv sync --extra web
uv run profit-restate-web
```

也可以使用仓库根目录的跨平台启动脚本：
- macOS / Linux：在仓库根目录终端运行 `./start-web.sh`。
- Windows（双击）：在文件管理器中双击 `start-web.bat`。
- Windows（终端）：在仓库根目录运行 `start-web.bat`。

网页可「开始分析」，在「本地已有结果」中选中打开，并下载 / 删除 `out/` 下的结果。已有同一年报结果时须勾选「允许覆盖已有结果」。结果会保存为 `out/代码_年份_workpaper.md`（及同名 `.json`）；年报缓存在 `data/cache/`（均不入库）。分析进行中不能改列表或删除。「取消排队」只取消尚未开始的任务。

## 读哪里

| 文件 / 目录 | 职责 |
| --- | --- |
| **本 README** | 一句话定位 + 最快上手 |
| [docs/product/](docs/product/README.md) | **产品文档**（简介、主张、底稿、案例） |
| [docs/engineering/](docs/engineering/README.md) | 工程文档（模块、数据源、测试） |
| [docs/README.md](docs/README.md) | 文档地图 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 如何改代码、测试、提交 |
| [AGENTS.md](AGENTS.md) | 编程 Agent 硬约定 |
| [CHANGELOG.md](CHANGELOG.md) | 版本变更 |
