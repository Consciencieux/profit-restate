# 仓库简介

`profit-restate` 是工行杯方案《科创企业盈利质量审查——基于政府补助与研发资本化的年报附注分析》的实现仓库。主路径：须配置接口密钥的智能体从科创板、创业板等公开年报附注中抽取政府补助与研发资本化相关数字并注明页码，经程序核对后，按代码中写明的固定步骤调整利润，导出一页审查底稿。命令行与本地网页只是本地调用方式。

- 方案书仓库：https://gitee.com/Hackintosh_HD/gonghang-cup （同步镜像：https://github.com/Consciencieux/gonghang-cup）
- 演示样本：待补（公司列表为空，待重新选定后再写入用例）
- 包名 / 命令：`profit_restate` / `profit-restate`（路径与文件名用英文）

## 主要步骤（做什么）

```
年报 PDF + 能直接读到的合计
  → 合计由程序直接读取（不经大模型改写）
  → 智能体调用工具抽取附注明细并注明页码
  → 程序核对（对不上则不得写成已核对通过，禁止改数凑平）
  → 按代码中的固定步骤调整
  → 一页底稿（Markdown / JSON；含可选的简要参考意见栏）
```

同行分位、分层提示等属于后续功能，未完成前不写入主步骤，也不写成已经具备。

## 硬性约定

- **合计**（利润总额、营业收入、费用化研发）：优先读结构化表格。当前原型用东方财富利润表接口作为合计的第一来源（不是标准电子报表）；取不到再解析年报文字。合计**不经大模型改写**。
- **智能体**只处理附注里不好统一格式的字段：项目级补助、摊销、政策段落、问询函，以及页码。页码只能来自工具返回值。运行前须配置 `OPENAI_API_KEY`（兼容接口还需 `OPENAI_BASE_URL`）；无密钥或认证失败必须提示填密钥，**禁止**默认退回关键词 / 确定性抽取。
- **核对由程序完成**。两套补助数字（计入损益合计与非经常性补助）并列写出，不互相改成同一个数。
- 调整怎么算，以本仓库代码为准，不以方案书里的符号公式表为准（该表已废止）。
- 手算或试算表不等于「系统已经能抽」；选定样本并完成核对测试之前，不要写成已经交付。

## 本地跑出一份底稿

```bash
uv sync --python 3.12 --extra dev
cp .env.example .env          # 必须；填写 OPENAI_API_KEY 后才能运行智能体抽取
# 选定样本后：
# uv run profit-restate run <CODE> <YEAR>
# uv run profit-restate show <CODE> <YEAR>
```

运行前必须在 `.env` 中填写 `OPENAI_API_KEY`；如使用 OpenAI 兼容接口，还需配置对应的 `OPENAI_BASE_URL`。无密钥时不能跑通主路径。

- 底稿：`out/<CODE>_<YEAR>_workpaper.md`（及 `.json`）；当前无样例输出
- 年报缓存：`data/cache/`（不入库）
- 核对用的标准答案：待补（公司列表为空，待重新选定样本后再加）

环境与提交流程见根目录 [CONTRIBUTING.md](../../CONTRIBUTING.md)；模块说明见 [工程文档](../engineering/README.md)。

## 不做什么

- 不替代内部评级，不输出违约概率或信用分
- 不做通用粉饰识别，也不做全流程自动放贷
- 不覆盖没有公开年报的非上市小微企业

作品名称、创新说明与方案设计以方案书为准：https://gitee.com/Hackintosh_HD/gonghang-cup （GitHub：https://github.com/Consciencieux/gonghang-cup）中的 `docs/website-fields.md`、`docs/innovation.md`、`docs/architecture.md`。
