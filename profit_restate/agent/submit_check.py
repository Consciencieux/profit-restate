"""Submit reconciliation and footnote post-processing helpers."""

from __future__ import annotations

from typing import Any

_C_ROW_LABELS = frozenset({"资本化研发投入", "资本化研发支出"})

_CITATION_LABELS = {
    "find_non_recurring_grant": "非经常性损益明细表",
    "find_rd_capitalization": "研发支出/开发支出表",
    "find_pl_grant_total": "政府补助附注-计入当期损益的政府补助",
    "find_deferred_grant_balance": "递延收益-政府补助期末余额",
}


def c_from_investment_row(found_c: dict[str, Any]) -> bool:
    label = str(found_c.get("C_label") or found_c.get("label") or "").strip()
    return label in _C_ROW_LABELS


def pl_amount_refs(found_pl: dict[str, Any]) -> list[Any]:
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
            if submitted_zero and not c_from_investment_row(found_c):
                pass
            else:
                mismatches.append("提交的本期资本化金额与 find_rd_capitalization 结果不一致")
    submitted_pl = submitted.get("pl_grant_total_yuan")
    if submitted_pl is not None and pl_hits:
        matched = False
        any_total = False
        for hit in pl_hits:
            refs = pl_amount_refs(hit)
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


def normalize_footnote(raw: dict) -> dict:
    out = dict(raw)
    out.setdefault("grant_projects", [])
    out.setdefault("citations", [])
    out.setdefault("inquiry_text", "无")
    out.setdefault("policy_text", "")
    out.setdefault("A_yuan", None)
    return out


def citations_from_tool_log(tool_log: list[dict[str, Any]]) -> list[str]:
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
