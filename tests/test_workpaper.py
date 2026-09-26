"""Workpaper markdown labels for restated indicators."""

from __future__ import annotations

from profit_restate.agent.synthesis import fallback_synthesis, synthesis_facts, synthesis_numbers_ok
from profit_restate.workpaper import _to_markdown


def _anluo_payload() -> dict:
    return {
        "code": "688107",
        "year": 2023,
        "name": "安路科技",
        "totals": {"P": -197_188_000, "R": 700_786_000, "E": 384_159_000, "source": "eastmoney_tabular"},
        "footnote": {
            "S_nr_yuan": 17_249_882.39,
            "S_nr_page": 232,
            "C_yuan": 0.0,
            "C_page": 21,
            "A_yuan": 0.0,
            "A_page": 202,
        },
        "restate": {
            "P": -197_188_000,
            "P_star": -214_437_882.39,
            "D_S": 0.087,
            "D_S_R": 0.025,
            "kappa": 0.0,
            "rho_star": 0.548,
            "D_S_distorted": True,
            "A_applied": 0.0,
            "A_accepted": True,
        },
        "checker": {"blocked": False, "pending_human": []},
        "citations": [],
        "synthesis": "安路科技2023年剔除后仍亏损，补助对收入影响有限，无资本化，研发投入很高。",
    }


def test_adjusted_table_uses_short_band_meanings():
    md = _to_markdown(_anluo_payload())
    assert "含义" in md
    assert "当期自身经营未实现盈利" in md
    assert "不能判断对补助依赖高低" in md
    assert "不高。非经常补助不是收入的主要来源" in md
    assert "无资本化" in md
    assert "很高。高强度研发与当期亏损同时存在" in md
    assert "## 综合判断" in md
    assert md.index("## 待人工") < md.index("## 综合判断")
    assert "研发投入很高" in md
    assert "## 事实出处" in md
    assert "引用链" not in md
    assert "简要参考意见" not in md


def test_fallback_synthesis_uses_table_bands():
    facts = synthesis_facts(
        code="688107",
        year=2023,
        name="安路科技",
        totals={"P": -197_188_000},
        restate={
            "P": -197_188_000,
            "P_star": -214_437_882.39,
            "D_S": 0.087,
            "D_S_R": 0.025,
            "kappa": 0.0,
            "rho_star": 0.548,
            "D_S_distorted": True,
        },
        pending_names=["两套政府补助口径"],
    )
    text = fallback_synthesis(facts)
    assert "安路科技（688107）2023" in text
    assert "还原后为" in text
    assert "试算" in text
    assert "D_S为" not in text


def test_synthesis_rejects_wrong_restated_profit():
    facts = synthesis_facts(
        code="688107",
        year=2023,
        name="安路科技",
        totals={"P": -197_188_000},
        restate={
            "P": -197_188_000,
            "P_star": -214_437_882.39,
            "D_S": 0.087,
            "D_S_R": 0.025,
            "kappa": 0.0,
            "rho_star": 0.548,
            "D_S_distorted": True,
        },
        pending_names=[],
    )
    bad = "安路科技还原利润为-19,718.8万元，补助影响不大。"
    good = "安路科技还原后为-21,443.8万元，占收入2.5%，自身仍亏损。"
    assert synthesis_numbers_ok(bad, facts) is False
    assert synthesis_numbers_ok(good, facts) is True
