"""Download annual-report PDFs (cninfo) and cache locally."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import httpx

from profit_restate.paths import CACHE

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)

_TOP_SEARCH_URL = "https://www.cninfo.com.cn/new/information/topSearch/query"
_ANNOUNCEMENT_URL = "https://www.cninfo.com.cn/new/hisAnnouncement/query"
_STOCK_LIST_URLS = (
    "https://www.cninfo.com.cn/new/data/szse_stock.json",
    "https://www.cninfo.com.cn/new/data/bj_stock.json",
    # sse_stock.json historically 404; kept last and skipped on failure
    "https://www.cninfo.com.cn/new/data/sse_stock.json",
)


def cache_pdf_path(code: str, year: int) -> Path:
    return CACHE / f"{code}_{year}.pdf"


def cached_issuer_short_name(code: str, year: int) -> str:
    """读本地 meta 里缓存的简称；没有则空字符串。"""
    meta = CACHE / f"{code}_{year}.meta.json"
    if not meta.is_file():
        return ""
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    if not isinstance(data, dict):
        return ""
    return str(data.get("name") or data.get("zwjc") or "").strip()


def _cache_hint(code: str, year: int) -> str:
    return f"可将年报 PDF 放到 data/cache/{code}_{year}.pdf 后重试。"


def fetch_annual_report(code: str, year: int, *, force: bool = False) -> Path:
    """Return local PDF path, downloading if needed."""
    dest = cache_pdf_path(code, year)
    if dest.exists() and dest.stat().st_size > 100_000 and not force:
        return dest

    url = _discover_cninfo_pdf(code, year)

    headers = {"User-Agent": UA, "Referer": "https://www.cninfo.com.cn/"}
    try:
        with httpx.Client(timeout=120.0, follow_redirects=True, headers=headers) as client:
            r = client.get(url)
            r.raise_for_status()
            dest.write_bytes(r.content)
    except httpx.HTTPError as exc:
        raise RuntimeError(
            f"【数据源】年报下载失败（{code} {year}）：无法获取 PDF。"
        ) from exc

    short_name = lookup_issuer_short_name(code)
    meta = CACHE / f"{code}_{year}.meta.json"
    meta.write_text(
        json.dumps(
            {
                "code": code,
                "year": year,
                "name": short_name,
                "url": url,
                "bytes": dest.stat().st_size,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return dest


def _cninfo_headers() -> dict[str, str]:
    return {
        "User-Agent": UA,
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Referer": "https://www.cninfo.com.cn/",
        "X-Requested-With": "XMLHttpRequest",
    }


def _column_plate_for(code: str, type_hint: str = "") -> tuple[str, str]:
    """Map code prefix (preferred) / cninfo type to hisAnnouncement column & plate.

    cninfo topSearch often returns type ``shj`` for both SSE and SZSE issuers;
    do not treat the substring ``sh`` inside ``shj`` as Shanghai.
    """
    if code.startswith(("43", "82", "83", "87", "88", "92")):
        return "bj", "bj"
    if code.startswith(("688", "689", "60", "90")):
        return "sse", "sh"
    if code.startswith(("000", "001", "002", "003", "300", "301")):
        return "szse", "sz"

    t = (type_hint or "").lower()
    if "bj" in t:
        return "bj", "bj"
    if t in {"sh", "sse", "sha"} or t.startswith("sse"):
        return "sse", "sh"
    if t in {"sz", "szse"} or t.startswith("sz"):
        return "szse", "sz"
    return "szse", "sz"


def _match_code_in_stock_list(payload: Any, code: str) -> dict[str, str] | None:
    items = payload.get("stockList") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        return None
    for item in items:
        if not isinstance(item, dict):
            continue
        if str(item.get("code") or "") == code and item.get("orgId"):
            return {
                "code": code,
                "orgId": str(item["orgId"]),
                "type": str(item.get("type") or ""),
                "zwjc": str(item.get("zwjc") or ""),
            }
    return None


def _resolve_cninfo_stock(
    code: str, *, client: httpx.Client | None = None
) -> dict[str, str] | None:
    """Resolve `{code, orgId, type, zwjc}` via topSearch, then stock list JSON.

    Returns None when the code is not found on cninfo (e.g. NEEQ / delisted).
    """
    owns_client = client is None
    if owns_client:
        client = httpx.Client(
            timeout=30.0, follow_redirects=True, headers=_cninfo_headers()
        )
    assert client is not None
    try:
        r = client.post(
            _TOP_SEARCH_URL, data={"keyWord": code, "maxNum": "10"}
        )
        r.raise_for_status()
        results = r.json()
        if isinstance(results, list):
            for item in results:
                if not isinstance(item, dict):
                    continue
                if str(item.get("code") or "") == code and item.get("orgId"):
                    return {
                        "code": code,
                        "orgId": str(item["orgId"]),
                        "type": str(item.get("type") or ""),
                        "zwjc": str(item.get("zwjc") or ""),
                    }

        for list_url in _STOCK_LIST_URLS:
            try:
                lr = client.get(list_url)
                if lr.status_code == 404:
                    continue
                lr.raise_for_status()
                hit = _match_code_in_stock_list(lr.json(), code)
                if hit:
                    if not hit["type"] and "bj_stock" in list_url:
                        hit["type"] = "bj"
                    return hit
            except httpx.HTTPError:
                continue
        return None
    finally:
        if owns_client:
            client.close()


def lookup_issuer_short_name(
    code: str, *, client: httpx.Client | None = None
) -> str:
    """从巨潮解析证券简称（zwjc）；查不到则返回空字符串。"""
    stock = _resolve_cninfo_stock(code, client=client)
    if not stock:
        return ""
    return str(stock.get("zwjc") or "").strip()


def _not_found_resolution_error(code: str, year: int) -> FileNotFoundError:
    return FileNotFoundError(
        f"【数据源】证券代码 {code} 在巨潮检索不到（可能是新三板挂牌或已摘牌）。"
        f"当前仅支持巨潮可检索的沪深京上市公司年报。"
        f"{_cache_hint(code, year)}"
    )


def _no_report_error(code: str, year: int, name: str = "") -> FileNotFoundError:
    who = f"{code}（{name}）" if name else code
    return FileNotFoundError(
        f"【数据源】已找到 {who}，但未检索到 {year} 年年度报告。"
        f"{_cache_hint(code, year)}"
    )


def _discover_cninfo_pdf(
    code: str, year: int, *, client: httpx.Client | None = None
) -> str:
    """Query cninfo for the full annual-report PDF URL (skip 摘要).

    Raises FileNotFoundError when the code cannot be resolved or the year has
    no annual report. Always returns a concrete URL on success.
    """
    owns_client = client is None
    if owns_client:
        client = httpx.Client(
            timeout=30.0, follow_redirects=True, headers=_cninfo_headers()
        )
    assert client is not None
    try:
        stock = _resolve_cninfo_stock(code, client=client)
        if stock is None:
            raise _not_found_resolution_error(code, year)

        column, plate = _column_plate_for(code, stock.get("type", ""))
        data = {
            "stock": f"{stock['code']},{stock['orgId']}",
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
        try:
            r = client.post(_ANNOUNCEMENT_URL, data=data)
            r.raise_for_status()
            payload = r.json()
        except Exception as exc:
            raise RuntimeError(
                f"【网络】查询巨潮年报公告失败（{code} {year}）。"
            ) from exc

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
        raise _no_report_error(code, year, stock.get("zwjc", ""))
    finally:
        if owns_client:
            client.close()
