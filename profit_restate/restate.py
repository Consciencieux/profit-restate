"""Fixed restatement formulas — implementation is authoritative; proposal keeps no symbol table. No LLM."""

from __future__ import annotations

from dataclasses import asdict, dataclass


EPS = 1e-9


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
    d_s = S_nr / (abs(P) + EPS)
    d_s_r = S_nr / (R + EPS)
    kappa = C / (E + C + EPS)
    rho = (E + C) / (R + EPS)
    distorted = (P <= 0) or (d_s >= 1.0)

    p_star_pl: float | None = None
    d_pl: float | None = None
    if S_pl is not None:
        p_star_pl = P - float(S_pl) - C + A
        d_pl = float(S_pl) / (abs(P) + EPS)

    d_def: float | None = None
    if Deferred_flow is not None:
        d_def = float(Deferred_flow) / (abs(P) + EPS)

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
