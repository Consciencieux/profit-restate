"""Workpaper markdown labels for restated indicators."""

from __future__ import annotations

from profit_restate.workpaper import _to_markdown


def test_adjusted_table_explains_each_indicator():
    md = _to_markdown(
        {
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
        }
    )
    assert "含义" in md
    assert "为亏损" in md
    assert "不能用于判断对补助的依赖程度" in md
    assert "每百元营业收入对应补助约 2.5 元" in md
    assert "全部计入费用，无资本化" in md
    assert "每百元营业收入对应研发投入约 54.8 元" in md
