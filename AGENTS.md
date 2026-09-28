# AGENTS.md

给编程 Agent / 自动改码工具看的**短约定**。方案书管设计口径与公式主张；本仓代码与测试管运行事实。

**工程文档（模块边界、数据源、核对器、测试）→ [docs/engineering/README.md](docs/engineering/README.md)**

## 先读

1. [docs/engineering/README.md](docs/engineering/README.md)（改代码必读）
2. 文档地图：[docs/README.md](docs/README.md)；产品侧：[docs/product/](docs/product/README.md)
3. 动公式或主张时：方案书仓 `docs/innovation.md` → `docs/design.md` → `main.tex`
4. 预期架构、仓库布局与路线图：本仓 `docs/engineering/architecture.md`、`docs/engineering/layout.md`、`docs/engineering/roadmap.md`
5. 上手命令：根 `README.md`

## 硬禁止（实现仓）

- 合计（$P/R/E$）不经模型；不改数凑平；页码只来自工具返回值。
- 附注抽取须配置接口密钥；无 key / 401 必须提示填密钥，禁止默认退回关键词或确定性抽取。
- 两套补助口径并列不互改；口径差只进备查、不进待核验、不单独降级，还原用非经常；待核验只保留抽错/缺页/摊销或明细·submit 对账类程序问题；摊销须经采信判定；`submit` 金额与页码须与工具返回对账，不一致则降级。
- 不提交 `.env`、`data/cache/`、`out/`；路径与包名用英文（`profit_restate`）。
- 测试金标准不写进模型提示词。

## 改什么同步什么

| 改动 | 同步 |
| --- | --- |
| 公式 / $D_S$ 规则 | 主张→方案书；运行→`profit_restate/restate.py` + 测试；再同步 docs |
| 本项结论 / 文末审查（实现） | `profit_restate/judgment/` + `profit_restate/agent/synthesis.py` + `docs/engineering/architecture.md` |
| 智能体工具 / submit 对账 | `profit_restate/agent/tool_runtime.py` + `profit_restate/agent/submit_check.py` + `docs/engineering/architecture.md` |
| 金标准断言 | `tests/` + 方案书案例节 |
| 模块边界 / 网页实现 / 核对实现 | `docs/engineering/architecture.md` 等 |
| 仓库目录树 / 路径布局 | `docs/engineering/layout.md` |
| 结果说明读法 / 对外主张 | `docs/product/` |

贡献流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。
