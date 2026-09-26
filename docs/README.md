# 文档（docs/）

本目录放**需要展开写的说明**。根目录 `README.md` / `CONTRIBUTING.md` / `AGENTS.md` 只做入口，避免同一段说明复制多处。

## 和根目录文件怎么分工

| 位置 | 读者 | 写什么 | 不写什么 |
| --- | --- | --- | --- |
| `/README.md` | 任何人 | 是什么、30 秒跑起来、链到本文 | 长篇架构、字段表、贡献细则 |
| `/CONTRIBUTING.md` | 要提 PR 的人 | 环境、测试门禁、提交约定、改动放哪 | 模块设计细节（→ engineering） |
| `/AGENTS.md` | 编程 Agent | 阅读顺序 + 硬禁止 + 同步表 | 教程式步骤（→ engineering / CONTRIBUTING） |
| `/CHANGELOG.md` | 所有人 | 版本变更记录 | 未来计划长文 |
| **`docs/product/`** | 审查员视角、评委、答辩 | 主张、底稿怎么读、案例验收数字 | 实现代码结构 |
| **`docs/engineering/`** | 开发者 | 模块边界、数据源、核对器、测试、uv/.env | 赛题创新叙事（→ 方案书） |

方案书仓 [Gitee gonghang-cup](https://gitee.com/Hackintosh_HD/gonghang-cup)（[GitHub](https://github.com/Consciencieux/gonghang-cup)）仍是作品主张与写作用设计的依据（`main.tex`、`docs/innovation.md`、`docs/design.md`）。本仓 `docs/engineering/` 写预期架构与路线图，不整份搬方案书。

## 本目录结构

```
docs/
  README.md                 # 文档地图
  product/
    README.md               # 产品文档入口
    overview.md             # 仓库简介（主张、硬规则、用法）
    architecture.md         # 目录职责 + 仓库布局
  engineering/
    README.md               # 工程文档入口
    architecture.md         # 预期架构：模块、数据流、代码须保证的约定
    roadmap.md              # 路线图：已完成与待办
```

后续单篇（需要时再写）：

- `product/workpaper.md` — 底稿栏位与「待人工」语义
- `product/cases.md` — 选定正式演示样本后的用例与验收数字（对方案书、对 `tests/`）
- `engineering/data-sources.md` — 巨潮 PDF、东财表格直读、真 XBRL 缺口

仓库简介见 [`product/overview.md`](product/overview.md)。目录与布局见 [`product/architecture.md`](product/architecture.md)。工程侧见 [`engineering/architecture.md`](engineering/architecture.md)、[`engineering/roadmap.md`](engineering/roadmap.md)。

## 写作约定

- 正文中文；**路径、包名、命令、代码标识符用英文**。
- 说法冲突时：方案书 `innovation.md` / `main.tex` > 本仓 `docs/product` > README 摘要句。
- 实现冲突：`docs/engineering` 与代码不一致时，以代码 + 测试为准，并立刻改文档。
- 不要把金标准答案写进 Agent 提示词；金标准只在 `tests/` 与方案书案例节。
