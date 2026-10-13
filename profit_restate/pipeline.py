"""End-to-end pipeline for one issuer-year."""

from __future__ import annotations

from typing import Any

from profit_restate.agent.loop import run_agent_loop
from profit_restate.agent.synthesis import synthesis_facts, write_synthesis, write_table_synthesis
from profit_restate.checker import (
    check_pipeline,
    decide_amortization,
    item_name,
    pending_from_checker_dict,
)
from profit_restate.judgment import build_judgment
from profit_restate.restate import restate
from profit_restate.sources.fetch import (
    cached_issuer_short_name,
    fetch_annual_report,
    lookup_issuer_short_name,
)
from profit_restate.sources.pdf import extract_pages
from profit_restate.sources.statement import StatementInput
from profit_restate.sources.totals import read_totals
from profit_restate.workpaper import export_workpaper


def run(code: str, year: int, *, force_fetch: bool = False) -> dict[str, Any]:
    pdf = fetch_annual_report(code, year, force=force_fetch)
    # 优先用下载时写入的 meta 简称；没有则再查一次巨潮
    name = cached_issuer_short_name(code, year) or lookup_issuer_short_name(code) or code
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
    return finish(
        code=code,
        year=year,
        name=name,
        pdf=str(pdf),
        totals=totals_prefill,
        footnote=footnote,
        input_route="listed_annual_report",
    )


def run_from_statement(statement: StatementInput) -> dict[str, Any]:
    """Same checker, restatement, judgment, and workpaper. No download, no model.

    Missing non-recurring grant blocks adjustment. Pass ``S_nr_yuan`` only after
    a reviewer classifies it. Missing capitalization or amortization follows the
    existing pending / block rules. This is not a check against real unlisted filings.
    """
    incoming = statement.normalized()
    return finish(
        code=incoming.code,
        year=incoming.year,
        name=incoming.name,
        pdf=None,
        totals=incoming.totals_dict(),
        footnote=incoming.footnote_dict(),
        input_route="structured_statement",
    )


def finish(
    *,
    code: str,
    year: int,
    name: str,
    pdf: str | None,
    totals: dict[str, Any],
    footnote: dict[str, Any],
    input_route: str,
) -> dict[str, Any]:
    """核对 → 还原 → 判断 → 底稿。不下载、不调用抽取模型。"""
    c = footnote.get("C_yuan")
    s_nr = footnote.get("S_nr_yuan")

    restate_ok = (
        totals.get("P") is not None
        and totals.get("R") is not None
        and totals.get("E") is not None
        and s_nr is not None
        and c is not None
    )
    report = check_pipeline(
        totals=totals,
        footnote=footnote,
        restate_ok=restate_ok,
    )

    amort = decide_amortization(footnote, totals)
    rest = None
    rest_dict = None
    if restate_ok and not report.blocked:
        s_pl = footnote.get("pl_grant_total_yuan")
        # 当年递延转入：与备查口径一致，优先与资产相关计入其他收益
        deferred_flow = footnote.get("asset_related_other_income_yuan")
        if deferred_flow is None:
            deferred_flow = footnote.get("deferred_transfer_yuan")
        rest = restate(
            P=float(totals["P"]),
            S_nr=float(s_nr),
            C=float(c),
            A=float(amort.applied),  # 未采信时为 0：表示不加回，不是把抽出数改写成 0 充真
            E=float(totals["E"]),
            R=float(totals["R"]),
            S_pl=float(s_pl) if s_pl is not None else None,
            Deferred_flow=float(deferred_flow) if deferred_flow is not None else None,
        )
        rest_dict = rest.to_dict()
        # 并列保留抽出与计入，避免只在公式里悄悄换数
        rest_dict["A_extracted"] = amort.extracted
        rest_dict["A_applied"] = amort.applied
        rest_dict["A_accepted"] = amort.accepted
        rest_dict["A_reject_reason"] = amort.reject_reason

    checker_dict = report.to_dict()
    pending_names = [
        item_name(i)
        for i in pending_from_checker_dict(checker_dict)
        if item_name(i)
    ]
    judgment = None
    if rest_dict:
        judgment = build_judgment(
            restate=rest_dict,
            footnote=footnote,
            pending=pending_names,
            blocked=bool(report.blocked),
            conclusion_verified=report.conclusion_verified,
        )
    synthesis = None
    quality_review = None
    if rest_dict and rest_dict.get("P_star") is not None:
        facts = synthesis_facts(
            code=code,
            year=year,
            name=name,
            totals=totals,
            restate=rest_dict,
            pending_names=pending_names,
            footnote=footnote,
        )
        if judgment is not None:
            facts["_judgment"] = judgment
        synthesis = write_table_synthesis(facts)
        quality_review = write_synthesis(facts)

    payload: dict[str, Any] = {
        "code": code,
        "year": year,
        "name": name,
        "pdf": pdf,
        "input_route": input_route,
        "totals": totals,
        "footnote": footnote,
        "checker": checker_dict,
        "restate": rest_dict,
        "judgment": judgment.to_dict() if judgment is not None else None,
        "citations": footnote.get("citations") or [],
        "synthesis": synthesis,
        "quality_review": quality_review,
    }
    md, js = export_workpaper(payload)
    payload["workpaper_md"] = str(md)
    payload["workpaper_json"] = str(js)
    return payload
