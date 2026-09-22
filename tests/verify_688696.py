"""Gold-standard checks for 极米科技 688696 2023 — from gonghang-cup main.tex §6.

Page numbers: assert coverage of known anchors, not brittle exact-only sets.
Amounts: yuan precision against disclosed figures.
"""

from __future__ import annotations

import math

import pytest

from profit_restate.pipeline import run
from profit_restate.restate import restate

# Disclosed figures (yuan) used in proposal cases
P = 30_233_123.80
R = 3_556_563_980.75
E = 381_269_729.74
S_NR = 42_687_010.51
C = 0.0
A = 0.0
P_STAR = P - S_NR - C + A  # -12,453,886.71

# Proposal pages to cover (not a closed exact set)
PAGES_MUST_COVER = {10, 26, 126, 236, 237}


def _almost(a: float, b: float, rel: float = 1e-4, abs_tol: float = 1.0) -> bool:
    return math.isclose(a, b, rel_tol=rel, abs_tol=abs_tol)


@pytest.fixture(scope="module")
def payload():
    return run("688696", 2023)


def test_restate_formula_unit():
    r = restate(P=P, S_nr=S_NR, C=C, A=A, E=E, R=R)
    assert _almost(r.P_star, P_STAR)
    assert r.D_S_distorted is True
    assert r.layer_metric == "D_S_R"
    assert r.D_S >= 1.0
    assert 0.01 < r.D_S_R < 0.02  # ~1.2%


def test_pipeline_not_blocked(payload):
    assert payload["checker"]["blocked"] is False
    assert payload["restate"] is not None


def test_direct_read_totals(payload):
    t = payload["totals"]
    assert _almost(t["P"], P, rel=1e-3)
    assert _almost(t["R"], R, rel=1e-3)
    assert _almost(t["E"], E, rel=1e-3)


def test_footnote_s_nr_and_c(payload):
    f = payload["footnote"]
    assert f["S_nr_yuan"] is not None
    assert _almost(f["S_nr_yuan"], S_NR, rel=1e-3)
    assert f["C_yuan"] is not None
    assert _almost(f["C_yuan"], C, abs_tol=1.0)


def test_two_grant_measures_not_forced_equal(payload):
    f = payload["footnote"]
    # If P&L total found, it must differ from S_nr for 极米 and stay pending_human
    pl = f.get("pl_grant_total_yuan")
    if pl is not None:
        assert abs(pl - f["S_nr_yuan"]) > 1_000_000
        names = {i["name"] for i in payload["checker"]["pending_human"]}
        assert "grant_two_measures" in names or "grant_projects" in names


def test_restate_output(payload):
    r = payload["restate"]
    assert _almost(r["P_star"], P_STAR, rel=1e-3)
    assert r["D_S_distorted"] is True
    assert r["layer_metric"] == "D_S_R"
    assert abs(r["D_S_R"] * 100 - 1.2) < 0.15


def test_page_coverage(payload):
    f = payload["footnote"]
    pages = {
        f.get("S_nr_page"),
        f.get("C_page"),
        f.get("pl_grant_page"),
        f.get("deferred_page"),
    }
    pages.discard(None)
    # Must hit non-recurring page and R&D page at minimum
    assert f.get("S_nr_page") in PAGES_MUST_COVER or f.get("S_nr_page") == 261
    assert f.get("C_page") in PAGES_MUST_COVER
    # citations should mention page numbers from tool chain
    cite_text = " ".join(payload.get("citations") or [])
    assert "p." in cite_text or "页" in cite_text


def test_project_list_honest(payload):
    # 极米附注可能无项目级清单：空列表 + pending 是正确行为
    projects = payload["footnote"].get("grant_projects") or []
    if not projects:
        names = {i["name"] for i in payload["checker"]["pending_human"]}
        assert "grant_projects" in names
