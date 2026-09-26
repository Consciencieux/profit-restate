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
                    "policy_text": {"type": "string"},
                    "inquiry_text": {"type": "string"},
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
5. 没有项目级清单时 grant_projects 交空数组，notes 写明「附注未单列」。
6. 完成后必须调用 submit_footnote_fields。
"""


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
    if name == "submit_footnote_fields":
        return {"ok": True, "submitted": args}
    return {"ok": False, "error": f"unknown tool {name}"}


def deterministic_footnote_extract(pages: list[dict]) -> dict:
    """Explicit no-LLM path for CI / offline verification; not an agent fallback."""
    nr_pages = [h["page"] for h in locate.locate_pages(pages, "non_recurring").get("hits", [])]
    rd_pages = [h["page"] for h in locate.locate_pages(pages, "rd_input").get("hits", [])]
    gg_pages = [h["page"] for h in locate.locate_pages(pages, "gov_grant").get("hits", [])]

    snr = table.find_non_recurring_grant(pages, nr_pages or None)
    rd = table.find_rd_capitalization(pages, rd_pages or None)
    pl = table.find_pl_grant_total(pages, gg_pages or None)

    footnote: dict = {
        "S_nr_yuan": snr.get("S_nr_yuan"),
        "S_nr_page": snr.get("page"),
        "C_yuan": rd.get("C_yuan"),
        "C_page": rd.get("page"),
        "A_yuan": None,
        "A_page": None,
        "pl_grant_total_yuan": pl.get("pl_grant_total_yuan"),
        "pl_grant_page": pl.get("page"),
        "deferred_transfer_yuan": pl.get("asset_related_yuan"),
        "deferred_page": pl.get("page"),
        "policy_text": rd.get("kappa_line") or "",
        "inquiry_text": "无",
        "grant_projects": [],
        "citations": [],
        "notes": "deterministic extract (explicit CI/offline verification only)",
    }
    if snr.get("ok"):
        footnote["citations"].append(
            f"非经常补助 S_nr={snr['S_nr_yuan']} @ p.{snr['page']}"
        )
    if rd.get("ok"):
        footnote["citations"].append(
            f"资本化 C={rd.get('C_yuan')} @ p.{rd.get('page')}"
        )
    if pl.get("ok"):
        footnote["citations"].append(
            f"计入损益补助合计={pl.get('pl_grant_total_yuan')} @ p.{pl.get('page')}"
        )
    if not footnote["grant_projects"]:
        footnote["notes"] += "；附注未单列项目级清单（或未抽出）"
    return footnote


def _raise_api_error(response: httpx.Response) -> None:
    """Raise a user-facing Chinese error for an unsuccessful model request."""
    if response.status_code in {401, 403}:
        raise RuntimeError(
            "智能体接口认证失败：密钥无效或无权，请检查 .env 中的 "
            "OPENAI_API_KEY；如使用兼容接口，也请检查 OPENAI_BASE_URL。"
        )
    if response.is_error:
        raise RuntimeError(
            f"智能体接口请求失败（HTTP {response.status_code}）："
            "请检查 .env 中的 OPENAI_BASE_URL、MODEL 配置及接口服务。"
        )


def _normalize_footnote(raw: dict) -> dict:
    out = dict(raw)
    out.setdefault("grant_projects", [])
    out.setdefault("citations", [])
    out.setdefault("inquiry_text", "无")
    out.setdefault("policy_text", "")
    out.setdefault("A_yuan", None)
    return out


def run_agent_loop(
    pages: list[dict],
    *,
    code: str,
    year: int,
    totals_prefill: dict,
    max_steps: int = 16,
) -> dict:
    """Return footnote fields; the agent path requires a configured API key."""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "请先在 .env 中填写 OPENAI_API_KEY；如使用兼容接口，还需检查或填写 "
            "OPENAI_BASE_URL，配置后才能运行智能体抽取。"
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
                "请用工具抽取附注层字段并 submit_footnote_fields。"
            ),
        },
    ]

    submitted: dict | None = None
    with httpx.Client(timeout=120.0) as client:
        for _ in range(max_steps):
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
                        "tool_choice": "auto",
                    },
                )
            except httpx.HTTPError as exc:
                raise RuntimeError(
                    "智能体接口请求失败：无法连接接口或请求超时，请检查 .env 中的 "
                    "OPENAI_BASE_URL 和网络连接。"
                ) from exc
            _raise_api_error(r)
            try:
                msg = r.json()["choices"][0]["message"]
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise RuntimeError(
                    "智能体未完成提交：接口返回格式异常，未使用确定性回退。"
                    "请检查模型和 .env 配置后重试。"
                ) from exc
            messages.append(msg)
            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                break
            for tc in tool_calls:
                fn = tc["function"]["name"]
                raw_args = tc["function"].get("arguments") or "{}"
                try:
                    args = json.loads(raw_args)
                except json.JSONDecodeError:
                    args = {}
                result = _dispatch(pages, fn, args)
                if fn == "submit_footnote_fields" and result.get("ok"):
                    submitted = result["submitted"]
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": json.dumps(result, ensure_ascii=False)[:12000],
                    }
                )
            if submitted is not None:
                break

    if submitted is None:
        raise RuntimeError(
            "智能体未完成提交：模型循环结束前没有调用 "
            "submit_footnote_fields；未使用确定性回退。请检查模型和 .env 配置后重试。"
        )
    return _normalize_footnote(submitted)
