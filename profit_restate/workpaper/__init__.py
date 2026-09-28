"""One-page workpaper export (md + json).

Public API is stable at ``profit_restate.workpaper`` (compat re-exports).
"""

from __future__ import annotations

from profit_restate.workpaper.export import _to_markdown, export_workpaper
from profit_restate.workpaper.sections import (  # noqa: F401
    amort_status as _amort_status,
    capex_judgment_from as _capex_judgment_from,
    deferred_structure as _deferred_structure,
    evidence_lines as _evidence_lines,
    grant_judgment_from as _grant_judgment_from,
    inquiry_empty as _inquiry_empty,
    issuer_heading as _issuer_heading,
    norm_pages as _norm_pages,
    page_note as _page_note,
    page_str as _page_str,
    pct as _pct,
    policy_brief as _policy_brief,
    project_rows as _project_rows,
    review_judgment as _review_judgment,
    source_label as _source_label,
    w as _w,
)

__all__ = [
    "export_workpaper",
    "_to_markdown",
]
