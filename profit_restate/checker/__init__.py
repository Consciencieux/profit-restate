"""程序核对：不得由模型改数求表面一致。

Domain helpers live in submodules; this package orchestrates and re-exports
the stable public API.
"""

from __future__ import annotations

from profit_restate.checker.amort import (
    AmortizationDecision,
    append_capitalization_checks,
    append_policy_check,
    decide_amortization,
)
from profit_restate.checker.common import (
    CheckItem,
    CheckReport,
    block_items_from_checker_dict,
    blocked_from_checker_dict,
    conclusion_verified_from_checker_dict,
    item_detail,
    item_name,
    pending_from_checker_dict,
)
from profit_restate.checker.grant import (
    append_deferred_balance_checks,
    append_grant_caliber_checks,
    append_grant_projects_checks,
    append_snr_checks,
)
from profit_restate.checker.totals import (
    append_restate_gate,
    append_submit_mismatch_checks,
    append_totals_checks,
)

__all__ = [
    "AmortizationDecision",
    "CheckItem",
    "CheckReport",
    "block_items_from_checker_dict",
    "blocked_from_checker_dict",
    "check_pipeline",
    "conclusion_verified_from_checker_dict",
    "decide_amortization",
    "item_detail",
    "item_name",
    "pending_from_checker_dict",
]


def check_pipeline(
    *,
    totals: dict,
    footnote: dict,
    restate_ok: bool,
) -> CheckReport:
    """程序核对：阻断 / 待人工 / 通过。两套补助口径差不进待核验。"""
    rep = CheckReport()
    append_totals_checks(rep, totals=totals)
    append_snr_checks(rep, footnote=footnote)
    append_capitalization_checks(rep, footnote=footnote, totals=totals)
    append_deferred_balance_checks(rep, footnote=footnote)
    append_grant_caliber_checks(rep, footnote=footnote)
    append_grant_projects_checks(rep, footnote=footnote)
    append_policy_check(rep, footnote=footnote)
    append_submit_mismatch_checks(rep, footnote=footnote)
    append_restate_gate(rep, restate_ok=restate_ok)
    return rep
