"""Deterministic brief reference opinion from verified workpaper facts.

No LLM. Not a credit rating / score / lending decision.
"""

from __future__ import annotations

from typing import Any

from profit_restate.checker import (
    blocked_from_checker_dict,
    conclusion_verified_from_checker_dict,
    item_name,
    pending_from_checker_dict,
)
from profit_restate.paths import wan_round, yuan_to_wan
from profit_restate.workpaper import indicator_meanings

_WITHHELD_TEXT = "核对未通过或数据未齐，暂不形成意见。"

_DISCLAIMER = (
    "本意见仅依据本页已列示、已核对的事实摘要，供审查人员与自身判断对照；"
    "不构成信用评级、信用分或授信决定。"
)


def _wan(x: float | None) -> str:
    if x is None:
        return "—"
    return f"{wan_round(yuan_to_wan(float(x))):,.1f}"


def _pct(x: float | None) -> str:
    if x is None:
        return "—"
    return f"{float(x) * 100:.1f}%"


def _pending_list(pending_human: Any) -> list[dict[str, Any]]:
    if not pending_human:
        return []
    out: list[dict[str, Any]] = []
    for item in pending_human:
        if isinstance(item, dict):
            # Normalize so callers can read either 名称 or name
            name = item_name(item)
            out.append({**item, "name": name, "名称": name})
        else:
            name = item_name(item)
            out.append({"name": name, "名称": name})
    return out


def build_reference_opinion(
    *,
    code: str,
    year: int,
    name: str | None = None,
    totals: dict[str, Any] | None = None,
    footnote: dict[str, Any] | None = None,
    checker: dict[str, Any] | None = None,
    restate: dict[str, Any] | None = None,
    pending_human: list | None = None,
) -> dict[str, str]:
    """Build ``{"status": "ready"|"degraded"|"withheld", "text": "..."}`` from verified numbers.

    Ready only when restatement dict is complete, checker is not blocked,
    and no conclusion-degrading pending item remains.
    Degraded keeps the trial numbers but must not be read as 已核对通过.
    Otherwise return the fixed withheld sentence (innovation.md).
    """
    checker = checker or {}
    blocked = blocked_from_checker_dict(checker)
    if pending_human is None:
        pending_human = pending_from_checker_dict(checker)

    if blocked or not isinstance(restate, dict) or restate.get("P_star") is None:
        return {"status": "withheld", "text": _WITHHELD_TEXT}

    verified = conclusion_verified_from_checker_dict(checker)
    a_accepted = bool(restate.get("A_accepted", True))
    if not a_accepted:
        verified = False

    code_s = str(code).strip()
    name_s = (name or "").strip()
    if not name_s or name_s == code_s:
        label = f"{code_s} {year}年"
    else:
        label = f"{name_s}（{code_s}）{year}年"

    p = restate.get("P")
    s_nr = restate.get("S_nr")
    c = restate.get("C")
    a_applied = restate.get("A_applied", restate.get("A"))
    a_extracted = restate.get("A_extracted", restate.get("A"))
    a_accepted = bool(restate.get("A_accepted", True))
    p_star = restate.get("P_star")
    d_s = restate.get("D_S")
    d_s_r = restate.get("D_S_R")
    kappa = restate.get("kappa")
    rho_star = restate.get("rho_star")
    layer = restate.get("layer_metric") or "D_S"
    distorted = bool(restate.get("D_S_distorted"))

    paras: list[str] = []
    if not verified and a_accepted:
        paras.append(
            f"对{label}，核对尚未全部通过，下列还原利润仅为试算（结论降级），"
            f"不得写成已核对通过。"
        )
        paras.append(
            f"调整前利润总额为{_wan(p)}万元；"
            f"扣除非经常性政府补助{_wan(s_nr)}万元、本期资本化研发{_wan(c)}万元，"
            f"并按摊销{_wan(a_applied)}万元加回后，试算还原利润为{_wan(p_star)}万元。"
        )
    elif a_accepted:
        paras.append(
            f"对{label}，在合计与附注相关字段已完成程序核对的前提下，"
            f"按固定规则对已核实输入做两项调整，形成如下事实摘要。"
        )
        paras.append(
            f"调整前利润总额为{_wan(p)}万元；"
            f"扣除非经常性政府补助{_wan(s_nr)}万元、本期资本化研发{_wan(c)}万元，"
            f"并加回摊销{_wan(a_applied)}万元后，还原利润为{_wan(p_star)}万元。"
        )
    else:
        paras.append(
            f"对{label}，在已抽出字段基础上按固定规则做试算（摊销未采信，结论降级），"
            f"形成如下事实摘要；不替代人工对摊销的核查。"
        )
        paras.append(
            f"调整前利润总额为{_wan(p)}万元；"
            f"扣除非经常性政府补助{_wan(s_nr)}万元、本期资本化研发{_wan(c)}万元；"
            f"抽出摊销{_wan(a_extracted)}万元未采信、未加入还原，"
            f"还原利润按不加回摊销计算为{_wan(p_star)}万元。"
        )

    # Ratios are descriptive only; 分层口径 itself is not delivered.
    if distorted or layer == "D_S_R":
        grant_line = (
            f"非经常性政府补助占利润总额的比例（D_S）为{_pct(d_s)}，"
            f"用于观察利润对补助的依赖程度；"
            f"因利润总额为负或过小，该比例缺乏解释力，"
            f"改报占营业收入的比例（D_S^R）{_pct(d_s_r)}，"
            f"用于观察补助相对收入规模的影响；"
        )
    else:
        grant_line = (
            f"非经常性政府补助占利润总额的比例（D_S）为{_pct(d_s)}，"
            f"用于观察利润对补助的依赖程度；"
            f"占营业收入的比例（D_S^R）为{_pct(d_s_r)}，"
            f"用于观察补助相对收入规模的影响；"
        )
    paras.append(
        grant_line
        + f"本期资本化研发占研发投入的比例（κ）为{_pct(kappa)}；"
        + f"研发投入占营业收入的比例（ρ*）为{_pct(rho_star)}。"
    )
    meaning = indicator_meanings(restate, totals)
    paras.append(
        "就本期数值而言："
        + meaning["P_star"]
        + meaning["D_S"]
        + meaning["D_S_R"]
        + meaning["kappa"]
        + meaning["rho_star"]
    )

    pending = _pending_list(pending_human)
    if pending:
        names = [item_name(i).strip() for i in pending]
        names = [n for n in names if n]
        if names:
            shown = "、".join(names[:5])
            extra = f"等共{len(names)}项" if len(names) > 5 else f"共{len(names)}项"
            paras.append(
                f"结果说明中仍有待人工事项（{shown}，{extra}）；"
                f"本意见仅供与人工判断对照，不替代对上述事项的核查。"
            )
        else:
            paras.append(
                f"结果说明中仍有待人工事项共{len(pending)}项；"
                f"本意见仅供与人工判断对照，不替代对上述事项的核查。"
            )

    paras.append(_DISCLAIMER)
    status = "ready" if verified else "degraded"
    return {"status": status, "text": "\n\n".join(paras)}
