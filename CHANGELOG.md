# 变更记录

只记录本仓库（profit-restate）产品实现的变更。  
格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

## [Unreleased]

### Changed

- 结果说明备查「递延转入」标明采用口径；另一口径（负债项目转入）不并入该行

### Fixed

- `restate.py` 文件头注释改为以实现为准（方案书不再维护符号公式表）
- `tests/README.md`：删除残句；`test_checker` 覆盖说明改为旧英文键忽略、不双读

## [0.1.1] - 2026-09-27

### Changed

- 待核验只保留三类程序问题（缺抽取、抽取形态可疑、submit 对账不符）；两套政府补助口径差只进备查，不进待核验、不单独降级结论
- 调整项主表三项；计入损益合计与递延转入改表下备查；还原固定用非经常补助
- `find_pl_grant_total`：标题后表体两行加总；对账只认 `pl_grant_total_yuan`
- 网页：公司+年份一行、摘要短文、结果分区；进度只盖状态区并隐藏空 ETA；拆 `profit_restate/web/`；打开/覆盖/删除交互
- 对外称「完整结果说明」；文档对齐现行待核验与备查规则
- Windows `start-web.bat`：CRLF；失败时 pause

### Fixed

- 收窄 float 入参，消除核对与对账类型报错
- 研发投入表「单位：亿元」换算成元

### Removed

- 死代码：`pending_degrades_conclusion`、`amortization_yuan_for_restate`、agent 写盘用 `partial`、`pl_grant_sum_yuan` 双写、网页旧别名等
- 简要参考意见（不再生成）
- 文档「需要时再补」占位条目

## [0.1.0] - 2026-09-26

首发可用原型：科创/创业板利润还原（政府补助与研发资本化），经核对闸门后导出一页银行底稿。

### Added

- CLI（`profit-restate`）与可选本地 Gradio 网页（`profit-restate-web` / `start-web.*`）
- 合计直读（东财表格化披露）+ 巨潮年报发现/缓存；附注经须配置密钥的智能体抽取（locate / find_* / submit）
- 程序核对闸门：摊销未采信/缺页码、明细加总不符、submit 对账失败等 → 不得写成已核对通过，可降级出试算
- 固定步骤利润还原与一页底稿（Markdown + JSON）
- 底稿含调整后含义、跨指标综合判断；待人工事项与结果键名为中文
- 文档：`docs/product/`、`docs/engineering/`、`AGENTS.md`、`CONTRIBUTING.md`；uv + Python 3.12

### Changed

- 附注抽取无密钥/失败时不退回关键词取数；已删除确定性附注抽取旁路
- 结果说明写入巨潮证券简称；无真实公司名时只用证券代码
- 报错按类别前缀：【配置】【模型】【数据源】【程序】【网络】
- 空节统一为「无」；合计来源标明表格化披露直读（非 XBRL）

### Fixed

- 巨潮 `shj` 误判导致深市/创业板查不到年报（证券代码前缀优先）
- 巨潮查询 `stock` 需 `{代码},{orgId}`；新三板等不可检索代码给出中文提示
- 网页误删 `pipeline_run` 导入；分析异常不再拖垮 Gradio 连接
- 摊销非零已计入还原但缺页码 → 待人工；提交附注与 find_* / 页码对账失败则降级
- 综合判断回读还原利润与占收入比例，对不上改用模板段落

### Removed

- 空表样本名/已知 PDF 旁路、三家硬编码演示样本及相关测试
- 未使用的 `data/raw/` 路径约定
