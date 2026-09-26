"""Fake statement pages for totals and label-near amounts."""

from __future__ import annotations

from profit_restate.sources.totals import _line_amount, _parse_income_statement
from profit_restate.tools.table import extract_amount_near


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
