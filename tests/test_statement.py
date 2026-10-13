"""Structured statement entry: same rules, no download and no model."""

from __future__ import annotations

import pytest

from profit_restate.checker import (
    blocked_from_checker_dict,
    conclusion_verified_from_checker_dict,
    item_name,
    pending_from_checker_dict,
)
from profit_restate.paths import OUT
from profit_restate.pipeline import run_from_statement
from profit_restate.sources.statement import StatementInput, coerce_amount


def _base(**overrides) -> StatementInput:
    fields = dict(
        code="900001",
        year=2024,
        name="示例科技",
        P=10_000_000.0,
        R=50_000_000.0,
        E=8_000_000.0,
        footnote={
            "S_nr_yuan": 1_000_000.0,
            "S_nr_page": 12,
            "C_yuan": 2_000_000.0,
            "C_page": 20,
            "A_yuan": 500_000.0,
            "A_page": 21,
        },
    )
    fields.update(overrides)
    return StatementInput(**fields)


def _cleanup(code: str, year: int) -> None:
    for suffix in (".md", ".json"):
        path = OUT / f"{code}_{year}_workpaper{suffix}"
        path.unlink(missing_ok=True)


@pytest.fixture
def no_model(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def _boom(*_args, **_kwargs):
        raise AssertionError("结构化入口不得下载年报或调用抽取模型")

    monkeypatch.setattr("profit_restate.pipeline.fetch_annual_report", _boom)
    monkeypatch.setattr("profit_restate.pipeline.run_agent_loop", _boom)
    monkeypatch.setattr("profit_restate.pipeline.extract_pages", _boom)
    monkeypatch.setattr("profit_restate.pipeline.read_totals", _boom)


def _pending_names(payload: dict) -> list[str]:
    return [item_name(i) for i in pending_from_checker_dict(payload["checker"])]


def test_missing_nonrecurring_blocks_before_adjustment(no_model):
    statement = _base(
        footnote={"C_yuan": 2_000_000.0, "C_page": 20, "A_yuan": 500_000.0, "A_page": 21}
    )
    try:
        payload = run_from_statement(statement)
        assert payload["input_route"] == "structured_statement"
        assert payload["restate"] is None
        assert blocked_from_checker_dict(payload["checker"]) is True
        assert conclusion_verified_from_checker_dict(payload["checker"]) is False
        text = open(payload["workpaper_md"], encoding="utf-8").read()
        assert "核对阻断｜无法还原" in text
        assert "非经常性政府补助" in text
        assert "尚未用真实非上市样本验证" in text
        assert "不经年报下载或模型改写" in text
    finally:
        _cleanup("900001", 2024)


def test_reviewer_classified_nonrecurring_enters_adjustment(no_model):
    try:
        payload = run_from_statement(_base())
        rest = payload["restate"]
        assert rest is not None
        assert rest["P_star"] == 7_500_000.0
        assert rest["A_applied"] == 500_000.0
        assert blocked_from_checker_dict(payload["checker"]) is False
        assert conclusion_verified_from_checker_dict(payload["checker"]) is True
        assert _pending_names(payload) == []
        text = open(payload["workpaper_md"], encoding="utf-8").read()
        assert "已通过｜无需人工核验" in text
        assert "750.0" in text
    finally:
        _cleanup("900001", 2024)


def test_classified_amount_without_page_still_adjusts(no_model):
    footnote = {
        "S_nr_yuan": 1_000_000.0,
        "C_yuan": 2_000_000.0,
        "C_page": 20,
        "A_yuan": 500_000.0,
        "A_page": 21,
    }
    try:
        payload = run_from_statement(_base(code="900004", footnote=footnote))
        assert payload["restate"]["P_star"] == 7_500_000.0
        assert blocked_from_checker_dict(payload["checker"]) is False
        assert conclusion_verified_from_checker_dict(payload["checker"]) is False
        assert "非经常补助缺页码" in _pending_names(payload)
        text = open(payload["workpaper_md"], encoding="utf-8").read()
        assert "待人工核验" in text
        assert "仅供对照" in text
    finally:
        _cleanup("900004", 2024)


def test_missing_capitalization_blocks(no_model):
    footnote = {"S_nr_yuan": 1_000_000.0, "S_nr_page": 12, "A_yuan": 500_000.0, "A_page": 21}
    try:
        payload = run_from_statement(_base(code="900002", footnote=footnote))
        assert payload["restate"] is None
        assert blocked_from_checker_dict(payload["checker"]) is True
        assert "本期资本化研发" in _pending_names(payload)
        text = open(payload["workpaper_md"], encoding="utf-8").read()
        assert "核对阻断｜无法还原" in text
        assert "本期资本化研发" in text
    finally:
        _cleanup("900002", 2024)


def test_missing_amortization_is_pending_and_not_added_back(no_model):
    footnote = {
        "S_nr_yuan": 1_000_000.0,
        "S_nr_page": 12,
        "C_yuan": 2_000_000.0,
        "C_page": 20,
    }
    try:
        payload = run_from_statement(_base(code="900003", footnote=footnote))
        rest = payload["restate"]
        assert rest is not None
        assert rest["P_star"] == 7_000_000.0
        assert rest["A_applied"] == 0.0
        assert rest["A_accepted"] is False
        assert blocked_from_checker_dict(payload["checker"]) is False
        assert conclusion_verified_from_checker_dict(payload["checker"]) is False
        assert "资本化摊销" in _pending_names(payload)
        text = open(payload["workpaper_md"], encoding="utf-8").read()
        assert "待人工核验" in text
        assert "仅供对照" in text
    finally:
        _cleanup("900003", 2024)


def test_blank_amount_is_not_zero():
    assert coerce_amount("", "利润总额") is None
    assert coerce_amount(None, "利润总额") is None
    with pytest.raises(ValueError, match="不是金额"):
        coerce_amount(True, "利润总额")
