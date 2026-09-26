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
    "你根据已核定的审查指标写一段综合判断，不超过250字。"
    "只能使用用户给出的数字和分档原句，不得改写还原利润或其他比例。"
    "不得写行业偏高、同业分位、信用评级或授信结论。"
    "若存在待人工事项，文末用一句话标明以上为试算。"
    "书面语，不要列点。"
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
    bits = [
        f"{facts['公司']}还原利润为{facts['还原利润_万元']}万元，{facts['还原利润含义']}。",
        f"D_S为{facts['D_S']}，{facts['D_S含义']}。",
        f"D_S^R为{facts['D_S_R']}，{facts['D_S_R含义']}。",
        f"资本化比例为{facts['kappa']}，{facts['kappa含义']}。",
        f"研发投入强度为{facts['rho_star']}，{facts['rho_star含义']}。",
    ]
    pending = facts.get("待人工") or []
    if pending:
        bits.append("存在待人工事项，以上为试算。")
    return "".join(bits)


def write_synthesis(facts: dict[str, Any]) -> str:
    """Call the model once. On any failure return the deterministic fallback."""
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
                "content": "请根据下列已核定事实写综合判断：\n"
                + json.dumps(facts, ensure_ascii=False),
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
        return text or fallback_synthesis(facts)
    except Exception:
        return fallback_synthesis(facts)
