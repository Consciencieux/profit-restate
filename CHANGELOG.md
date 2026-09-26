# 变更记录

只记录 **本仓库（profit-restate）产品实现** 的变更，与方案书仓 `gonghang-cup` 无关。  
格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

尚未打 Git 标签前，一律写在 `[Unreleased]`；真正发版时再截成 `0.x.y`。

## [Unreleased]

### 新增

- 本地 Gradio 网页入口：`profit_restate/web.py`（可选依赖 `[web]`，脚本 `profit-restate-web`）
- 可运行原型：`profit_restate`（合计直读、附注工具、核对闸门、固定步骤调整、一页底稿、CLI）
- 用 **uv** + Python 3.12 管理依赖（`pyproject.toml` / `uv.lock`）
- 保留确定性附注抽取函数供 CI / 离线金标准验证；主流程必须配置 API key，不自动回退
- 文档：`docs/product/`（含仓库简介）、`docs/engineering/`、`AGENTS.md`、`CONTRIBUTING.md`

### 移除

- 废弃 AI 随手指定的三家样本及相关硬编码：极米科技（688696）、华峰测控（688200）、博云新材（002297）；清空 `NAMES` / `KNOWN_PDFS`，删除 `tests/verify_688696.py`；文档用例改为待补

### 修复

- Gradio 本地页「connection to the server was lost」：`do_run`/`do_show` 全面捕获异常；`launch(server_name="127.0.0.1", show_error=True)`；显式 `demo.queue(default_concurrency_limit=1)`；UI 提示首次下载可能较久
- `restate is None` 时底稿仍可导出（「无法还原 / 待人工」），不再抛异常
- 附注标签支持 PDF 换行拆字；金额从标签后原文窗口提取
- 计入损益补助合计支持标题与明细跨页（如 236 / 237）

### 变更

- 合计来源标明 `eastmoney_tabular`（表格化披露直读，非 XBRL 实例）
- PDF 抽取改用 `pymupdf` 正式 API
