"""Fake statement pages for totals and label-near amounts."""

from __future__ import annotations

from profit_restate.sources.totals import _line_amount, _parse_income_statement
from profit_restate.tools.table import (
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
    out = _parse_income_statement([{"page": 90, "text": text}])
    assert out["R"] == 700_785_890.76
    assert out["P"] == -197_187_674.35


def test_income_statement_when_prior_year_column_comes_first():
    text = (
        "合并利润表\n"
        "项目 上期金额 本期金额\n"
        "营业收入 1,042,009,217.72 700,785,890.76\n"
        "利润总额 59,827,952.76 -197,187,674.35\n"
    )
    out = _parse_income_statement([{"page": 90, "text": text}])
    assert out["R"] == 700_785_890.76
    assert out["P"] == -197_187_674.35


def test_line_amount_skips_small_page_numbers():
    assert _line_amount("营业收入 12\n营业收入 700,785,890.76", ["营业收入"]) == 700_785_890.76


def test_find_rd_empty_capex_row_is_zero():
    pages = [{
        "page": 17,
        "text": (
            "研发投入情况表\n"
            "本期费用化研发投入 114,493,874.45\n"
            "本期资本化研发投入为空\n"
            "研发投入合计 114,493,874.45\n"
        ),
    }]
    hit = find_rd_capitalization(pages)
    assert hit["ok"] is True
    assert hit["C_yuan"] == 0.0


def test_find_rd_keeps_investment_row_amount():
    pages = [{
        "page": 58,
        "text": (
            "研发投入情况表\n"
            "资本化研发投入 1,899,700,374.25\n"
            "费用化研发投入 4,012,555,580.82\n"
        ),
    }]
    assert find_rd_capitalization(pages)["C_yuan"] == 1_899_700_374.25


def test_find_rd_yi_yuan_unit_scaled_to_yuan():
    pages = [{
        "page": 58,
        "text": (
            "研发投入情况表\n单位：亿元  币种：人民币\n"
            "本期费用化研发投入\n40.13\n"
            "本期资本化研发投入\n19.00\n"
            "研发投入合计\n59.13\n"
        ),
    }]
    hit = find_rd_capitalization(pages)
    assert hit["C_yuan"] == 19.00 * 1e8
    assert hit["E_yuan"] == 40.13 * 1e8
    assert hit["unit"] == "亿元"


def test_find_pl_asset_benefit_sum_and_stop_reject():
    ok_pages = [{
        "page": 241,
        "text": (
            "计入当期损益的政府补助\n"
            "与资产相关 29,136,652.32\n"
            "与收益相关 62,364,804.46\n"
            "合计 9,150.00\n"
        ),
    }]
    hit = find_pl_grant_total(ok_pages)
    assert hit["ok"] is True
    assert hit["pl_grant_total_yuan"] == 29_136_652.32 + 62_364_804.46
    assert hit["page"] == 241

    bad_pages = [{
        "page": 50,
        "text": (
            "计入当期损益的政府补助\n与资产相关\n3,000,000.00\n"
            "十二、与金融工具相关的风险\n与收益相关\n99,000,000.00\n"
        ),
    }]
    assert find_pl_grant_total(bad_pages)["ok"] is False


def test_find_pl_skips_wrong_titles():
    rollforward = [
        {
            "page": 170,
            "text": (
                "政府补助\n负债项目\n本期转入其他收益\n"
                "与资产相关 6,038,775.06\n与收益相关 10,860,805.00\n合计 16,899,580.06\n"
            ),
        },
        {
            "page": 176,
            "text": (
                "计入当期损益的政府补助\n"
                "与资产相关 8,000,000.00\n与收益相关 5,134,900.00\n合计 13,134,900.00\n"
            ),
        },
    ]
    hit = find_pl_grant_total(rollforward)
    assert hit["page"] == 176
    assert hit["pl_grant_total_yuan"] == 8_000_000.00 + 5_134_900.00

    long_title = [
        {
            "page": 7,
            "text": (
                "计入当期损益的政府补助，但与公司正常经营业务密切相关、符合国家政策规定、\n"
                "16,367,369.01\n"
            ),
        },
        {
            "page": 148,
            "text": (
                "3、计入当期损益的政府补助\n与资产相关\n11,012,132.30\n"
                "与收益相关\n9,986,604.40\n合计\n20,998,736.70\n"
            ),
        },
    ]
    hit2 = find_pl_grant_total(long_title)
    assert hit2["page"] == 148
    assert abs(hit2["pl_grant_total_yuan"] - 20_998_736.70) < 0.01


def test_find_pl_same_page_and_distant_stop():
    same = [{
        "page": 148,
        "text": (
            "2、涉及政府补助的负债项目\n与资产相关\n递延收益\n86,817,194.64\n"
            "与收益相关\n合计\n248,076,033.86\n"
            "3、计入当期损益的政府补助\n与资产相关\n11,012,132.30\n"
            "与收益相关\n9,986,604.40\n合计\n20,998,736.70\n"
            "十二、与金融工具相关的风险\n"
        ),
    }]
    hit = find_pl_grant_total(same)
    assert hit["page"] == 148
    assert abs(hit["pl_grant_total_yuan"] - 20_998_736.70) < 0.01

    text = (
        "3、计入当期损益的政府补助\n"
        "与资产相关\n3,000,000.00\n与收益相关\n1,500,000.00\n合计\n4,500,000.00\n"
    )
    text += "本段为无关叙述。" * 40
    text += "\n十二、与金融工具相关的风险\n与资产相关\n99,000,000.00\n与收益相关\n88,000,000.00\n"
    hit2 = find_pl_grant_total([{"page": 200, "text": text}])
    assert hit2["ok"] is True
    assert abs(hit2["pl_grant_total_yuan"] - 4_500_000.00) < 0.01


def _rd_page(body: str) -> list[dict]:
    return [{"page": 30, "text": "3、研发投入情况表\n单位：元\n本年度\n上年度\n变化幅度（%）\n" + body}]


def test_find_rd_blank_capex_cell_zero_when_total_equals_expensed():
    pages = _rd_page(
        "费用化研发投入\n12,345,678.90\n11,000,000.00\n12.23\n"
        "资本化研发投入\n"
        "研发投入合计\n12,345,678.90\n11,000,000.00\n12.23\n"
        "研发投入资本化的比重\n（%）\n研发投入总额较上年发生重大变化的原因\n"
    )
    hit = find_rd_capitalization(pages)
    assert hit["C_yuan"] == 0.0
    assert hit["E_yuan"] == 12_345_678.90


def test_find_rd_blank_capex_cell_zero_when_kappa_zero():
    pages = _rd_page(
        "费用化研发投入\n12,345,678.90\n"
        "资本化研发投入\n"
        "研发投入资本化的比重（%）\n0\n0\n"
    )
    assert find_rd_capitalization(pages)["C_yuan"] == 0.0


def test_find_rd_column_layout_blank_cell_is_unresolved():
    pages = _rd_page(
        "费用化研发投入\n资本化研发投入\n研发投入合计\n"
        "研发投入总额占营业收入比例（%）\n研发投入资本化的比重（%）\n"
        "30,000,000.00\n12,000,000.00\n42,000,000.00\n12.50\n28.57\n"
    )
    hit = find_rd_capitalization(pages)
    assert hit["ok"] is True
    assert hit["C_yuan"] is None
    assert hit["C_label"] == "资本化研发投入"
