"""Fake statement pages for totals and label-near amounts."""

from __future__ import annotations

from profit_restate.sources.totals import _line_amount, _parse_income_statement
from profit_restate.tools.table import (
    extract_amount_near,
    find_pl_grant_total,
    find_rd_capitalization,
)


def test_income_statement_prefers_current_year_column():
    text = (
        "合并利润表\n"
        "项目 本期金额 上期金额\n"
        "营业收入 700,785,890.76 1,042,009,217.72\n"
        "利润总额 -197,187,674.35 59,827,952.76\n"
    )
    pages = [{"page": 90, "text": text}]
    out = _parse_income_statement(pages)
    assert out["R"] == 700_785_890.76
    assert out["P"] == -197_187_674.35


def test_income_statement_when_prior_year_column_comes_first():
    text = (
        "合并利润表\n"
        "项目 上期金额 本期金额\n"
        "营业收入 1,042,009,217.72 700,785,890.76\n"
        "利润总额 59,827,952.76 -197,187,674.35\n"
    )
    pages = [{"page": 90, "text": text}]
    out = _parse_income_statement(pages)
    assert out["R"] == 700_785_890.76
    assert out["P"] == -197_187_674.35


def test_line_amount_skips_small_page_numbers():
    text = "营业收入 12\n营业收入 700,785,890.76"
    assert _line_amount(text, ["营业收入"]) == 700_785_890.76


def test_extract_amount_near_uses_first_number_after_label():
    pages = [
        {
            "page": 10,
            "text": "计入当期损益的政府补助 17,249,882.39 30,114,338.75",
        }
    ]
    hit = extract_amount_near(pages, 10, "计入当期损益的政府补助")
    assert hit["ok"] is True
    assert hit["amount_yuan"] == 17_249_882.39
    assert hit["page"] == 10


def test_find_rd_empty_capex_row_is_zero():
    pages = [
        {
            "page": 17,
            "text": (
                "研发投入情况表\n"
                "本期费用化研发投入 114,493,874.45\n"
                "本期资本化研发投入为空\n"
                "研发投入合计 114,493,874.45\n"
            ),
        }
    ]
    hit = find_rd_capitalization(pages)
    assert hit["ok"] is True
    assert hit["C_yuan"] == 0.0
    assert hit["C_label"] == "资本化研发投入"


def test_find_rd_keeps_investment_row_amount():
    pages = [
        {
            "page": 58,
            "text": (
                "研发投入情况表\n"
                "资本化研发投入 1,899,700,374.25\n"
                "费用化研发投入 4,012,555,580.82\n"
            ),
        }
    ]
    hit = find_rd_capitalization(pages)
    assert hit["C_yuan"] == 1_899_700_374.25
    assert hit["C_label"] == "资本化研发投入"


def test_find_pl_prefers_asset_plus_benefit():
    pages = [
        {
            "page": 241,
            "text": (
                "计入当期损益的政府补助\n"
                "与资产相关 29,136,652.32\n"
                "与收益相关 62,364,804.46\n"
                "合计 9,150.00\n"
            ),
        }
    ]
    hit = find_pl_grant_total(pages)
    assert hit["ok"] is True
    assert hit["pl_grant_total_yuan"] == 29_136_652.32 + 62_364_804.46
    assert hit["pl_grant_sum_yuan"] == hit["pl_grant_total_yuan"]
    assert hit["page"] == 241


def test_find_pl_skips_deferred_rollforward_page():
    pages = [
        {
            "page": 170,
            "text": (
                "政府补助\n"
                "负债项目\n"
                "本期转入其他收益\n"
                "与资产相关 6,038,775.06\n"
                "与收益相关 10,860,805.00\n"
                "合计 16,899,580.06\n"
            ),
        },
        {
            "page": 176,
            "text": (
                "计入当期损益的政府补助\n"
                "与资产相关 8,000,000.00\n"
                "与收益相关 5,134,900.00\n"
                "合计 13,134,900.00\n"
            ),
        },
    ]
    hit = find_pl_grant_total(pages)
    assert hit["page"] == 176
    assert hit["pl_grant_total_yuan"] == 8_000_000.00 + 5_134_900.00


def test_find_pl_same_page_skips_liability_table_before_title():
    """同页先负债转入、后计入损益时，只取标题后的两行。"""
    pages = [
        {
            "page": 148,
            "text": (
                "2、涉及政府补助的负债项目\n"
                "与资产相关\n"
                "递延收益\n"
                "86,817,194.64\n"
                "与收益相关\n"
                "合计\n"
                "248,076,033.86\n"
                "3、计入当期损益的政府补助\n"
                "与资产相关\n"
                "11,012,132.30\n"
                "与收益相关\n"
                "9,986,604.40\n"
                "合计\n"
                "20,998,736.70\n"
                "十二、与金融工具相关的风险\n"
            ),
        }
    ]
    hit = find_pl_grant_total(pages)
    assert hit["page"] == 148
    assert hit["asset_related_yuan"] == 11_012_132.30
    assert hit["benefit_related_yuan"] == 9_986_604.40
    assert abs(hit["pl_grant_total_yuan"] - 20_998_736.70) < 0.01


def test_find_pl_two_rows_complete_before_distant_stop():
    """两行已齐备后远处才出现 stop 短语，仍取两行加总（主路径早停，不依赖截断）。"""
    text = (
        "3、计入当期损益的政府补助\n"
        "与资产相关\n"
        "3,000,000.00\n"
        "与收益相关\n"
        "1,500,000.00\n"
        "合计\n"
        "4,500,000.00\n"
    )
    text += "本段为无关叙述。" * 40
    text += (
        "\n十二、与金融工具相关的风险\n"
        "与资产相关\n"
        "99,000,000.00\n"
        "与收益相关\n"
        "88,000,000.00\n"
    )
    pages = [{"page": 200, "text": text}]
    hit = find_pl_grant_total(pages)
    assert hit["ok"] is True
    assert hit["page"] == 200
    assert hit["asset_related_yuan"] == 3_000_000.00
    assert hit["benefit_related_yuan"] == 1_500_000.00
    assert abs(hit["pl_grant_total_yuan"] - 4_500_000.00) < 0.01


def test_find_pl_skips_non_recurring_long_title():
    """非经常性损益长句「计入当期损益的政府补助，但与公司…」不作标题。"""
    pages = [
        {
            "page": 7,
            "text": (
                "计入当期损益的政府补助，但与公司正常经营业务密切相关、符合国家政策规定、\n"
                "16,367,369.01\n"
            ),
        },
        {
            "page": 8,
            "text": (
                "与资产相关且持续计入\n"
                "战略性新兴产业创新支撑工程项目\n"
                "270,000.00\n"
                "合计\n"
                "21,047,822.52\n"
            ),
        },
        {
            "page": 148,
            "text": (
                "3、计入当期损益的政府补助\n"
                "与资产相关\n"
                "11,012,132.30\n"
                "与收益相关\n"
                "9,986,604.40\n"
                "合计\n"
                "20,998,736.70\n"
            ),
        },
    ]
    hit = find_pl_grant_total(pages)
    assert hit["page"] == 148
    assert abs(hit["pl_grant_total_yuan"] - 20_998_736.70) < 0.01


def test_find_rd_yi_yuan_unit_scaled_to_yuan():
    pages = [
        {
            "page": 58,
            "text": (
                "研发投入情况表\n"
                "单位：亿元  币种：人民币\n"
                "本期费用化研发投入\n"
                "40.13\n"
                "本期资本化研发投入\n"
                "19.00\n"
                "研发投入合计\n"
                "59.13\n"
            ),
        }
    ]
    hit = find_rd_capitalization(pages)
    assert hit["C_yuan"] == 19.00 * 1e8
    assert hit["E_yuan"] == 40.13 * 1e8
    assert hit["unit"] == "亿元"
