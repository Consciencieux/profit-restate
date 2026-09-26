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
    assert "自己赚不赚钱" in md
    assert "利润依不依赖补助" in md
    assert "相对整家公司收入" in md
    assert "被资本化" in md
    assert "研发力度" in md
