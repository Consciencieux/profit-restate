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

_TABLE_SYSTEM = (
    "你写一段综合判断，200字以内，书面语，不分点。"
    "必须把还原利润、补助、资本化、研发强度合在一起说清这一家当期是什么状态："
    "自身经营是否盈利、补助是缩小亏损还是撑起账面盈利、研发费用是当期消化还是后移。"
    "禁止按指标逐条复述表格，禁止重复粘贴「含义」列原句。"
    "数字必须与用户给定值一致，不得改还原利润或其他比例。"
    "不得写信用评级或授信结论。"
    "若有待人工事项，文末一句标明以上为试算。"
)

_SYSTEM = (
    "你写一段科创企业盈利质量审查结论，300到450字，书面语，两到三段，不要列点。"
    "只审查账面利润里有多少来自非经常性政府补助、有多少来自研发资本化。"
    "按固定规则：扣除非经常补助，把本期资本化研发计回费用并处理摊销，看还原后利润是否还在，并说明还原后的研发投入强度。"
    "读者已看过调整后表和表下综合判断，这里不要再解释 D_S、κ、ρ* 的定义，也不要做经营点评。"
    "还原利润万元数必须出现一次且与用户给定值一致。"
    "对不上或有待人工，不得写成已核对通过。"
    "不替代评级，不预测违约，不写授信结论。"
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
    """Profit-quality close: grants and capitalization vs reported profit."""
    name = facts.get("公司") or "该公司"
    p = _num(facts.get("账面利润_万元"))
    p_star = _num(facts.get("还原利润_万元"))
    s = _num(facts.get("非经常补助_万元"))
    pl = _num(facts.get("计入损益补助_万元"))
    c = _num(facts.get("本期资本化_万元"))
    p_star_s = facts.get("还原利润_万元") or "—"
    book = facts.get("账面符号")
    rest = facts.get("还原符号")

    if book == "盈" and rest == "亏":
        head = (
            f"{name}账面利润未能通过两项调整。"
            f"扣除非经常补助并把本期资本化研发计回费用后，还原利润为{p_star_s}万元，由盈转亏，"
            "当期披露盈利主要来自政府补助或研发资本化，盈利质量不足。"
        )
    elif rest == "亏":
        head = (
            f"{name}经两项调整后仍为亏损，还原利润{p_star_s}万元。"
            "账面利润里的非经常补助和资本化没有把亏损做成盈利，也没有改变亏损方向。"
        )
        if p is not None and p_star is not None and p_star < p:
            head += "还原后亏损大于账面，补助只是减小了账面亏损。"
    else:
        head = (
            f"{name}经两项调整后仍为盈利，还原利润{p_star_s}万元。"
            "扣除非经常补助并计回本期资本化研发后，盈利仍然在，账面利润不完全依赖这两项。"
        )

    grant = ""
    if s is not None and s > 0:
        grant += f"非经常补助{facts['非经常补助_万元']}万元"
        if facts.get("补助占收入") not in {None, "—"}:
            grant += f"（约占收入{facts['补助占收入']}）"
        grant += "已从利润中扣除。"
        if pl is not None and abs(pl - s) > 0.1:
            grant += "计入损益补助合计与非经常口径不一致，扣除额尚未定论。"
    cap = ""
    if c is None or abs(c) < 0.05:
        cap += "本期研发未资本化，不存在把研发支出留在开发支出里抬高利润。"
    else:
        cap += (
            f"本期资本化{facts['本期资本化_万元']}万元，占研发投入{facts.get('资本化占研发') or '—'}，"
            "已按规则计回费用。"
        )
        if facts.get("摊销已采信") is False:
            cap += f"抽出摊销{facts.get('摊销抽出_万元')}万元未采信，摊销加回尚未计入。"
    intensity = ""
    if facts.get("研发占收入") not in {None, "—"}:
        intensity = f"还原后研发投入强度为{facts['研发占收入']}。"

    tail = ""
    pending = [str(x) for x in (facts.get("待人工") or []) if x]
    if pending:
        tail = (
            "因" + "、".join(pending[:4]) + "尚未核对，本页不得写成已核对通过，还原结果仅供对照。"
        )
    return head + grant + cap + intensity + tail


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


def fallback_table_synthesis(facts: dict[str, Any]) -> str:
    """After-table combined-state paragraph."""
    name = facts.get("公司") or "该公司"
    p_star_s = facts.get("还原利润_万元") or "—"
    book = facts.get("账面符号")
    rest = facts.get("还原符号")
    s = _num(facts.get("非经常补助_万元"))
    c = _num(facts.get("本期资本化_万元"))
    if book == "盈" and rest == "亏":
        text = (
            f"{name}账面为盈利，还原利润{p_star_s}万元已转为亏损，"
            "自身经营未实现盈利，账面盈利由非经常补助或资本化撑起。"
        )
    elif rest == "亏":
        text = (
            f"{name}还原利润{p_star_s}万元，自身经营未实现盈利。"
        )
        if s is not None and s > 0:
            text += "非经常补助只缩小了亏损，没有撑起账面盈利。"
    else:
        text = f"{name}还原利润{p_star_s}万元，剔除两项调整后仍为盈利。"
        if s is not None and s > 0:
            text += "补助有贡献，但不是唯一支撑。"
    if c is None or abs(c) < 0.05:
        text += "本期研发费用在当期消化，没有资本化后移。"
    else:
        text += f"本期资本化{facts['本期资本化_万元']}万元，部分研发费用后移。"
    if facts.get("研发占收入") not in {None, "—"}:
        text += f"研发投入强度为{facts['研发占收入']}。"
    pending = [str(x) for x in (facts.get("待人工") or []) if x]
    if pending:
        text += "以上为试算。"
    return text


def _call_model(system: str, user: str, facts: dict[str, Any], fallback) -> str:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return fallback(facts)
    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("MODEL", "gpt-4o-mini")
    try:
        with httpx.Client(timeout=60.0) as client:
            r = client.post(
                f"{base}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "temperature": 0.3,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user + json.dumps(facts, ensure_ascii=False)},
                    ],
                },
            )
        if r.is_error:
            return fallback(facts)
        text = (r.json()["choices"][0]["message"].get("content") or "").strip()
        if not text or not synthesis_numbers_ok(text, facts):
            return fallback(facts)
        return text
    except Exception:
        return fallback(facts)


def write_table_synthesis(facts: dict[str, Any]) -> str:
    return _call_model(
        _TABLE_SYSTEM,
        "根据下列事实写综合判断，不要逐条复述表格。\n",
        facts,
        fallback_table_synthesis,
    )


def write_synthesis(facts: dict[str, Any]) -> str:
    return _call_model(
        _SYSTEM,
        "写盈利质量审查结论：两项调整后利润还在不在，补助和资本化各起了什么作用。不要摘录表格。\n",
        facts,
        fallback_synthesis,
    )
