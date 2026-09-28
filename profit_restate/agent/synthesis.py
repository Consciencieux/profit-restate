"""Workpaper prose: judgment enums are computed in judgment.py.

Models may only polish the Python template. They must not invent
dependence, ratings, or multi-year claims.
"""

from __future__ import annotations

import json
import os
from typing import Any, Callable

import httpx
from dotenv import load_dotenv

from profit_restate.judgment import (
    ReviewJudgment,
    build_judgment,
    render_quality_review,
    render_table_synthesis,
)
from profit_restate.paths import ROOT, wan_round, yuan_to_wan

load_dotenv(ROOT / ".env")

PROMPT_TABLE = (
    "下面已有固定审查结论草稿。你只可润色文句，不得改判断、不得改数字、不得增删结论层级。"
    "必须保留「核心结论：」与「关注事项：」两段。"
    "不得把「较敏感」写成「依赖政府补助」，除非用户事实里 dependence 为 strong。"
    "禁止「自身经营」「盈利质量较好」「信用评级」「授信」。"
    "零资本化必须保留「本期未发生研发支出资本化」。"
    "若草稿含「不改变核心还原」「还原仍只扣非经常」，必须原样保留这些短语。"
)

PROMPT_QUALITY = (
    "下面已有固定审查结论草稿。你只可润色文句，不得改判断、不得改数字。"
    "必须保留调整后利润万元数。"
    "不得把「较敏感」升级为「依赖政府补助」，除非用户事实里 dependence 为 strong。"
    "禁止「自身经营」「盈利质量较好」「信用评级」「授信」。"
    "对不上或有待人工，不得写成已核对通过。"
)

_FORBIDDEN_PHRASES = ("自身经营", "利润表政府补助", "盈利质量较好", "信用评级")


def _strip_unfounded_trial(text: str, facts: dict[str, Any]) -> str:
    """无待人工事项时，删掉模型擅自加的「试算」尾巴。"""
    if facts.get("待人工"):
        return text
    for tail in ("以上为试算。", "以上为试算", "（试算）"):
        text = text.replace(tail, "")
    return text.rstrip()


def _wan(x: Any) -> str:
    if x is None:
        return "—"
    return f"{wan_round(yuan_to_wan(float(x))):,.1f}"


def _pct(x: Any) -> str:
    if x is None:
        return "—"
    return f"{float(x) * 100:.1f}%"


def _num(x: Any) -> float | None:
    if x is None or x == "—":
        return None
    if isinstance(x, (int, float)):
        return float(x)
    try:
        return float(str(x).replace(",", "").replace("%", ""))
    except ValueError:
        return None


def _sign(x: Any) -> str:
    n = _num(x)
    if n is None:
        return "—"
    return "亏" if n < 0 else "盈"


def _two_subsidy_gap_large(
    s_nr: float | None,
    s_pl: float | None,
    p: float | None,
    d_pl: float | None = None,
) -> bool:
    """相对利润有信息量才视为差一大截；不用「差额≥1000万」单判。"""
    if d_pl is not None:
        try:
            if float(d_pl) >= 0.20:
                return True
        except (TypeError, ValueError):
            pass
    if s_nr is None or s_pl is None:
        return False
    diff = abs(float(s_pl) - float(s_nr))
    denom = max(abs(float(p)) if p is not None else 0.0, 1.0)
    return (diff / denom) >= 0.10


def synthesis_facts(
    *,
    code: str,
    year: int,
    name: str | None,
    totals: dict[str, Any] | None,
    restate: dict[str, Any],
    pending_names: list[str],
    footnote: dict[str, Any] | None = None,
) -> dict[str, Any]:
    totals = totals or {}
    fn = footnote or {}
    label = (name or "").strip()
    title = f"{label}（{code}）{year}年报" if label and label != str(code) else f"{code} {year}年报"
    p = restate.get("P")
    if p is None:
        p = totals.get("P")
    s = restate.get("S_nr")
    if s is None:
        s = fn.get("S_nr_yuan")
    c = restate.get("C")
    if c is None:
        c = fn.get("C_yuan")
    a_acc = restate.get("A_accepted")
    s_pl = restate.get("S_pl")
    if s_pl is None:
        s_pl = fn.get("pl_grant_total_yuan")
    d_pl = restate.get("D_pl")
    p_star_pl = restate.get("P_star_pl")
    bal = fn.get("deferred_balance_yuan")
    s_f = float(s) if isinstance(s, (int, float)) else _num(s)
    pl_f = float(s_pl) if isinstance(s_pl, (int, float)) else _num(s_pl)
    p_f = float(p) if isinstance(p, (int, float)) else _num(p)
    if p_star_pl is None and p_f is not None and pl_f is not None:
        p_star_pl = p_f - pl_f
    if d_pl is None and p_f not in {None, 0.0} and pl_f is not None:
        d_pl = pl_f / p_f
    gap = _two_subsidy_gap_large(s_f, pl_f, p_f, d_pl)
    rest_for_j = dict(restate)
    if rest_for_j.get("P") is None:
        rest_for_j["P"] = p
    if rest_for_j.get("S_nr") is None:
        rest_for_j["S_nr"] = s
    if rest_for_j.get("C") is None:
        rest_for_j["C"] = c
    if rest_for_j.get("S_pl") is None:
        rest_for_j["S_pl"] = s_pl
    if rest_for_j.get("D_pl") is None:
        rest_for_j["D_pl"] = d_pl
    if rest_for_j.get("P_star_pl") is None:
        rest_for_j["P_star_pl"] = p_star_pl
    judgment = build_judgment(
        restate=rest_for_j,
        footnote=fn,
        pending=pending_names,
        conclusion_verified=not bool(pending_names),
    )
    return {
        "公司": title,
        "账面利润_万元": _wan(p),
        "营业收入_万元": _wan(totals.get("R", restate.get("R"))),
        "费用化研发_万元": _wan(totals.get("E", restate.get("E"))),
        "非经常补助_万元": _wan(s),
        "计入损益补助_万元": _wan(s_pl if s_pl is not None else fn.get("pl_grant_total_yuan")),
        "计入损益占利润": _pct(d_pl),
        "两套补助是否差一大截": gap,
        "对照利润_万元": _wan(p_star_pl),
        "对照符号": _sign(p_star_pl),
        "递延余额_万元": _wan(bal) if bal is not None else None,
        "本期资本化_万元": _wan(c),
        "摊销抽出_万元": _wan(restate.get("A_extracted", fn.get("A_yuan"))),
        "摊销已采信": True if a_acc is None else bool(a_acc),
        "还原利润_万元": _wan(restate.get("P_star")),
        "账面符号": _sign(p),
        "还原符号": _sign(restate.get("P_star")),
        "补助占收入": _pct(restate.get("D_S_R")),
        "资本化占研发": _pct(restate.get("kappa")),
        "研发占收入": _pct(restate.get("rho_star")),
        "待人工": pending_names,
        "_judgment": judgment,
        "_deferred_balance_yuan": bal,
    }


def _as_judgment(facts: dict[str, Any]) -> ReviewJudgment:
    raw = facts.get("_judgment")
    if isinstance(raw, ReviewJudgment):
        return raw
    if isinstance(raw, dict) and raw.get("grant"):
        return build_judgment(
            restate=facts.get("_restate") or {},
            footnote=facts.get("_footnote") or {},
            pending=list(facts.get("待人工") or []),
        )
    return build_judgment(restate={}, footnote={}, pending=list(facts.get("待人工") or []))


def fallback_table_synthesis(facts: dict[str, Any]) -> str:
    j = facts.get("_judgment")
    if not isinstance(j, ReviewJudgment):
        # Tests may omit _judgment; rebuild from displayed facts is lossy.
        # Keep a minimal path via attached object only.
        j = _as_judgment(facts)
    return render_table_synthesis(
        j,
        title=str(facts.get("公司") or "该公司"),
        pending=list(facts.get("待人工") or []),
        deferred_balance_yuan=facts.get("_deferred_balance_yuan"),
    )


def fallback_synthesis(facts: dict[str, Any]) -> str:
    j = facts.get("_judgment")
    if not isinstance(j, ReviewJudgment):
        j = _as_judgment(facts)
    return render_quality_review(
        j,
        title=str(facts.get("公司") or "该公司"),
        pending=list(facts.get("待人工") or []),
    )


def _compact(text: str) -> str:
    return str(text).replace(",", "").replace("，", "").replace(" ", "")


def synthesis_numbers_ok(text: str, facts: dict[str, Any]) -> bool:
    figure = facts.get("还原利润_万元")
    if figure is None or figure == "—":
        return True
    body = _compact(text)
    token = _compact(figure)
    if token in body:
        return True
    return bool(token.endswith(".0") and token[:-2] in body)


def _facts_for_model(facts: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in facts.items() if not str(k).startswith("_")}
    j = facts.get("_judgment")
    if isinstance(j, ReviewJudgment):
        out["judgment"] = j.to_dict()
    return out


_LEAK_MARKERS = (
    "事实：",
    '"judgment"',
    '"两套补助是否差一大截"',
    '"core_impact"',
    '"capitalization_level"',
)


def _leaked_internal_payload(text: str) -> bool:
    """Model copied the facts JSON or judgment object into the workpaper."""
    body = str(text or "")
    if any(tok in body for tok in _LEAK_MARKERS):
        return True
    if body.count("{") >= 2 and '"公司"' in body:
        return True
    return False


def strip_leaked_payload(text: str) -> str:
    """Drop a trailing 事实：{...} dump if a model pasted the prompt payload."""
    raw = str(text or "").strip()
    for marker in ("\n事实：", "\n事实:", "事实：{"):
        i = raw.find(marker)
        if i >= 0:
            raw = raw[:i].rstrip()
    return raw


def _judgment_gate(text: str, facts: dict[str, Any]) -> bool:
    if _leaked_internal_payload(text):
        return False
    j = facts.get("_judgment")
    dep = None
    if isinstance(j, ReviewJudgment):
        dep = j.grant.dependence
    if dep != "strong" and "依赖政府补助" in text:
        if "不足以认定" not in text and "无法认定" not in text:
            return False
    return True


def _complete(
    system: str,
    user: str,
    facts: dict[str, Any],
    fallback: Callable[[dict[str, Any]], str],
) -> str:
    draft = fallback(facts)
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return draft
    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("MODEL", "gpt-4o-mini")
    try:
        with httpx.Client(timeout=60.0) as client:
            response = client.post(
                f"{base}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": system},
                        {
                            "role": "user",
                            "content": user
                            + "草稿：\n"
                            + draft
                            + "\n事实：\n"
                            + json.dumps(_facts_for_model(facts), ensure_ascii=False),
                        },
                    ],
                },
            )
        if response.is_error:
            return draft
        text = (response.json()["choices"][0]["message"].get("content") or "").strip()
        if not text or not synthesis_numbers_ok(text, facts):
            return draft
        if any(tok in text for tok in _FORBIDDEN_PHRASES):
            return draft
        if not _judgment_gate(text, facts):
            return draft
        text = text.replace(
            "未发现资本化导致的费用确认后移",
            "本期未发生研发支出资本化，因此不存在因研发资本化导致的当期费用确认后移",
        )
        text = _strip_unfounded_trial(text, facts)
        text = strip_leaked_payload(text)
        if _leaked_internal_payload(text):
            return draft
        if facts.get("两套补助是否差一大截"):
            pl_token = _compact(str(facts.get("计入损益补助_万元") or ""))
            body = _compact(text)
            if (
                "核心结论" not in text
                or "关注事项" not in text
                or "不改变核心还原" not in text
                or "还原仍只扣非经常" not in text
            ):
                return draft
            if pl_token and pl_token != "—" and pl_token not in body:
                return draft
        return text
    except Exception:
        return draft


def write_table_synthesis(facts: dict[str, Any]) -> str:
    return _complete(
        PROMPT_TABLE,
        "只润色下列草稿，不要改判断。\n",
        facts,
        fallback_table_synthesis,
    )


def write_synthesis(facts: dict[str, Any]) -> str:
    """文末审查只用判断模板，不再送模型润色（避免把事实 JSON 贴进底稿）。"""
    return fallback_synthesis(facts)
