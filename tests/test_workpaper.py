"""Workpaper markdown labels for restated indicators."""

from __future__ import annotations

from profit_restate.agent.synthesis import (
    fallback_synthesis,
    fallback_table_synthesis,
    strip_leaked_payload,
    synthesis_facts,
    synthesis_numbers_ok,
)
from profit_restate.workpaper import _to_markdown, indicator_meanings


def _anluo_payload() -> dict:
    return {
        "code": "688107",
        "year": 2023,
        "name": "安路科技",
        "totals": {"P": -197_188_000, "R": 700_786_000, "E": 384_159_000, "source": "eastmoney_tabular"},
        "footnote": {
            "S_nr_yuan": 17_249_882.39,
            "S_nr_page": 232,
            "C_yuan": 0.0,
            "C_page": 21,
            "A_yuan": 0.0,
            "A_page": 202,
            "pl_grant_total_yuan": 18_722_364.26,
            "pl_grant_page": 230,
            "policy_text": "开发阶段满足资本化条件",
            "policy_page": 135,
            "inquiry_text": "无",
        },
        "restate": {
            "P": -197_188_000,
            "P_star": -214_437_882.39,
            "D_S": 0.087,
            "D_S_R": 0.025,
            "kappa": 0.0,
            "rho_star": 0.548,
            "D_S_distorted": True,
            "A_applied": 0.0,
            "A_accepted": True,
        },
        "checker": {"是否阻断": False, "待人工": [], "结论已核对": True},
        "citations": [],
        "synthesis": "安路科技2023年剔除后仍亏损，补助对收入影响有限，无资本化，研发投入很高。",
        "quality_review": "两项调整后仍为亏损，不得写成已核对通过。",
    }


def test_adjusted_table_uses_short_band_meanings():
    md = _to_markdown(_anluo_payload())
    assert "| 项目 | 数值 | 来源 | 用途 |" in md
    assert "| 项目 | 抽取值 | 计入还原 | 来源 | 状态 |" in md
    assert "### 综合判断" not in md
    assert "综合判断：" not in md
    assert md.index("## 基础数据") < md.index("## 政府补助审查") < md.index("## 研发资本化审查")
    assert md.index("## 研发资本化审查") < md.index("## 综合调整结果") < md.index("## 年报问询")
    assert md.index("## 研发资本化审查") < md.index("## 综合调整结果") < md.index("## 年报问询")
    assert "资本化政策：" in md
    assert md.index("资本化政策：") < md.index("## 综合调整结果")
    assert md.index("## 年报问询") < md.index("## 关键事实与来源")
    assert md.index("## 关键事实与来源") < md.index("## 盈利质量审查")
    assert "## 调整项" not in md
    assert "## 项目级补助" not in md
    assert "## 调整后" not in md
    assert "\n## 资本化依据\n" not in md
    assert "### 资本化依据" not in md
    assert "资本化政策：" in md
    assert "本期判断：" not in md
    assert "### 本项结论" in md
    assert md.count("### 本项结论") == 2
    assert "本项结论：" not in md
    assert "研究阶段支出计入当期损益" in md
    assert "未摘到与补助或资本化有关的问询回复" not in md
    assert "## 年报问询" in md
    assert "## 核对状态" in md
    assert "核对状态：已通过｜无需人工核验" in md
    assert "程序核对通过，没有需要人工补看的抽取或对账问题" not in md
    assert "未披露与政府补助或研发资本化有关的问询及回复" in md
    assert "## 待人工核验" not in md
    assert "## 年报中的问询回复" not in md
    assert "不是检索全部监管问询" not in md
    assert "问询函：无" not in md
    assert "## 政策 / 问询" not in md
    assert "东方财富利润表" in md
    assert "eastmoney_tabular" not in md
    assert "## 盈利质量审查" in md
    assert "简要参考意见" not in md
    assert "不经模型" not in md
    assert "2023年报" in md
    assert "两项调整后仍为亏损" in md
    assert "研发投入很高" not in md
    assert "## 指标说明" not in md
    assert "## 事实出处" not in md
    assert "## 关键事实与来源" in md
    assert "其他备查：" not in md
    assert "其他相关信息：" in md
    assert "备查、不计入还原" not in md
    assert "计入当期损益的政府补助" in md
    assert "| 非经常性补助 $S_{\\mathrm{nr}}$ | 1,725.0 万元 | 第 232 页 | 核心还原 |" in md
    assert "页码/含义" not in md
    assert "### 占账面比例" not in md
    assert "### 影响指标" not in md
    assert "### 核心调整指标" not in md
    assert "### 占研发 / 收入比例" not in md
    assert "调整后利润 $P^{\\ast}$" in md
    assert "资本化研发 / 研发投入 $\\kappa$" in md
    assert "## 调整前" not in md
    assert "## 基础数据" in md


def test_beicha_marks_deferred_measure_used():
    payload = _anluo_payload()
    payload["footnote"].update(
        {
            "asset_related_other_income_yuan": 6_038_775.06,
            "asset_related_other_income_page": 207,
            "deferred_transfer_yuan": 16_899_580.06,
            "deferred_page": 207,
        }
    )
    md = _to_markdown(payload)
    assert (
        "递延转入：603.9 万元（第 207 页；与资产相关计入其他收益；负债项目转入口径仅见事实出处）"
        in md
    )


def test_beicha_deferred_falls_back_to_liability_line():
    payload = _anluo_payload()
    payload["footnote"].update(
        {"deferred_transfer_yuan": 16_899_580.06, "deferred_page": 207}
    )
    md = _to_markdown(payload)
    assert "递延转入：1,690.0 万元（第 207 页）" in md


def test_fallback_synthesis_uses_table_bands():
    facts = synthesis_facts(
        code="688107",
        year=2023,
        name="安路科技",
        totals={"P": -197_188_000, "R": 700_786_000, "E": 384_159_000},
        restate={
            "P": -197_188_000,
            "S_nr": 17_249_882.39,
            "C": 0.0,
            "P_star": -214_437_882.39,
            "D_S": 0.087,
            "D_S_R": 0.025,
            "kappa": 0.0,
            "rho_star": 0.548,
            "D_S_distorted": True,
            "A_accepted": True,
        },
        pending_names=["资本化摊销"],
        footnote={"pl_grant_total_yuan": 18_722_364.26},
    )
    table = fallback_table_synthesis(facts)
    assert "核心结论" in table
    assert "仍为亏损" in table
    assert "缩小了亏损" in table
    assert "本期研发支出均费用化" not in table
    assert "本期未发生研发支出资本化" in table
    assert "因此不存在因研发资本化导致的当期费用确认后移" not in table
    assert "自身经营" not in table
    assert "试算" in table
    text = fallback_synthesis(facts)
    assert "安路科技（688107）2023年报" in text
    assert "两项调整后仍为亏损" in text
    assert "调整后利润" in text
    assert "本期研发支出均费用化" not in text
    assert "本期未发生研发支出资本化" in text
    assert "不得写成已核对通过" in text
    assert "自身经营" not in text
    assert "自身没有赚到钱" not in text
    assert "投入尚未被收入覆盖" not in text


def test_workpaper_strips_leaked_facts_json():
    payload = _anluo_payload()
    payload["quality_review"] = (
        "整体判断：两项调整后仍为亏损。\n"
        "事实：{\"公司\": \"安路科技（688107）2025年报\", \"judgment\": {\"grant\": {\"core_impact\": \"limited\"}}}"
    )
    md = _to_markdown(payload)
    assert "整体判断：两项调整后仍为亏损。" in md
    assert "事实：" not in md
    assert '"judgment"' not in md
    assert "core_impact" not in md
    assert strip_leaked_payload(payload["quality_review"]).endswith("仍为亏损。")


def test_synthesis_rejects_wrong_restated_profit():
    facts = synthesis_facts(
        code="688107",
        year=2023,
        name="安路科技",
        totals={"P": -197_188_000, "R": 700_786_000},
        restate={
            "P": -197_188_000,
            "P_star": -214_437_882.39,
            "D_S_R": 0.025,
        },
        pending_names=[],
    )
    bad = "安路科技还原利润为-19,718.8万元，补助影响不大。"
    good = "自身仍亏损，还原利润-21,443.8万元，补助改变不了方向。"
    assert synthesis_numbers_ok(bad, facts) is False
    assert synthesis_numbers_ok(good, facts) is True


def _jimi_like_facts() -> dict:
    return synthesis_facts(
        code="688696",
        year=2025,
        name="极米科技",
        totals={"P": 133_170_331.94, "R": 3_467_484_106.01, "E": 400_389_951.31},
        restate={
            "P": 133_170_331.94,
            "S_nr": 22_872_811.93,
            "S_pl": 91_501_456.78,
            "C": 0.0,
            "P_star": 110_297_520.01,
            "P_star_pl": 41_668_875.16,
            "D_S": 0.17175606305693797,
            "D_S_R": 0.006596371095214483,
            "D_pl": 91_501_456.78 / 133_170_331.94,
            "D_def": 29_136_652.32 / 133_170_331.94,
            "kappa": 0.0,
            "rho_star": 0.11546987356510907,
            "D_S_distorted": False,
            "A_accepted": True,
        },
        pending_names=[],
        footnote={
            "pl_grant_total_yuan": 91_501_456.78,
            "S_nr_yuan": 22_872_811.93,
            "deferred_balance_yuan": 760_050_625.49,
        },
    )


def test_workpaper_contains_contrast_block():
    payload = _anluo_payload()
    payload["totals"]["P"] = 133_170_331.94
    payload["footnote"].update(
        {
            "S_nr_yuan": 22_872_811.93,
            "pl_grant_total_yuan": 91_501_456.78,
            "asset_related_other_income_yuan": 29_136_652.32,
        }
    )
    payload["restate"].update(
        {
            "P": 133_170_331.94,
            "P_star": 110_297_520.01,
            "S_nr": 22_872_811.93,
            "S_pl": 91_501_456.78,
            "P_star_pl": 41_668_875.16,
            "D_S": 0.172,
            "D_S_distorted": False,
            "D_pl": 91_501_456.78 / 133_170_331.94,
            "D_def": 29_136_652.32 / 133_170_331.94,
        }
    )
    md = _to_markdown(payload)
    assert "## 政府补助审查" in md
    assert "## 研发资本化审查" in md
    assert md.index("## 政府补助审查") < md.index("## 研发资本化审查") < md.index("## 综合调整结果")
    assert "### 敏感性对照" not in md
    assert "对照利润" in md
    assert "### 本项结论" in md
    assert "本项结论：" not in md
    assert "不能混用" in md
    assert "对照只作敏感性观察" in md
    assert "较敏感" in md
    assert "不足以认定存在政府补助依赖" in md
    assert "计入当期损益的政府补助" in md
    assert "对照利润（同一套 $C$、$A$，扣除项改为计入损益补助）" not in md
    assert "对照利润（扣除计入损益补助，含 $C$、$A$）" not in md
    assert "递延收益—政府补助期末余额：未抽出，不推断" in md
    assert md.count("递延收益—政府补助期末余额") == 1
    assert "D_pl" not in md and "$D_{\\mathrm{pl}}$" not in md
    assert "备查：" not in md.replace("其他相关信息：", "")
    meaning = indicator_meanings(
        {"P_star": 1.0, "P": 10.0, "D_S": 0.05, "D_S_R": 0.01, "kappa": 0.0, "rho_star": 0.1, "D_pl": 0.69, "D_S_distorted": False},
        {"P": 10.0},
    )
    assert meaning["D_pl"].startswith("高")
    assert "对计入损益补助较为敏感" in meaning["D_pl"]
    assert "并非撑起" not in meaning["D_pl"]
    meaning_pl = indicator_meanings(
        {
            "P_star": 110_297_520.01,
            "P": 133_170_331.94,
            "D_S": 0.17,
            "D_S_R": 0.007,
            "kappa": 0.0,
            "rho_star": 0.11,
            "D_pl": 0.687,
            "D_def": 0.219,
            "P_star_pl": 41_668_875.16,
            "D_S_distorted": False,
        },
        {"P": 133_170_331.94},
    )
    assert "对照后仍为盈利" in meaning_pl["P_star_pl"]
    assert "21.9%" not in meaning_pl["D_def"]
    assert "不在核心还原扣除项" in meaning_pl["D_def"]
    assert "有一定支撑" not in meaning_pl["D_def"]


def test_fosun_like_skips_grant_contrast_table():
    payload = _anluo_payload()
    payload.update({"code": "600196", "year": 2025, "name": "复星医药"})
    payload["totals"]["P"] = 5_111_983_000
    payload["footnote"].update(
        {"S_nr_yuan": 154_940_000, "pl_grant_total_yuan": 169_803_000, "C_yuan": 1_900_000_000}
    )
    payload["restate"].update(
        {
            "P": 5_111_983_000,
            "S_nr": 154_940_000,
            "S_pl": 169_803_000,
            "C": 1_900_000_000,
            "P_star": 3_880_316_000,
            "D_S": 0.030,
            "D_S_distorted": False,
            "D_pl": 0.033,
            "kappa": 0.321,
        }
    )
    md = _to_markdown(payload)
    assert "### 敏感性对照" not in md
    assert "对照利润（扣除计入损益补助" not in md
    assert "## 研发资本化审查" in md
    assert md.index("资本化政策：") < md.index("## 综合调整结果")


def test_beicha_deferred_balance_when_extracted():
    payload = _anluo_payload()
    payload["footnote"]["deferred_balance_yuan"] = 760_000_000.0
    payload["footnote"]["deferred_balance_page"] = 238
    md = _to_markdown(payload)
    assert "递延收益—政府补助期末余额：76,000.0 万元（第 238 页）" in md


def test_beicha_unearned_grant_listed_separately():
    payload = _anluo_payload()
    payload["footnote"]["deferred_balance_yuan"] = 760_050_625.49
    payload["footnote"]["deferred_balance_page"] = 238
    payload["footnote"]["unearned_grant_yuan"] = 205_096_546.58
    payload["footnote"]["unearned_grant_page"] = 239
    md = _to_markdown(payload)
    assert "递延收益—政府补助期末余额：76,005.1 万元（第 238 页）" in md
    assert "尚未满足政府补助条件的款项：20,509.7 万元（第 239 页）" in md
    assert "不并入递延余额" in md


def test_fallback_jimi_layer2_not_only_zhongdeng():
    facts = _jimi_like_facts()
    assert facts["两套补助是否差一大截"] is True
    assert facts["计入损益占利润"].startswith("68.")
    assert "4,166.9" in facts["对照利润_万元"] or "4,167" in facts["对照利润_万元"]
    table = fallback_table_synthesis(facts)
    assert "核心结论" in table
    assert "11,029.8" in table
    assert "计入当期损益的政府补助合计" in table
    assert "占利润" in table
    assert "关注事项" in table
    assert "对照利润仍为正" in table
    assert "不改变核心还原" in table
    assert "还原仍只扣非经常" in table
    assert table.count("本期未发生研发支出资本化") == 1
    assert "自身经营" not in table
    assert "利润表政府补助" not in table
    assert "未发现资本化" not in table
    assert "本期未发生研发支出资本化" in table
    assert "76,005.1" in table
    assert "不据此推断未来利润" in table
    # must not cover layer-2 with only 并非撑起
    assert not (table.count("并非撑起") >= 1 and "还原仍只扣非经常" not in table)
    quality = fallback_synthesis(facts)
    assert "计入当期损益的政府补助合计" in quality
    assert "不改变核心还原" in quality
    assert "还原仍只扣非经常" in quality
    assert "11,029.8" in quality
    assert "自身经营" not in quality
    assert "不足以认定存在政府补助依赖" in quality
    assert "较敏感" in quality


def test_project_rounding_note_added_when_display_sum_differs():
    payload = _anluo_payload()
    payload["footnote"]["pl_grant_total_yuan"] = 91_501_456.78
    payload["footnote"]["grant_projects"] = [
        {"name": "项目A", "amount_yuan": 29_136_652.32, "page": 11},
        {"name": "项目B", "amount_yuan": 62_364_804.46, "page": 12},
    ]
    md = _to_markdown(payload)
    assert "注：项目行展示值之和与合计存在 0.1 万元差异，系展示值四舍五入造成。" in md
    assert "| 项目A | 2,913.7 万元 | 第 11 页 | 补助结构 |" in md


def test_page_references_normalized_in_citations():
    payload = _anluo_payload()
    payload["citations"] = ["p.11 研发投入情况表", "见 p241 附注", "第230页 政策"]
    md = _to_markdown(payload)
    assert "- 第 11 页 研发投入情况表" in md
    assert "- 见 第 241 页 附注" in md
    assert "第 230 页 计入当期损益的政府补助合计" in md
    assert "- 第 230 页 政策" not in md


def test_evidence_lines_include_source_amounts():
    payload = _anluo_payload()
    payload["footnote"].update(
        {
            "pl_grant_total_yuan": 91_501_456.78,
            "pl_grant_page": 241,
            "grant_projects": [
                {"name": "与资产相关", "amount_yuan": 29_136_652.32, "page": 241},
                {"name": "与收益相关", "amount_yuan": 62_364_804.46, "page": 241},
            ],
            "asset_related_other_income_yuan": 29_136_652.32,
            "asset_related_other_income_page": 239,
            "deferred_balance_yuan": 760_050_625.49,
            "deferred_balance_page": 239,
            "unearned_grant_yuan": 205_096_546.58,
            "unearned_grant_page": 203,
        }
    )
    payload["citations"] = ["第 241 页 计入当期损益的政府补助"]
    md = _to_markdown(payload)
    assert "第 11 页 非经常性损益：计入当期损益的政府补助（非经常口径）1,725.0 万元" not in md
    assert "第 232 页 非经常性损益：计入当期损益的政府补助（非经常口径）1,725.0 万元" in md
    assert "与资产相关 2,913.7 万元" in md
    assert "与收益相关 6,236.5 万元" in md
    assert "合计 9,150.1 万元" in md
    assert "递延收益—政府补助期末余额 76,005.1 万元" in md
    assert "尚未满足政府补助条件的款项 20,509.7 万元" in md
    assert md.count("第 241 页") >= 1
