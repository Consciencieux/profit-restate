"""Fixed restatement formulas — implementation is authoritative; proposal keeps no symbol table. No LLM."""

from __future__ import annotations

from dataclasses import asdict, dataclass


EPS = 1e-9


def ratio_or_none(num: float | None, den: float | None) -> float | None:
    """比例计算：分母为 0 或缺失时返回 None（不适用）。

    不得用极小值兜底：那会把无定义的比例变成任意大的数值，让后续触发条件
    在没有任何业务含义的数上点火。
    """
    if num is None or den is None or den == 0:
        return None
    return num / den


@dataclass
class RestateResult:
    P: float
    S_nr: float
    C: float
    A: float
    E: float
    R: float
    P_star: float
    D_S: float
    D_S_R: float
    kappa: float
    rho_star: float
    D_S_distorted: bool
    D_S_for_layer: float
    layer_metric: str  # "D_S" | "D_S_R"
    # Contrast-only (None if S_pl / Deferred_flow missing). Do not change P*.
    S_pl: float | None = None
    Deferred_flow: float | None = None
    P_star_pl: float | None = None
    D_pl: float | None = None
    D_def: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def restate(
    *,
    P: float,
    S_nr: float,
    C: float,
    A: float,
    E: float,
    R: float,
    S_pl: float | None = None,
    Deferred_flow: float | None = None,
) -> RestateResult:
    """P* = P - S_nr - C + A; kappa, rho*; D_S distortion rule.

    Contrast-only (do not feed into P*): P*_pl / D_pl / D_def when S_pl or Deferred_flow given.
    """
    p_star = P - S_nr - C + A
    d_s = ratio_or_none(S_nr, abs(P))
    d_s_r = ratio_or_none(S_nr, R)
    kappa = ratio_or_none(C, E + C)
    rho = ratio_or_none(E + C, R)
    distorted = (P <= 0) or (d_s is not None and d_s >= 1.0)

    p_star_pl: float | None = None
    d_pl: float | None = None
    if S_pl is not None:
        p_star_pl = P - float(S_pl) - C + A
        d_pl = ratio_or_none(float(S_pl), abs(P))

    d_def: float | None = None
    if Deferred_flow is not None:
        d_def = ratio_or_none(float(Deferred_flow), abs(P))

    return RestateResult(
        P=P,
        S_nr=S_nr,
        C=C,
        A=A,
        E=E,
        R=R,
        P_star=p_star,
        D_S=d_s,
        D_S_R=d_s_r,
        kappa=kappa,
        rho_star=rho,
        D_S_distorted=distorted,
        D_S_for_layer=d_s_r if distorted else d_s,
        layer_metric="D_S_R" if distorted else "D_S",
        S_pl=float(S_pl) if S_pl is not None else None,
        Deferred_flow=float(Deferred_flow) if Deferred_flow is not None else None,
        P_star_pl=p_star_pl,
        D_pl=d_pl,
        D_def=d_def,
    )


def d_pl_band(d_pl: float) -> str:
    """Bands for 计入损益补助占利润（独立于 D_S）。"""
    if d_pl < 0.20:
        return "不高"
    if d_pl < 0.50:
        return "偏高"
    return "高"
