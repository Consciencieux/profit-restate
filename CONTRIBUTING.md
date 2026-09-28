# 贡献指南

本文只写**怎么参与开发**。架构与口径见 [docs/](docs/README.md)；Agent 硬禁止见 [AGENTS.md](AGENTS.md)。

## 环境

- **uv** + Python **3.12**（`<3.14`）
- 密钥：`.env.example` → `.env`（勿提交）；智能体抽取须填密钥，细则见 [AGENTS.md](AGENTS.md)

```bash
uv sync --python 3.12 --extra dev
```

## 提交前

```bash
uv run pytest -q
# 金标准门禁：见 docs/engineering/roadmap.md；补核定答案后再加对应 tests/
```

- 默认分支 `main`；提交说明写清「为什么」
- 勿提交：`.env`、`.venv/`、`data/cache/`、`out/`、本地 PDF

## 改动放哪

| 类型 | 位置 |
| --- | --- |
| 代码 | `profit_restate/` |
| 测试 | `tests/` |
| 工程说明 | `docs/engineering/` |
| 产品 / 结果说明 | `docs/product/` |
| 方案主张与公式叙事 | 方案书仓 `gonghang-cup`（设计口径） |

方案书管设计口径与公式主张；本仓代码与测试管运行事实。改公式主张时先改方案书，再改本仓实现与 `docs/`，并记入 `CHANGELOG.md`。若文档与代码冲突，以代码与测试为准并立刻改文档。

## 行为边界

本原型服务竞赛演示与可复核结果说明，不替代银行授信，不输出违约概率或信用分。
