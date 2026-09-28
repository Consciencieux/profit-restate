"""Tool-calling agent loop. Model must not rewrite direct-read totals."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx
from dotenv import load_dotenv

from profit_restate.paths import ROOT
from profit_restate.tools import locate, table

load_dotenv(ROOT / ".env")

TOOL_SPECS = [
    {
        "type": "function",
        "function": {
            "name": "locate_pages",
            "description": "Locate annual-report pages for a topic by keywords.",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {
                        "type": "string",
                        "enum": [
                            "non_recurring",
                            "rd_input",
                            "gov_grant",
                            "dev_expend",
                            "income_stmt",
                        ],
                    }
                },
                "required": ["topic"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_page",
            "description": "Return full text of a 1-based page.",
            "parameters": {
                "type": "object",
                "properties": {"page": {"type": "integer"}},
                "required": ["page"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "extract_amount_near",
            "description": "Find numeric amount near a label on a page.",
            "parameters": {
                "type": "object",
                "properties": {
                    "page": {"type": "integer"},
                    "label": {"type": "string"},
                },
                "required": ["page", "label"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_rd_capitalization",
            "description": "Extract C (capitalized R&D) from R&D table.",
            "parameters": {
                "type": "object",
                "properties": {
                    "hint_pages": {
                        "type": "array",
                        "items": {"type": "integer"},
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_non_recurring_grant",
            "description": "Extract S_nr from non-recurring government-grant line.",
            "parameters": {
                "type": "object",
                "properties": {
                    "hint_pages": {
                        "type": "array",
                        "items": {"type": "integer"},
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_pl_grant_total",
            "description": "Extract P&L government-grant note total. Distinct from S_nr.",
            "parameters": {
                "type": "object",
                "properties": {
                    "hint_pages": {
                        "type": "array",
                        "items": {"type": "integer"},
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_deferred_grant_balance",
            "description": (
                "Extract deferred-income government-grant ending balance. "
                "Do not use the liability-item table total (includes other payables)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "hint_pages": {
                        "type": "array",
                        "items": {"type": "integer"},
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_footnote_fields",
            "description": "Submit footnote-layer fields. Do NOT include P/R/E.",
            "parameters": {
                "type": "object",
                "properties": {
                    "S_nr_yuan": {"type": "number"},
                    "S_nr_page": {"type": "integer"},
                    "C_yuan": {"type": "number"},
                    "C_page": {"type": "integer"},
                    "A_yuan": {"type": ["number", "null"]},
                    "A_page": {"type": ["integer", "null"]},
                    "pl_grant_total_yuan": {"type": ["number", "null"]},
                    "pl_grant_page": {"type": ["integer", "null"]},
                    "deferred_transfer_yuan": {"type": ["number", "null"]},
                    "deferred_page": {"type": ["integer", "null"]},
                    "asset_related_other_income_yuan": {"type": ["number", "null"]},
                    "asset_related_other_income_page": {"type": ["integer", "null"]},
                    "deferred_balance_yuan": {"type": ["number", "null"]},
                    "deferred_balance_page": {"type": ["integer", "null"]},
                    "vat_refund_yuan": {"type": ["number", "null"]},
                    "vat_refund_page": {"type": ["integer", "null"]},
                    "unearned_grant_yuan": {"type": ["number", "null"]},
                    "unearned_grant_page": {"type": ["integer", "null"]},
                    "A_to_intangible_yuan": {"type": ["number", "null"]},
                    "A_to_pnl_yuan": {"type": ["number", "null"]},
                    "A_rollforward_empty": {"type": "boolean"},
                    "policy_text": {"type": "string"},
                    "policy_page": {"type": ["integer", "null"]},
                    "inquiry_text": {"type": "string"},
                    "inquiry_page": {"type": ["integer", "null"]},
                    "grant_projects": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "amount_yuan": {"type": "number"},
                                "page": {"type": "integer"},
                            },
                        },
                    },
                    "citations": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "notes": {"type": "string"},
                },
                "required": ["S_nr_yuan", "S_nr_page", "C_yuan", "C_page"],
            },
        },
    },
]


SYSTEM = """你是科创年报附注抽取编排器。硬规则：
1. P/R/E 等合计已由代码直读预填，你不得改写。
2. 你只处理附注异质字段：S_nr、C、A、计入损益补助合计（另列）、递延转入、项目级补助、政策句、问询函。
3. 页码只能来自工具返回值，禁止臆造。
4. 计入损益补助合计与非经常补助 S_nr 是两套口径：并列提交，禁止改数凑平。
5. 没有逐项目清单时：若附注已拆「与资产相关 / 与收益相关」两行，把这两行写入 grant_projects；否则交空数组，notes 写明「附注未单列」。
6. 完成后必须调用 submit_footnote_fields。
7. 优先 locate_pages 定位，再用 find_rd_capitalization / find_non_recurring_grant / find_pl_grant_total / find_deferred_grant_balance 抽取；避免对募集资金等无关章节盲目 read_page。
8. 一旦必填项 S_nr、C 及其页码已齐，立即调用 submit_footnote_fields；可选字段可为 null 或空，勿继续翻页。
9. policy_text 只摘研发资本化 / 开发阶段资本化条件，禁止把「政府补助」会计政策写入该栏；有摘录时同时填 policy_page。
10. 递延转入优先填「与资产相关的政府补助确认的其他收益」到 asset_related_other_income_yuan；负债项目「本期转入其他收益合计」放到 deferred_transfer_yuan，二者不要混成一个数。
11. 开发支出表「本期减少：确认为无形资产 / 转入当期损益」为空或 0，则 A_yuan=0，并设 A_rollforward_empty=true、A_to_intangible_yuan=0、A_to_pnl_yuan=0，页码用该表页。不要把「研发投入合计」或费用化里的折旧摊销当作资本化摊销。
12. 问询只填年报中与补助或研发资本化有关的问询及回复；没有则 inquiry_text 留空，有则同时填 inquiry_page。
13. deferred_balance_yuan 只填「递延收益」科目下政府补助的期末余额（可用 find_deferred_grant_balance）。禁止把「涉及政府补助的负债项目」表的合计行当作余额；该合计常含其他应付款／尚未满足条件款项。抽不到可空，禁止臆造。余额只备查，不改变还原利润。
14. 「尚未满足政府补助条件的款项」如附注单列，填 unearned_grant_yuan 与页码，不得并入 deferred_balance_yuan。
15. 附注若单列增值税返还／即征即退，填 vat_refund_yuan 与页码；未单列则空。不计入还原。
"""

# read_page 写入对话时的正文截断长度（避免上下文被长页淹没）
_READ_PAGE_MSG_CHARS = 2000

_FORCE_SUBMIT_TOOL_CHOICE = {
    "type": "function",
    "function": {"name": "submit_footnote_fields"},
}


def _dispatch(pages: list[dict], name: str, args: dict) -> Any:
    if name == "locate_pages":
        return locate.locate_pages(pages, args["topic"])
    if name == "read_page":
        return table.read_page(pages, int(args["page"]))
    if name == "extract_amount_near":
        return table.extract_amount_near(pages, int(args["page"]), args["label"])
    if name == "find_rd_capitalization":
        return table.find_rd_capitalization(pages, args.get("hint_pages"))
    if name == "find_non_recurring_grant":
        return table.find_non_recurring_grant(pages, args.get("hint_pages"))
    if name == "find_pl_grant_total":
        return table.find_pl_grant_total(pages, args.get("hint_pages"))
    if name == "find_deferred_grant_balance":
        return table.find_deferred_grant_balance(pages, args.get("hint_pages"))
    if name == "submit_footnote_fields":
        return {"ok": True, "submitted": args}
    return {"ok": False, "error": f"【程序】未知工具 {name}"}


def _tool_result_for_messages(name: str, result: Any) -> str:
    """Serialize tool result for the messages list; truncate long read_page text."""
    if name == "read_page" and isinstance(result, dict) and result.get("ok"):
        text = result.get("text") or ""
        total = len(text) if isinstance(text, str) else 0
        payload = dict(result)
        if total > _READ_PAGE_MSG_CHARS:
            payload["text"] = (
                text[:_READ_PAGE_MSG_CHARS]
                + f"\n…（已截断，全文共 {total} 字）"
            )
            payload["truncated"] = True
            payload["chars_total"] = total
        return json.dumps(payload, ensure_ascii=False)
    return json.dumps(result, ensure_ascii=False)[:12000]


_C_ROW_LABELS = frozenset({"资本化研发投入", "资本化研发支出"})


def _c_from_investment_row(found_c: dict[str, Any]) -> bool:
    label = str(found_c.get("C_label") or found_c.get("label") or "").strip()
    return label in _C_ROW_LABELS


def _pl_amount_refs(found_pl: dict[str, Any]) -> list[Any]:
    refs: list[Any] = [found_pl.get("pl_grant_total_yuan")]
    asset_v = found_pl.get("asset_related_yuan")
    benefit_v = found_pl.get("benefit_related_yuan")
    if asset_v is not None and benefit_v is not None:
        try:
            refs.append(float(asset_v) + float(benefit_v))
        except (TypeError, ValueError):
            pass
    return [x for x in refs if x is not None]


def reconcile_submit(submitted: dict, tool_log: list[dict[str, Any]]) -> list[str]:
    """Compare submit fields with tool results from this run. Empty means no conflict."""
    last: dict[str, dict[str, Any]] = {}
    pl_hits: list[dict[str, Any]] = []
    pages: set[int] = set()
    for ev in tool_log:
        name = ev.get("name")
        result = ev.get("result")
        if not isinstance(result, dict) or not result.get("ok"):
            continue
        page = result.get("page")
        if page is not None:
            try:
                pages.add(int(page))
            except (TypeError, ValueError):
                pass
        if name in {
            "find_non_recurring_grant",
            "find_rd_capitalization",
            "find_pl_grant_total",
            "find_deferred_grant_balance",
            "extract_amount_near",
        }:
            last[str(name)] = result
        if name == "find_pl_grant_total":
            pl_hits.append(result)

    mismatches: list[str] = []

    def _off(a: Any, b: Any) -> bool:
        try:
            return abs(float(a) - float(b)) > 1.0
        except (TypeError, ValueError):
            return True

    found_snr = last.get("find_non_recurring_grant")
    if found_snr and submitted.get("S_nr_yuan") is not None and found_snr.get("S_nr_yuan") is not None:
        if _off(submitted.get("S_nr_yuan"), found_snr.get("S_nr_yuan")):
            mismatches.append("提交的非经常补助金额与 find_non_recurring_grant 结果不一致")
    found_c = last.get("find_rd_capitalization")
    submitted_c = submitted.get("C_yuan")
    found_c_yuan = found_c.get("C_yuan") if found_c else None
    if found_c and submitted_c is not None and found_c_yuan is not None:
        if _off(submitted_c, found_c_yuan):
            submitted_zero = abs(float(submitted_c)) <= 1.0
            if submitted_zero and not _c_from_investment_row(found_c):
                pass
            else:
                mismatches.append("提交的本期资本化金额与 find_rd_capitalization 结果不一致")
    submitted_pl = submitted.get("pl_grant_total_yuan")
    if submitted_pl is not None and pl_hits:
        matched = False
        any_total = False
        for hit in pl_hits:
            refs = _pl_amount_refs(hit)
            if hit.get("pl_grant_total_yuan") is not None:
                any_total = True
            if refs and any(not _off(submitted_pl, x) for x in refs):
                matched = True
                break
        if any_total and not matched:
            mismatches.append("提交的计入损益补助合计与 find_pl_grant_total 结果不一致")

    found_bal = last.get("find_deferred_grant_balance")
    submitted_bal = submitted.get("deferred_balance_yuan")
    if (
        found_bal
        and submitted_bal is not None
        and found_bal.get("deferred_balance_yuan") is not None
        and _off(submitted_bal, found_bal.get("deferred_balance_yuan"))
    ):
        mismatches.append(
            "提交的递延收益余额与 find_deferred_grant_balance 结果不一致（不得用负债项目合计）"
        )

    if pages:
        for key, label in (
            ("S_nr_page", "非经常补助页码"),
            ("C_page", "本期资本化页码"),
            ("A_page", "摊销页码"),
            ("pl_grant_page", "计入损益补助页码"),
            ("deferred_balance_page", "递延收益余额页码"),
        ):
            raw = submitted.get(key)
            if raw is None:
                continue
            try:
                page_i = int(raw)
            except (TypeError, ValueError):
                mismatches.append(f"{label}不是有效页码")
                continue
            if page_i not in pages:
                mismatches.append(f"{label}未出现在本次工具返回中")
    return mismatches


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


def _normalize_footnote(raw: dict) -> dict:
    out = dict(raw)
    out.setdefault("grant_projects", [])
    out.setdefault("citations", [])
    out.setdefault("inquiry_text", "无")
    out.setdefault("policy_text", "")
    out.setdefault("A_yuan", None)
    return out


_CITATION_LABELS = {
    "find_non_recurring_grant": "非经常性损益明细表",
    "find_rd_capitalization": "研发支出/开发支出表",
    "find_pl_grant_total": "政府补助附注-计入当期损益的政府补助",
    "find_deferred_grant_balance": "递延收益-政府补助期末余额",
}


def _citations_from_tool_log(tool_log: list[dict[str, Any]]) -> list[str]:
    """submit 未给事实出处时的兜底：页码只取本次 find_* 工具成功返回。"""
    found: list[str] = []
    seen: set[tuple[Any, str]] = set()
    for entry in tool_log:
        label = _CITATION_LABELS.get(entry.get("name") or "")
        result = entry.get("result")
        if not label or not isinstance(result, dict) or not result.get("ok"):
            continue
        page = result.get("page")
        if page is None or (page, label) in seen:
            continue
        seen.add((page, label))
        found.append(f"第 {page} 页 {label}")
    return found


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
