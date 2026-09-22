"""Download annual-report PDFs (cninfo) and cache locally."""

from __future__ import annotations

import json
import re
from pathlib import Path

import httpx

from profit_restate.paths import CACHE

# Known direct adjunct URLs (cninfo) for gold-standard cases.
KNOWN_PDFS: dict[tuple[str, int], str] = {
    # 极米科技 2023 年年度报告
    ("688696", 2023): "http://static.cninfo.com.cn/finalpage/2024-04-26/1219819582.PDF",
}

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)


def cache_pdf_path(code: str, year: int) -> Path:
    return CACHE / f"{code}_{year}.pdf"


def fetch_annual_report(code: str, year: int, *, force: bool = False) -> Path:
    """Return local PDF path, downloading if needed."""
    dest = cache_pdf_path(code, year)
    if dest.exists() and dest.stat().st_size > 100_000 and not force:
        return dest

    url = KNOWN_PDFS.get((code, year))
    if url is None:
        url = _discover_cninfo_pdf(code, year)
    if not url:
        raise FileNotFoundError(
            f"No PDF URL for {code} {year}. Add to KNOWN_PDFS or check cninfo."
        )

    headers = {"User-Agent": UA, "Referer": "https://www.cninfo.com.cn/"}
    with httpx.Client(timeout=120.0, follow_redirects=True, headers=headers) as client:
        r = client.get(url)
        r.raise_for_status()
        dest.write_bytes(r.content)

    meta = CACHE / f"{code}_{year}.meta.json"
    meta.write_text(
        json.dumps(
            {"code": code, "year": year, "url": url, "bytes": dest.stat().st_size},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return dest


def _discover_cninfo_pdf(code: str, year: int) -> str | None:
    """Best-effort query of cninfo announcement API for annual report."""
    if code.startswith(("688", "60")):
        column, plate = "sse", "sh"
    else:
        column, plate = "szse", "sz"

    url = "https://www.cninfo.com.cn/new/hisAnnouncement/query"
    data = {
        "stock": code,
        "searchkey": f"{year}年年度报告",
        "plate": plate,
        "category": "category_ndbg_szsh",
        "pageNum": "1",
        "pageSize": "10",
        "column": column,
        "tabName": "fulltext",
        "sortName": "",
        "sortType": "",
        "limit": "",
        "seDate": f"{year + 1}-01-01~{year + 1}-06-30",
    }
    headers = {
        "User-Agent": UA,
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Referer": "https://www.cninfo.com.cn/",
        "X-Requested-With": "XMLHttpRequest",
    }
    try:
        with httpx.Client(timeout=30.0, follow_redirects=True, headers=headers) as client:
            r = client.post(url, data=data)
            r.raise_for_status()
            payload = r.json()
    except Exception:
        return None

    anns = payload.get("announcements") or []
    for a in anns:
        title = a.get("announcementTitle") or ""
        if "摘要" in title:
            continue
        if re.search(rf"{year}\s*年.*年度报告", title):
            adjunct = a.get("adjunctUrl") or ""
            if adjunct:
                return (
                    adjunct
                    if adjunct.startswith("http")
                    else "http://static.cninfo.com.cn/" + adjunct.lstrip("/")
                )
    return None
