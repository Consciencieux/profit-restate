"""Chinese narrative / string builders for review judgments.

Computation and enums live in ``profit_restate.judgment.core``; this module only
renders prose from already-decided enums and metrics.
"""

from __future__ import annotations

from typing import Any

from profit_restate.judgment.core import (
    CapitalizationJudgment,
    GrantJudgment,
    ReviewJudgment,
    _num,
    _profitable,
)


def _wan(x: Any) -> str:
    from profit_restate.paths import wan_round, yuan_to_wan

    n = _num(x)
    if n is None:
        return "—"
    return f"{wan_round(yuan_to_wan(n)):,.1f}"


def _pct(x: Any) -> str:
    n = _num(x)
    if n is None:
        return "—"
    return f"{n * 100:.1f}%"


def render_grant_item(j: GrantJudgment, *, amort_note: str | None = None) -> str:
    """本项结论 for the government-grant module. Numbers are evidence, not the judgment."""
    del amort_note
    m = j.metrics
    d_s = _pct(m.get("D_S"))
    d_pl = _pct(m.get("D_pl"))
    p_pl = _wan(m.get("P_star_pl"))
    parts: list[str] = []

    if j.core_impact == "unknown":
        parts.append("非经常性补助不足以形成核心还原判断。")
    elif j.core_impact == "earnings_direction_changed":
        parts.append(
            f"核心还原下，非经常性补助占利润 {d_s}，扣除后盈利方向由盈转亏，"
            "非经常性补助改变了本期盈利性质。"
        )
    elif j.core_impact == "material":
        parts.append(
            f"核心还原下，非经常性补助占利润 {d_s}，扣除后未改变盈利方向，影响较大，"
            "但非经常性补助不是扭转盈亏的因素。"
        )
    else:
        if m.get("P") is not None and not _profitable(m.get("P")):
            parts.append(
                f"核心还原下，非经常性补助占亏损规模 {d_s}，账面本已亏损，"
                "扣除后仍为亏损，非经常性补助不是维持盈利的因素。"
            )
        else:
            parts.append(
                f"核心还原下，非经常性补助占利润 {d_s}，扣除后未改变盈利方向，影响有限，"
                "非经常性补助不是维持盈利的主要因素。"
            )

    if j.sensitivity == "high":
        remain = ""
        raw_pl = m.get("P_star_pl")
        if raw_pl is not None:
            remain = (
                "对照利润转为亏损"
                if not _profitable(raw_pl)
                else f"对照利润仍为正（{p_pl}万元）"
            )
        parts.append("年报同时披露两套政府补助口径，不能混用。")
        parts.append(
            f"宽口径下计入当期损益的政府补助占利润 {d_pl}；"
            + (f"即使全部扣除后{remain}。" if remain else "")
        )
        parts.append("利润对政府补助较敏感。对照只作敏感性观察，不改核心还原。")
    elif j.show_sensitivity:
        parts.append(
            f"年报同时披露两套政府补助口径，不能混用；已展开敏感性对照（计入损益占利润 {d_pl}），"
            "但未达到「较敏感」门槛。"
        )
        parts.append("对照只作敏感性观察，不改核心还原。")
    elif j.sensitivity == "low":
        parts.append("计入损益合计占利润不高，宽口径下利润对政府补助不敏感。")

    if j.dependence == "strong":
        parts.append("扣除相关补助后利润接近零或转负，且占利润比例高，盈利对政府补助存在较强依赖。")
    else:
        parts.append("单期数据不足以认定存在政府补助依赖。")
    return "".join(parts)


def render_capex_item(
    j: CapitalizationJudgment,
    *,
    a_note: str = "已采信",
) -> str:
    m = j.metrics
    c = m.get("C")
    kappa = _pct(m.get("kappa"))
    a_applied = _wan(m.get("A_applied"))
    parts: list[str] = []
    if j.capitalization_level == "none" or j.expense_deferment == "none":
        parts.append(
            f"本期资本化研发为 0，不存在通过资本化将研发费用递延确认的问题。"
            f"摊销抽取与计入还原一致，状态为{a_note}。"
        )
        return "".join(parts)

    if j.capitalization_level == "unknown":
        parts.append("本期资本化研发未能形成判断。")
        return "".join(parts)

    level_zh = "较高" if j.capitalization_level == "high" else "有限"
    parts.append(
        f"本期资本化研发 {_wan(c)} 万元，占研发投入 {kappa}，资本化程度{level_zh}，"
        "部分研发支出未在当期费用化。"
    )
    if j.profit_impact == "material":
        parts.append("资本化净额相对利润规模较大，对当期利润存在明显影响。")
    elif j.profit_impact == "limited":
        parts.append("资本化净额相对利润规模有限。")
    elif j.profit_impact == "unusable_base":
        parts.append("账面利润为负或接近零，不以资本化/利润比例判断影响大小。")
    parts.append(f"计入还原的摊销为 {a_applied} 万元，{a_note}。")
    if j.direction_changed:
        parts.append("仅就资本化调整而言，盈亏方向发生变化。")
    else:
        parts.append("按本作品口径计回费用并加回已采信摊销后，未单独因资本化改变盈利方向。")
    return "".join(parts)


def render_table_synthesis(
    j: ReviewJudgment,
    *,
    title: str,
    pending: list[str] | None = None,
    deferred_balance_yuan: Any = None,
) -> str:
    g, c, o = j.grant, j.capitalization, j.overall
    p_star = _wan(o.metrics.get("P_star"))
    book_pos = _profitable(o.metrics.get("P"))
    rest_pos = _profitable(o.metrics.get("P_star"))

    if o.direction_changed and book_pos and not rest_pos:
        core = (
            f"核心结论：{title}账面为盈利，调整后利润{p_star}万元已转为亏损，"
            "核心盈利方向发生变化。"
        )
    elif rest_pos:
        core = f"核心结论：{title}两项调整后利润为{p_star}万元，仍为盈利，核心盈利方向未发生变化。"
    else:
        core = f"核心结论：{title}调整后利润{p_star}万元，仍为亏损，核心盈利方向未由亏转盈。"
        snr = _num(g.metrics.get("S_nr"))
        if snr is not None and snr > 0:
            core += "非经常补助只缩小了亏损，没有撑起账面盈利。"

    if c.capitalization_level == "none" or c.expense_deferment == "none":
        core += "本期未发生研发支出资本化。"
    elif c.expense_deferment == "present":
        core += (
            f"本期资本化{ _wan(c.metrics.get('C')) }万元，"
            f"占研发投入{_pct(c.metrics.get('kappa'))}，部分研发费用后移。"
        )

    attn: list[str] = []
    if g.sensitivity == "high" or g.dependence == "strong" or g.show_sensitivity:
        pl = _wan(g.metrics.get("S_pl"))
        share = _pct(g.metrics.get("D_pl"))
        p_pl = _wan(g.metrics.get("P_star_pl"))
        if g.metrics.get("P_star_pl") is not None and not _profitable(g.metrics.get("P_star_pl")):
            conclusion = f"对照利润转为亏损（{p_pl}万元）"
        elif g.metrics.get("P_star_pl") is not None:
            conclusion = f"对照利润仍为正（{p_pl}万元）"
        else:
            conclusion = "对照利润未能计算"
        grant_bit = (
            f"政府补助方面：计入当期损益的政府补助合计{pl}万元，占利润{share}；"
            f"同一套资本化调整下全额扣除后{conclusion}。"
            "该对照不改变核心还原，还原仍只扣非经常补助。"
        )
        if g.sensitivity == "high":
            grant_bit += "宽口径下利润对政府补助较敏感。"
        if g.dependence == "strong":
            grant_bit += "本期数据达到较强依赖门槛。"
        else:
            grant_bit += "单期数据不足以认定存在政府补助依赖。"
        if deferred_balance_yuan is not None and _num(deferred_balance_yuan) is not None:
            grant_bit += (
                f"期末递延收益—政府补助余额{_wan(deferred_balance_yuan)}万元，属存量，"
                "不计入核心还原，不据此推断未来利润。"
            )
        attn.append(grant_bit)
    else:
        attn.append("政府补助方面：补助不是本期主要调整因素。")

    if c.expense_deferment == "present":
        attn.append(
            f"研发资本化方面：本期资本化{_wan(c.metrics.get('C'))}万元，"
            f"占研发投入{_pct(c.metrics.get('kappa'))}，已按规则计回费用。"
        )

    text = core
    if attn:
        text += "\n\n关注事项：" + "".join(attn)
    if o.verification_state in {"trial", "blocked"} or pending:
        text += "以上为试算。"
    return text


def render_quality_review(
    j: ReviewJudgment,
    *,
    title: str,
    pending: list[str] | None = None,
) -> str:
    g, c, o = j.grant, j.capitalization, j.overall
    p_star = _wan(o.metrics.get("P_star"))
    rest_pos = _profitable(o.metrics.get("P_star"))
    d_s = _pct(g.metrics.get("D_S"))
    d_pl = _pct(g.metrics.get("D_pl"))

    if o.direction_changed and _profitable(o.metrics.get("P")) and not rest_pos:
        head = (
            f"{title}经两项调整后由盈转亏，调整后利润{p_star}万元，核心盈利方向发生变化。"
        )
    elif rest_pos:
        head = (
            f"{title}经两项调整后仍为盈利，调整后利润{p_star}万元，核心盈利方向未发生变化。"
        )
    else:
        head = f"{title}经两项调整后仍为亏损，调整后利润{p_star}万元。"

    if g.core_impact == "earnings_direction_changed":
        grant_core = f"非经常性补助占利润{d_s}，扣除后改变了盈利性质。"
    elif not _profitable(o.metrics.get("P")):
        grant_core = "账面本已亏损，非经常性补助不是维持盈利的因素。"
    else:
        grant_core = f"非经常性补助占利润{d_s}，不是维持盈利的主要因素。"

    if g.sensitivity == "high":
        grant_wide = (
            f"计入当期损益的政府补助合计{_wan(g.metrics.get('S_pl'))}万元，占利润{d_pl}，"
            "宽口径下利润对政府补助较敏感；该对照不改变核心还原，还原仍只扣非经常补助。"
        )
        p_pl = g.metrics.get("P_star_pl")
        if p_pl is not None:
            if _profitable(p_pl):
                grant_wide += f"即使全部扣除后对照利润仍为正（{_wan(p_pl)}万元）。"
            else:
                grant_wide += f"即使全部扣除后对照利润转为亏损（{_wan(p_pl)}万元）。"
    elif g.show_sensitivity:
        grant_wide = (
            f"计入当期损益的政府补助合计{_wan(g.metrics.get('S_pl'))}万元，占利润{d_pl}，"
            "已展开敏感性对照，但未达到「较敏感」门槛；该对照不改变核心还原。"
        )
    else:
        grant_wide = "宽口径下利润对政府补助不敏感。"

    if g.dependence == "strong":
        dep = "本期数据达到较强依赖门槛。"
    else:
        dep = "单期数据不足以认定存在政府补助依赖。"

    if c.capitalization_level == "none" or c.expense_deferment == "none":
        cap = "本期未发生研发支出资本化，因此不存在因研发资本化导致的当期费用确认后移。"
    else:
        cap = (
            f"本期资本化研发{_wan(c.metrics.get('C'))}万元，占研发投入{_pct(c.metrics.get('kappa'))}，"
            "部分研发支出未在当期费用化，已按规则计回费用。"
        )
        if c.profit_impact == "material":
            cap += "资本化对当期利润存在明显影响。"
        if c.direction_changed:
            cap += "仅就资本化调整而言盈亏方向发生变化。"

    text = (
        f"整体判断：{head}{grant_core}{grant_wide}{dep}{cap}"
    )
    pending_names = [str(x) for x in (pending or []) if x]
    if o.verification_state in {"trial", "blocked"} or pending_names:
        text += (
            "因" + "、".join(pending_names[:4] or ["尚未核对事项"])
            + "尚未核对，本页不得写成已核对通过，还原结果仅供对照。"
        )
    return text

