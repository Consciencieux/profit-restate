"""金标准用例：固定年报片段与核定答案（2025）。

片段摘自 688696 / 600196 2025 年报对应页，数字为人工核定值。
仅验证抽取、核对、还原与底稿输出，不进入模型提示词。
"""

from __future__ import annotations

import pytest

from profit_restate.agent.loop import reconcile_submit
from profit_restate.agent.synthesis import (
    fallback_synthesis,
    fallback_table_synthesis,
    synthesis_facts,
)
from profit_restate.checker import check_pipeline
from profit_restate.judgment import build_judgment
from profit_restate.restate import restate
from profit_restate.tools.table import (
    find_deferred_grant_balance,
    find_non_recurring_grant,
    find_pl_grant_total,
    find_rd_capitalization,
)
from profit_restate.workpaper import _to_markdown

# ---------- 固定片段 ----------

JIMI_P267_SNR = (
    "二十、补充资料 1、当期非经常性损益明细表 √适用□不适用 单位：元币种：人民币 "
    "项目 金额 说明 非流动性资产处置损益，包括已计提资产减值准备的冲销部分 251,039.65 "
    "计入当期损益的政府补助，但与公司正常经营业务密切相关、符合国家政策规定、"
    "按照确定的标准享有、对公司损益产生持续影响的政府补助除外 22,872,811.93 "
    "除同公司正常经营业务相关的有效套期保值业务外，非金融企业持有金融资产和"
    "金融负债产生的公允价值变动损益以及处置金融资产和金融负债产生的损益 12,344,034.79"
)

JIMI_P29_RD = (
    "3、研发投入情况表 单位：元币种：人民币 本年度 上年度 变化幅度（%） "
    "费用化研发投入 400,389,951.31 367,648,581.69 8.91 "
    "资本化研发投入 研发投入合计 400,389,951.31 367,648,581.69 8.91 "
    "研发投入总额占营业收入比例（%） 11.55 10.80 "
    "研发投入资本化的比重（%）"
)

JIMI_P241_PL = (
    "3、计入当期损益的政府补助 √适用□不适用 单位：元币种：人民币 "
    "类型 本期发生额 上期发生额 与资产相关 29,136,652.32 29,136,652.32 "
    "与收益相关 62,364,804.46 59,085,620.76 合计 91,501,456.78 88,222,273.08 "
    "其他说明： 无 十二、与金融工具相关的风险"
)

JIMI_P238_HEAD = (
    "十一、政府补助 1、报告期末按应收金额确认的政府补助 □适用√不适用 "
    "未能在预计时点收到预计金额的政府补助的原因 □适用√不适用 "
    "2、涉及政府补助的负债项目 √适用□不适用"
)

JIMI_P239_BODY = (
    "单位：元币种：人民币 财务报 表项目 期初余 额 本期新 增补助 金额 "
    "本期计 入营业 外收入 金额 本期转 入其他 收益 本期其 他变动 期末余 额 "
    "与资产/ 收益相 关 "
    "递延收 益 777,488,2 77.81 29,136,65 2.32 748,351,6 25.49 与资产 相关 "
    "递延收 益 10,488,00 0.00 5,995,000 .00 4,784,000 .00 11,699,00 0.00 与收益 相关 "
    "其他应 付款 72,133,95 9.47 71,578,44 9.11 61,384,13 8.00 205,096,5 46.58 与收益 相关 "
    "合计 860,110,2 37.28 77,573,44 9.11 33,920,65 2.32 61,384,13 8.00 965,147,1 72.07"
)

JIMI_P209_NOTE = (
    "51、 递延收益\n递延收益情况 √适用 □不适用 单位：元币种：人民币 "
    "项目 期初余额 本期增加 本期减少 期末余额 形成原因 "
    "政府补 助 787,976,277.81 5,995,000.0 0 33,920,652. 32 760,050,625.49 "
    "合计 787,976,277.81 5,995,000.0 0 33,920,652. 32 760,050,625.49 "
    "其他说明： √适用□不适用"
)

FUXING_P11_SNR = (
    "非经常性损益项目和金额 √适用□不适用 单位：元币种：人民币 项目 金额 说明 "
    "非流动性资产处置损益，包括已计提资产减值准备的冲销部分 1,062,810,305.58 "
    "计入当期损益的政府补助，但与公司正常经营业务密切相关、符合国家政策规定、"
    "按照确定的标准享有、对公司损益产生持续影响的政府补助除外 154,940,119.96 "
    "除同公司正常经营业务相关的有效套期保值业务外 354,890,128.87"
)

FUXING_P58_RD = (
    "4、 研发投入 (1).研发投入情况表 √适用 □不适用 单位：亿元 币种：人民币 "
    "本期费用化研发投入 40.13 本期资本化研发投入 19.00 研发投入合计 59.13 "
    "研发投入总额占营业收入比例（%） 14.19 研发投入资本化的比重（%） 32.13"
)

FUXING_P262_LIAB = (
    "九、 政府补助 1. 按应收金额确认的政府补助 其他应收款年末余额中不包含应收政府补助款。 "
    "2. 涉及政府补助的负债项目 于2025年12月31日，涉及政府补助的负债项目如下： "
    "年初余额 本年新增 本年计入其他收益 年末余额 与资产/收 益相关 "
    "递延收益 461,379,236.64 81,503,300.67 (81,685,983.87 ) 461,196,553.44 资产相关 "
    "递延收益 196,511,824.16 83,791,889.19 (88,116,898.83 ) 192,186,814.52 收益相关 "
    "合计 657,891,060.80 165,295,189.86 (169,802,882.70 ) 653,383,367.96 "
    "3. 计入当期损益的政府补助 2025年 2024年 "
    "与资产相关的政府补助 计入其他收益 81,685,983.87 42,297,813.94 "
    "与收益相关的政府补助 计入其他收益 88,116,898.83 56,617,694.08 "
    "合计 169,802,882.70 98,915,508.02"
)


def _pages(*items: tuple[int, str]) -> list[dict]:
    return [{"page": page, "text": text} for page, text in items]


# ---------- 抽取字段 ----------


def test_gold_jimi_extract_fields():
    pages = _pages((267, JIMI_P267_SNR), (29, JIMI_P29_RD), (241, JIMI_P241_PL))
    snr = find_non_recurring_grant(pages)
    assert snr["ok"] and abs(snr["S_nr_yuan"] - 22_872_811.93) < 0.01
    assert snr["page"] == 267
    rd = find_rd_capitalization(pages)
    assert rd["ok"] and rd["C_yuan"] == 0.0
    assert abs(rd["E_yuan"] - 400_389_951.31) < 0.01
    pl = find_pl_grant_total(pages)
    assert pl["ok"] and abs(pl["pl_grant_total_yuan"] - 91_501_456.78) < 0.01
    assert abs(pl["asset_related_yuan"] - 29_136_652.32) < 0.01
    assert abs(pl["benefit_related_yuan"] - 62_364_804.46) < 0.01


def test_gold_fuxing_extract_fields():
    pages = _pages((11, FUXING_P11_SNR), (58, FUXING_P58_RD), (262, FUXING_P262_LIAB))
    snr = find_non_recurring_grant(pages)
    assert snr["ok"] and abs(snr["S_nr_yuan"] - 154_940_119.96) < 0.01
    assert snr["page"] == 11
    rd = find_rd_capitalization(pages)
    assert rd["ok"] and rd["unit"] == "亿元"
    assert abs(rd["C_yuan"] - 1_900_000_000.0) < 1.0
    assert abs(rd["E_yuan"] - 4_013_000_000.0) < 1.0
    pl = find_pl_grant_total(pages)
    assert pl["ok"] and abs(pl["pl_grant_total_yuan"] - 169_802_882.70) < 0.01


# ---------- 递延余额（复星不得用负债合计；极米题在上一页也能取） ----------


def test_gold_fuxing_deferred_rows_not_liability_total():
    hit = find_deferred_grant_balance(_pages((262, FUXING_P262_LIAB)))
    assert hit["ok"]
    assert hit["measure"] == "deferred_income_rows"
    assert abs(hit["deferred_balance_yuan"] - 653_383_367.96) < 0.01
    # 6.57 亿负债合计与 3.84 亿重复加总都不是余额
    assert abs(hit["deferred_balance_yuan"] - 657_891_060.80) > 1.0
    assert abs(hit["deferred_balance_yuan"] - 384_373_629.04) > 1.0


def test_gold_jimi_deferred_head_on_previous_page():
    hit = find_deferred_grant_balance(
        _pages((238, JIMI_P238_HEAD), (239, JIMI_P239_BODY))
    )
    assert hit["ok"] and hit["page"] == 239
    assert hit["measure"] == "deferred_income_rows"
    assert abs(hit["deferred_balance_yuan"] - 760_050_625.49) < 0.01
    # 9.65 亿是含其他应付款的负债合计，禁止当余额
    assert abs(hit["deferred_balance_yuan"] - 965_147_172.07) > 1.0


def test_gold_jimi_deferred_note_beats_false_positive():
    hit = find_deferred_grant_balance(_pages((209, JIMI_P209_NOTE)))
    assert hit["ok"] and hit["page"] == 209
    assert hit["measure"] == "deferred_income_grant"
    assert abs(hit["deferred_balance_yuan"] - 760_050_625.49) < 0.01


def test_gold_reconcile_rejects_liability_total():
    tool_log = [
        {
            "name": "find_deferred_grant_balance",
            "result": {
                "ok": True,
                "page": 239,
                "deferred_balance_yuan": 760_050_625.49,
            },
        }
    ]
    mismatches = reconcile_submit(
        {"deferred_balance_yuan": 965_147_172.07, "deferred_balance_page": 239},
        tool_log,
    )
    assert any("递延收益余额" in m for m in mismatches)


def test_gold_checker_balance_without_page_pending():
    report = check_pipeline(
        totals={"P": 133_170_331.94, "R": 3_467_484_106.01, "E": 400_389_951.31},
        footnote={
            "S_nr_yuan": 22_872_811.93,
            "S_nr_page": 267,
            "C_yuan": 0.0,
            "C_page": 29,
            "A_yuan": 0.0,
            "A_page": 231,
            "pl_grant_total_yuan": 91_501_456.78,
            "pl_grant_page": 241,
            "deferred_balance_yuan": 760_050_625.49,
        },
        restate_ok=True,
    )
    assert "递延收益余额缺页码" in " ".join(i.name for i in report.pending_human)


# ---------- 调整计算 ----------


def test_gold_restate_jimi():
    r = restate(
        P=133_170_331.94,
        S_nr=22_872_811.93,
        C=0.0,
        A=0.0,
        E=400_389_951.31,
        R=3_467_484_106.01,
        S_pl=91_501_456.78,
        Deferred_flow=29_136_652.32,
    )
    assert abs(r.P_star - 110_297_520.01) < 0.01
    assert r.D_S == pytest.approx(0.171756, abs=1e-5)
    assert r.D_S_R == pytest.approx(0.006596, abs=1e-5)
    assert r.kappa == 0.0
    assert r.rho_star == pytest.approx(0.115470, abs=1e-5)
    assert r.P_star_pl is not None
    assert abs(r.P_star_pl - 41_668_875.16) < 0.01
    assert r.D_pl is not None
    assert r.D_pl == pytest.approx(0.687101, abs=1e-5)
    assert r.D_def is not None
    assert r.D_def == pytest.approx(0.218792, abs=1e-5)


def test_gold_restate_fuxing():
    r = restate(
        P=5_111_983_263.87,
        S_nr=154_940_119.96,
        C=1_900_000_000.0,
        A=823_273_144.3,
        E=4_012_555_580.82,
        R=41_661_612_748.15,
        S_pl=169_802_882.70,
        Deferred_flow=81_685_983.87,
    )
    assert abs(r.P_star - 3_880_316_288.21) < 0.01
    # 对照口径与核心口径用同一套资本化调整
    assert r.P_star_pl is not None
    p_star_pl = r.P_star_pl
    assert abs(p_star_pl - 3_865_453_525.47) < 0.01
    assert abs(p_star_pl - (r.P - 169_802_882.70 - r.C + r.A)) < 0.01
    assert abs(p_star_pl - (r.P - 169_802_882.70)) > 1.0
    assert r.D_S == pytest.approx(0.030309, abs=1e-5)
    assert r.D_pl is not None
    assert r.D_pl == pytest.approx(0.033217, abs=1e-5)
    assert r.kappa == pytest.approx(0.321350, abs=1e-5)
    assert r.rho_star == pytest.approx(0.141919, abs=1e-5)


# ---------- 判断对象与两段文字 ----------


def test_gold_judgment_jimi_and_texts():
    r = restate(
        P=133_170_331.94,
        S_nr=22_872_811.93,
        C=0.0,
        A=0.0,
        E=400_389_951.31,
        R=3_467_484_106.01,
        S_pl=91_501_456.78,
        Deferred_flow=29_136_652.32,
    )
    judgment = build_judgment(
        restate=r.to_dict(),
        footnote={"deferred_balance_yuan": 760_050_625.49},
        pending=[],
        conclusion_verified=True,
    )
    assert judgment.grant.sensitivity == "high"
    assert judgment.grant.show_sensitivity is True
    assert judgment.grant.core_impact == "limited"
    assert judgment.grant.dependence == "not_identifiable"
    assert judgment.capitalization.capitalization_level == "none"
    assert judgment.overall.verification_state == "verified"
    assert judgment.overall.direction_changed is False

    facts = synthesis_facts(
        code="688696",
        year=2025,
        name="极米科技",
        totals={"P": 133_170_331.94, "R": 3_467_484_106.01, "E": 400_389_951.31},
        restate=r.to_dict(),
        pending_names=[],
        footnote={"deferred_balance_yuan": 760_050_625.49},
    )
    facts["_judgment"] = judgment
    facts["_deferred_balance_yuan"] = 760_050_625.49
    table = fallback_table_synthesis(facts)
    assert "核心结论" in table and "关注事项" in table
    assert "9,150.1" in table and "68.7%" in table and "4,166.9" in table
    assert "不改变核心还原" in table and "还原仍只扣非经常" in table
    assert "76,005.1" in table and "不据此推断未来利润" in table
    quality = fallback_synthesis(facts)
    assert "本期未发生研发支出资本化" in quality
    assert "966" not in quality and "96,514.7" not in quality


def test_gold_judgment_fuxing():
    r = restate(
        P=5_111_983_263.87,
        S_nr=154_940_119.96,
        C=1_900_000_000.0,
        A=823_273_144.3,
        E=4_012_555_580.82,
        R=41_661_612_748.15,
        S_pl=169_802_882.70,
        Deferred_flow=81_685_983.87,
    )
    judgment = build_judgment(restate=r.to_dict(), footnote={}, pending=[], conclusion_verified=True)
    assert judgment.grant.show_sensitivity is False
    assert judgment.grant.sensitivity == "low"
    assert judgment.capitalization.capitalization_level == "high"
    assert judgment.capitalization.expense_deferment == "present"
    assert judgment.capitalization.profit_impact == "material"
    assert judgment.capitalization.direction_changed is False


# ---------- 一页结果说明 ----------


def _jimi_gold_payload() -> dict:
    r = restate(
        P=133_170_331.94,
        S_nr=22_872_811.93,
        C=0.0,
        A=0.0,
        E=400_389_951.31,
        R=3_467_484_106.01,
        S_pl=91_501_456.78,
        Deferred_flow=29_136_652.32,
    )
    rest = r.to_dict()
    rest["A_extracted"] = 0.0
    rest["A_applied"] = 0.0
    rest["A_accepted"] = True
    footnote = {
        "S_nr_yuan": 22_872_811.93,
        "S_nr_page": 267,
        "C_yuan": 0.0,
        "C_page": 29,
        "A_yuan": 0.0,
        "A_page": 231,
        "pl_grant_total_yuan": 91_501_456.78,
        "pl_grant_page": 241,
        "asset_related_other_income_yuan": 29_136_652.32,
        "asset_related_other_income_page": 239,
        "deferred_balance_yuan": 760_050_625.49,
        "deferred_balance_page": 209,
        "unearned_grant_yuan": 205_096_546.58,
        "unearned_grant_page": 203,
        "grant_projects": [
            {"name": "与资产相关的政府补助", "amount_yuan": 29_136_652.32, "page": 241},
            {"name": "与收益相关的政府补助", "amount_yuan": 62_364_804.46, "page": 241},
        ],
        "policy_text": "研究阶段支出计入当期损益；开发阶段支出同时满足条件后资本化。",
        "policy_page": 149,
    }
    judgment = build_judgment(
        restate=rest,
        footnote=footnote,
        pending=[],
        conclusion_verified=True,
    )
    facts = synthesis_facts(
        code="688696",
        year=2025,
        name="极米科技",
        totals={"P": 133_170_331.94, "R": 3_467_484_106.01, "E": 400_389_951.31},
        restate=rest,
        pending_names=[],
        footnote=footnote,
    )
    facts["_judgment"] = judgment
    facts["_deferred_balance_yuan"] = 760_050_625.49
    return {
        "code": "688696",
        "year": 2025,
        "name": "极米科技",
        "totals": {
            "P": 133_170_331.94,
            "R": 3_467_484_106.01,
            "E": 400_389_951.31,
            "source": "eastmoney_tabular",
        },
        "footnote": footnote,
        "restate": rest,
        "checker": {"是否阻断": False, "待人工": [], "结论已核对": True},
        "judgment": judgment.to_dict(),
        "citations": [],
        "synthesis": fallback_table_synthesis(facts),
        "quality_review": fallback_synthesis(facts),
    }


def test_gold_workpaper_jimi_layout_and_numbers():
    md = _to_markdown(_jimi_gold_payload())
    assert "核对状态：已通过｜无需人工核验" in md
    assert "| 调整后利润 $P^{\\ast}$ | 11,029.8 |" in md
    assert "非经常性补助 / 利润 $D_{S}$ | 17.2%" in md
    assert "宽口径下计入当期损益的政府补助占利润 68.7%" in md
    assert "对照利润仍为正（4,166.9万元）" in md
    assert "本期资本化研发为 0" in md
    assert "本期未发生研发支出资本化，因此不存在因研发资本化导致的当期费用确认后移" in md
    assert "第 267 页 非经常性损益" in md
    assert "递延收益—政府补助期末余额：76,005.1 万元（第 209 页）" in md
    assert "尚未满足政府补助条件的款项：20,509.7 万元（第 203 页）" in md
    assert "0.1 万元差异" in md
    assert "96,514.7" not in md
    assert "## 政府补助审查" in md and "## 研发资本化审查" in md
    assert "## 综合调整结果" in md and "## 关键事实与来源" in md
    assert "综合判断：" not in md
