"""核对器待人工说明应为中文书面语。"""

from __future__ import annotations

from profit_restate.checker import (
    blocked_from_checker_dict,
    check_pipeline,
    decide_amortization,
    item_name,
    pending_from_checker_dict,
)


def test_two_measures_and_missing_projects_not_pending():
    """两套口径差与无项目清单：不进待核验；仅两套差本身不降级。"""
    # 无项目清单 → 不进待核验；结论可已核对
    missing = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1e6,
            "S_nr_page": 10,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "pl_grant_total_yuan": 1e6,
            "grant_projects": [],
        },
        restate_ok=True,
    )
    names = " ".join(i.name for i in missing.pending_human)
    assert "项目级政府补助清单" not in names
    assert missing.conclusion_verified is True

    # 两套差 + 项目加总对不上：两套本身仍 pass，不进待核验
    mixed = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1_000_000.0,
            "S_nr_page": 10,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "pl_grant_total_yuan": 2_000_000.0,
            "grant_projects": [{"name": "某项", "amount_yuan": 1.0, "page": 1}],
        },
        restate_ok=True,
    )
    assert not any(i.name == "两套政府补助口径" for i in mixed.pending_human)
    hit = [i for i in mixed.items if i.name == "两套政府补助口径"]
    assert hit and hit[0].ok is True and hit[0].action == "pass"
    assert "两套不一致" in hit[0].detail

    # 仅两套口径差（无项目清单）：结论仍可已核对通过
    alone = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1_000_000.0,
            "S_nr_page": 10,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "pl_grant_total_yuan": 2_000_000.0,
            "grant_projects": [],
        },
        restate_ok=True,
    )
    assert alone.pending_human == []
    assert alone.conclusion_verified is True
    d = alone.to_dict()
    assert d["结论已核对"] is True
    assert d["是否阻断"] is False


def test_checker_chinese_keys_roundtrip():
    report = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1e6,
            "S_nr_page": 10,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "grant_projects": [],
        },
        restate_ok=True,
    )
    d = report.to_dict()
    assert "待人工" in d and "是否阻断" in d and "核对项" in d
    assert "pending_human" not in d and "blocked" not in d and "items" not in d
    assert d["是否阻断"] is False
    assert d["待人工"] == []
    assert "通过" in {i["处理"] for i in d["核对项"]}

    modern = {
        "核对项": [{"名称": "x", "是否通过": False, "说明": "d", "处理": "待人工"}],
        "待人工": [{"名称": "资本化摊销", "是否通过": False, "说明": "未披露", "处理": "待人工"}],
        "是否阻断": False,
    }
    pending = pending_from_checker_dict(modern)
    assert blocked_from_checker_dict(modern) is False
    assert item_name(pending[0]) == "资本化摊销"
    legacy = {"pending_human": [{"name": "旧键"}], "blocked": True}
    assert pending_from_checker_dict(legacy) == []
    assert blocked_from_checker_dict(legacy) is False


def test_amortization_equals_c_plus_e_pending_not_silently_zeroed():
    """A≈C+E → 独立待人工项；抽出保留；计入还原为 0（未采信）。"""
    c = 10_890_323.44
    e = 92_807_338.71
    a = c + e
    totals = {"P": -20_672_917.64, "R": 1_706_920_158.93, "E": e}
    footnote = {
        "S_nr_yuan": 50_444_662.25,
        "S_nr_page": 215,
        "C_yuan": c,
        "C_page": 31,
        "A_yuan": a,
        "A_page": 31,
        "pl_grant_total_yuan": 50_444_662.25,
        "grant_projects": [{"name": "某项", "amount_yuan": 1.0, "page": 178}],
    }
    report = check_pipeline(totals=totals, footnote=footnote, restate_ok=True)
    hit = [i for i in report.pending_human if i.name == "摊销疑似抽成研发投入合计"]
    assert hit
    assert "不加回" in hit[0].detail
    assert not any(i.name == "资本化摊销" and i.action == "pending_human" for i in report.items)
    dec = decide_amortization(footnote, totals)
    assert dec.accepted is False
    assert dec.reject_reason == "looks_like_rd_total"
    assert dec.extracted == a
    assert dec.applied == 0.0


def test_amortization_near_c_plus_e_within_relative_tol():
    """相对 0.1% 内也应触发（不只 1 元）。"""
    c = 10_000_000.0
    e = 90_000_000.0
    c_plus_e = c + e
    a = c_plus_e * 1.0005  # 0.05% off — within 0.1%
    totals = {"P": 1e8, "R": 5e8, "E": e}
    footnote = {
        "S_nr_yuan": 1e6,
        "C_yuan": c,
        "A_yuan": a,
        "pl_grant_total_yuan": 1e6,
        "grant_projects": [{"name": "某项", "amount_yuan": 1.0, "page": 1}],
    }
    dec = decide_amortization(footnote, totals)
    assert dec.reject_reason == "looks_like_rd_total"
    report = check_pipeline(totals=totals, footnote=footnote, restate_ok=True)
    assert any(i.name == "摊销疑似抽成研发投入合计" for i in report.pending_human)


def test_amortization_missing_separate_from_misextract():
    totals = {"P": 1e8, "R": 5e8, "E": 1e7}
    footnote = {
        "S_nr_yuan": 1e6,
        "C_yuan": 2e6,
        "A_yuan": None,
        "pl_grant_total_yuan": 1e6,
        "grant_projects": [{"name": "某项", "amount_yuan": 1.0, "page": 1}],
    }
    report = check_pipeline(totals=totals, footnote=footnote, restate_ok=True)
    hit = [i for i in report.pending_human if i.name == "资本化摊销"]
    assert hit
    assert "不加回" in hit[0].detail
    assert not any("疑似" in i.name for i in report.pending_human)


def test_amortization_real_value_passes():
    totals = {"P": 1e8, "R": 5e8, "E": 1e7}
    footnote = {
        "S_nr_yuan": 1e6,
        "C_yuan": 2e6,
        "A_yuan": 500_000.0,
        "A_page": 30,
        "pl_grant_total_yuan": 1e6,
        "grant_projects": [{"name": "某项", "amount_yuan": 1.0, "page": 1}],
    }
    report = check_pipeline(totals=totals, footnote=footnote, restate_ok=True)
    assert not any(i.action == "pending_human" and "摊销" in i.name for i in report.items)
    dec = decide_amortization(footnote, totals)
    assert dec.accepted is True
    assert dec.applied == 500_000.0


def test_amortization_larger_than_c_plus_e_not_flagged():
    """摊销可以大于当年 C+E，不得仅因「很大」报警。"""
    totals = {"P": 1e8, "R": 5e8, "E": 1e7}
    footnote = {
        "S_nr_yuan": 1e6,
        "C_yuan": 2e6,
        "A_yuan": 50_000_000.0,  # >> C+E
        "pl_grant_total_yuan": 1e6,
        "grant_projects": [{"name": "某项", "amount_yuan": 1.0, "page": 1}],
    }
    dec = decide_amortization(footnote, totals)
    assert dec.accepted is True
    assert dec.applied == 50_000_000.0


def test_project_sum_mismatch_pending():
    report = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1_000_000.0,
            "S_nr_page": 10,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "pl_grant_total_yuan": 1_000_000.0,
            "grant_projects": [
                {"name": "甲", "amount_yuan": 100_000.0, "page": 1},
                {"name": "乙", "amount_yuan": 200_000.0, "page": 1},
            ],
        },
        restate_ok=True,
    )
    hit = [i for i in report.pending_human if i.name == "项目级补助明细加总"]
    assert hit
    assert report.conclusion_verified is False


def test_project_sum_matches_pl_total():
    report = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1_000_000.0,
            "S_nr_page": 10,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "pl_grant_total_yuan": 1_000_000.0,
            "grant_projects": [
                {"name": "与资产相关", "amount_yuan": 300_000.0, "page": 195},
                {"name": "与收益相关", "amount_yuan": 700_000.0, "page": 195},
            ],
        },
        restate_ok=True,
    )
    assert not any(i.name == "项目级补助明细加总" and i.action == "pending_human" for i in report.items)
    assert report.conclusion_verified is True


def test_rollforward_empty_accepts_zero_amortization():
    totals = {"P": 1e8, "R": 5e8, "E": 1e7}
    footnote = {
        "S_nr_yuan": 1e6,
        "S_nr_page": 10,
        "C_yuan": 2e6,
        "C_page": 20,
        "A_yuan": None,
        "A_to_intangible_yuan": 0.0,
        "A_to_pnl_yuan": 0.0,
        "pl_grant_total_yuan": 1e6,
        "grant_projects": [{"name": "某项", "amount_yuan": 1e6, "page": 1}],
    }
    dec = decide_amortization(footnote, totals)
    assert dec.accepted is True
    assert dec.applied == 0.0
    assert dec.reject_reason == "disclosed_zero"
    report = check_pipeline(totals=totals, footnote=footnote, restate_ok=True)
    assert not any(i.name == "资本化摊销" and i.action == "pending_human" for i in report.items)
    assert report.conclusion_verified is True


def test_policy_grant_text_pending_does_not_degrade():
    report = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1e6,
            "S_nr_page": 10,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "pl_grant_total_yuan": 1e6,
            "grant_projects": [{"name": "某项", "amount_yuan": 1e6, "page": 1}],
            "policy_text": "政府补助包括与资产相关和与收益相关的政府补助。采用总额法确认为递延收益。",
        },
        restate_ok=True,
    )
    assert any(i.name == "资本化政策疑似抽成补助政策" for i in report.pending_human)
    assert report.conclusion_verified is True


def test_missing_page_degrades():
    report = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1e6,
            "S_nr_page": None,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "pl_grant_total_yuan": 1e6,
            "grant_projects": [{"name": "某项", "amount_yuan": 1e6, "page": 1}],
        },
        restate_ok=True,
    )
    assert any(i.name == "非经常补助缺页码" for i in report.pending_human)
    assert report.conclusion_verified is False


def test_accepted_amortization_without_page_degrades():
    report = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1e6,
            "S_nr_page": 10,
            "C_yuan": 2e6,
            "C_page": 20,
            "A_yuan": 500_000.0,
            "pl_grant_total_yuan": 1e6,
            "grant_projects": [{"name": "某项", "amount_yuan": 1e6, "page": 1}],
        },
        restate_ok=True,
    )
    assert any(i.name == "摊销缺页码" for i in report.pending_human)
    assert report.conclusion_verified is False


def test_disclosed_zero_amortization_without_page_ok():
    report = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1e6,
            "S_nr_page": 10,
            "C_yuan": 2e6,
            "C_page": 20,
            "A_yuan": None,
            "A_rollforward_empty": True,
            "pl_grant_total_yuan": 1e6,
            "grant_projects": [{"name": "某项", "amount_yuan": 1e6, "page": 1}],
        },
        restate_ok=True,
    )
    assert not any(i.name == "摊销缺页码" for i in report.pending_human)
    assert report.conclusion_verified is True


def test_submit_mismatch_degrades():
    report = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1e6,
            "S_nr_page": 10,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "pl_grant_total_yuan": 1e6,
            "grant_projects": [{"name": "某项", "amount_yuan": 1e6, "page": 1}],
            "submit_mismatches": ["提交的非经常补助金额与 find_non_recurring_grant 结果不一致"],
        },
        restate_ok=True,
    )
    assert any(i.name == "提交与工具结果不符" for i in report.pending_human)
    assert report.conclusion_verified is False


def test_two_deferred_lines_not_pending():
    report = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1e6,
            "S_nr_page": 10,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "pl_grant_total_yuan": 1e6,
            "asset_related_other_income_yuan": 6_038_775.06,
            "deferred_transfer_yuan": 16_899_580.06,
            "grant_projects": [{"name": "某项", "amount_yuan": 1e6, "page": 1}],
        },
        restate_ok=True,
    )
    assert not any(i.name == "递延转入口径" for i in report.pending_human)
    assert report.conclusion_verified is True


def test_deferred_balance_page_rules():
    """缺整项不阻断；有金额无页码→待核验；有金额有页码→通过。"""
    base = {
        "S_nr_yuan": 1e6,
        "S_nr_page": 10,
        "C_yuan": 0.0,
        "C_page": 20,
        "A_yuan": 0.0,
        "pl_grant_total_yuan": 1e6,
        "grant_projects": [],
    }
    missing = check_pipeline(totals={"P": 1e8, "R": 5e8, "E": 1e7}, footnote=dict(base), restate_ok=True)
    assert not any("递延收益" in i.name for i in missing.pending_human)
    assert not any(i.name == "递延收益余额缺页码" for i in missing.items)
    assert missing.conclusion_verified is True
    assert missing.blocked is False

    no_page = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={**base, "deferred_balance_yuan": 760_000_000.0, "deferred_balance_page": None},
        restate_ok=True,
    )
    assert "递延收益余额缺页码" in [i.name for i in no_page.pending_human]
    assert no_page.conclusion_verified is False

    with_page = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={**base, "deferred_balance_yuan": 760_000_000.0, "deferred_balance_page": 238},
        restate_ok=True,
    )
    assert not any(i.name == "递延收益余额缺页码" for i in with_page.pending_human)
    hit = [i for i in with_page.items if i.name == "递延收益—政府补助期末余额"]
    assert hit and hit[0].ok is True
    assert with_page.conclusion_verified is True
