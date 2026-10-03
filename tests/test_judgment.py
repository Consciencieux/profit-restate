"""Deterministic review-judgment enums (not prose)."""

from __future__ import annotations

import pytest

from profit_restate.judgment import (
    CORE_MATERIAL_DS,
    SENSITIVITY_HIGH_D_PL,
    build_judgment,
    grant_contrast_material,
    render_grant_item,
    render_quality_review,
    render_table_synthesis,
)


def _jimi_restate() -> dict:
    return {
        "P": 133_170_331.94,
        "S_nr": 22_872_811.93,
        "S_pl": 91_501_456.78,
        "C": 0.0,
        "A_applied": 0.0,
        "P_star": 110_297_520.01,
        "P_star_pl": 41_668_875.16,
        "D_S": 0.17175606305693797,
        "D_pl": 91_501_456.78 / 133_170_331.94,
        "kappa": 0.0,
        "E": 400_389_951.31,
        "R": 3_467_484_106.01,
    }


def _fosun_restate() -> dict:
    return {
        "P": 5_111_983_000,
        "S_nr": 154_940_000,
        "S_pl": 169_803_000,
        "C": 1_900_000_000,
        "A_applied": 823_273_000,  # placeholder if present; test isolates C/P
        "P_star": 3_880_316_000,
        "D_S": 0.030,
        "D_pl": 0.033,
        "kappa": 0.321,
        "E": 1_900_000_000 / 0.321 - 1_900_000_000,
    }


def test_jimi_grant_sensitive_not_dependent():
    r = _jimi_restate()
    f = {"S_nr_yuan": r["S_nr"], "pl_grant_total_yuan": r["S_pl"], "C_yuan": 0.0}
    assert grant_contrast_material(r, f) is True
    j = build_judgment(restate=r, footnote=f, pending=[], conclusion_verified=True)
    assert j.grant.core_direction == "unchanged"
    assert j.grant.core_impact == "limited"
    assert r["D_S"] < CORE_MATERIAL_DS
    assert r["D_pl"] >= SENSITIVITY_HIGH_D_PL
    assert j.grant.sensitivity == "high"
    assert j.grant.dependence == "not_identifiable"
    assert j.grant.show_sensitivity is True
    assert j.capitalization.capitalization_level == "none"
    assert j.capitalization.expense_deferment == "none"
    assert j.capitalization.profit_impact == "none"
    assert j.capitalization.direction_changed is False
    assert j.overall.direction_changed is False
    assert "grant_sensitivity" in j.overall.attention_items
    assert "grant_dependence" not in j.overall.attention_items
    assert j.overall.verification_state == "verified"


def test_contrast_display_is_not_sensitivity_judgment():
    r = {
        "P": 100.0,
        "S_nr": 10.0,
        "S_pl": 25.0,
        "D_S": 0.10,
        "D_pl": 0.25,
        "C": 0.0,
        "P_star": 90.0,
        "P_star_pl": 75.0,
    }
    assert grant_contrast_material(r, {}) is True
    j = build_judgment(restate=r, footnote={})
    assert j.grant.show_sensitivity is True
    assert j.grant.sensitivity == "low"
    assert j.grant.dependence == "not_identifiable"


def test_strong_dependence_requires_near_zero_or_loss_after_pl():
    r = {
        "P": 100.0,
        "S_nr": 20.0,
        "S_pl": 80.0,
        "D_S": 0.20,
        "D_pl": 0.80,
        "C": 0.0,
        "A_applied": 0.0,
        "P_star": 80.0,
        "P_star_pl": 2.0,
    }
    j = build_judgment(restate=r, footnote={})
    assert j.grant.sensitivity == "high"
    assert j.grant.dependence == "strong"
    flipped = dict(r)
    flipped["P_star_pl"] = 40.0
    j2 = build_judgment(restate=flipped, footnote={})
    assert j2.grant.dependence == "not_identifiable"


def test_fosun_capex_degree_and_profit_impact_split():
    r = _fosun_restate()
    j = build_judgment(restate=r, footnote={"C_yuan": r["C"]})
    assert j.grant.core_impact == "limited"
    assert j.grant.sensitivity == "low"
    assert j.grant.show_sensitivity is False
    assert j.capitalization.capitalization_level == "high"
    assert j.capitalization.expense_deferment == "present"
    assert j.capitalization.profit_impact == "material"
    assert j.capitalization.direction_changed is False
    assert "capex_deferment" in j.overall.attention_items


def test_capex_unusable_when_profit_nonpositive():
    r = {"P": -10_000_000.0, "C": 2_000_000.0, "A_applied": 0.0, "kappa": 0.2, "E": 8_000_000.0}
    j = build_judgment(restate=r, footnote={"C_yuan": 2_000_000.0})
    assert j.capitalization.profit_impact == "unusable_base"
    assert j.capitalization.expense_deferment == "present"


@pytest.mark.parametrize(
    "case,restate,pending,verified,api,needles",
    [
        (
            "loss",
            {
                "P": -10_000_000.0,
                "S_nr": 1_000_000.0,
                "S_pl": 1_200_000.0,
                "D_S": 0.1,
                "D_pl": 0.12,
                "C": 0.0,
                "P_star": -11_000_000.0,
            },
            [],
            True,
            "grant",
            ("占亏损规模", "仍为亏损"),
        ),
        (
            "low_sens",
            {
                "P": 100_000_000.0,
                "S_nr": 1_000_000.0,
                "S_pl": 2_000_000.0,
                "D_S": 0.01,
                "D_pl": 0.02,
                "C": 0.0,
                "P_star": 99_000_000.0,
                "P_star_pl": 98_000_000.0,
            },
            [],
            True,
            "grant",
            ("不敏感",),
        ),
        (
            "trial",
            {
                "P": 100_000_000.0,
                "S_nr": 1_000_000.0,
                "S_pl": 2_000_000.0,
                "D_S": 0.01,
                "D_pl": 0.02,
                "C": 0.0,
                "P_star": 99_000_000.0,
            },
            ["资本化摊销"],
            False,
            "table",
            ("以上为试算",),
        ),
    ],
)
def test_render_text_branch_guards(case, restate, pending, verified, api, needles):
    """Branch smoke for judgment/text render_* (loss / low-sens / pending trial)."""
    j = build_judgment(
        restate=restate, footnote={}, pending=pending, conclusion_verified=verified
    )
    if api == "grant":
        text = render_grant_item(j.grant)
    else:
        text = render_table_synthesis(j, title="测例", pending=pending)
    for needle in needles:
        assert needle in text, (case, needle, text)


def test_contrast_shown_below_high_is_not_called_insensitive():
    r = {
        "P": 100_000_000.0,
        "S_nr": 10_000_000.0,
        "S_pl": 30_000_000.0,
        "D_S": 0.10,
        "D_pl": 0.30,
        "C": 0.0,
        "P_star": 90_000_000.0,
        "P_star_pl": 70_000_000.0,
    }
    j = build_judgment(restate=r, footnote={}, pending=[], conclusion_verified=True)
    assert j.grant.sensitivity == "low" and j.grant.show_sensitivity is True
    item = render_grant_item(j.grant)
    review = render_quality_review(j, title="示例科技（000001）2024年报")
    for text in (item, review):
        assert "不敏感" not in text
        assert "未达到「较敏感」门槛" in text


def test_missing_or_zero_denominator_gives_no_conclusion():
    """分母缺失或为 0 时，判断层不得输出“影响有限/不敏感”这类结论。"""
    from profit_restate.judgment.core import judge_grant

    missing = judge_grant({"S_nr": 2_000_000.0, "S_pl": 2_000_000.0})
    assert missing.core_impact == "unknown"
    assert missing.sensitivity == "unknown"

    zero = judge_grant({"P": 0.0, "S_nr": 2_000_000.0, "S_pl": 2_000_000.0})
    assert zero.core_impact == "unknown"
    assert zero.sensitivity == "unknown"
    assert zero.metrics["D_S"] is None
    assert zero.metrics["D_pl"] is None

    normal = judge_grant({"P": 133_170_331.94, "S_nr": 22_872_811.93, "S_pl": 91_501_456.78})
    assert normal.sensitivity == "high"
    assert normal.metrics["D_pl"] is not None
