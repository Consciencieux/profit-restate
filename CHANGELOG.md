# 变更记录

只记录 **本仓库（profit-restate）产品实现** 的变更，与方案书仓 `gonghang-cup` 无关。  
格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

尚未打 Git 标签前，一律写在 `[Unreleased]`；真正发版时再截成 `0.x.y`。

## [Unreleased]

### 新增

- 本地 Gradio 网页入口：`profit_restate/web.py`（可选依赖 `[web]`，脚本 `profit-restate-web`）
- 可运行原型：`profit_restate`（合计直读、附注工具、核对闸门、固定步骤调整、一页底稿、CLI）
- 用 **uv** + Python 3.12 管理依赖（`pyproject.toml` / `uv.lock`）
- 文档：`docs/product/`（含仓库简介）、`docs/engineering/`、`AGENTS.md`、`CONTRIBUTING.md`

### 移除

- 删除 `deterministic_footnote_extract`（原标为 CI/离线用途，从未接入主流程）；文档不再暗示有确定性退路
- 移除空表 `NAMES` / `KNOWN_PDFS` 及旁路查找：底稿公司名暂用证券代码；年报 URL 仅走巨潮发现
- 废弃 AI 随手指定的三家样本及相关硬编码：极米科技（688696）、华峰测控（688200）、博云新材（002297）；删除 `tests/verify_688696.py`；文档用例改为待补
- 删除未使用的 `paths.RAW` / `data/raw/` 及 `.gitignore` 对应项

### 修复

- Gradio 本地页「connection to the server was lost」：`do_run`/`do_show` 全面捕获异常；`launch(server_name="127.0.0.1", show_error=True)`；显式 `demo.queue(default_concurrency_limit=1)`；UI 提示首次下载可能较久
- `restate is None` 时底稿仍可导出（「无法还原 / 待人工」），不再抛异常
- 附注标签支持 PDF 换行拆字；金额从标签后原文窗口提取
- 计入损益补助合计支持标题与明细跨页（如 236 / 237）

### 变更

- 报错按类别前缀：【配置】【模型】【数据源】【程序】【网络】
- 文档与错误提示对齐：附注抽取须配置密钥；无密钥/失败不退回关键词取数；确定性抽取函数已删除
- 合计来源标明 `eastmoney_tabular`（表格化披露直读，非 XBRL 实例）
- `sources/xbrl.py` 重命名为 `sources/totals.py`（名实相符：东财 + 年报正文读合计，非标准 XBRL）；同步 import 与文档
- `tests/` 仅保留占位 README（金标准待补），不假装有测试
- PDF 抽取改用 `pymupdf` 正式 API
