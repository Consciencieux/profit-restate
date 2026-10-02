"""Direct-read of three statement totals: P (利润总额), R (营业收入), E (费用化研发).

Prefer deterministic parse of the annual-report consolidated income statement for
P/R (the report itself is the official disclosure). Fall back to the Eastmoney
income-sheet API only when the report text cannot be parsed. E always comes from
report text. Not standard XBRL. Never pass these fields through the model.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

import httpx

from profit_restate.sources.pdf import extract_pages


@dataclass
class Totals:
    code: str
    year: int
    P: float | None = None  # 利润总额 元
    R: float | None = None  # 营业收入 元
    E: float | None = None  # 费用化研发 元
    source: str = "unset"  # eastmoney_tabular | statement_parse | mixed
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["notes"] = self.notes
        return d


def read_totals(code: str, year: int, pdf_path) -> Totals:
    totals = Totals(code=code, year=year, notes=[])

    pages = extract_pages(pdf_path)
    stmt = _parse_income_statement(pages)
    if stmt.get("P") is not None:
        totals.P = stmt["P"]
        totals.notes.append(f"P from consolidated income statement p.{stmt.get('P_page')}.")
    if stmt.get("R") is not None:
        totals.R = stmt["R"]
        totals.notes.append(f"R from consolidated income statement p.{stmt.get('R_page')}.")
    if totals.P is not None and totals.R is not None:
        totals.source = "statement_parse"

    # 年报解析不到时才回退到东财；来源如实记入结果说明。
    if totals.P is None or totals.R is None:
        em_row = _try_eastmoney_income(code, year)
        if em_row:
            from_report = totals.source == "statement_parse"
            if totals.P is None:
                totals.P = em_row.get("TOTAL_PROFIT")
            if totals.R is None:
                totals.R = em_row.get("TOTAL_OPERATE_INCOME")
            totals.source = "mixed" if from_report else "eastmoney_tabular"
            totals.notes.append(
                "P/R filled from Eastmoney income API (tabular disclosure; not XBRL instance)."
            )
        else:
            totals.notes.append(
                "Eastmoney income API unavailable; P/R must come from report text."
            )

    e = _parse_rd_expense(pages)
    if e.get("E") is not None:
        totals.E = e["E"]
        totals.notes.append(f"E from R&D / income-statement line p.{e.get('E_page')}.")

    if totals.P is None or totals.R is None or totals.E is None:
        missing = [k for k, v in (("P", totals.P), ("R", totals.R), ("E", totals.E)) if v is None]
        raise RuntimeError(
            f"【数据源】合计直读失败：缺少字段 {missing}（{code} {year}）。"
        )

    if totals.source == "unset":
        totals.source = "statement_parse"
    return totals


def _try_eastmoney_income(code: str, year: int) -> dict | None:
    date = f"{year}-12-31"
    url = (
        "https://datacenter-web.eastmoney.com/api/data/v1/get"
        "?reportName=RPT_DMSK_FN_INCOME&columns=ALL"
        f"&filter=(SECURITY_CODE%3D%22{code}%22)(REPORT_DATE%3D%27{date}%27)"
        "&pageNumber=1&pageSize=1&sortTypes=-1&sortColumns=REPORT_DATE"
        "&source=WEB&client=WEB"
    )
    try:
        with httpx.Client(timeout=20.0) as client:
            r = client.get(url)
            r.raise_for_status()
            data = r.json()
        rows = (data.get("result") or {}).get("data") or []
        return rows[0] if rows else None
    except Exception:
        return None


_NUM = re.compile(
    r"(?<![\d.])(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+\.\d+|-?\d+)(?![\d.])"
)


def _parse_num(s: str) -> float:
    return float(s.replace(",", ""))


def _parse_income_statement(pages: list[dict]) -> dict:
    """Locate consolidated 利润表 block and pull 营业收入 / 利润总额."""
    out: dict = {}
    for p in pages:
        text = p["text"]
        if "利润表" not in text and "合併利潤表" not in text:
            # still allow if strong anchors present
            if "营业收入" not in text or "利润总额" not in text:
                continue
        # Prefer pages that look like the actual statement (have 附注 column cues)
        if "营业收入" in text and "营业总收入" not in text[:200]:
            pass
        if "营业收入" in text:
            m = _line_amount(text, ["营业收入", "一、营业收入"])
            if m is not None and out.get("R") is None:
                out["R"] = m
                out["R_page"] = p["page"]
        if "利润总额" in text:
            m = _line_amount(text, ["利润总额", "四、利润总额", "三、利润总额"])
            if m is not None and out.get("P") is None:
                # Guard: profit total usually < revenue for healthy firms; still accept
                out["P"] = m
                out["P_page"] = p["page"]
        if out.get("P") and out.get("R"):
            break
    return out


def _parse_rd_expense(pages: list[dict]) -> dict:
    """费用化研发：优先研发投入表「费用化研发投入」，否则利润表「研发费用」."""
    for p in pages:
        text = p["text"]
        if "费用化研发投入" in text or "费用化研发支出" in text:
            m = _line_amount(text, ["费用化研发投入", "费用化研发支出"])
            if m is not None:
                return {"E": m, "E_page": p["page"]}
    for p in pages:
        text = p["text"]
        if "研发费用" in text and ("利润表" in text or "本期金额" in text or "附注" in text):
            m = _line_amount(text, ["研发费用"])
            if m is not None and m > 1e6:  # skip tiny footnote hits
                return {"E": m, "E_page": p["page"]}
    return {}


def _prefer_current_year(cands: list[float], header: str) -> float:
    """SSE/SZSE statements list 本期金额 before 上期金额; invert if header is reversed."""
    if len(cands) == 1:
        return cands[0]
    if "上期金额" in header and "本期金额" in header:
        if header.find("上期金额") < header.find("本期金额"):
            return cands[1]
        return cands[0]
    if "上年金额" in header and "本期金额" in header:
        if header.find("上年金额") < header.find("本期金额"):
            return cands[1]
        return cands[0]
    return cands[0]


def _line_amount(text: str, labels: list[str]) -> float | None:
    """Find first plausible amount after a label; prefer 本期 over 上期."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        for lab in labels:
            if lab not in line:
                continue
            header = "\n".join(lines[max(0, i - 3) : i + 1])
            nums = _NUM.findall(line)
            cands = []
            for n in nums:
                try:
                    v = _parse_num(n)
                except ValueError:
                    continue
                if abs(v) >= 1000:
                    cands.append(v)
            if cands:
                return _prefer_current_year(cands, header)
            for j in range(1, 3):
                if i + j >= len(lines):
                    break
                nums2 = _NUM.findall(lines[i + j])
                cands2 = []
                for n in nums2:
                    try:
                        v = _parse_num(n)
                    except ValueError:
                        continue
                    if abs(v) >= 1000:
                        cands2.append(v)
                if cands2:
                    look = header + "\n" + lines[i + j]
                    return _prefer_current_year(cands2, look)
    return None
