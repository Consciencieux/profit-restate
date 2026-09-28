"""Deterministic review judgments. Enums first; prose is a translation.

Public API is stable at ``profit_restate.judgment`` (compat re-exports).
"""

from __future__ import annotations

from profit_restate.judgment.core import (
    CAPEX_MATERIAL_TO_P,
    CONTRAST_D_PL,
    CONTRAST_GAP_TO_P,
    CORE_MATERIAL_DS,
    DEPENDENCE_D_PL,
    DEPENDENCE_RESIDUAL,
    KAPPA_HIGH,
    NEAR_ZERO_YUAN,
    SENSITIVITY_HIGH_D_PL,
    ZERO_YUAN,
    CapitalizationJudgment,
    GrantJudgment,
    OverallJudgment,
    ReviewJudgment,
    build_judgment,
    grant_contrast_material,
    judge_capitalization,
    judge_grant,
    judge_overall,
)
from profit_restate.judgment.text import (
    render_capex_item,
    render_grant_item,
    render_quality_review,
    render_table_synthesis,
)

__all__ = [
    "CORE_MATERIAL_DS",
    "SENSITIVITY_HIGH_D_PL",
    "DEPENDENCE_D_PL",
    "DEPENDENCE_RESIDUAL",
    "KAPPA_HIGH",
    "CAPEX_MATERIAL_TO_P",
    "NEAR_ZERO_YUAN",
    "ZERO_YUAN",
    "CONTRAST_D_PL",
    "CONTRAST_GAP_TO_P",
    "grant_contrast_material",
    "GrantJudgment",
    "CapitalizationJudgment",
    "OverallJudgment",
    "ReviewJudgment",
    "judge_grant",
    "judge_capitalization",
    "judge_overall",
    "build_judgment",
    "render_grant_item",
    "render_capex_item",
    "render_table_synthesis",
    "render_quality_review",
]
