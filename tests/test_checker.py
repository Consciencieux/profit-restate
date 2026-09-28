"""核对器待人工说明应为中文书面语。"""

from __future__ import annotations

from profit_restate.checker import (
    blocked_from_checker_dict,
    check_pipeline,
    decide_amortization,
    item_name,
    pending_from_checker_dict,
)


def test_missing_grant_projects_not_pending():
    report = check_pipeline(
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
    names = " ".join(i.name for i in report.pending_human)
    assert "项目级政府补助清单" not in names
    assert report.conclusion_verified is True


def test_two_measures_not_pending_still_pass_item():
    """两套口径差不进待核验；核对项为通过说明；结论不单独降级。"""
    report = check_pipeline(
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
    assert not any(i.name == "两套政府补助口径" for i in report.pending_human)
    hit = [i for i in report.items if i.name == "两套政府补助口径"]
    assert hit
    assert hit[0].ok is True
    assert hit[0].action == "pass"
    assert "两套不一致" in hit[0].detail
    assert "不作改数凑平" in hit[0].detail
    assert "不得写成已核对通过" not in hit[0].detail
    assert "1,000,000" not in hit[0].detail
    assert "2,000,000" not in hit[0].detail
    # 另有项目级加总对不上，故结论仍可能降级；仅两套差本身不降级见下例



def test_to_dict_uses_chinese_keys():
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
    assert "待人工" in d
    assert "是否阻断" in d
    assert "核对项" in d
    assert "pending_human" not in d
    assert "blocked" not in d
    assert "items" not in d
    assert d["是否阻断"] is False
    assert d["待人工"] == []
    actions = {i["处理"] for i in d["核对项"]}
    assert "通过" in actions


def test_checker_dict_chinese_keys_only():
    modern = {
        "核对项": [{"名称": "x", "是否通过": False, "说明": "d", "处理": "待人工"}],
        "待人工": [{"名称": "资本化摊销", "是否通过": False, "说明": "未披露", "处理": "待人工"}],
        "是否阻断": False,
    }
    pending = pending_from_checker_dict(modern)
    assert blocked_from_checker_dict(modern) is False
    assert item_name(pending[0]) == "资本化摊销"
    # Legacy English keys are ignored (no dual-read).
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
    assert "研发投入合计" in hit[0].detail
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


def test_two_grant_measures_alone_does_not_degrade_conclusion():
    """仅两套口径差：不进待核验，结论仍可已核对通过。"""
    report = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1_000_000.0,
            "S_nr_page": 10,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "pl_grant_total_yuan": 2_000_000.0,
            "grant_projects": [],  # 无项目清单 → 无加总待核验
        },
        restate_ok=True,
    )
    assert not any(i.name == "两套政府补助口径" for i in report.pending_human)
    assert report.pending_human == []
    assert report.conclusion_verified is True
    d = report.to_dict()
    assert d["结论已核对"] is True
    assert d["是否阻断"] is False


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



def test_deferred_balance_missing_not_pending():
    """缺递延余额整项：不阻断、不进待核验、不降级。"""
    report = check_pipeline(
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
    assert not any("递延收益" in i.name for i in report.pending_human)
    assert not any(i.name == "递延收益余额缺页码" for i in report.items)
    assert report.conclusion_verified is True
    assert report.blocked is False


def test_deferred_balance_without_page_pending():
    report = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1e6,
            "S_nr_page": 10,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "deferred_balance_yuan": 760_000_000.0,
            "deferred_balance_page": None,
            "pl_grant_total_yuan": 1e6,
            "grant_projects": [],
        },
        restate_ok=True,
    )
    names = [i.name for i in report.pending_human]
    assert "递延收益余额缺页码" in names
    assert report.conclusion_verified is False


def test_deferred_balance_with_page_pass():
    report = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1e6,
            "S_nr_page": 10,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "deferred_balance_yuan": 760_000_000.0,
            "deferred_balance_page": 238,
            "pl_grant_total_yuan": 1e6,
            "grant_projects": [],
        },
        restate_ok=True,
    )
    assert not any(i.name == "递延收益余额缺页码" for i in report.pending_human)
    hit = [i for i in report.items if i.name == "递延收益—政府补助期末余额"]
    assert hit and hit[0].ok is True
    assert report.conclusion_verified is True
