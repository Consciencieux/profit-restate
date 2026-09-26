"""Restatement formula boundaries and a frozen footnote→check→P* path."""

from __future__ import annotations

from profit_restate.checker import check_pipeline, decide_amortization
from profit_restate.restate import restate


def test_p_star_is_p_minus_grant_minus_c_plus_a():
    out = restate(P=50_000_000, S_nr=8_000_000, C=2_000_000, A=500_000, E=18_000_000, R=200_000_000)
    assert out.P_star == 40_500_000
    assert out.D_S_distorted is False
    assert out.layer_metric == "D_S"


def test_negative_profit_uses_revenue_layer():
    out = restate(P=-197_188_000, S_nr=17_249_882.39, C=0, A=0, E=384_159_000, R=700_786_000)
    assert out.P_star == -197_188_000 - 17_249_882.39
    assert out.D_S_distorted is True
    assert out.layer_metric == "D_S_R"
    assert abs(out.kappa) < 1e-12


def test_kappa_and_rho_include_capitalized_rd():
    out = restate(P=10, S_nr=1, C=25, A=3, E=75, R=200)
    assert abs(out.kappa - 0.25) < 1e-9
    assert abs(out.rho_star - 0.5) < 1e-9


def test_frozen_footnote_path_computes_trial_p_star():
    totals = {"P": -197_188_000.0, "R": 700_786_000.0, "E": 384_159_000.0}
    footnote = {
        "S_nr_yuan": 17_249_882.39,
        "S_nr_page": 232,
        "C_yuan": 0.0,
        "C_page": 21,
        "A_yuan": 0.0,
        "A_page": 202,
        "pl_grant_total_yuan": 18_722_364.26,
        "grant_projects": [
            {"name": "与资产相关", "amount_yuan": 4_883_377.34, "page": 207},
            {"name": "与收益相关", "amount_yuan": 13_838_986.92, "page": 207},
        ],
    }
    report = check_pipeline(totals=totals, footnote=footnote, restate_ok=True)
    assert report.blocked is False
    assert report.conclusion_verified is False  # two grant measures
    dec = decide_amortization(footnote, totals)
    rest = restate(
        P=float(totals["P"]),
        S_nr=float(footnote["S_nr_yuan"]),
        C=float(footnote["C_yuan"]),
        A=float(dec.applied),
        E=float(totals["E"]),
        R=float(totals["R"]),
    )
    assert rest.P_star == totals["P"] - footnote["S_nr_yuan"]
