"""Government-grant domain checks (S_nr, P&L total, projects, deferred)."""

from __future__ import annotations

from profit_restate.checker.common import CheckItem, CheckReport, pending_detail, yuan_zh


def append_snr_checks(rep: CheckReport, *, footnote: dict) -> None:
    s_nr = footnote.get("S_nr_yuan")
    if s_nr is None:
        rep.items.append(CheckItem("非经常性政府补助", False, "未能从附注抽出非经常性政府补助金额。", "block"))
        return
    page = footnote.get("S_nr_page")
    page_note = f"（见第 {page} 页）" if page is not None else ""
    rep.items.append(CheckItem("非经常性政府补助", True, f"非经常性政府补助为 {yuan_zh(s_nr)}{page_note}。", "pass"))
    if page is None:
        rep.items.append(CheckItem(
            "非经常补助缺页码", False,
            pending_detail("extract", "已抽出非经常性政府补助金额，但无工具页码，不得写成已核对通过。"),
            "pending_human",
        ))


def append_deferred_balance_checks(rep: CheckReport, *, footnote: dict) -> None:
    bal = footnote.get("deferred_balance_yuan")
    if bal is None:
        # 缺字段整项不阻断、不降级；结果说明写「未抽出，不推断」。
        return
    bal_page = footnote.get("deferred_balance_page")
    bal_page_note = f"（见第 {bal_page} 页）" if bal_page is not None else ""
    rep.items.append(CheckItem(
        "递延收益—政府补助期末余额",
        True,
        f"递延收益—政府补助期末余额为 {yuan_zh(bal)}{bal_page_note}；不改变还原。",
        "pass",
    ))
    if bal_page is None:
        rep.items.append(CheckItem(
            "递延收益余额缺页码",
            False,
            pending_detail(
                "extract",
                "已抽出递延收益—政府补助期末余额，但无工具页码，不得写成已核对通过。",
            ),
            "pending_human",
        ))


def append_grant_caliber_checks(rep: CheckReport, *, footnote: dict) -> None:
    s_nr = footnote.get("S_nr_yuan")
    pl_total = footnote.get("pl_grant_total_yuan")
    if s_nr is None or pl_total is None:
        return
    if abs(pl_total - s_nr) > 1.0:
        detail = "两套不一致；还原用非经常补助；不作改数凑平（金额见调整项备查）。"
    else:
        detail = "计入损益补助合计与非经常性政府补助一致。"
    rep.items.append(CheckItem("两套政府补助口径", True, detail, "pass"))


def append_grant_projects_checks(rep: CheckReport, *, footnote: dict) -> None:
    projects = footnote.get("grant_projects")
    if not projects:
        return
    s_nr = footnote.get("S_nr_yuan")
    pl_total = footnote.get("pl_grant_total_yuan")
    rep.items.append(CheckItem("项目级政府补助清单", True, f"已抽出 {len(projects)} 个补助项目。", "pass"))
    amounts: list[float] = []
    missing_amount = False
    for p in projects:
        if not isinstance(p, dict):
            continue
        raw = p.get("amount_yuan")
        if raw is None:
            missing_amount = True
            break
        amounts.append(float(raw))
    if missing_amount:
        rep.items.append(CheckItem(
            "项目级补助明细加总", False,
            pending_detail("extract", "项目级清单中有条目缺少金额，无法与附注合计核对。"),
            "pending_human",
        ))
        return
    summed = sum(amounts)
    refs: list[tuple[str, float]] = []
    if s_nr is not None:
        refs.append(("非经常性政府补助", float(s_nr)))
    if pl_total is not None:
        refs.append(("计入损益补助合计", float(pl_total)))
    if refs and not any(abs(summed - val) <= 1.0 for _, val in refs):
        shown = "、".join(f"{lab} {yuan_zh(val)}" for lab, val in refs)
        rep.items.append(CheckItem(
            "项目级补助明细加总", False,
            pending_detail(
                "report",
                f"项目明细加总为 {yuan_zh(summed)}，与{shown}均相差超过 1 元；"
                "不得改数凑平，调整后利润仅作试算。",
            ),
            "pending_human",
        ))
    elif refs:
        matched = next(lab for lab, val in refs if abs(summed - val) <= 1.0)
        rep.items.append(CheckItem(
            "项目级补助明细加总", True,
            f"项目明细加总 {yuan_zh(summed)} 与{matched}一致。",
            "pass",
        ))
