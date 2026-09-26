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
from profit_restate.restate import restate
from profit_restate.sources.fetch import (
    cached_issuer_short_name,
    fetch_annual_report,
    lookup_issuer_short_name,
)
from profit_restate.sources.pdf import extract_pages
from profit_restate.sources.totals import read_totals
from profit_restate.reference_opinion import build_reference_opinion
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

    amort = decide_amortization(footnote, totals_prefill)
    rest = None
    rest_dict = None
    if restate_ok and not report.blocked:
        # restate_ok 已保证下列字段非空；此处再断言一次，方便类型检查
        assert totals.P is not None and totals.R is not None and totals.E is not None
        assert s_nr is not None and c is not None
        rest = restate(
            P=float(totals.P),
            S_nr=float(s_nr),
            C=float(c),
            A=float(amort.applied),  # 未采信时为 0：表示不加回，不是把抽出数改写成 0 充真
            E=float(totals.E),
            R=float(totals.R),
        )
        rest_dict = rest.to_dict()
        # 并列保留抽出与计入，避免只在公式里悄悄换数
        rest_dict["A_extracted"] = amort.extracted
        rest_dict["A_applied"] = amort.applied
        rest_dict["A_accepted"] = amort.accepted
        rest_dict["A_reject_reason"] = amort.reject_reason

    checker_dict = report.to_dict()
    reference_opinion = build_reference_opinion(
        code=code,
        year=year,
        name=name,
        totals=totals.to_dict(),
        footnote=footnote,
        checker=checker_dict,
        restate=rest_dict,
        pending_human=pending_from_checker_dict(checker_dict),
    )
    synthesis = None
    quality_review = None
    if rest_dict and rest_dict.get("P_star") is not None:
        facts = synthesis_facts(
            code=code,
            year=year,
            name=name,
            totals=totals.to_dict(),
            restate=rest_dict,
            pending_names=[
                item_name(i)
                for i in pending_from_checker_dict(checker_dict)
                if item_name(i)
            ],
            footnote=footnote,
            citations=footnote.get("citations") or [],
        )
        synthesis = write_table_synthesis(facts)
        quality_review = write_synthesis(facts)

    payload: dict[str, Any] = {
        "code": code,
        "year": year,
        "name": name,
        "pdf": str(pdf),
        "totals": totals.to_dict(),
        "footnote": footnote,
        "checker": checker_dict,
        "restate": rest_dict,
        "citations": footnote.get("citations") or [],
        "reference_opinion": reference_opinion,
        "synthesis": synthesis,
        "quality_review": quality_review,
    }
    md, js = export_workpaper(payload)
    payload["workpaper_md"] = str(md)
    payload["workpaper_json"] = str(js)
    return payload
