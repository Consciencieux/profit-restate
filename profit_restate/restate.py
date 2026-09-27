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
) -> RestateResult:
    """P* = P - S_nr - C + A; kappa, rho*; D_S distortion rule."""
    p_star = P - S_nr - C + A
    d_s = S_nr / (abs(P) + EPS)
    d_s_r = S_nr / (R + EPS)
    kappa = C / (E + C + EPS)
    rho = (E + C) / (R + EPS)
    distorted = (P <= 0) or (d_s >= 1.0)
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
    )
