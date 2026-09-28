"""Totals (P/R/E) presence checks, submit mismatches, and restate gate."""

from __future__ import annotations

from profit_restate.checker.common import CheckItem, CheckReport, pending_detail, yuan_zh

TOTAL_LABELS = {
    "P": "利润总额",
    "R": "营业收入",
    "E": "费用化研发",
}


def append_totals_checks(rep: CheckReport, *, totals: dict) -> None:
    for k in ("P", "R", "E"):
        label = TOTAL_LABELS[k]
        if totals.get(k) is None:
            rep.items.append(CheckItem(label, False, f"未能直接读到{label}，无法继续核对。", "block"))
        else:
            rep.items.append(CheckItem(label, True, f"{label}为 {yuan_zh(totals[k])}。", "pass"))


def append_submit_mismatch_checks(rep: CheckReport, *, footnote: dict) -> None:
    mismatches = footnote.get("submit_mismatches") or []
    if mismatches:
        detail = "；".join(str(x) for x in mismatches)
        rep.items.append(CheckItem(
            "提交与工具结果不符", False,
            pending_detail("extract", detail + "。提交字段未与本次工具结果对齐，不得写成已核对通过。"),
            "pending_human",
        ))


def append_restate_gate(rep: CheckReport, *, restate_ok: bool) -> None:
    if not restate_ok:
        rep.items.append(CheckItem("调整计算", False, "调整所需输入不完整，无法给出调整后结论。", "block"))
    else:
        rep.items.append(CheckItem("调整计算", True, "调整所需输入已齐全。", "pass"))
