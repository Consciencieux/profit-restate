"""Capitalization / amortization acceptance checks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from profit_restate.checker.common import CheckItem, CheckReport, pending_detail, yuan_zh


def rollforward_discloses_zero_amortization(footnote: dict) -> bool:
    """开发支出本期减少两栏均为 0/空，视为已披露本期摊销为 0。"""
    if footnote.get("A_rollforward_empty") is True:
        return True
    to_intan = footnote.get("A_to_intangible_yuan")
    to_pnl = footnote.get("A_to_pnl_yuan")
    if to_intan is None or to_pnl is None:
        return False
    return abs(float(to_intan)) <= 1.0 and abs(float(to_pnl)) <= 1.0


@dataclass
class AmortizationDecision:
    """摊销采信结论：抽出数保留展示；未采信时还原不加回（applied=0）。"""

    extracted: float | None
    applied: float
    accepted: bool
    reject_reason: str | None  # None | missing | disclosed_zero | looks_like_rd_total | looks_like_C | looks_like_E
    c_plus_e: float | None = None
    tolerance: float | None = None
    page: Any = None


def amount_near(a: float, b: float) -> tuple[bool, float]:
    """绝对 1 元与相对 0.1% 取较大者为容差。"""
    tol = max(1.0, 0.001 * abs(float(b)))
    return abs(float(a) - float(b)) <= tol, tol


def decide_amortization(footnote: dict, totals: dict) -> AmortizationDecision:
    """判定摊销是否采信。比较用附注 C + 合计直读 E；缺一则不做「约等于投入合计」判定。"""
    c = footnote.get("C_yuan")
    a = footnote.get("A_yuan")
    e = totals.get("E")
    page = footnote.get("A_page")

    if c is not None and float(c) > 0 and a is None:
        if rollforward_discloses_zero_amortization(footnote):
            return AmortizationDecision(
                extracted=0.0,
                applied=0.0,
                accepted=True,
                reject_reason="disclosed_zero",
                page=page or footnote.get("dev_expend_page"),
            )
        return AmortizationDecision(
            extracted=None,
            applied=0.0,
            accepted=False,
            reject_reason="missing",
            page=page,
        )

    if a is None:
        return AmortizationDecision(
            extracted=None,
            applied=0.0,
            accepted=True,
            reject_reason=None,
            page=page,
        )

    a_f = float(a)
    # 仅当 C、E 齐全且本期有资本化时，才做「抄成投入合计 / 抄成 C / 抄成 E」检测
    if c is not None and float(c) > 0 and e is not None:
        c_f, e_f = float(c), float(e)
        c_plus_e = c_f + e_f
        for reason, ref in (
            ("looks_like_rd_total", c_plus_e),
            ("looks_like_C", c_f),
            ("looks_like_E", e_f),
        ):
            near, tol = amount_near(a_f, ref)
            if near:
                return AmortizationDecision(
                    extracted=a_f,
                    applied=0.0,
                    accepted=False,
                    reject_reason=reason,
                    c_plus_e=c_plus_e,
                    tolerance=tol,
                    page=page,
                )

    return AmortizationDecision(
        extracted=a_f,
        applied=a_f,
        accepted=True,
        reject_reason=None,
        page=page,
    )


def append_capitalization_checks(
    rep: CheckReport, *, footnote: dict, totals: dict
) -> AmortizationDecision:
    """Append C / amortization check items; return the amortization decision."""
    c = footnote.get("C_yuan")
    if c is None:
        rep.items.append(CheckItem(
            "本期资本化研发", False,
            pending_detail("extract", "未能从附注确定本期资本化研发金额。"),
            "pending_human",
        ))
    else:
        page = footnote.get("C_page")
        page_note = f"（见第 {page} 页）" if page is not None else ""
        rep.items.append(CheckItem("本期资本化研发", True, f"本期资本化研发为 {yuan_zh(c)}{page_note}。", "pass"))
        if page is None:
            rep.items.append(CheckItem(
                "本期资本化缺页码", False,
                pending_detail("extract", "已抽出本期资本化研发金额，但无工具页码，不得写成已核对通过。"),
                "pending_human",
            ))

    dec = decide_amortization(footnote, totals)
    page = footnote.get("A_page")
    page_note = f"（见第 {page} 页）" if page is not None else ""
    if dec.reject_reason == "missing":
        rep.items.append(CheckItem(
            "资本化摊销", False,
            pending_detail(
                "report",
                "本期有资本化研发，但附注未单独披露当期摊销；还原不加回摊销，不得写成已核对通过。",
            ),
            "pending_human",
        ))
    elif dec.reject_reason in {"looks_like_rd_total", "looks_like_C", "looks_like_E"}:
        assert dec.extracted is not None
        # looks_like_* 仅在 decide_amortization 判定 C>0（及需要时 E 有值）后出现。
        assert c is not None
        e = totals.get("E")
        assert e is not None
        c_f, e_f = float(c), float(e)
        if dec.reject_reason == "looks_like_rd_total":
            assert dec.c_plus_e is not None and dec.tolerance is not None
            c_page = footnote.get("C_page")
            c_page_note = f"（见第 {c_page} 页）" if c_page is not None else ""
            name = "摊销疑似抽成研发投入合计"
            detail = (
                f"抽出摊销 {yuan_zh(dec.extracted)}{page_note}，"
                f"与资本化 {yuan_zh(c_f)}{c_page_note}加费用化 {yuan_zh(e_f)} "
                f"之和 {yuan_zh(dec.c_plus_e)} 相差不超过 {yuan_zh(dec.tolerance)}；"
                "疑似把研发投入合计误当作摊销。"
                "结果说明保留抽出数；还原不加回该笔，不得写成已核对通过。"
            )
        elif dec.reject_reason == "looks_like_C":
            name = "摊销疑似抽成资本化金额"
            detail = (
                f"抽出摊销 {yuan_zh(dec.extracted)}{page_note} 与本期资本化 "
                f"{yuan_zh(c_f)} 几乎相等；疑似同一行抄错。"
                "结果说明保留抽出数；还原不加回该笔，不得写成已核对通过。"
            )
        else:
            name = "摊销疑似抽成费用化研发"
            detail = (
                f"抽出摊销 {yuan_zh(dec.extracted)}{page_note} 与费用化研发 "
                f"{yuan_zh(e_f)} 几乎相等；疑似同一行抄错。"
                "结果说明保留抽出数；还原不加回该笔，不得写成已核对通过。"
            )
        rep.items.append(CheckItem(name, False, pending_detail("extract", detail), "pending_human"))
    else:
        if dec.reject_reason == "disclosed_zero":
            amort_detail = "开发支出本期减少「确认为无形资产 / 转入当期损益」为空，按已披露摊销 0 采信，不加回。"
        else:
            amort_detail = f"资本化摊销 {yuan_zh(dec.applied)} 已采信并计入还原{page_note}。"
        rep.items.append(CheckItem("资本化摊销", True, amort_detail, "pass"))
        if dec.accepted and abs(float(dec.applied)) > 1.0 and page is None:
            rep.items.append(CheckItem(
                "摊销缺页码", False,
                pending_detail("extract", "摊销已采信并计入还原，但无工具页码，不得写成已核对通过。"),
                "pending_human",
            ))
    return dec


def append_policy_check(rep: CheckReport, *, footnote: dict) -> None:
    policy = str(footnote.get("policy_text") or "")
    if not policy.strip():
        return
    grantish = any(k in policy for k in ("政府补助", "与资产相关", "与收益相关", "递延收益"))
    rdish = any(k in policy for k in ("开发阶段", "研究阶段", "资本化条件", "开发支出", "内部研究开发"))
    if grantish and not rdish:
        rep.items.append(CheckItem(
            "资本化政策疑似抽成补助政策", False,
            pending_detail(
                "extract",
                "「资本化政策」栏摘到的是政府补助会计政策，不是研发资本化条件；不得采信为资本化政策。",
            ),
            "pending_human",
        ))
