"""Caller-supplied statement. Skips the annual-report download and the model.

The listed-company path (``pipeline.run``) is unchanged. This input only
reuses the checker, restatement, judgment, and workpaper. It is not evidence
that the rules fit real unlisted filings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Workpaper source key. Distinct from statement_parse / eastmoney_tabular.
SOURCE_AUDITED_STATEMENT = "audited_statement"


def coerce_amount(value: Any, field: str) -> float | None:
    """None stays missing. Do not turn a blank or a bad value into 0."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"【程序】{field} 不是金额。")
    if isinstance(value, str):
        text = value.strip().replace(",", "")
        if not text:
            return None
        try:
            value = float(text)
        except ValueError as exc:
            raise ValueError(f"【程序】{field} 不是金额。") from exc
    elif not isinstance(value, (int, float)):
        raise ValueError(f"【程序】{field} 不是金额。")
    number = float(value)
    if number != number or number in (float("inf"), float("-inf")):
        raise ValueError(f"【程序】{field} 不是金额。")
    return number


@dataclass
class StatementInput:
    """Totals and footnote amounts already in hand.

    Leave ``S_nr_yuan`` unset when the filing has no non-recurring line.
    After a reviewer classifies that amount, pass it (and a page if known)
    and call the pipeline again. Do not invent the number here.
    """

    code: str
    year: int
    name: str
    P: float | None
    R: float | None
    E: float | None
    footnote: dict[str, Any] = field(default_factory=dict)

    def totals_dict(self) -> dict[str, Any]:
        return {
            "P": coerce_amount(self.P, "利润总额"),
            "R": coerce_amount(self.R, "营业收入"),
            "E": coerce_amount(self.E, "费用化研发"),
            "source": SOURCE_AUDITED_STATEMENT,
            "notes": [
                "合计由调用方提供，不经年报下载，不经模型改写。",
            ],
        }

    def footnote_dict(self) -> dict[str, Any]:
        if not isinstance(self.footnote, dict):
            raise ValueError("【程序】附注金额须是字典，不能由本入口改写。")
        return dict(self.footnote)

    def normalized(self) -> StatementInput:
        code = str(self.code or "").strip()
        if not code:
            raise ValueError("【程序】缺少主体代码。")
        if isinstance(self.year, bool) or not isinstance(self.year, int):
            raise ValueError("【程序】报告期年份须是整数。")
        name = str(self.name or "").strip()
        return StatementInput(
            code=code,
            year=self.year,
            name=name or code,
            P=coerce_amount(self.P, "利润总额"),
            R=coerce_amount(self.R, "营业收入"),
            E=coerce_amount(self.E, "费用化研发"),
            footnote=self.footnote_dict(),
        )
