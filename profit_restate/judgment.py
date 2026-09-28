"""Deterministic review judgments. Enums first; prose is a translation.

Contrast-table display (`grant_contrast_material` / show_sensitivity) is not the
same gate as sensitivity_judgment. Single-year data cannot claim multi-year
subsidy dependence.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from profit_restate.restate import EPS

# Core non-recurring impact vs profit. 17.2% (688696) is limited; 30% starts material.
CORE_MATERIAL_DS = 0.30

# Sensitivity judgment (not the contrast-table trigger).
# Display may open at D_pl >= 20%; "较敏感" only at D_pl >= 50% (existing "高" band).
SENSITIVITY_HIGH_D_PL = 0.50

# Dependence: high bar, default not_identifiable. No multi-year persistence.
DEPENDENCE_D_PL = 0.50
DEPENDENCE_RESIDUAL = 0.05  # P*_pl / P when P > 0; near-zero or negative → may qualify

# Capitalization share of R&D spend.
KAPPA_HIGH = 0.30

# Capitalization vs |P|; 20% is material relative to book profit.
CAPEX_MATERIAL_TO_P = 0.20

# |P| below this (yuan) makes C/|P| unusable as a ranking.
NEAR_ZERO_YUAN = 10_000.0

ZERO_YUAN = 0.05  # display rounding floor, yuan

# Contrast-table display only. Not the sensitivity judgment.
CONTRAST_D_PL = 0.20
CONTRAST_GAP_TO_P = 0.10


def grant_contrast_material(restate: dict[str, Any] | None, footnote: dict[str, Any] | None = None) -> bool:
    """Whether to expand the sensitivity table. Independent of sensitivity_judgment."""
    r = restate or {}
    f = footnote or {}
    p = _num(r.get("P"))
    s_nr = _num(r.get("S_nr", f.get("S_nr_yuan")))
    s_pl = _num(r.get("S_pl", f.get("pl_grant_total_yuan")))
    d_pl = _num(r.get("D_pl"))
    if d_pl is not None and d_pl >= CONTRAST_D_PL:
        return True
    if s_nr is None or s_pl is None or p is None:
        return False
    diff = abs(s_pl - s_nr)
    denom = max(abs(p), 1.0)
    return (diff / denom) >= CONTRAST_GAP_TO_P


def _num(x: Any) -> float | None:
    if x is None or x == "—":
        return None
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    try:
        return float(str(x).replace(",", "").replace("%", ""))
    except (TypeError, ValueError):
        return None


def _zero(x: Any) -> bool:
    n = _num(x)
    return n is None or abs(n) < ZERO_YUAN


def _profitable(x: Any) -> bool:
    n = _num(x)
    return n is not None and n > 0


def _ratio(num: Any, den: Any) -> float | None:
    n, d = _num(num), _num(den)
    if n is None or d is None:
        return None
    return n / (abs(d) + EPS)


@dataclass
class GrantJudgment:
    core_direction: str  # unchanged | changed | unknown
    core_impact: str  # limited | material | earnings_direction_changed | unknown
    sensitivity: str  # low | high | unknown
    dependence: str  # not_identifiable | strong
    show_sensitivity: bool
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CapitalizationJudgment:
    capitalization_level: str  # none | limited | high | unknown
    expense_deferment: str  # none | present | unknown
    profit_impact: str  # none | limited | material | unusable_base | unknown
    direction_changed: bool | None
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OverallJudgment:
    direction_changed: bool | None
    attention_items: list[str]
    verification_state: str  # verified | trial | blocked | unknown
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ReviewJudgment:
    grant: GrantJudgment
    capitalization: CapitalizationJudgment
    overall: OverallJudgment

    def to_dict(self) -> dict[str, Any]:
        return {
            "grant": self.grant.to_dict(),
            "capitalization": self.capitalization.to_dict(),
            "overall": self.overall.to_dict(),
        }


def judge_grant(
    restate: dict[str, Any] | None,
    footnote: dict[str, Any] | None = None,
) -> GrantJudgment:
    r = restate or {}
    f = footnote or {}
    p = _num(r.get("P"))
    s_nr = _num(r.get("S_nr", f.get("S_nr_yuan")))
    s_pl = _num(r.get("S_pl", f.get("pl_grant_total_yuan")))
    d_s = _num(r.get("D_S"))
    if d_s is None and p is not None and s_nr is not None:
        d_s = s_nr / (abs(p) + EPS)
    d_pl = _num(r.get("D_pl"))
    if d_pl is None and p is not None and s_pl is not None:
        d_pl = s_pl / (abs(p) + EPS)
    p_minus_snr = None if p is None or s_nr is None else p - s_nr
    c = _num(r.get("C", f.get("C_yuan"))) or 0.0
    a = _num(r.get("A_applied", r.get("A", f.get("A_yuan")))) or 0.0
    p_star_pl = _num(r.get("P_star_pl"))
    if p_star_pl is None and p is not None and s_pl is not None:
        p_star_pl = p - s_pl - c + a

    show = grant_contrast_material(r, f) if r else False

    if p is None or s_nr is None:
        core_direction = "unknown"
        core_impact = "unknown"
    else:
        core_direction = "changed" if _profitable(p) != _profitable(p_minus_snr) else "unchanged"
        if core_direction == "changed" and _profitable(p) and not _profitable(p_minus_snr):
            core_impact = "earnings_direction_changed"
        elif d_s is not None and d_s >= CORE_MATERIAL_DS:
            core_impact = "material"
        else:
            core_impact = "limited"

    if d_pl is None:
        sensitivity = "unknown" if s_pl is None else "low"
    elif d_pl >= SENSITIVITY_HIGH_D_PL:
        sensitivity = "high"
    else:
        sensitivity = "low"

    dependence = "not_identifiable"
    if (
        p is not None
        and _profitable(p)
        and d_pl is not None
        and d_pl >= DEPENDENCE_D_PL
        and p_star_pl is not None
        and (p_star_pl <= 0 or (p_star_pl / (p + EPS)) <= DEPENDENCE_RESIDUAL)
    ):
        dependence = "strong"

    return GrantJudgment(
        core_direction=core_direction,
        core_impact=core_impact,
        sensitivity=sensitivity,
        dependence=dependence,
        show_sensitivity=bool(show),
        metrics={
            "D_S": d_s,
            "D_pl": d_pl,
            "P_minus_S_nr": p_minus_snr,
            "P_star_pl": p_star_pl,
            "S_nr": s_nr,
            "S_pl": s_pl,
            "P": p,
        },
    )


def judge_capitalization(
    restate: dict[str, Any] | None,
    footnote: dict[str, Any] | None = None,
) -> CapitalizationJudgment:
    r = restate or {}
    f = footnote or {}
    p = _num(r.get("P"))
    c = _num(r.get("C", f.get("C_yuan")))
    a = _num(r.get("A_applied", r.get("A")))
    if a is None:
        a = _num(f.get("A_yuan")) or 0.0
    e = _num(r.get("E"))
    kappa = _num(r.get("kappa"))
    if kappa is None and c is not None and e is not None:
        kappa = c / (e + c + EPS)

    if c is None:
        level, defer = "unknown", "unknown"
    elif _zero(c):
        level, defer = "none", "none"
    else:
        defer = "present"
        level = "high" if (kappa is not None and kappa >= KAPPA_HIGH) else "limited"

    c_over_p = _ratio(c, p)
    net = None if c is None else c - (a or 0.0)
    net_over_p = _ratio(net, p)
    p_capex = None if p is None or c is None else p - c + (a or 0.0)

    if c is None or p is None:
        impact = "unknown"
        direction: bool | None = None
    elif _zero(c):
        impact = "none"
        direction = False
    elif p <= 0 or abs(p) < NEAR_ZERO_YUAN:
        impact = "unusable_base"
        direction = _profitable(p) != _profitable(p_capex)
    else:
        scale = max(abs(c_over_p or 0.0), abs(net_over_p or 0.0))
        impact = "material" if scale >= CAPEX_MATERIAL_TO_P else "limited"
        direction = _profitable(p) != _profitable(p_capex)

    return CapitalizationJudgment(
        capitalization_level=level,
        expense_deferment=defer,
        profit_impact=impact,
        direction_changed=direction,
        metrics={
            "C": c,
            "A_applied": a,
            "kappa": kappa,
            "C_over_abs_P": c_over_p,
            "C_minus_A_over_abs_P": net_over_p,
            "P_minus_C_plus_A": p_capex,
            "P": p,
        },
    )


def judge_overall(
    restate: dict[str, Any] | None,
    grant: GrantJudgment,
    capex: CapitalizationJudgment,
    *,
    pending: list[Any] | None = None,
    blocked: bool = False,
    conclusion_verified: bool | None = None,
) -> OverallJudgment:
    r = restate or {}
    p = _num(r.get("P"))
    p_star = _num(r.get("P_star"))
    if p is None or p_star is None:
        direction: bool | None = None
    else:
        direction = _profitable(p) != _profitable(p_star)

    attention: list[str] = []
    if grant.core_impact == "earnings_direction_changed" or grant.core_direction == "changed":
        attention.append("grant_direction")
    if grant.dependence == "strong":
        attention.append("grant_dependence")
    elif grant.sensitivity == "high":
        attention.append("grant_sensitivity")
    if capex.direction_changed:
        attention.append("capex_direction")
    elif capex.expense_deferment == "present" and (
        capex.capitalization_level == "high" or capex.profit_impact == "material"
    ):
        attention.append("capex_deferment")

    if blocked:
        state = "blocked"
    elif pending:
        state = "trial"
        attention.append("verification")
    elif conclusion_verified is True:
        state = "verified"
    elif conclusion_verified is False:
        state = "trial"
        attention.append("verification")
    else:
        state = "unknown"

    return OverallJudgment(
        direction_changed=direction,
        attention_items=attention,
        verification_state=state,
        metrics={"P": p, "P_star": p_star},
    )


def build_judgment(
    *,
    restate: dict[str, Any] | None,
    footnote: dict[str, Any] | None = None,
    pending: list[Any] | None = None,
    blocked: bool = False,
    conclusion_verified: bool | None = None,
) -> ReviewJudgment:
    grant = judge_grant(restate, footnote)
    capex = judge_capitalization(restate, footnote)
    overall = judge_overall(
        restate,
        grant,
        capex,
        pending=pending,
        blocked=blocked,
        conclusion_verified=conclusion_verified,
    )
    return ReviewJudgment(grant=grant, capitalization=capex, overall=overall)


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
    parts: list[str] = ["本项结论："]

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
    elif j.sensitivity == "low":
        parts.append("计入损益合计占利润不高，宽口径下利润对政府补助不敏感。")
    elif j.show_sensitivity:
        parts.append(
            f"年报同时披露两套政府补助口径，不能混用；已展开敏感性对照（计入损益占利润 {d_pl}），"
            "但未达到「较敏感」门槛。"
        )
        parts.append("对照只作敏感性观察，不改核心还原。")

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
    parts: list[str] = ["本项结论："]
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
        if _num(g.metrics.get("S_nr")) and _num(g.metrics.get("S_nr")) > 0:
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

