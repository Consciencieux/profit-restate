"""金标准用例：固定年报片段与核定答案（2025）。

片段摘自 688696 / 600196 2025 年报对应页，数字为人工核定值。
仅验证抽取、核对、还原与底稿输出，不进入模型提示词。
薄金标准：递延余额真片段 + 极米端到端数字/枚举/关键章节；不锁 md 章节顺序散文与合规口号。
"""

from __future__ import annotations

import pytest

from profit_restate.agent.synthesis import (
    fallback_synthesis,
    fallback_table_synthesis,
    synthesis_facts,
)
from profit_restate.judgment import build_judgment
from profit_restate.restate import restate
from profit_restate.tools.table import find_deferred_grant_balance
from profit_restate.workpaper import _to_markdown

# ---------- 固定片段 ----------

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


def test_gold_deferred_balance_true_snippets():
    """复星行加总 + 极米跨页 + 极米附注题防误判。"""
    fuxing = find_deferred_grant_balance(_pages((262, FUXING_P262_LIAB)))
    assert fuxing["ok"]
    assert fuxing["measure"] == "deferred_income_rows"
    assert abs(fuxing["deferred_balance_yuan"] - 653_383_367.96) < 0.01
    # 6.57 亿负债合计与 3.84 亿重复加总都不是余额
    assert abs(fuxing["deferred_balance_yuan"] - 657_891_060.80) > 1.0
    assert abs(fuxing["deferred_balance_yuan"] - 384_373_629.04) > 1.0

    jimi_cross = find_deferred_grant_balance(
        _pages((238, JIMI_P238_HEAD), (239, JIMI_P239_BODY))
    )
    assert jimi_cross["ok"] and jimi_cross["page"] == 239
    assert jimi_cross["measure"] == "deferred_income_rows"
    assert abs(jimi_cross["deferred_balance_yuan"] - 760_050_625.49) < 0.01
    # 9.65 亿是含其他应付款的负债合计，禁止当余额
    assert abs(jimi_cross["deferred_balance_yuan"] - 965_147_172.07) > 1.0

    jimi_note = find_deferred_grant_balance(_pages((209, JIMI_P209_NOTE)))
    assert jimi_note["ok"] and jimi_note["page"] == 209
    assert jimi_note["measure"] == "deferred_income_grant"
    assert abs(jimi_note["deferred_balance_yuan"] - 760_050_625.49) < 0.01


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
        "_r": r,
        "_judgment": judgment,
        "_facts": facts,
    }


def test_gold_jimi_end_to_end():
    """极米端到端：还原数字、判断枚举、底稿关键数字与章节；不锁章节顺序散文与合规口号。"""
    payload = _jimi_gold_payload()
    r = payload.pop("_r")
    judgment = payload.pop("_judgment")
    facts = payload.pop("_facts")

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

    assert judgment.grant.sensitivity == "high"
    assert judgment.grant.show_sensitivity is True
    assert judgment.grant.core_impact == "limited"
    assert judgment.grant.dependence == "not_identifiable"
    assert judgment.capitalization.capitalization_level == "none"
    assert judgment.overall.verification_state == "verified"
    assert judgment.overall.direction_changed is False

    table = fallback_table_synthesis(facts)
    assert "核心结论" in table and "关注事项" in table
    assert "9,150.1" in table and "68.7%" in table and "4,166.9" in table
    assert "76,005.1" in table

    md = _to_markdown(payload)
    assert "| 调整后利润 $P^{\\ast}$ | 11,029.8 |" in md
    assert "17.2%" in md
    assert "68.7%" in md and "4,166.9" in md
    assert "76,005.1" in md and "20,509.7" in md
    assert "96,514.7" not in md
    assert "## 政府补助审查" in md and "## 研发资本化审查" in md
    assert "## 综合调整结果" in md and "## 关键事实与来源" in md
