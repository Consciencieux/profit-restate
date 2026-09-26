# 变更记录

只记录 **本仓库（profit-restate）产品实现** 的变更，与方案书仓 `gonghang-cup` 无关。  
格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

尚未打 Git 标签前，一律写在 `[Unreleased]`；真正发版时再截成 `0.x.y`。

## [Unreleased]

### 文档
- 综合判断改为跨指标归纳，禁止按表格逐条复述；模型失败时的回退文本同样按组合写
- 完善 `tests/README.md`：标明单元测试≠演示样本，避免把测试里的公司名误当成选定案例

### 新增

- 简要参考意见：`profit_restate/reference_opinion.py` 仅依据已核对数字确定性生成；核对未通过时 withheld；接入 `pipeline.py`，底稿去掉「生成逻辑尚未实现」占位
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
- 网页：补回误删的 `pipeline_run` 导入，避免「开始分析」报 name is not defined
- 提交附注与本次 `find_*` / 页码工具结果对账，对不上则待人工并降级
- 摊销非零已计入还原但缺页码 → 与补助、资本化同样待人工；披露为零仍不要求摊销页
- 综合判断回读还原利润与占收入比例，对不上改用模板段落
- 参考意见同时看传入的待人工列表，冲突口径不得标 ready
- 底稿「引用链」改为「事实出处」；去掉「简要参考意见」，只保留「综合判断」
- 核对：两套补助不一致、摊销未采信/缺失、明细加总不符、关键金额缺页码 → `结论已核对=false`，参考意见 `degraded`（仍可出试算，不标 ready）
- 核对：开发支出本期减少两栏为空视为已披露摊销 0；资本化政策抽成补助政策、两条递延口径并列待人工
- 递延转入优先「与资产相关计入其他收益」
- 核对：摊销≈C+E（容差 max(1元, 0.1%×|C+E|)）标「摊销疑似抽成研发投入合计」；缺摊销与疑似分列；还原不加回但底稿保留抽出数与未采信说明
- pipeline：还原计算前断言合计/附注字段非空，消除类型检查「可能为 None」提示
- 结果说明标题：无真实公司名时只写证券代码，避免出现「300328（300328）」
- 待人工事项改为中文说明（如项目级补助清单），不再出现 grant_projects 等英文条目
- 修复：巨潮类型 `shj` 误判为上交所，导致创业板等深市代码查不到年报（改为证券代码前缀优先）

- 附注智能体循环：系统/首轮提示优先 locate+find_*、齐备即 submit；read_page 工具结果截断写入对话；末步以 API `tool_choice` 强制 `submit_footnote_fields`（非文本续问）；默认 max_steps=20；耗尽仍未 submit 仍报【模型】
- 巨潮年报发现：`hisAnnouncement/query` 的 `stock` 改为 `{代码},{orgId}`；经 topSearch / 股票列表解析 orgId 与市场；新三板等巨潮不可检索代码给出明确中文提示并可手动放入 `data/cache/`
- Gradio 本地页「connection to the server was lost」：`do_run`/`do_show` 全面捕获异常；`launch(server_name="127.0.0.1", show_error=True)`；显式 `demo.queue(default_concurrency_limit=1)`；UI 提示首次下载可能较久
- `restate is None` 时底稿仍可导出（「无法还原 / 待人工」），不再抛异常
- 附注标签支持 PDF 换行拆字；金额从标签后原文窗口提取
- 计入损益补助合计支持标题与明细跨页（如 236 / 237）

### 变更
- 结果说明写入巨潮证券简称（如 宜安科技（300328）），不再用代码冒充公司名

- 结果 JSON / 命令行摘要中的 `pending_human` 改为「待人工」等中文键名；读旧文件仍兼容
- 报错按类别前缀：【配置】【模型】【数据源】【程序】【网络】
- 文档与错误提示对齐：附注抽取须配置密钥；无密钥/失败不退回关键词取数；确定性抽取函数已删除
- 合计来源标明 `eastmoney_tabular`（表格化披露直读，非 XBRL 实例）
- `sources/xbrl.py` 重命名为 `sources/totals.py`（名实相符：东财 + 年报正文读合计，非标准 XBRL）；同步 import 与文档
- `tests/` 增加 `test_reference_opinion.py`（确定性意见模板）；金标准年报片段仍待补
- PDF 抽取改用 `pymupdf` 正式 API
