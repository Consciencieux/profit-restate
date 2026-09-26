"""Whole-report judgment. Numbers are evidence, not an inventory."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx
from dotenv import load_dotenv

from profit_restate.paths import ROOT, wan_round, yuan_to_wan
from profit_restate.workpaper import indicator_meanings

load_dotenv(ROOT / ".env")

_SYSTEM = (
    "你根据底稿做完整分析，350到500字，书面语，分成两到三段，不要列点。"
    "读者已经看过前面的表，不要再按字段报数。"
    "要回答的是：这家公司当期自身能不能赚钱；补助在盈亏里起了什么作用；"
    "研发是当期消化还是后移，这和亏损/盈利是什么关系；"
    "哪些未核对事项会让上述判断站不住。"
    "数字只在比较时出现，例如补助相对亏损或收入有多大、还原后亏损是扩大还是扭转。"
    "还原利润的万元数必须出现一次且与用户给定值一致。"
    "不得写信用评级或授信结论。"
)


def _wan(x: Any) -> str:
    if x is None:
        return "—"
    return f"{wan_round(yuan_to_wan(float(x))):,.1f}"


def _pct(x: Any) -> str:
    if x is None:
        return "—"
    return f"{x * 100:.1f}%"


def _num(x: Any) -> float | None:
    if x is None or x == "—":
        return None
    if isinstance(x, (int, float)):
        return float(x)
    try:
        return float(str(x).replace(",", "").replace("%", ""))
    except ValueError:
        return None


def synthesis_facts(
    *,
    code: str,
    year: int,
    name: str | None,
    totals: dict[str, Any] | None,
    restate: dict[str, Any],
    pending_names: list[str],
    footnote: dict[str, Any] | None = None,
    citations: list | None = None,
) -> dict[str, Any]:
    meaning = indicator_meanings(restate, totals)
    label = (name or "").strip()
    title = f"{label}（{code}）{year}" if label and label != str(code) else f"{code} {year}"
    fn = footnote or {}
    totals = totals or {}
    a_accepted = restate.get("A_accepted")
    if a_accepted is None:
        a_accepted = True
    p = restate.get("P")
    if p is None:
        p = totals.get("P")
    s = restate.get("S_nr")
    if s is None:
        s = fn.get("S_nr_yuan")
    c = restate.get("C")
    if c is None:
        c = fn.get("C_yuan")
    return {
        "公司": title,
        "账面利润_万元": _wan(p),
        "营业收入_万元": _wan(totals.get("R") if totals.get("R") is not None else restate.get("R")),
        "费用化研发_万元": _wan(totals.get("E") if totals.get("E") is not None else restate.get("E")),
        "非经常补助_万元": _wan(s),
        "计入损益补助_万元": _wan(fn.get("pl_grant_total_yuan")),
        "本期资本化_万元": _wan(c),
        "摊销抽出_万元": _wan(restate.get("A_extracted") if restate.get("A_extracted") is not None else fn.get("A_yuan")),
        "摊销已采信": bool(a_accepted),
        "还原利润_万元": _wan(restate.get("P_star")),
        "账面符号": "亏" if p is not None and float(p) < 0 else "盈",
        "还原符号": "亏" if restate.get("P_star") is not None and float(restate["P_star"]) < 0 else "盈",
        "补助占收入": _pct(restate.get("D_S_R")),
        "资本化占研发": _pct(restate.get("kappa")),
        "研发占收入": _pct(restate.get("rho_star")),
        "项目级补助条数": len(fn.get("grant_projects") or []),
        "已抽出资本化政策": bool(str(fn.get("policy_text") or "").strip()),
        "待人工": pending_names,
        "含义_还原": meaning["P_star"],
    }


def fallback_synthesis(facts: dict[str, Any]) -> str:
    """Compare magnitudes and draw conclusions; do not inventory fields."""
    name = facts.get("公司") or "该公司"
    p = _num(facts.get("账面利润_万元"))
    p_star = _num(facts.get("还原利润_万元"))
    s = _num(facts.get("非经常补助_万元"))
    pl = _num(facts.get("计入损益补助_万元"))
    c = _num(facts.get("本期资本化_万元"))
    e = _num(facts.get("费用化研发_万元"))
    r = _num(facts.get("营业收入_万元"))
    p_star_s = facts.get("还原利润_万元") or "—"
    book = facts.get("账面符号")
    rest = facts.get("还原符号")

    if book == "盈" and rest == "亏":
        head = (
            f"{name}账面盈利在本底稿口径下站不住。"
            f"还原利润{p_star_s}万元已转为亏损，说明当期披露的盈利主要来自非经常补助或资本化，而不是经营本身。"
        )
    elif rest == "亏":
        head = (
            f"{name}当期自身没有赚到钱。"
            f"账面已是亏损，还原利润{p_star_s}万元后亏损仍然在，补助没有把公司做成盈利。"
        )
        if p is not None and p_star is not None and p_star < p:
            head += "剔除后亏损进一步扩大，补助只是减轻了账面亏损幅度。"
    else:
        head = (
            f"{name}按本底稿口径剔除后仍为盈利，还原利润{p_star_s}万元。"
            "当期盈利不需要靠本期补助或资本化才能成立。"
        )

    mid = ""
    if s is not None and s > 0:
        if p is not None and abs(p) > 0 and s < 0.3 * abs(p):
            mid += f"非经常补助{facts['非经常补助_万元']}万元，相对账面盈亏体量不大，改变不了方向。"
        elif rest == "亏":
            mid += f"非经常补助{facts['非经常补助_万元']}万元进入利润，但相对还原后的亏损仍不够扭转。"
        else:
            mid += f"非经常补助{facts['非经常补助_万元']}万元对利润有贡献，需看剔除后是否仍盈利。"
        if facts.get("补助占收入") not in {None, "—"}:
            mid += f"该笔补助约占收入{facts['补助占收入']}，不是收入的主要来源。"
        if pl is not None and s is not None and abs(pl - s) > 0.1:
            mid += "计入损益的补助合计与非经常口径对不上，补助金额本身还不能定论。"
    if int(facts.get("项目级补助条数") or 0) == 0:
        mid += "项目构成未抽出，无法判断补助是零散补贴还是少数大额项目。"

    rd = ""
    if c is None or abs(c) < 0.05:
        rd += "本期没有资本化，利润没有被研发资本化抬高。"
    else:
        rd += (
            f"本期资本化{facts['本期资本化_万元']}万元，占研发投入{facts.get('资本化占研发') or '—'}，"
            "一部分研发没有进当期费用，阅读利润时要考虑费用后移。"
        )
    if e is not None and r is not None and r > 0 and e / r >= 0.3:
        rd += (
            f"费用化研发{facts['费用化研发_万元']}万元，已相当于收入的{facts.get('研发占收入') or '—'}，"
            "高研发投入和当期亏损是同一件事情：投入尚未被收入覆盖。"
        )
    elif e is not None:
        rd += f"费用化研发{facts['费用化研发_万元']}万元。"
    if facts.get("摊销已采信") is False:
        rd += f"抽出摊销{facts.get('摊销抽出_万元')}万元未采信，摊销对还原利润的影响还不能写入结论。"
    if not facts.get("已抽出资本化政策") and c is not None and c > 0:
        rd += "资本化政策未抽出，无法核对这些资本化是否有依据。"

    tail = ""
    pending = [str(x) for x in (facts.get("待人工") or []) if x]
    if pending:
        tail = "在" + "、".join(pending[:4]) + "核对完成前，以上分析只能作为试算，不能写成已核对结论。"
    return head + mid + rd + tail


def _compact_number(text: str) -> str:
    return str(text).replace(",", "").replace("，", "").replace(" ", "")


def _has_figure(body: str, figure: Any) -> bool:
    if figure is None or figure == "—":
        return True
    tok = _compact_number(figure)
    if tok in body:
        return True
    return bool(tok.endswith(".0") and tok[:-2] in body)


def synthesis_numbers_ok(text: str, facts: dict[str, Any]) -> bool:
    return _has_figure(_compact_number(text), facts.get("还原利润_万元"))


def write_synthesis(facts: dict[str, Any]) -> str:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return fallback_synthesis(facts)

    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("MODEL", "gpt-4o-mini")
    payload = {
        "model": model,
        "temperature": 0.3,
        "messages": [
            {"role": "system", "content": _SYSTEM},
            {
                "role": "user",
                "content": (
                    "根据下列底稿事实做分析，不要摘录表格。\n"
                    + json.dumps(facts, ensure_ascii=False)
                ),
            },
        ],
    }
    try:
        with httpx.Client(timeout=60.0) as client:
            r = client.post(
                f"{base}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        if r.is_error:
            return fallback_synthesis(facts)
        text = (r.json()["choices"][0]["message"].get("content") or "").strip()
        if not text or not synthesis_numbers_ok(text, facts):
            return fallback_synthesis(facts)
        return text
    except Exception:
        return fallback_synthesis(facts)
