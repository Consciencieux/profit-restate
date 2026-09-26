"""Page-level PDF text extraction."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from profit_restate.paths import CACHE


def pages_cache_path(pdf: Path) -> Path:
    return CACHE / f"{pdf.stem}.pages.json"


def extract_pages(pdf: Path, *, force: bool = False) -> list[dict]:
    """Return [{page: 1-based int, text: str}, ...]. Prefer PyMuPDF; fallback Ghostscript."""
    cache = pages_cache_path(pdf)
    if cache.exists() and not force:
        return json.loads(cache.read_text(encoding="utf-8"))

    pages: list[dict]
    try:
        pages = _extract_pymupdf(pdf)
    except Exception:
        try:
            pages = _extract_ghostscript(pdf)
        except Exception as exc:
            raise RuntimeError(
                f"【数据源】PDF 抽页失败：无法从 {pdf.name} 提取文本。"
            ) from exc

    cache.write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
    return pages


def _extract_pymupdf(pdf: Path) -> list[dict]:
    import pymupdf  # PyMuPDF 1.24+；`fitz` 旧别名已弃用

    doc = pymupdf.open(pdf)
    out = []
    try:
        for i in range(doc.page_count):
            page = doc[i]
            out.append({"page": i + 1, "text": page.get_text("text")})
    finally:
        doc.close()
    return out


def _extract_ghostscript(pdf: Path) -> list[dict]:
    """Fallback: gs txtwrite → one big text; split on form feed if present."""
    tmp = CACHE / f"{pdf.stem}.gs.txt"
    cmd = [
        "gs",
        "-dSAFER",
        "-dNOPAUSE",
        "-dBATCH",
        "-sDEVICE=txtwrite",
        f"-sOutputFile={tmp}",
        str(pdf),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    raw = tmp.read_text(encoding="utf-8", errors="ignore")
    chunks = raw.split("\f") if "\f" in raw else [raw]
    return [{"page": i + 1, "text": c} for i, c in enumerate(chunks)]


def get_page_text(pages: list[dict], page: int) -> str:
    for p in pages:
        if p["page"] == page:
            return p["text"]
    raise KeyError(f"【程序】页码 {page} 不在抽页结果中")
