"""Footnote / table region read-back with page stamp."""

from __future__ import annotations

import re
from typing import Any

from profit_restate.sources.pdf import get_page_text

NUM_RE = re.compile(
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


def _explicit_empty_cell(cell: str) -> bool:
    return _EMPTY_CELL.search(cell.strip()[:80]) is not None


def _digitless_cell(cell: str) -> bool:
    return NUM_RE.search(cell.strip()[:80]) is None


_PCT_UNIT_LINE = re.compile(r"^[（(]\s*%\s*[)）]$")


def _first_cell_number(text: str, label: str) -> float | None:
    """标签后第一个非空行恰为数字时取该数（跳过「（%）」续行）；否则 None。"""
    m = _label_pattern(label).search(text)
    if not m:
        return None
    for line in text[m.end() :].splitlines():
        s = line.strip()
        if not s or _PCT_UNIT_LINE.match(s):
            continue
        return float(s.replace(",", "")) if NUM_RE.fullmatch(s) else None
    return None


def _blank_c_confirmed(text: str) -> bool:
    """资本化格无数字时，须研发投入合计≈费用化，或资本化比重为 0，才按 0；否则不确定。"""
    total = _first_cell_number(text, "研发投入合计")
    expensed = _first_cell_number(text, "费用化研发投入")
    if expensed is None:
        expensed = _first_cell_number(text, "费用化研发支出")
    if total is not None and expensed is not None and abs(total - expensed) <= 1.0:
        return True
    return _first_cell_number(text, "研发投入资本化的比重") == 0.0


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
    for n in NUM_RE.findall(window):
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
            if _explicit_empty_cell(cell):
                c = 0.0
                break
            if _digitless_cell(cell):
                c = 0.0 if _blank_c_confirmed(text) else None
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


# 附注「计入当期损益的政府补助」；排除非经常性损益长句「…，但与公司正常…」。
_PL_GRANT_TITLE_RE = re.compile(
    r"计入\s*当期\s*损益\s*的\s*政府\s*补助(?!\s*[，,]\s*但)"
)
# 整格「与资产相关 / 与收益相关」，排除「与资产相关且持续计入」。
_PL_ASSET_ROW_RE = re.compile(r"与\s*资\s*产\s*相\s*关(?!\s*且)")
_PL_BENEFIT_ROW_RE = re.compile(r"与\s*收\s*益\s*相\s*关(?!\s*且)")
# 下一节标题：截断表体，避免把后一节的类型行加进来。
_PL_SECTION_STOP = re.compile(
    r"(?:"
    r"十二[、.]|"
    r"与金融工具相关的风险|"
    r"涉及政府补助的负债项目|"
    r"报告期末按应收金额确认的政府补助|"
    r"其他说明"
    r")"
)


def _amount_after_match(
    text: str, match: re.Match[str], *, min_abs: float = 1000.0
) -> float | None:
    window = text[match.end() : match.end() + 240]
    for n in NUM_RE.findall(window):
        try:
            v = float(n.replace(",", ""))
        except ValueError:
            continue
        if abs(v) >= min_abs:
            return v
    return None


def _pl_two_row_total(page: int, section: str) -> dict[str, Any] | None:
    """标题后表体：截到下一节 → 取与资产/与收益两行金额加总。"""
    stop = _PL_SECTION_STOP.search(section)
    body = section[: stop.start()] if stop else section
    asset_m = _PL_ASSET_ROW_RE.search(body)
    benefit_m = _PL_BENEFIT_ROW_RE.search(body)
    if asset_m is None or benefit_m is None:
        return None
    asset_v = _amount_after_match(body, asset_m)
    benefit_v = _amount_after_match(body, benefit_m)
    if asset_v is None or benefit_v is None:
        return None
    return {
        "ok": True,
        "page": page,
        "pl_grant_total_yuan": round(asset_v + benefit_v, 2),
        "asset_related_yuan": asset_v,
        "benefit_related_yuan": benefit_v,
        "note": "P&L grant total (note); distinct from non-recurring S_nr",
    }


def find_pl_grant_total(pages: list[dict], hint_pages: list[int] | None = None) -> dict[str, Any]:
    """计入当期损益的政府补助合计：标题 → 表体 → 两行加总。"""
    by_page = {p["page"]: p["text"] for p in pages}
    title_pages = [
        page for page, text in by_page.items() if _PL_GRANT_TITLE_RE.search(text)
    ]
    if hint_pages:
        hinted = [p for p in hint_pages if p in title_pages]
        title_pages = hinted + [p for p in title_pages if p not in hinted]
    candidates: list[int] = []
    for page in title_pages:
        for p in (page, page + 1):
            if p in by_page and p not in candidates:
                candidates.append(p)

    for page in candidates:
        text = by_page[page]
        m = _PL_GRANT_TITLE_RE.search(text)
        if m:
            section = text[m.end() :]
        elif page - 1 in title_pages and (
            _PL_ASSET_ROW_RE.search(text) or _PL_BENEFIT_ROW_RE.search(text)
        ):
            # 标题在上一页、表体落在本页。
            section = text
        else:
            continue
        hit = _pl_two_row_total(page, section)
        if hit is not None:
            return hit
    return {"ok": False, "error": "P&L government grant note total not found"}


# 递延收益—政府补助期末余额。禁止把「涉及政府补助的负债项目」合计
# （含其他应付款 / 尚未满足条件款项）当成余额。
_DEFERRED_NOTE_HEAD_RE = re.compile(
    r"(?:^|\n)\s*(?:\d+[、.．]|（\d+）|\(\d+\))\s*递\s*延\s*收\s*益\s*(?:\n|$)"
)
_LIABILITY_GRANT_HEAD_RE = re.compile(
    r"涉\s*及\s*政\s*府\s*补\s*助\s*的\s*负\s*债\s*项\s*目"
)
_GOV_GRANT_ROW_RE = re.compile(r"政\s*府\s*补\s*助")
_DEFERRED_ROW_RE = re.compile(r"递\s*延\s*收\s*益")
_WIDE_TOTAL_STOP_RE = re.compile(
    r"其\s*他\s*应\s*付\s*款|尚未满足政府补助条件|合\s*计|与?\s*资产\s*相\s*关|与?\s*收益\s*相\s*关"
)
# PDF 常把长金额拆行：「760,050,6 25.49」「5,995,000 .00」「33,920,652. 32」。
# 只在断裂处拼接：千分位组内 1–2 位后断、小数点后断、小数点前断。
_SPLIT_AMOUNT_COMMA = re.compile(r"(?<=,)(\d{1,2})\s+(?=\d)")
_SPLIT_AMOUNT_DOT = re.compile(r"(?<=\d\.)\s+(?=\d)|(?<=\d)\s+(?=\.\d)")


def join_split_amounts(text: str) -> str:
    text = _SPLIT_AMOUNT_COMMA.sub(r"\1", text)
    return _SPLIT_AMOUNT_DOT.sub("", text)


def _nums_in(text: str, *, min_abs: float = 1000.0) -> list[float]:
    out: list[float] = []
    for n in NUM_RE.findall(text):
        try:
            v = float(n.replace(",", ""))
        except ValueError:
            continue
        if abs(v) >= min_abs:
            out.append(v)
    return out


def _last_amount(window: str) -> float | None:
    nums = _nums_in(window)
    return nums[-1] if nums else None


def _deferred_from_note_section(page: int, text: str) -> dict[str, Any] | None:
    """「递延收益」科目附注：政府补助行取年末列（窗口内最后一个大额）。"""
    if _LIABILITY_GRANT_HEAD_RE.search(text):
        return None
    head = _DEFERRED_NOTE_HEAD_RE.search(text)
    if head is None:
        return None
    section = text[head.end() :]
    row = _GOV_GRANT_ROW_RE.search(section)
    if row is None:
        return None
    window = section[row.end() : row.end() + 280]
    stop = re.search(r"(?:^|\n)\s*(?:\d+[、.．]|其他说明)", window)
    if stop:
        window = window[: stop.start()]
    ending = _last_amount(window)
    if ending is None:
        return None
    return {
        "ok": True,
        "page": page,
        "deferred_balance_yuan": ending,
        "measure": "deferred_income_grant",
        "note": "递延收益附注政府补助期末余额，不含负债项目合计",
    }


def _deferred_from_liability_rows(page: int, text: str) -> dict[str, Any] | None:
    """负债项目表：只加总「递延收益」各行期末数，排除合计与其他应付款。"""
    if _LIABILITY_GRANT_HEAD_RE.search(text) is None:
        return None
    start = _LIABILITY_GRANT_HEAD_RE.search(text)
    assert start is not None
    section = text[start.end() :]
    stop = re.search(r"(?:^|\n)\s*(?:\d+[、.．]\s*)?(?:计入当期损益的政府补助|其他说明)", section)
    if stop:
        section = section[: stop.start()]
    endings: list[float] = []
    matches = list(_DEFERRED_ROW_RE.finditer(section))
    for i, m in enumerate(matches):
        # 窗口止于下一行名；否则末列会串入下一行，重复计数
        end = matches[i + 1].start() if i + 1 < len(matches) else m.end() + 220
        window = section[m.end() : end]
        cut = _WIDE_TOTAL_STOP_RE.search(window)
        if cut:
            window = window[: cut.start()]
        ending = _last_amount(window)
        if ending is not None:
            endings.append(ending)
    if not endings:
        return None
    return {
        "ok": True,
        "page": page,
        "deferred_balance_yuan": round(sum(endings), 2),
        "measure": "deferred_income_rows",
        "row_endings_yuan": endings,
        "note": "负债项目表递延收益行期末加总，不含合计/其他应付款",
    }


def find_deferred_grant_balance(
    pages: list[dict], hint_pages: list[int] | None = None
) -> dict[str, Any]:
    """递延收益—政府补助期末余额。合计行与未达标其他应付款不得计入。"""
    by_page = {p["page"]: join_split_amounts(p.get("text") or "") for p in pages}
    order = list(by_page)
    if hint_pages:
        hinted = [p for p in hint_pages if p in by_page]
        order = hinted + [p for p in order if p not in hinted]
    note_hit: dict[str, Any] | None = None
    row_hit: dict[str, Any] | None = None
    for page in order:
        text = by_page[page]
        if note_hit is None:
            note_hit = _deferred_from_note_section(page, text)
        if row_hit is None:
            row_hit = _deferred_from_liability_rows(page, text)
            if row_hit is None and isinstance(page, int):
                # 表题可能在上一页末尾（如 p238 题、p239 表体）
                prev = by_page.get(page - 1)
                if (
                    prev
                    and _LIABILITY_GRANT_HEAD_RE.search(prev)
                    and _DEFERRED_ROW_RE.search(text)
                ):
                    row_hit = _deferred_from_liability_rows(page, prev[-300:] + text)
    if note_hit is not None:
        return note_hit
    if row_hit is not None:
        return row_hit
    return {"ok": False, "error": "deferred income government-grant ending balance not found"}
