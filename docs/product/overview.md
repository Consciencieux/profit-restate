# 仓库简介

`profit-restate` 是工行杯方案《科创企业盈利质量穿透审查》的**实现仓最小原型**：从科创板 / 创业板等公开年报中，把政府补助与研发资本化两项抽成可核对数字，按固定公式还原利润与研发强度，导出带附注页码的一页审查底稿。

- 方案书仓：[Consciencieux/gonghang-cup](https://github.com/Consciencieux/gonghang-cup)
- 演示样本：待补（公司列表为空，待重新选定后再写入用例）
- 包名 / 命令：`profit_restate` / `profit-restate`（路径与文件名用英文）

## 链路（做什么）

```
年报 PDF + 可得结构化合计
  → 合计直读（不经模型）
  → Agent 调工具抽附注异质字段并装订页码
  → 代码核对闸门（对不上则待人工，禁止改数凑平）
  → 固定公式还原
  → 一页底稿（md / json）
```

## 硬规则（产品口径）

- **合计**（$P$、$R$、$E$）：优先结构化表格直读（原型用东方财富利润表接口**顶替** XBRL 实例，**不是**真 XBRL），否则确定性解析报表；**不经模型**。
- **Agent** 只处理附注异质字段：项目级补助、摊销 $A$、政策段落、问询函、页码装订。
- 页码只能来自工具返回值；核对是**代码闸门**。
- 两套补助口径（计入损益合计 vs 非经常 $S_{\mathrm{nr}}$）**并列**，不互相凑平。
- 手算 / 试算表 ≠「系统已经能抽」；未手标留出测试通过前不要写死该主张。

## 本地跑出一份底稿

```bash
uv sync --python 3.12 --extra dev
cp .env.example .env          # 可选；无 API key 也可走确定性抽取
# 选定样本后：
# uv run profit-restate run <CODE> <YEAR>
# uv run profit-restate show <CODE> <YEAR>
```

- 底稿：`out/<CODE>_<YEAR>_workpaper.md`（及 `.json`）；当前无样例输出
- 年报缓存：`data/cache/`（不入库）
- 金标准：待补（公司列表为空，待重新选定样本后再加回归测试）

环境与提交流程见根目录 [CONTRIBUTING.md](../../CONTRIBUTING.md)；模块实现见 [工程文档](../engineering/README.md)。

## 不做什么

- 不替代内部评级、不输出违约概率 / 信用分
- 不做通用百项粉饰识别或全流程智能放款
- 不覆盖无公开年报的非上市小微

公式与创新叙事以方案书 `main.tex` / `docs/innovation.md` 为准。
