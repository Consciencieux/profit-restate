"""End-to-end pipeline for one issuer-year."""

from __future__ import annotations

from typing import Any

from profit_restate.agent.loop import run_agent_loop
from profit_restate.checker import check_pipeline, pending_from_checker_dict
from profit_restate.restate import restate
from profit_restate.sources.fetch import fetch_annual_report
from profit_restate.sources.pdf import extract_pages
from profit_restate.sources.totals import read_totals
from profit_restate.reference_opinion import build_reference_opinion
from profit_restate.workpaper import export_workpaper


def run(code: str, year: int, *, force_fetch: bool = False) -> dict[str, Any]:
    pdf = fetch_annual_report(code, year, force=force_fetch)
    pages = extract_pages(pdf)
    totals = read_totals(code, year, pdf)

    totals_prefill = {
        "P": totals.P,
        "R": totals.R,
        "E": totals.E,
        "source": totals.source,
        "notes": totals.notes,
    }
    # Agent extraction is the main path and requires an API key.
    footnote = run_agent_loop(
        pages, code=code, year=year, totals_prefill=totals_prefill
    )

    # C may be 0; treat missing C as None → checker pending; for restate use 0 only if found
    c = footnote.get("C_yuan")
    a = footnote.get("A_yuan")
    s_nr = footnote.get("S_nr_yuan")

    restate_ok = (
        totals.P is not None
        and totals.R is not None
        and totals.E is not None
        and s_nr is not None
        and c is not None
    )
    report = check_pipeline(
        totals=totals_prefill,
        footnote=footnote,
        restate_ok=restate_ok,
    )

    rest = None
    if restate_ok and not report.blocked:
        rest = restate(
            P=float(totals.P),
            S_nr=float(s_nr),
            C=float(c),
            A=float(a or 0),
            E=float(totals.E),
            R=float(totals.R),
        )

    checker_dict = report.to_dict()
    reference_opinion = build_reference_opinion(
        code=code,
        year=year,
        name=code,
        totals=totals.to_dict(),
        footnote=footnote,
        checker=checker_dict,
        restate=rest.to_dict() if rest else None,
        pending_human=pending_from_checker_dict(checker_dict),
    )

    payload: dict[str, Any] = {
        "code": code,
        "year": year,
        "name": code,  # 无公司名表时底稿用证券代码
        "pdf": str(pdf),
        "totals": totals.to_dict(),
        "footnote": footnote,
        "checker": checker_dict,
        "restate": rest.to_dict() if rest else None,
        "citations": footnote.get("citations") or [],
        "reference_opinion": reference_opinion,
    }
    md, js = export_workpaper(payload)
    payload["workpaper_md"] = str(md)
    payload["workpaper_json"] = str(js)
    return payload
