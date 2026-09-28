"""Two agent paragraphs for the workpaper.

综合判断（表下）
    分「核心结论」与「关注事项」：核心结论只合成调整后利润路径；
    关注事项在计入损益补助与非经常差一大截时给出压力测试对照，
    并写明该对照不改变核心还原，不得只用「并非撑起」带过。

盈利质量审查（文末）
    只问非经常补助和研发资本化有没有撑起账面利润；
    计入损益补助与非经常差一大截时须另写一层，不得只用「并非撑起」带过。
"""

from __future__ import annotations

import json
import os
from typing import Any, Callable

import httpx
from dotenv import load_dotenv

from profit_restate.paths import ROOT, wan_round, yuan_to_wan

load_dotenv(ROOT / ".env")

PROMPT_TABLE = (
    "你写一段综合判断，260字以内，书面语，分两段，不得混成一句糊弄。"
    "第一段以「核心结论：」开头，只按还原路径说清——"
    "调整后利润X万元、是盈利还是亏损，非经常补助与本期资本化是否改变盈亏方向，"
    "研发费用是当期消化还是资本化后移；零资本化时写「本期未发生研发支出资本化，因此不存在因研发资本化导致的当期费用确认后移」；"
    "禁止用「自身经营」一类超出数据范围的表述。"
    "第二段以「关注事项：」开头，分「政府补助方面」「研发资本化方面」。"
    "仅当计入损益与非经常差相对利润较大或计入损益占利润较高时，才写合计X万元、占利润Y%及对照不改变还原；"
    "两套接近则写补助不是本期主要调整因素。"
    "资本化方面写本期是否资本化及占研发投入；零资本化写本期未发生研发支出资本化。"
    "禁止用「利润表政府补助合计」这一说法。"
    "禁止只用「并非撑起账面盈利」一类句子带过关注事项。"
    "禁止按指标逐条复述表格，禁止重复粘贴「含义」列原句。"
    "数字必须与用户给定值一致，不得改调整后利润或其他比例。"
    "不得写信用评级或授信结论。"
    "若有待人工事项，文末一句标明以上为试算。"
)

PROMPT_QUALITY = (
    "你写一段科创企业盈利质量审查结论，300到450字，书面语，两到三段，不要列点。"
    "分两层："
    "（1）核心结论：只按还原路径——扣除非经常补助，把本期资本化研发计回费用并处理摊销，"
    "看调整后利润是否还在，并说明还原后的研发投入强度；"
    "（2）关注事项：若两套补助差一大截，必须写清计入当期损益的政府补助合计X万、占利润Y%，"
    "即使扣除全部计入损益补助，对照利润为Z万元，该对照不改变核心还原，还原仍只扣非经常；"
    "禁止用「自身经营」一类超出数据范围的表述；"
    "禁止用「利润表政府补助合计」这一说法；"
    "禁止只用「并非撑起账面盈利」带过第（2）层。"
    "读者已看过调整后表和表下综合判断，不要再解释指标定义，也不要做经营点评。"
    "调整后利润万元数必须出现一次且与用户给定值一致。"
    "对不上或有待人工，不得写成已核对通过。"
    "不替代评级，不预测违约，不写授信结论。"
)

_FORBIDDEN_PHRASES = ("自身经营", "利润表政府补助")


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
    }


def _layer2_pl_sentence(facts: dict[str, Any]) -> str:
    """关注事项按两条审查方向分写。"""
    grant = ""
    if facts.get("两套补助是否差一大截"):
        pl = facts.get("计入损益补助_万元") or "—"
        share = facts.get("计入损益占利润") or "—"
        p_pl = facts.get("对照利润_万元") or "—"
        if facts.get("对照符号") == "亏":
            conclusion = f"对照利润转为亏损（{p_pl}万元）"
        else:
            conclusion = f"对照利润仍为正（{p_pl}万元）"
        grant = (
            f"政府补助方面：计入当期损益的政府补助合计{pl}万元，占利润{share}；"
            f"同一套资本化调整下全额扣除后{conclusion}。"
            "该对照不改变核心还原，还原仍只扣非经常补助。"
        )
        bal = facts.get("递延余额_万元")
        if bal not in {None, "—"}:
            grant += (
                f"期末递延收益—政府补助余额{bal}万元，属存量，不计入核心还原，"
                "不据此推断未来利润。"
            )
    else:
        grant = "政府补助方面：核心还原仅扣除非经常性补助。"
    c = _num(facts.get("本期资本化_万元"))
    capex = ""
    if c is not None and abs(c) >= 0.05:
        capex = (
            f"研发资本化方面：本期资本化{facts.get('本期资本化_万元')}万元，"
            f"占研发投入{facts.get('资本化占研发') or '—'}，已按规则计回费用。"
        )
    if not grant and not capex:
        return ""
    return "关注事项：" + grant + capex


def fallback_table_synthesis(facts: dict[str, Any]) -> str:
    name = facts.get("公司") or "该公司"
    p_star = facts.get("还原利润_万元") or "—"
    s = _num(facts.get("非经常补助_万元"))
    c = _num(facts.get("本期资本化_万元"))
    book, rest = facts.get("账面符号"), facts.get("还原符号")
    if book == "盈" and rest == "亏":
        text = (
            f"核心结论：{name}账面为盈利，调整后利润{p_star}万元已转为亏损，"
            "账面盈利由非经常补助或资本化撑起。"
        )
    elif rest == "亏":
        text = f"核心结论：{name}调整后利润{p_star}万元，仍为亏损。"
        if s is not None and s > 0:
            text += "非经常补助只缩小了亏损，没有撑起账面盈利。"
    else:
        text = f"核心结论：{name}调整后利润{p_star}万元，按两项还原调整后利润仍为正。"
        if s is not None and s > 0:
            if facts.get("两套补助是否差一大截"):
                text += "政府补助方面，核心还原仅扣除非经常性补助。"
            else:
                text += "政府补助方面，核心还原仅扣除非经常性补助。"
    if c is None or abs(c) < 0.05:
        text += "本期未发生研发支出资本化，因此不存在因研发资本化导致的当期费用确认后移。"
    else:
        text += f"本期资本化{facts.get('本期资本化_万元')}万元，部分研发费用后移。"
    if facts.get("研发占收入") not in {None, "—"}:
        text += f"研发投入强度为{facts['研发占收入']}。"
    layer2 = _layer2_pl_sentence(facts)
    if layer2:
        text += "\n\n" + layer2
    if facts.get("待人工"):
        text += "以上为试算。"
    return text


def fallback_synthesis(facts: dict[str, Any]) -> str:
    name = facts.get("公司") or "该公司"
    p = _num(facts.get("账面利润_万元"))
    p_star = _num(facts.get("还原利润_万元"))
    s = _num(facts.get("非经常补助_万元"))
    pl = _num(facts.get("计入损益补助_万元"))
    c = _num(facts.get("本期资本化_万元"))
    shown = facts.get("还原利润_万元") or "—"
    book, rest = facts.get("账面符号"), facts.get("还原符号")
    if book == "盈" and rest == "亏":
        text = (
            f"{name}账面利润未能通过两项调整。"
            f"扣除非经常补助并把本期资本化研发计回费用后，调整后利润为{shown}万元，由盈转亏，"
            "当期披露盈利主要来自政府补助或研发资本化，盈利质量不足。"
        )
    elif rest == "亏":
        text = (
            f"{name}经两项调整后仍为亏损，调整后利润{shown}万元。"
            "账面利润里的非经常补助和资本化没有把亏损做成盈利。"
        )
        if p is not None and p_star is not None and p_star < p:
            text += "调整后亏损大于账面，补助只是减小了账面亏损。"
    else:
        text = (
            f"{name}经两项调整后仍为盈利，调整后利润{shown}万元。"
            "按两项还原调整后，利润仍为正。"
        )
    if s is not None and s > 0:
        text += f"非经常补助{facts['非经常补助_万元']}万元"
        if facts.get("补助占收入") not in {None, "—"}:
            text += f"（约占收入{facts['补助占收入']}）"
        text += "已从利润中扣除。"
    layer2 = _layer2_pl_sentence(facts)
    if layer2:
        text += layer2
    if c is None or abs(c) < 0.05:
        if "本期未发生研发支出资本化" not in text:
            text += "本期未发生研发支出资本化，因此不存在因研发资本化导致的当期费用确认后移。"
    if facts.get("研发占收入") not in {None, "—"}:
        text += f"还原后研发投入强度为{facts['研发占收入']}。"
    pending = [str(x) for x in (facts.get("待人工") or []) if x]
    if pending:
        text += (
            "因" + "、".join(pending[:4])
            + "尚未核对，本页不得写成已核对通过，还原结果仅供对照。"
        )
    return text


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


def _complete(
    system: str,
    user: str,
    facts: dict[str, Any],
    fallback: Callable[[dict[str, Any]], str],
) -> str:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return fallback(facts)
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
                    "temperature": 0.3,
                    "messages": [
                        {"role": "system", "content": system},
                        {
                            "role": "user",
                            "content": user + json.dumps(facts, ensure_ascii=False),
                        },
                    ],
                },
            )
        if response.is_error:
            return fallback(facts)
        text = (response.json()["choices"][0]["message"].get("content") or "").strip()
        if not text or not synthesis_numbers_ok(text, facts):
            return fallback(facts)
        if any(tok in text for tok in _FORBIDDEN_PHRASES):
            return fallback(facts)
        text = text.replace(
            "未发现资本化导致的费用确认后移",
            "本期未发生研发支出资本化，因此不存在因研发资本化导致的当期费用确认后移",
        )
        text = _strip_unfounded_trial(text, facts)
        # Layer-2 gate: if gap is large, model must not cover with「并非撑起」alone.
        if facts.get("两套补助是否差一大截"):
            pl_token = _compact(str(facts.get("计入损益补助_万元") or ""))
            body = _compact(text)
            if (
                "核心结论" not in text
                or "关注事项" not in text
                or "不改变核心还原" not in text
                or "还原仍只扣非经常" not in text
            ):
                return fallback(facts)
            if pl_token and pl_token != "—" and pl_token not in body:
                return fallback(facts)
        return text
    except Exception:
        return fallback(facts)


def write_table_synthesis(facts: dict[str, Any]) -> str:
    return _complete(
        PROMPT_TABLE,
        "根据下列事实写综合判断，不要逐条复述表格。\n",
        facts,
        fallback_table_synthesis,
    )


def write_synthesis(facts: dict[str, Any]) -> str:
    return _complete(
        PROMPT_QUALITY,
        "写盈利质量审查结论。不要摘录表格，不要做经营点评。\n",
        facts,
        fallback_synthesis,
    )
