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
                "P_star": -214_437_882.39,
                "D_S": 0.087,
                "D_S_R": 0.025,
                "kappa": 0.0,
                "rho_star": 0.548,
                "A_applied": 0.0,
                "A_accepted": True,
            },
            "checker": {"blocked": False, "pending_human": []},
            "citations": [],
        }
    )
    assert "怎么看" in md
    assert "是否仍实现盈利" in md
    assert "利润对补助的依赖程度" in md
    assert "补助相对收入规模" in md
    assert "未于当期计入费用" in md
    assert "研发投入强度" in md
