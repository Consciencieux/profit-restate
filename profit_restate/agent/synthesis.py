"""One-shot agent paragraph that restates table bands; must not change numbers."""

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
    "你写一段综合判断，200字以内，书面语，不分点。"
    "必须把还原利润、补助、资本化、研发强度合在一起说清这一家当期是什么状态："
    "自身经营是否盈利、补助是缩小亏损还是撑起账面盈利、研发费用是当期消化还是后移。"
    "禁止按指标逐条复述表格，禁止重复粘贴「含义」列原句。"
    "数字必须与用户给定值一致，不得改还原利润或其他比例。"
    "不得写信用评级或授信结论。"
    "若有待人工事项，文末一句标明以上为试算。"
)


def _wan(x: Any) -> str:
    if x is None:
        return "—"
    return f"{wan_round(yuan_to_wan(float(x))):,.1f}"


def _pct(x: Any) -> str:
    if x is None:
        return "—"
    return f"{float(x) * 100:.1f}%"


def synthesis_facts(
    *,
    code: str,
    year: int,
    name: str | None,
    totals: dict[str, Any] | None,
    restate: dict[str, Any],
    pending_names: list[str],
) -> dict[str, Any]:
    meaning = indicator_meanings(restate, totals)
    label = (name or "").strip()
    title = f"{label}（{code}）{year}" if label and label != str(code) else f"{code} {year}"
    return {
        "公司": title,
        "调整前利润总额_万元": _wan(restate.get("P") if restate.get("P") is not None else (totals or {}).get("P")),
        "非经常补助_万元": _wan(restate.get("S_nr")),
        "本期资本化_万元": _wan(restate.get("C")),
        "还原利润_万元": _wan(restate.get("P_star")),
        "还原利润含义": meaning["P_star"],
        "D_S": _pct(restate.get("D_S")),
        "D_S含义": meaning["D_S"],
        "D_S_R": _pct(restate.get("D_S_R")),
        "D_S_R含义": meaning["D_S_R"],
        "kappa": _pct(restate.get("kappa")),
        "kappa含义": meaning["kappa"],
        "rho_star": _pct(restate.get("rho_star")),
        "rho_star含义": meaning["rho_star"],
        "待人工": pending_names,
    }


def fallback_synthesis(facts: dict[str, Any]) -> str:
    """Combination template, not a row-by-row readout."""
    name = facts.get("公司") or "该公司"
    p_star = facts.get("还原利润_万元") or "—"
    p = facts.get("调整前利润总额_万元") or "—"
    grant_rev = facts.get("D_S_R含义") or ""
    kappa = facts.get("kappa含义") or ""
    rho = facts.get("rho_star含义") or ""
    p_msg = facts.get("还原利润含义") or ""
    text = (
        f"{name}调整前利润总额为{p}万元，还原后为{p_star}万元。"
        f"{p_msg}。"
    )
    if "不是收入的主要来源" in grant_rev or "不高" in grant_rev or "很低" in grant_rev:
        text += "非经常补助相对收入不高，亏损或盈利格局并非主要靠补助支撑。"
    elif "偏高" in grant_rev:
        text += "非经常补助相对收入已经偏高，阅读利润时需单独看待补助贡献。"
    elif "不能判断" in (facts.get("D_S含义") or ""):
        text += "利润总额为负，不宜用占利润的比例判断补助依赖，应看占收入的比例。"
    if "无资本化" in kappa:
        text += "本期研发全部费用化，不存在资本化抬高利润。"
    elif "后移" in kappa or "未计入" in kappa:
        text += "存在资本化，部分研发费用未进入当期。"
    if "很高" in rho or "较高" in rho:
        text += "研发投入强度高，若同时亏损，属于投入尚未被收入覆盖。"
    pending = facts.get("待人工") or []
    if pending:
        text += "存在待人工事项，以上为试算。"
    return text


def _compact_number(text: str) -> str:
    return (
        str(text)
        .replace(",", "")
        .replace("，", "")
        .replace(" ", "")
    )


def _has_figure(body: str, figure: Any) -> bool:
    if figure is None or figure == "—":
        return True
    tok = _compact_number(figure)
    if tok in body:
        return True
    return bool(tok.endswith(".0") and tok[:-2] in body)


def synthesis_numbers_ok(text: str, facts: dict[str, Any]) -> bool:
    body = _compact_number(text)
    if not _has_figure(body, facts.get("还原利润_万元")):
        return False
    if not _has_figure(body, facts.get("D_S_R")):
        return False
    return True


def write_synthesis(facts: dict[str, Any]) -> str:
    """Call the model once. On any failure or number mismatch return the fallback."""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return fallback_synthesis(facts)

    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("MODEL", "gpt-4o-mini")
    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": _SYSTEM},
            {
                "role": "user",
                "content": (
                    "根据下列事实写综合判断。"
                    "不要按 D_S、D_S^R、κ、ρ* 的顺序把表格念一遍，"
                    "要说明这些结果合在一起意味着什么。"
                    "还原利润必须出现用户给出的万元数。\n"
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
