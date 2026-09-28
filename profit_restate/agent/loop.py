"""Tool-calling agent loop. Model must not rewrite direct-read totals."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx
from dotenv import load_dotenv

from profit_restate.agent.submit_check import (
    citations_from_tool_log,
    normalize_footnote,
    reconcile_submit,
)
from profit_restate.agent.tool_runtime import (
    FORCE_SUBMIT_TOOL_CHOICE,
    SYSTEM,
    TOOL_SPECS,
    dispatch,
    tool_result_for_messages,
)
from profit_restate.paths import ROOT

load_dotenv(ROOT / ".env")

# Re-export names tests / callers patch or import from this module.
TOOL_SPECS = TOOL_SPECS
SYSTEM = SYSTEM
_FORCE_SUBMIT_TOOL_CHOICE = FORCE_SUBMIT_TOOL_CHOICE
_dispatch = dispatch
_tool_result_for_messages = tool_result_for_messages
_normalize_footnote = normalize_footnote
_citations_from_tool_log = citations_from_tool_log


def _raise_api_error(response: httpx.Response) -> None:
    """Raise a categorized user-facing Chinese error for an unsuccessful model request."""
    if response.status_code in {401, 403}:
        raise RuntimeError(
            "【配置】接口认证失败（HTTP "
            f"{response.status_code}）：密钥无效或无权，请检查 .env 中的 "
            "OPENAI_API_KEY；如使用兼容接口，也请检查 OPENAI_BASE_URL。"
        )
    if response.is_error:
        raise RuntimeError(
            f"【配置】接口请求失败（HTTP {response.status_code}）："
            "请检查 OPENAI_BASE_URL、MODEL 或接口服务状态。"
        )


def _last_text_snippet(messages: list[dict], limit: int = 200) -> str:
    """取对话中最近一段非空文本，供【模型】报错末次摘要。"""
    for m in reversed(messages):
        content = m.get("content")
        if isinstance(content, str) and content.strip():
            s = " ".join(content.strip().split())
            return s[:limit]
        if isinstance(content, list):
            parts: list[str] = []
            for p in content:
                if isinstance(p, dict) and p.get("type") == "text":
                    parts.append(str(p.get("text") or ""))
                elif isinstance(p, str):
                    parts.append(p)
            joined = " ".join("".join(parts).split())
            if joined:
                return joined[:limit]
    return ""


def run_agent_loop(
    pages: list[dict],
    *,
    code: str,
    year: int,
    totals_prefill: dict,
    max_steps: int = 20,
) -> dict:
    """返回附注字段。主路径须已配置接口密钥；失败时抛错，不退回关键词抽取。"""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "【配置】未配置 OPENAI_API_KEY：请在 .env 中填写；"
            "如使用兼容接口，还需配置 OPENAI_BASE_URL。"
        )

    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("MODEL", "gpt-4o-mini")

    messages: list[dict] = [
        {"role": "system", "content": SYSTEM},
        {
            "role": "user",
            "content": (
                f"公司 {code} {year} 年报已分页。合计预填（只读）：\n"
                f"{json.dumps(totals_prefill, ensure_ascii=False)}\n"
                "请优先 locate_pages，再调用 find_rd_capitalization / "
                "find_non_recurring_grant / find_pl_grant_total / "
                "find_deferred_grant_balance 抽取；"
                "必填 S_nr、C 及页码齐备后立即 submit_footnote_fields，"
                "submit 时填写 citations（每条「第X页 出处名」），"
                "可选字段可空。勿对募集资金等无关章节盲目 read_page。"
            ),
        },
    ]

    submitted: dict | None = None
    ended_plain = False  # 无 tool_calls 的纯文本结束；不续问、不 nudge
    tool_log: list[dict[str, Any]] = []
    with httpx.Client(timeout=120.0) as client:
        for step in range(max_steps):
            # 末步 API 强制 tool_choice=submit（非文本续问）
            force_submit = step == max_steps - 1 and submitted is None
            tool_choice: Any = (
                _FORCE_SUBMIT_TOOL_CHOICE if force_submit else "auto"
            )
            try:
                r = client.post(
                    f"{base}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "messages": messages,
                        "tools": TOOL_SPECS,
                        "tool_choice": tool_choice,
                    },
                )
            except httpx.HTTPError as exc:
                raise RuntimeError(
                    "【网络】无法连接或超时：请检查网络与 OPENAI_BASE_URL。"
                ) from exc
            _raise_api_error(r)
            try:
                msg = r.json()["choices"][0]["message"]
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise RuntimeError(
                    "【程序】接口返回格式异常：无法解析 choices[0].message。"
                ) from exc
            messages.append(msg)
            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                # 未调用工具（含未 submit）则立刻结束，不做续问
                ended_plain = True
                break
            for tc in tool_calls:
                fn = tc["function"]["name"]
                raw_args = tc["function"].get("arguments") or "{}"
                try:
                    args = json.loads(raw_args)
                except json.JSONDecodeError:
                    args = {}
                result = _dispatch(pages, fn, args)
                tool_log.append({"name": fn, "result": result})
                if fn == "submit_footnote_fields" and result.get("ok"):
                    submitted = result["submitted"]
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": _tool_result_for_messages(fn, result),
                    }
                )
            if submitted is not None:
                break

    if submitted is None:
        snippet = _last_text_snippet(messages, 200)
        if ended_plain:
            detail = "模型以纯文本结束且未调用 submit_footnote_fields"
        else:
            detail = "模型循环耗尽仍未调用 submit_footnote_fields"
        err = f"【模型】{detail}"
        if snippet:
            err += f"；末次摘要：{snippet}"
        raise RuntimeError(err)
    out = _normalize_footnote(submitted)
    if not out.get("citations"):
        out["citations"] = _citations_from_tool_log(tool_log)
    mismatches = reconcile_submit(submitted, tool_log)
    if mismatches:
        out["submit_mismatches"] = mismatches
    return out
