"""Footnote / table region read-back with page stamp."""

from __future__ import annotations

import re
from typing import Any

from profit_restate.sources.pdf import get_page_text

_NUM = re.compile(
    r"(?<![\d.])(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+\.\d+|-?\d+)(?![\d.])"
)


def _label_pattern(label: str) -> re.Pattern[str]:
    """Allow whitespace/newlines between label characters (PDF line wraps)."""
    parts = [re.escape(ch) for ch in label if not ch.isspace()]
    return re.compile(r"\s*".join(parts))


def read_page(pages: list[dict], page: int) -> dict[str, Any]:
    try:
        text = get_page_text(pages, page)
    except KeyError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "page": page, "text": text, "chars": len(text)}


_EMPTY_CELL = re.compile(r"不适用|为空|无金额|空\s|^\s*[—–\-－]+\s*$")
_RD_CELL_STOP = re.compile(
    r"研发投入合计|费用化研发投入|费用化研发支出|资本化的比重|本期费用化"
)


def _cell_after_label(text: str, label: str, *, span: int = 240) -> str | None:
    m = _label_pattern(label).search(text)
    if not m:
        return None
    window = text[m.end() : m.end() + span]
    stop = _RD_CELL_STOP.search(window)
    return window[: stop.start()] if stop else window[:100]


def _empty_or_zero_cell(cell: str) -> bool:
    snippet = cell.strip()[:80]
    if _EMPTY_CELL.search(snippet):
        return True
    return _NUM.search(snippet) is None


def extract_amount_near(
    pages: list[dict],
    page: int,
    label: str,
    *,
    min_abs: float = 1000.0,
    text: str | None = None,
) -> dict[str, Any]:
    """Find first amount after a label; label match tolerates whitespace, amount from original text."""
    try:
        raw = text if text is not None else get_page_text(pages, page)
    except KeyError as e:
        return {"ok": False, "error": str(e)}

    pat = _label_pattern(label)
    m = pat.search(raw)
    if not m:
        return {"ok": False, "page": page, "label": label, "error": "label not found"}

    # Take a limited window AFTER the label so we do not glue prior-year numbers into this one.
    window = raw[m.end() : m.end() + 240]
    nums: list[float] = []
    for n in _NUM.findall(window):
        try:
            v = float(n.replace(",", ""))
        except ValueError:
            continue
        if abs(v) >= min_abs or (min_abs == 0 and abs(v) >= 0):
            nums.append(v)
    if not nums:
        return {
            "ok": False,
            "page": page,
            "label": label,
            "error": "no amount after label",
            "context": window[:200],
        }
    amount = nums[0]
    header = raw[max(0, m.start() - 80) : m.end() + 80]
    if len(nums) >= 2 and "本期金额" in header and "上期金额" in header:
        if header.find("上期金额") < header.find("本期金额"):
            amount = nums[1]
    return {
        "ok": True,
        "page": page,
        "label": label,
        "amount_yuan": amount,
        "candidates_yuan": nums[:5],
        "context": (raw[max(0, m.start() - 20) : m.end() + 120])[:300],
    }


def _page_has_label(text: str, label: str) -> bool:
    return _label_pattern(label).search(text) is not None


def find_rd_capitalization(pages: list[dict], hint_pages: list[int] | None = None) -> dict[str, Any]:
    """Pull C (本期资本化) and E from R&D investment table if present."""
    scan = hint_pages or [p["page"] for p in pages]
    for page in scan:
        try:
            text = get_page_text(pages, page)
        except KeyError:
            continue
        if not (
            _page_has_label(text, "资本化研发投入")
            or _page_has_label(text, "资本化研发支出")
            or "研发投入资本化的比重" in text
        ):
            continue
        c = None
        c_label = None
        e = None
        kappa_line = None
        for label in ("资本化研发投入", "资本化研发支出"):
            cell = _cell_after_label(text, label)
            if cell is None:
                continue
            c_label = label
            if _empty_or_zero_cell(cell):
                c = 0.0
                break
            hit = extract_amount_near(pages, page, label, min_abs=0, text=text)
            if hit.get("ok"):
                c = hit["amount_yuan"]
                break
        for label in ("费用化研发投入", "费用化研发支出"):
            hit = extract_amount_near(pages, page, label, min_abs=0, text=text)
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
                "C_label": c_label,
                "E_yuan": e,
                "kappa_line": kappa_line,
            }
    return {"ok": False, "error": "R&D capitalization table not found"}


def find_non_recurring_grant(pages: list[dict], hint_pages: list[int] | None = None) -> dict[str, Any]:
    """S_nr from 非经常性损益 — government grant line."""
    labels = [
        "计入当期损益的政府补助，但与公司正常经营业务密切相关",
        "计入当期损益的政府补助",
    ]
    scan = hint_pages or [p["page"] for p in pages]
    for page in scan:
        try:
            text = get_page_text(pages, page)
        except KeyError:
            continue
        if "非经常性损益" not in text and not _page_has_label(text, "政府补助"):
            continue
        for label in labels:
            hit = extract_amount_near(pages, page, label, min_abs=1000, text=text)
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
    """计入当期损益的政府补助合计（附注）。Title and table may span adjacent pages."""
    by_page = {p["page"]: p["text"] for p in pages}
    all_pages = sorted(by_page)
    seeds = hint_pages or all_pages

    title_pages: list[int] = []
    for page in seeds:
        text = by_page.get(page, "")
        if _page_has_label(text, "计入当期损益的政府补助") or (
            "政府补助" in text and ("与资产相关" in text or "与收益相关" in text)
        ):
            title_pages.append(page)

    # Also scan neighbors of hint hits
    candidates: list[int] = []
    for page in title_pages or seeds:
        for p in (page - 1, page, page + 1, page + 2):
            if p in by_page and p not in candidates:
                candidates.append(p)

    for page in candidates:
        text = by_page[page]
        # Prefer pages that carry the asset/benefit breakdown table
        if "与资产相关" not in text and "与收益相关" not in text:
            continue
        asset = extract_amount_near(pages, page, "与资产相关", min_abs=1000, text=text)
        benefit = extract_amount_near(pages, page, "与收益相关", min_abs=1000, text=text)
        # Prefer explicit 合计 after the two lines when present
        total_hit = extract_amount_near(pages, page, "合计", min_abs=1e6, text=text)

        total = None
        asset_v = asset.get("amount_yuan") if asset.get("ok") else None
        benefit_v = benefit.get("amount_yuan") if benefit.get("ok") else None
        if asset_v is not None and benefit_v is not None:
            total = asset_v + benefit_v
        elif total_hit.get("ok"):
            total = total_hit["amount_yuan"]

        if total is not None:
            return {
                "ok": True,
                "page": page,
                "pl_grant_total_yuan": total,
                "pl_grant_sum_yuan": (
                    asset_v + benefit_v
                    if asset_v is not None and benefit_v is not None
                    else None
                ),
                "asset_related_yuan": asset_v,
                "benefit_related_yuan": benefit_v,
                "note": "P&L grant total (note); distinct from non-recurring S_nr",
            }
    return {"ok": False, "error": "P&L government grant note total not found"}
