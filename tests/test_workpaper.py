"""Workpaper markdown labels for restated indicators."""

from __future__ import annotations

from profit_restate.agent.synthesis import (
    strip_leaked_payload,
    synthesis_facts,
    synthesis_numbers_ok,
)
from profit_restate.checker import check_pipeline
from profit_restate.workpaper import _to_markdown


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


def test_adjusted_table_chapter_order():
    md = _to_markdown(_anluo_payload())
    assert (
        md.index("## 基础数据")
        < md.index("## 政府补助审查")
        < md.index("## 研发资本化审查")
        < md.index("## 综合调整结果")
        < md.index("## 年报问询")
        < md.index("## 关键事实与来源")
        < md.index("## 盈利质量审查")
    )


def test_beicha_deferred_transfer_measure_and_fallback():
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

    fallback = _anluo_payload()
    fallback["footnote"].update(
        {"deferred_transfer_yuan": 16_899_580.06, "deferred_page": 207}
    )
    md2 = _to_markdown(fallback)
    assert "递延转入：1,690.0 万元（第 207 页）" in md2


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


def test_contrast_shown_or_skipped_by_gate():
    shown = _anluo_payload()
    shown["totals"]["P"] = 133_170_331.94
    shown["footnote"].update(
        {
            "S_nr_yuan": 22_872_811.93,
            "pl_grant_total_yuan": 91_501_456.78,
            "asset_related_other_income_yuan": 29_136_652.32,
        }
    )
    shown["restate"].update(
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
    md = _to_markdown(shown)
    assert "| 敏感性对照 |" in md
    assert "### 敏感性对照" not in md

    skipped = _anluo_payload()
    skipped.update({"code": "600196", "year": 2025, "name": "复星医药"})
    skipped["totals"]["P"] = 5_111_983_000
    skipped["footnote"].update(
        {"S_nr_yuan": 154_940_000, "pl_grant_total_yuan": 169_803_000, "C_yuan": 1_900_000_000}
    )
    skipped["restate"].update(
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
    md2 = _to_markdown(skipped)
    assert "| 敏感性对照 |" not in md2


def test_beicha_deferred_balance_and_unearned_grant():
    payload = _anluo_payload()
    payload["footnote"]["deferred_balance_yuan"] = 760_050_625.49
    payload["footnote"]["deferred_balance_page"] = 238
    payload["footnote"]["unearned_grant_yuan"] = 205_096_546.58
    payload["footnote"]["unearned_grant_page"] = 239
    md = _to_markdown(payload)
    assert "递延收益—政府补助期末余额" in md and "76,005.1" in md
    assert md.count("递延收益—政府补助期末余额") == 2
    assert "尚未满足政府补助条件的款项" in md and "20,509.7" in md
    assert "不并入递延余额" in md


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
    assert "第 232 页 非经常性损益：计入当期损益的政府补助（非经常口径）1,725.0 万元" in md
    assert "与资产相关 2,913.7 万元" in md
    assert "与收益相关 6,236.5 万元" in md
    assert "合计 9,150.1 万元" in md
    assert "递延收益—政府补助期末余额 76,005.1 万元" in md
    assert "尚未满足政府补助条件的款项 20,509.7 万元" in md
    assert md.count("第 241 页") >= 1


def _blocked_md(footnote: dict) -> str:
    totals = {"P": 50_000_000.0, "R": 300_000_000.0, "E": 20_000_000.0, "source": "statement_parse"}
    report = check_pipeline(totals=totals, footnote=footnote, restate_ok=False)
    return _to_markdown({
        "code": "000001",
        "year": 2024,
        "name": "示例科技",
        "totals": totals,
        "footnote": footnote,
        "checker": report.to_dict(),
        "restate": None,
        "judgment": None,
        "citations": [],
    })


def test_blocked_md_lists_block_items_instead_of_passed():
    md = _blocked_md({"S_nr_yuan": None, "C_yuan": 0.0, "C_page": 20})
    assert "核对状态：核对阻断｜无法还原" in md
    assert "已通过" not in md
    assert "- **非经常性政府补助**：" in md
    assert "- **调整计算**：" in md
    assert "另有待人工核验事项" not in md
    assert "无法还原（输入不全）" in md


def test_blocked_md_also_lists_pending():
    md = _blocked_md({"S_nr_yuan": None, "C_yuan": None})
    assert "核对状态：核对阻断｜无法还原" in md
    assert "另有待人工核验事项" in md
    assert "- **本期资本化研发**：" in md
