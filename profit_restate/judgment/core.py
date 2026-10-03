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
# 原型阶段设定的判断档位：非监管标准，也不是授信判断阈值；正式适配时按实际管理要求重新校准。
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
# 原型阶段设定的展示触发参数；早期取数理由未留存记录，不追补理由，正式适配时重新校准。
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
    """以 |den| 为分母；分母缺失或为 0 时返回 None（不适用），不用极小值兜底。"""
    n, d = _num(num), _num(den)
    if n is None or d is None or d == 0:
        return None
    return n / abs(d)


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
        d_s = _ratio(s_nr, p)
    d_pl = _num(r.get("D_pl"))
    if d_pl is None and p is not None and s_pl is not None:
        d_pl = _ratio(s_pl, p)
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
        elif d_s is None:
            # 分母为 0（利润总额为零）：比例不适用，不得据此下“影响有限”的结论
            core_impact = "unknown"
        elif d_s >= CORE_MATERIAL_DS:
            core_impact = "material"
        else:
            core_impact = "limited"

    if d_pl is None:
        # 缺少数值或分母为 0：比例不适用，不得给出“不敏感/不触发”的结论
        sensitivity = "unknown"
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
        kappa = _ratio(c, e + c)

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
