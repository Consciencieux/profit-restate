"""One-page workpaper export (md + json)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from profit_restate.checker import (
    block_items_from_checker_dict,
    blocked_from_checker_dict,
    pending_from_checker_dict,
)
from profit_restate.paths import OUT
from profit_restate.workpaper.sections import (
    amort_status,
    review_judgment,
    section_basics,
    section_capex_review,
    section_combined_result,
    section_evidence,
    section_grant_review,
    section_header,
    section_inquiry,
    section_quality,
    section_verification,
)

# Stable aliases used by tests / internal callers that imported private names.
from profit_restate.workpaper.sections import (  # noqa: F401
    issuer_heading as _issuer_heading,
    w as _w,
    pct as _pct,
    source_label as _source_label,
    page_str as _page_str,
    norm_pages as _norm_pages,
    page_note as _page_note,
    inquiry_empty as _inquiry_empty,
    evidence_lines as _evidence_lines,
    amort_status as _amort_status,
    deferred_structure as _deferred_structure,
    project_rows as _project_rows,
    policy_brief as _policy_brief,
    review_judgment as _review_judgment,
    grant_judgment_from as _grant_judgment_from,
    capex_judgment_from as _capex_judgment_from,
)


def export_workpaper(payload: dict[str, Any]) -> tuple[Path, Path]:
    code = payload["code"]
    year = payload["year"]
    stem = f"{code}_{year}_workpaper"
    md_path = OUT / f"{stem}.md"
    json_path = OUT / f"{stem}.json"

    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(_to_markdown(payload), encoding="utf-8")
    return md_path, json_path


def _to_markdown(p: dict[str, Any]) -> str:
    t = p.get("totals") or {}
    f = p.get("footnote") or {}
    r = p.get("restate")
    c = p.get("checker") or {}
    cites = p.get("citations") or []
    pending = pending_from_checker_dict(c)
    a_applied, a_accepted, a_note = amort_status(r if isinstance(r, dict) else None, f)
    review = review_judgment(p)
    show_contrast = review.grant.show_sensitivity

    lines: list[str] = []
    lines += section_header(p, t)
    lines += section_verification(
        pending,
        blocked=blocked_from_checker_dict(c),
        block_items=block_items_from_checker_dict(c),
    )
    lines += section_basics(t)
    lines += section_grant_review(
        f=f,
        r=r if isinstance(r, dict) else None,
        review=review,
        show_contrast=show_contrast,
    )
    lines += section_capex_review(
        f=f,
        r=r if isinstance(r, dict) else None,
        review=review,
        a_applied=a_applied,
        a_accepted=a_accepted,
        a_note=a_note,
    )
    lines += section_combined_result(
        t=t,
        f=f,
        r=r if isinstance(r, dict) else None,
        a_applied=a_applied,
    )
    lines += section_inquiry(f)
    lines += section_evidence(f, cites)
    lines += section_quality(p)
    return "\n".join(lines)
