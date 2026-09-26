"""Unit tests for cninfo stock resolve / annual-report PDF discovery (mocked HTTP)."""

from __future__ import annotations

import httpx
import pytest

from profit_restate.sources.fetch import (
    _column_plate_for,
    _discover_cninfo_pdf,
    _resolve_cninfo_stock,
    lookup_issuer_short_name,
)


def _transport(handler):
    return httpx.MockTransport(handler)


def test_column_plate_sh_star():
    assert _column_plate_for("688696", "shj") == ("sse", "sh")
    assert _column_plate_for("600000", "") == ("sse", "sh")


def test_column_plate_sz():
    assert _column_plate_for("000001", "") == ("szse", "sz")
    assert _column_plate_for("300750", "") == ("szse", "sz")

def test_column_plate_sz_not_misled_by_shj():
    """cninfo type shj must not send ChiNext (300xxx) to SSE."""
    assert _column_plate_for("300328", "shj") == ("szse", "sz")
    assert _column_plate_for("000001", "shj") == ("szse", "sz")




def test_column_plate_bj():
    assert _column_plate_for("920000", "bj") == ("bj", "bj")
    assert _column_plate_for("830799", "") == ("bj", "bj")


def test_resolve_via_top_search():
    def handler(request: httpx.Request) -> httpx.Response:
        if "topSearch" in str(request.url):
            return httpx.Response(
                200,
                json=[
                    {
                        "code": "688696",
                        "orgId": "9900041814",
                        "type": "shj",
                        "zwjc": "极米科技",
                    }
                ],
            )
        return httpx.Response(500, text="unexpected")

    client = httpx.Client(transport=_transport(handler))
    stock = _resolve_cninfo_stock("688696", client=client)
    assert stock == {
        "code": "688696",
        "orgId": "9900041814",
        "type": "shj",
        "zwjc": "极米科技",
    }


def test_resolve_falls_back_to_stock_list_when_top_search_empty():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "topSearch" in url:
            return httpx.Response(200, json=[])
        if "szse_stock.json" in url:
            return httpx.Response(
                200,
                json={
                    "stockList": [
                        {
                            "code": "002297",
                            "orgId": "gssz0002297",
                            "zwjc": "博云新材",
                        }
                    ]
                },
            )
        if url.endswith(".json"):
            return httpx.Response(404)
        return httpx.Response(500, text="unexpected")

    client = httpx.Client(transport=_transport(handler))
    stock = _resolve_cninfo_stock("002297", client=client)
    assert stock is not None
    assert stock["orgId"] == "gssz0002297"
    assert stock["zwjc"] == "博云新材"


def test_resolve_unknown_neeq_returns_none():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "topSearch" in url:
            return httpx.Response(200, json=[])
        if "szse_stock.json" in url or "bj_stock.json" in url:
            return httpx.Response(200, json={"stockList": []})
        if "sse_stock.json" in url:
            return httpx.Response(404)
        return httpx.Response(500, text="unexpected")

    client = httpx.Client(transport=_transport(handler))
    assert _resolve_cninfo_stock("836475", client=client) is None


def test_discover_success_688696_like():
    posts: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "topSearch" in url:
            return httpx.Response(
                200,
                json=[
                    {
                        "code": "688696",
                        "orgId": "9900041814",
                        "type": "shj",
                        "zwjc": "极米科技",
                    }
                ],
            )
        if "hisAnnouncement/query" in url:
            form = dict(httpx.QueryParams(request.content.decode()))
            posts.append(form)
            return httpx.Response(
                200,
                json={
                    "announcements": [
                        {
                            "announcementTitle": "2023年年度报告摘要",
                            "adjunctUrl": "finalpage/summary.PDF",
                        },
                        {
                            "announcementTitle": "2023年年度报告",
                            "adjunctUrl": "finalpage/2024-04-26/1219819582.PDF",
                        },
                    ]
                },
            )
        return httpx.Response(500, text="unexpected")

    client = httpx.Client(transport=_transport(handler))
    url = _discover_cninfo_pdf("688696", 2023, client=client)
    assert url == "http://static.cninfo.com.cn/finalpage/2024-04-26/1219819582.PDF"
    assert posts and posts[0]["stock"] == "688696,9900041814"
    assert posts[0]["column"] == "sse"
    assert posts[0]["plate"] == "sh"


def test_discover_neeq_raises_clear_chinese_message():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "topSearch" in url:
            return httpx.Response(200, json=[])
        if url.endswith(".json"):
            if "sse_stock" in url:
                return httpx.Response(404)
            return httpx.Response(200, json={"stockList": []})
        return httpx.Response(500, text="unexpected")

    client = httpx.Client(transport=_transport(handler))
    with pytest.raises(FileNotFoundError) as ei:
        _discover_cninfo_pdf("836475", 2023, client=client)
    msg = str(ei.value)
    assert "836475" in msg
    assert "巨潮检索不到" in msg
    assert "新三板" in msg
    assert "data/cache/836475_2023.pdf" in msg


def test_discover_found_but_no_report_raises():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "topSearch" in url:
            return httpx.Response(
                200,
                json=[
                    {
                        "code": "688696",
                        "orgId": "9900041814",
                        "type": "shj",
                        "zwjc": "极米科技",
                    }
                ],
            )
        if "hisAnnouncement/query" in url:
            return httpx.Response(200, json={"announcements": []})
        return httpx.Response(500, text="unexpected")

    client = httpx.Client(transport=_transport(handler))
    with pytest.raises(FileNotFoundError) as ei:
        _discover_cninfo_pdf("688696", 2099, client=client)
    msg = str(ei.value)
    assert "已找到" in msg
    assert "极米科技" in msg
    assert "2099" in msg
    assert "未检索到" in msg


def test_lookup_issuer_short_name_returns_zwjc():
    def handler(request: httpx.Request) -> httpx.Response:
        if "topSearch" in str(request.url):
            return httpx.Response(
                200,
                json=[
                    {
                        "code": "300328",
                        "orgId": "9900022217",
                        "type": "shj",
                        "zwjc": "宜安科技",
                    }
                ],
            )
        return httpx.Response(500, text="unexpected")

    client = httpx.Client(transport=_transport(handler))
    assert lookup_issuer_short_name("300328", client=client) == "宜安科技"


def test_lookup_issuer_short_name_unknown_empty():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "topSearch" in url:
            return httpx.Response(200, json=[])
        if url.endswith(".json"):
            if "sse_stock" in url:
                return httpx.Response(404)
            return httpx.Response(200, json={"stockList": []})
        return httpx.Response(500, text="unexpected")

    client = httpx.Client(transport=_transport(handler))
    assert lookup_issuer_short_name("836475", client=client) == ""

