"""Footnote / table region read-back with page stamp."""

from __future__ import annotations

import re
from typing import Any

from profit_restate.sources.pdf import get_page_text

_NUM = re.compile(
    r"(?<![\d.])(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+\.\d+|-?\d+)(?![\d.])"
)


def read_page(pages: list[dict], page: int) -> dict[str, Any]:
    try:
        text = get_page_text(pages, page)
    except KeyError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "page": page, "text": text, "chars": len(text)}


def extract_amount_near(
    pages: list[dict], page: int, label: str, *, min_abs: float = 1000.0
) -> dict[str, Any]:
    """Deterministic helper: find amounts near a label on a given page."""
    try:
        text = get_page_text(pages, page)
    except KeyError as e:
        return {"ok": False, "error": str(e)}

    lines = text.splitlines()
    for i, line in enumerate(lines):
        if label not in line:
            continue
        window = "\n".join(lines[i : i + 4])
        nums = []
        for n in _NUM.findall(window):
            try:
                v = float(n.replace(",", ""))
            except ValueError:
                continue
            if abs(v) >= min_abs:
                nums.append(v)
        if nums:
            return {
                "ok": True,
                "page": page,
                "label": label,
                "amount_yuan": nums[0],
                "candidates_yuan": nums[:5],
                "context": window[:300],
            }
    return {"ok": False, "page": page, "label": label, "error": "label not found"}


def find_rd_capitalization(pages: list[dict], hint_pages: list[int] | None = None) -> dict[str, Any]:
    """Pull C (本期资本化) and E from R&D investment table if present."""
    scan = hint_pages or [p["page"] for p in pages]
    for page in scan:
        try:
            text = get_page_text(pages, page)
        except KeyError:
            continue
        if "资本化研发投入" not in text and "资本化研发支出" not in text:
            if "研发投入资本化的比重" not in text and "资本化" not in text:
                continue
        c = None
        e = None
        kappa_line = None
        for label in ("资本化研发投入", "资本化研发支出"):
            hit = extract_amount_near(pages, page, label, min_abs=0)
            if hit.get("ok"):
                # allow 0
                c = hit["amount_yuan"]
                break
        for label in ("费用化研发投入", "费用化研发支出"):
            hit = extract_amount_near(pages, page, label, min_abs=0)
            if hit.get("ok"):
                e = hit["amount_yuan"]
                break
        for line in text.splitlines():
            if "研发投入资本化的比重" in line or "资本化研发投入占研发投入" in line:
                kappa_line = line.strip()[:200]
                break
        if c is not None or e is not None:
            return {
                "ok": True,
                "page": page,
                "C_yuan": c,
                "E_yuan": e,
                "kappa_line": kappa_line,
            }
    return {"ok": False, "error": "R&D capitalization table not found"}


def find_non_recurring_grant(pages: list[dict], hint_pages: list[int] | None = None) -> dict[str, Any]:
    """S_nr from 非经常性损益 — government grant line."""
    labels = [
        "计入当期损益的政府补助",
        "计入当期损益的政府补助，但与公司正常经营业务密切相关",
    ]
    scan = hint_pages or [p["page"] for p in pages]
    for page in scan:
        try:
            text = get_page_text(pages, page)
        except KeyError:
            continue
        if "非经常性损益" not in text and "政府补助" not in text:
            continue
        for label in labels:
            if label not in text:
                continue
            hit = extract_amount_near(pages, page, label, min_abs=1000)
            if hit.get("ok"):
                return {
                    "ok": True,
                    "page": page,
                    "label": label,
                    "S_nr_yuan": hit["amount_yuan"],
                    "context": hit.get("context"),
                }
    return {"ok": False, "error": "non-recurring government grant line not found"}


def find_pl_grant_total(pages: list[dict], hint_pages: list[int] | None = None) -> dict[str, Any]:
    """计入当期损益的政府补助合计（附注），与 S_nr 口径不同，只并列不凑平。"""
    scan = hint_pages or [p["page"] for p in pages]
    for page in scan:
        try:
            text = get_page_text(pages, page)
        except KeyError:
            continue
        if "计入当期损益的政府补助" not in text:
            continue
        # Prefer note section with 与资产相关 / 与收益相关 breakdown
        if "与资产相关" not in text and "与收益相关" not in text:
            continue
        hit = extract_amount_near(pages, page, "合计", min_abs=1e6)
        # More robust: look for line structure
        asset = extract_amount_near(pages, page, "与资产相关", min_abs=1000)
        benefit = extract_amount_near(pages, page, "与收益相关", min_abs=1000)
        total = None
        if asset.get("ok") and benefit.get("ok"):
            total = asset["amount_yuan"] + benefit["amount_yuan"]
        elif hit.get("ok"):
            total = hit["amount_yuan"]
        if total is not None:
            return {
                "ok": True,
                "page": page,
                "pl_grant_total_yuan": total,
                "asset_related_yuan": asset.get("amount_yuan"),
                "benefit_related_yuan": benefit.get("amount_yuan"),
                "note": "P&L grant total (note); distinct from non-recurring S_nr",
            }
    return {"ok": False, "error": "P&L government grant note total not found"}
