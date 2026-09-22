"""Keyword page locator — returns page numbers + snippets only."""

from __future__ import annotations

from typing import Any


KEYWORDS: dict[str, list[str]] = {
    "non_recurring": ["非经常性损益", "非經常性損益"],
    "rd_input": ["研发投入", "研發投入", "研发支出", "资本化研发"],
    "gov_grant": ["政府补助", "政府補助", "计入当期损益的政府补助"],
    "dev_expend": ["开发支出", "開發支出"],
    "income_stmt": ["合并利润表", "合併利潤表", "利润表"],
}


def locate_pages(pages: list[dict], topic: str, *, top_k: int = 8) -> dict[str, Any]:
    """Score pages by keyword hits for a topic. Page numbers come only from here."""
    keys = KEYWORDS.get(topic)
    if not keys:
        return {"ok": False, "error": f"unknown topic {topic}", "hits": []}

    scored: list[tuple[int, int, str]] = []
    for p in pages:
        text = p["text"]
        score = sum(text.count(k) for k in keys)
        if score <= 0:
            continue
        # snippet: first line containing any key
        snippet = ""
        for line in text.splitlines():
            if any(k in line for k in keys):
                snippet = line.strip()[:200]
                break
        scored.append((score, p["page"], snippet))

    scored.sort(key=lambda x: (-x[0], x[1]))
    hits = [
        {"page": page, "score": score, "snippet": snippet}
        for score, page, snippet in scored[:top_k]
    ]
    return {"ok": True, "topic": topic, "hits": hits}
