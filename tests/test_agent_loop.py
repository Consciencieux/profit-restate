"""Unit tests for agent loop (mocked httpx; no live API)."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from profit_restate.agent import loop as agent_loop
from profit_restate.agent.loop import (
    _FORCE_SUBMIT_TOOL_CHOICE,
    _tool_result_for_messages,
    reconcile_submit,
    run_agent_loop,
)


def _ok_response(message: dict) -> MagicMock:
    r = MagicMock()
    r.status_code = 200
    r.is_error = False
    r.json.return_value = {"choices": [{"message": message}]}
    return r


def _tool_call(name: str, args: dict, call_id: str = "call_1") -> dict:
    return {
        "id": call_id,
        "type": "function",
        "function": {
            "name": name,
            "arguments": json.dumps(args, ensure_ascii=False),
        },
    }


def _assistant_tools(*tool_calls: dict) -> dict:
    return {"role": "assistant", "content": None, "tool_calls": list(tool_calls)}


SUBMIT_ARGS = {
    "S_nr_yuan": 1_000_000.0,
    "S_nr_page": 10,
    "C_yuan": 200_000.0,
    "C_page": 20,
}


@pytest.fixture
def api_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("MODEL", "deepseek-flash")


def _mock_client_with_posts(responses: list[MagicMock]) -> MagicMock:
    client = MagicMock()
    client.__enter__.return_value = client
    client.__exit__.return_value = None
    client.post.side_effect = responses
    return client


def test_find_then_submit_succeeds(api_env: None) -> None:
    pages: list[dict] = []
    responses = [
        _ok_response(
            _assistant_tools(
                _tool_call("find_non_recurring_grant", {}, "c1"),
            )
        ),
        _ok_response(
            _assistant_tools(
                _tool_call("find_rd_capitalization", {}, "c2"),
            )
        ),
        _ok_response(
            _assistant_tools(
                _tool_call("submit_footnote_fields", SUBMIT_ARGS, "c3"),
            )
        ),
    ]
    client = _mock_client_with_posts(responses)
    with patch.object(agent_loop.httpx, "Client", return_value=client):
        out = run_agent_loop(
            pages,
            code="688000",
            year=2023,
            totals_prefill={"P": 1.0, "R": 2.0, "E": 3.0},
            max_steps=8,
        )
    assert out["S_nr_yuan"] == SUBMIT_ARGS["S_nr_yuan"]
    assert out["C_yuan"] == SUBMIT_ARGS["C_yuan"]
    assert client.post.call_count == 3
    # Early steps use auto; never forced before last unused step
    for call in client.post.call_args_list:
        assert call.kwargs["json"]["tool_choice"] == "auto"


def test_last_step_forces_submit_tool_choice(api_env: None) -> None:
    pages = [{"page": 1, "text": "x" * 50}]
    read_msg = _assistant_tools(_tool_call("read_page", {"page": 1}, "r1"))
    # With max_steps=3: two read_page then forced submit on step 2
    responses = [
        _ok_response({**read_msg, "tool_calls": [_tool_call("read_page", {"page": 1}, "r0")]}),
        _ok_response({**read_msg, "tool_calls": [_tool_call("read_page", {"page": 1}, "r1")]}),
        _ok_response(
            _assistant_tools(
                _tool_call("submit_footnote_fields", SUBMIT_ARGS, "s1"),
            )
        ),
    ]
    client = _mock_client_with_posts(responses)

    # Stub read_page so dispatch does not need a full PDF page map
    def fake_dispatch(pages_arg: list, name: str, args: dict) -> Any:
        if name == "read_page":
            return {"ok": True, "page": args["page"], "text": "募集资金" * 100, "chars": 400}
        if name == "submit_footnote_fields":
            return {"ok": True, "submitted": args}
        return {"ok": False, "error": "unexpected"}

    with (
        patch.object(agent_loop.httpx, "Client", return_value=client),
        patch.object(agent_loop, "_dispatch", side_effect=fake_dispatch),
    ):
        out = run_agent_loop(
            pages,
            code="688696",
            year=2023,
            totals_prefill={"P": 1.0},
            max_steps=3,
        )

    assert out["S_nr_yuan"] == SUBMIT_ARGS["S_nr_yuan"]
    assert client.post.call_count == 3
    bodies = [c.kwargs["json"] for c in client.post.call_args_list]
    assert bodies[0]["tool_choice"] == "auto"
    assert bodies[1]["tool_choice"] == "auto"
    assert bodies[2]["tool_choice"] == _FORCE_SUBMIT_TOOL_CHOICE
    assert bodies[2]["tool_choice"]["function"]["name"] == "submit_footnote_fields"


def test_never_adds_submit_nudge_user_message(api_env: None) -> None:
    """No user-role 续问 / 请调用 submit text nudge (API force only)."""
    responses = [
        _ok_response(
            _assistant_tools(_tool_call("read_page", {"page": 1}, "r0")),
        ),
        _ok_response(
            _assistant_tools(
                _tool_call("submit_footnote_fields", SUBMIT_ARGS, "s1"),
            )
        ),
    ]
    client = _mock_client_with_posts(responses)

    def fake_dispatch(pages_arg: list, name: str, args: dict) -> Any:
        if name == "read_page":
            return {"ok": True, "page": 1, "text": "short", "chars": 5}
        if name == "submit_footnote_fields":
            return {"ok": True, "submitted": args}
        return {"ok": False}

    captured_message_lists: list[list[dict]] = []
    resp_iter = iter(responses)

    def post_with_capture(*args: Any, **kwargs: Any) -> MagicMock:
        body = kwargs["json"]
        captured_message_lists.append([dict(m) for m in body["messages"]])
        return next(resp_iter)

    client.post.side_effect = post_with_capture

    with (
        patch.object(agent_loop.httpx, "Client", return_value=client),
        patch.object(agent_loop, "_dispatch", side_effect=fake_dispatch),
    ):
        run_agent_loop(
            [],
            code="688000",
            year=2023,
            totals_prefill={},
            max_steps=2,
        )

    forbidden = ("请调用 submit", "续问")
    for msgs in captured_message_lists:
        for m in msgs:
            if m.get("role") != "user":
                continue
            content = m.get("content") or ""
            for bad in forbidden:
                assert bad not in content, f"found nudge {bad!r} in {content!r}"


def test_read_page_result_truncated_in_messages() -> None:
    long_text = "甲" * 3500
    raw = {"ok": True, "page": 103, "text": long_text, "chars": 3500}
    serialized = _tool_result_for_messages("read_page", raw)
    payload = json.loads(serialized)
    assert payload["truncated"] is True
    assert payload["chars_total"] == 3500
    assert len(payload["text"]) < 3500
    assert "已截断" in payload["text"]
    assert "3500" in payload["text"]


def test_reconcile_submit_flags_amount_and_unseen_page():
    submitted = {
        "S_nr_yuan": 9_999_999.0,
        "S_nr_page": 99,
        "C_yuan": 200_000.0,
        "C_page": 20,
    }
    log = [
        {"name": "find_non_recurring_grant", "result": {"ok": True, "S_nr_yuan": 1_000_000.0, "page": 10}},
        {"name": "find_rd_capitalization", "result": {"ok": True, "C_yuan": 200_000.0, "page": 20}},
        {"name": "read_page", "result": {"ok": True, "page": 10, "text": "x"}},
    ]
    hits = reconcile_submit(submitted, log)
    assert any("非经常补助金额" in x for x in hits)
    assert any("非经常补助页码" in x for x in hits)
    assert not any("资本化金额" in x for x in hits)


def test_reconcile_submit_quiet_when_tools_missed():
    submitted = {"S_nr_yuan": 1.0, "S_nr_page": 10, "C_yuan": 0.0, "C_page": 20}
    assert reconcile_submit(submitted, []) == []


def test_reconcile_zero_c_ignores_non_investment_row():
    submitted = {"S_nr_yuan": 1.0, "S_nr_page": 10, "C_yuan": 0.0, "C_page": 20}
    log = [
        {
            "name": "find_rd_capitalization",
            "result": {"ok": True, "C_yuan": 40_000_000.0, "page": 90, "C_label": "资本化"},
        }
    ]
    hits = reconcile_submit(submitted, log)
    assert not any("资本化金额" in x for x in hits)


def test_reconcile_zero_c_flags_investment_row():
    submitted = {"S_nr_yuan": 1.0, "S_nr_page": 10, "C_yuan": 0.0, "C_page": 20}
    log = [
        {
            "name": "find_rd_capitalization",
            "result": {
                "ok": True,
                "C_yuan": 1_899_700_374.25,
                "page": 58,
                "C_label": "资本化研发投入",
            },
        }
    ]
    hits = reconcile_submit(submitted, log)
    assert any("资本化金额" in x for x in hits)


def test_reconcile_pl_accepts_two_line_sum():
    submitted = {
        "S_nr_yuan": 1.0,
        "S_nr_page": 10,
        "C_yuan": 0.0,
        "C_page": 20,
        "pl_grant_total_yuan": 91_501_456.78,
    }
    log = [
        {
            "name": "find_pl_grant_total",
            "result": {
                "ok": True,
                "page": 241,
                "pl_grant_total_yuan": 9_150.0,
                "asset_related_yuan": 29_136_652.32,
                "benefit_related_yuan": 62_364_804.46,
            },
        }
    ]
    hits = reconcile_submit(submitted, log)
    assert not any("计入损益补助合计" in x for x in hits)


def test_reconcile_pl_accepts_matching_earlier_tool_hit():
    submitted = {
        "S_nr_yuan": 1.0,
        "S_nr_page": 10,
        "C_yuan": 0.0,
        "C_page": 20,
        "pl_grant_total_yuan": 13_134_900.0,
    }
    log = [
        {
            "name": "find_pl_grant_total",
            "result": {
                "ok": True,
                "page": 170,
                "pl_grant_total_yuan": 16_899_580.06,
            },
        },
        {
            "name": "find_pl_grant_total",
            "result": {
                "ok": True,
                "page": 176,
                "pl_grant_total_yuan": 13_134_900.0,
            },
        },
    ]
    hits = reconcile_submit(submitted, log)
    assert not any("计入损益补助合计" in x for x in hits)


def test_citations_from_tool_log_dedupes_find_pages():
    log = [
        {"name": "find_non_recurring_grant", "result": {"ok": True, "page": 232}},
        {"name": "find_pl_grant_total", "result": {"ok": True, "page": 230}},
        {"name": "find_pl_grant_total", "result": {"ok": True, "page": 230}},
        {"name": "find_rd_capitalization", "result": {"ok": False, "page": 21}},
        {"name": "read_page", "result": {"ok": True, "page": 1}},
    ]
    assert agent_loop._citations_from_tool_log(log) == [
        "第 232 页 非经常性损益明细表",
        "第 230 页 政府补助附注-计入当期损益的政府补助",
    ]


def test_submit_without_citations_falls_back_to_tool_pages(api_env: None) -> None:
    responses = [
        _ok_response(
            _assistant_tools(_tool_call("find_non_recurring_grant", {}, "c1"))
        ),
        _ok_response(
            _assistant_tools(_tool_call("submit_footnote_fields", SUBMIT_ARGS, "c2"))
        ),
    ]
    client = _mock_client_with_posts(responses)
    found = {"ok": True, "page": 232}
    submitted = {"ok": True, "submitted": SUBMIT_ARGS}
    with patch.object(agent_loop.httpx, "Client", return_value=client), patch.object(
        agent_loop, "_dispatch", side_effect=[found, submitted]
    ):
        out = run_agent_loop(
            [],
            code="688000",
            year=2023,
            totals_prefill={"P": 1.0, "R": 2.0, "E": 3.0},
            max_steps=4,
        )
    assert out["citations"] == ["第 232 页 非经常性损益明细表"]


def test_reconcile_rejects_liability_total_as_deferred_balance():
    submitted = {
        "S_nr_yuan": 1.0,
        "S_nr_page": 10,
        "C_yuan": 0.0,
        "C_page": 20,
        "deferred_balance_yuan": 965_147_172.07,
        "deferred_balance_page": 239,
    }
    log = [
        {
            "name": "find_deferred_grant_balance",
            "result": {
                "ok": True,
                "page": 239,
                "deferred_balance_yuan": 760_050_625.49,
            },
        }
    ]
    hits = reconcile_submit(submitted, log)
    assert any("递延收益余额" in x for x in hits)
