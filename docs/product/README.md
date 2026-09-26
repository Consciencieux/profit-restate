# 产品文档

面向**使用者视角**（科创审查、评委、答辩口述），不讲代码结构。

## 索引

| 文档 | 说明 |
| --- | --- |
| [overview.md](overview.md) | **仓库简介**：主要步骤、硬性约定、怎么跑出底稿、不做什么 |
| [architecture.md](architecture.md) | **仓库布局**：目录职责表 + 仓库布局树 |
| （本文） | 产品文档入口 |
| `workpaper.md` | 待补：底稿字段与待人工语义 |
| `cases.md` | 待补：选定样本后的用例与金标准对照 |

## 职责

- 作品主张与「做什么 / 不做什么」
- 底稿栏位、两套补助口径、待人工如何读
- 案例与验收数字（与方案书、`tests/` 对齐）
- 使用步骤（命令级；环境细节见工程文档）

## 不放这里

- 模块划分、工具 API、核对器实现 → [工程文档](../engineering/README.md)
- 提 PR / 分支约定 → [CONTRIBUTING.md](../../CONTRIBUTING.md)
- Agent 硬禁止 → [AGENTS.md](../../AGENTS.md)

## 真相源

公式与创新叙事以方案书为准：https://gitee.com/Hackintosh_HD/gonghang-cup（GitHub：https://github.com/Consciencieux/gonghang-cup；`main.tex`、`docs/innovation.md`、`docs/architecture.md`）。

快速跑通：根目录 [README](../../README.md)。
