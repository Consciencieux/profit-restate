"""Workpaper markdown labels for restated indicators."""

from __future__ import annotations

from profit_restate.agent.synthesis import (
    fallback_synthesis,
    fallback_table_synthesis,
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
    assert "含义" in md
    assert "当期自身经营未实现盈利" in md
    assert "不能判断对补助依赖高低" in md
    assert "不高。非经常补助不是收入的主要来源" in md
    assert "无资本化" in md
    assert "很高。高强度研发与当期亏损同时存在" in md
    assert "### 综合判断" not in md
    assert "综合判断：" in md
    assert md.index("## 调整项") < md.index("## 项目级补助") < md.index("## 调整后")
    assert md.index("## 调整后") < md.index("综合判断：") < md.index("## 待人工核验")
    assert md.index("## 待人工核验") < md.index("## 资本化依据")
    assert md.index("## 资本化依据") < md.index("## 年报中的问询回复") < md.index("## 事实出处")
    assert md.index("## 事实出处") < md.index("## 盈利质量审查")
    assert "## 资本化依据" in md
    assert "摘自年报第135页" in md
    assert "开发阶段满足资本化条件" in md
    assert "未摘到与补助或资本化有关的问询回复" not in md
    assert "## 年报中的问询回复" in md
    assert "不是检索全部监管问询" not in md
    assert "问询函：无" not in md
    assert "## 政策 / 问询" not in md
    assert "东方财富利润表" in md
    assert "eastmoney_tabular" not in md
    assert "## 盈利质量审查" in md
    assert "简要参考意见" not in md
    assert "## 调整前" in md
    assert "不经模型" not in md
    assert "2023年报" in md
    assert "研发投入很高" in md
    assert "两项调整后仍为亏损" in md
    assert "## 指标说明" not in md
    assert "## 事实出处" in md
    assert "另列" not in md
    assert "备查：" in md
    assert "备查、不计入还原" not in md
    assert "计入损益补助合计：1,872.2 万元（第230页）；不计入还原" in md
    assert "非经常补助：1,725.0 万元（第232页）；还原用此口径" in md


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
        "递延转入：603.9 万元（207；与资产相关计入其他收益；负债项目转入口径仅见事实出处）"
        in md
    )


def test_beicha_deferred_falls_back_to_liability_line():
    payload = _anluo_payload()
    payload["footnote"].update(
        {"deferred_transfer_yuan": 16_899_580.06, "deferred_page": 207}
    )
    md = _to_markdown(payload)
    assert "递延转入：1,690.0 万元（207）" in md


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
    assert "自身经营未实现盈利" in table
    assert "缩小了亏损" in table
    assert "当期消化" in table
    assert "试算" in table
    text = fallback_synthesis(facts)
    assert "安路科技（688107）2023年报" in text
    assert "两项调整后仍为亏损" in text
    assert "还原利润" in text
    assert "未资本化" in text
    assert "研发投入强度" in text
    assert "不得写成已核对通过" in text
    assert "自身没有赚到钱" not in text
    assert "投入尚未被收入覆盖" not in text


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
            "deferred_balance_yuan": None,
        },
    )


def test_workpaper_contains_contrast_block():
    payload = _anluo_payload()
    payload["restate"].update(
        {
            "S_pl": 18_722_364.26,
            "P_star_pl": -197_188_000 - 18_722_364.26,
            "D_pl": 18_722_364.26 / 197_188_000,
            "D_def": None,
        }
    )
    md = _to_markdown(payload)
    assert "### 补助依赖对照（不改变还原）" in md
    assert "计入损益/利润" in md
    assert "对照试算利润" in md
    assert "递延收益—政府补助期末余额：未抽出，不推断" in md
    assert "备查：" in md
    # D_pl meanings for high band
    meaning = indicator_meanings(
        {"P_star": 1.0, "P": 10.0, "D_S": 0.05, "D_S_R": 0.01, "kappa": 0.0, "rho_star": 0.1, "D_pl": 0.69, "D_S_distorted": False},
        {"P": 10.0},
    )
    assert "计入损益补助占利润一半以上" in meaning["D_pl"]
    assert "并非撑起" not in meaning["D_pl"]


def test_beicha_deferred_balance_when_extracted():
    payload = _anluo_payload()
    payload["footnote"]["deferred_balance_yuan"] = 760_000_000.0
    payload["footnote"]["deferred_balance_page"] = 238
    md = _to_markdown(payload)
    assert "递延收益—政府补助期末余额：76,000.0 万元（第238页）" in md


def test_fallback_jimi_layer2_not_only_zhongdeng():
    facts = _jimi_like_facts()
    assert facts["两套补助是否差一大截"] is True
    assert facts["计入损益占利润"].startswith("68.")
    assert "4,166.9" in facts["对照利润_万元"] or "4,167" in facts["对照利润_万元"]
    table = fallback_table_synthesis(facts)
    assert "还原利润" in table
    assert "11,029.8" in table
    assert "利润表政府补助合计" in table
    assert "占利润" in table
    assert "经常性或递延摊入未扣" in table
    assert "还原仍只扣非经常" in table
    # must not cover layer-2 with only 并非撑起
    assert not (table.count("并非撑起") >= 1 and "还原仍只扣非经常" not in table)
    quality = fallback_synthesis(facts)
    assert "利润表政府补助合计" in quality
    assert "还原仍只扣非经常" in quality
    assert "11,029.8" in quality
