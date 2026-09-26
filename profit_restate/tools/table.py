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


_YI_YUAN = re.compile(r"单位\s*[：:]\s*亿元")


def _scale_yi_yuan(text: str) -> float:
    """研发投入情况表若标明「单位：亿元」，金额按亿元换算成元。"""
    return 1e8 if _YI_YUAN.search(text) else 1.0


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
        scale = _scale_yi_yuan(text)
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
                c = float(hit["amount_yuan"]) * scale
                break
        for label in ("费用化研发投入", "费用化研发支出"):
            hit = extract_amount_near(pages, page, label, min_abs=0, text=text)
            if hit.get("ok"):
                e = float(hit["amount_yuan"]) * scale
                break
        for line in text.splitlines():
            if "研发投入资本化的比重" in line or "资本化研发投入占研发投入" in line:
                kappa_line = line.strip()[:200]
                break
        if c is not None or e is not None:
            out: dict[str, Any] = {
                "ok": True,
                "page": page,
                "C_yuan": c,
                "C_label": c_label,
                "E_yuan": e,
                "kappa_line": kappa_line,
            }
            if scale != 1.0:
                out["unit"] = "亿元"
                out["scale"] = scale
            return out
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


# 附注「计入当期损益的政府补助」表；排除非经常性损益长句「…，但与公司正常…」。
_PL_GRANT_TITLE_RE = re.compile(
    r"计入\s*当期\s*损益\s*的\s*政府\s*补助(?!\s*[，,]\s*但)"
)
# 类型行须为整格「与资产相关 / 与收益相关」，排除「与资产相关且持续计入」。
_PL_ASSET_ROW_RE = re.compile(r"与\s*资\s*产\s*相\s*关(?!\s*且)")
_PL_BENEFIT_ROW_RE = re.compile(r"与\s*收\s*益\s*相\s*关(?!\s*且)")
# 回退用：两行尚未齐备且出现下一节标记时截断表体；主路径不依赖本列表。
_PL_SECTION_STOP = re.compile(
    r"(?:"
    r"十二[、.]|"
    r"与金融工具相关的风险|"
    r"涉及政府补助的负债项目|"
    r"报告期末按应收金额确认的政府补助|"
    r"其他说明"
    r")"
)


def _pl_grant_section(text: str) -> str | None:
    """返回「计入当期损益的政府补助」标题之后的表体（不先截断；截断在取数时按需回退）。"""
    m = _PL_GRANT_TITLE_RE.search(text)
    if not m:
        return None
    return text[m.end() :]


def _amount_after_match(
    text: str, match: re.Match[str], *, min_abs: float = 1000.0
) -> float | None:
    window = text[match.end() : match.end() + 240]
    for n in _NUM.findall(window):
        try:
            v = float(n.replace(",", ""))
        except ValueError:
            continue
        if abs(v) >= min_abs:
            return v
    return None


def _pl_rows_in_body(body: str) -> tuple[re.Match[str] | None, re.Match[str] | None]:
    return _PL_ASSET_ROW_RE.search(body), _PL_BENEFIT_ROW_RE.search(body)


def _pl_breakdown_from_section(
    pages: list[dict], page: int, section: str
) -> dict[str, Any] | None:
    """标题后取「与资产相关 + 与收益相关」两行加总。

    主路径：两行均找到（且位于下一节标记之前，若有）即返回，不再往后扫。
    回退：两行未齐备时，若出现 _PL_SECTION_STOP 则截断表体后再判；缺一不采信。
    """
    body = section
    asset_m, benefit_m = _pl_rows_in_body(body)
    stop = _PL_SECTION_STOP.search(body)

    # 主路径：两行已在 stop 之前齐备 → 取数返回，不必依赖截断列表。
    if asset_m is not None and benefit_m is not None:
        later = max(asset_m.start(), benefit_m.start())
        if stop is None or stop.start() > later:
            asset_v = _amount_after_match(body, asset_m)
            benefit_v = _amount_after_match(body, benefit_m)
            if asset_v is not None and benefit_v is not None:
                summed = round(asset_v + benefit_v, 2)
                return {
                    "ok": True,
                    "page": page,
                    "pl_grant_total_yuan": summed,
                    "pl_grant_sum_yuan": summed,
                    "asset_related_yuan": asset_v,
                    "benefit_related_yuan": benefit_v,
                    "note": "P&L grant total (note); distinct from non-recurring S_nr",
                }

    # 回退：两行未齐备（或 stop 插在两行之间）时截断后再取；缺一则不采信。
    if stop is not None:
        body = body[: stop.start()]
        asset_m, benefit_m = _pl_rows_in_body(body)

    if asset_m is None or benefit_m is None:
        return None
    asset_v = _amount_after_match(body, asset_m)
    benefit_v = _amount_after_match(body, benefit_m)
    if asset_v is None or benefit_v is None:
        return None
    summed = round(asset_v + benefit_v, 2)
    return {
        "ok": True,
        "page": page,
        "pl_grant_total_yuan": summed,
        "pl_grant_sum_yuan": summed,
        "asset_related_yuan": asset_v,
        "benefit_related_yuan": benefit_v,
        "note": "P&L grant total (note); distinct from non-recurring S_nr",
    }


def find_pl_grant_total(pages: list[dict], hint_pages: list[int] | None = None) -> dict[str, Any]:
    """计入当期损益的政府补助合计：只解析该标题后的表体两行加总。"""
    by_page = {p["page"]: p["text"] for p in pages}
    seeds = hint_pages or sorted(by_page)

    # 标题页优先；邻页仅在标题跨页时补扫。
    title_pages = [
        page for page, text in by_page.items() if _PL_GRANT_TITLE_RE.search(text)
    ]
    candidates: list[int] = []
    for page in title_pages or seeds:
        for p in (page, page + 1) if title_pages else (page - 1, page, page + 1):
            if p in by_page and p not in candidates:
                candidates.append(p)

    for page in candidates:
        text = by_page[page]
        section = _pl_grant_section(text)
        if section is None:
            # 标题在上一页、表体在本页：须已有类型行，用整页表体试一次。
            if (
                title_pages
                and page - 1 in title_pages
                and (
                    _PL_ASSET_ROW_RE.search(text) or _PL_BENEFIT_ROW_RE.search(text)
                )
            ):
                section = text
            else:
                continue
        hit = _pl_breakdown_from_section(pages, page, section)
        if hit is not None:
            return hit
    return {"ok": False, "error": "P&L government grant note total not found"}
