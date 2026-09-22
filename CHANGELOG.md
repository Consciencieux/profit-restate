# 变更记录

只记录 **本仓库（profit-restate）产品实现** 的变更，与方案书仓 `gonghang-cup` 无关。  
格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

尚未打 Git 标签前，一律写在 `[Unreleased]`；真正发版时再截成 `0.x.y`。

## [Unreleased]

### 新增

- 可运行原型：`profit_restate`（合计直读、附注工具、核对闸门、固定公式、一页底稿、CLI）
- 用 **uv** + Python 3.12 管理依赖（`pyproject.toml` / `uv.lock`）
- 极米 688696 / 2023 回归测试 `tests/verify_688696.py`（对照已核对公开披露数字，不是「系统已批量能抽」）
- 无 API key 时的确定性附注抽取回退
- 文档：`docs/product/`（含仓库简介）、`docs/engineering/`、`AGENTS.md`、`CONTRIBUTING.md`

### 修复

- `restate is None` 时底稿仍可导出（「无法还原 / 待人工」），不再抛异常
- 附注标签支持 PDF 换行拆字；金额从标签后原文窗口提取
- 计入损益补助合计支持标题与明细跨页（如 236 / 237）

### 变更

- 合计来源标明 `eastmoney_tabular`（表格化披露直读，非 XBRL 实例）
- PDF 抽取改用 `pymupdf` 正式 API
