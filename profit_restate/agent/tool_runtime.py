"""Tool specs, dispatch, and message serialization for the agent loop."""

from __future__ import annotations

import json
from typing import Any

from profit_restate.tools import locate, table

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
READ_PAGE_MSG_CHARS = 2000

FORCE_SUBMIT_TOOL_CHOICE = {
    "type": "function",
    "function": {"name": "submit_footnote_fields"},
}


def dispatch(pages: list[dict], name: str, args: dict) -> Any:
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


def tool_result_for_messages(name: str, result: Any) -> str:
    """Serialize tool result for the messages list; truncate long read_page text."""
    if name == "read_page" and isinstance(result, dict) and result.get("ok"):
        text = result.get("text") or ""
        total = len(text) if isinstance(text, str) else 0
        payload = dict(result)
        if total > READ_PAGE_MSG_CHARS:
            payload["text"] = (
                text[:READ_PAGE_MSG_CHARS]
                + f"\n…（已截断，全文共 {total} 字）"
            )
            payload["truncated"] = True
            payload["chars_total"] = total
        return json.dumps(payload, ensure_ascii=False)
    return json.dumps(result, ensure_ascii=False)[:12000]
