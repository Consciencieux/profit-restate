"""Saved workpaper files under out/: pairing, list, delete, input parse."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from profit_restate.paths import OUT

_GUIDE_PREFIXES = (
    "请",
    "未找到",
    "也可",
    "不支持",
    "文件不存在",
    "未勾选",
    "已有",
    "再点",
    "还没有",
    "共 ",
    "已删除",
    "已打开",
    "已刷新",
)


def parse_inputs(code: str, year: Any) -> tuple[str | None, int | None, str | None]:
    code_s = (code or "").strip()
    if not code_s:
        return None, None, "请填写证券代码。"
    try:
        year_i = int(year)
    except (TypeError, ValueError):
        return None, None, "请填写有效年份。"
    if year_i < 1990 or year_i > 2100:
        return None, None, "年份超出合理范围。"
    return code_s, year_i, None


def result_stem(code: str, year: int) -> str:
    return f"{code}_{year}_workpaper"


def result_paths(code: str, year: int) -> tuple[Path, Path]:
    stem = result_stem(code, year)
    return OUT / f"{stem}.md", OUT / f"{stem}.json"


def normalize_result_stem(filename: str | None) -> str | None:
    """Dropdown value or filename → stem without suffix. Directories stripped."""
    if filename is None:
        return None
    raw = str(filename).strip()
    if not raw:
        return None
    name = Path(raw).name
    if name in {".", ".."} or name != Path(raw.replace("\\", "/")).name:
        return None
    suffix = Path(name).suffix.lower()
    if suffix in {".md", ".json"}:
        return Path(name).stem
    return name


def paths_for_stem(stem: str) -> tuple[Path, Path]:
    return OUT / f"{stem}.md", OUT / f"{stem}.json"


def parse_code_year_from_stem(stem: str) -> tuple[str | None, int | None]:
    parts = stem.rsplit("_", 2)
    if len(parts) >= 3 and parts[-1] == "workpaper":
        try:
            return parts[0], int(parts[1])
        except ValueError:
            return parts[0], None
    return None, None


def result_exists(code: str, year: int) -> bool:
    md_path, js_path = result_paths(code, year)
    return md_path.is_file() or js_path.is_file()


def overwrite_block_reason(code: str, year: int, allow: bool) -> str | None:
    if result_exists(code, year) and not allow:
        return "已有该年报的结果。若要覆盖，请勾选「允许覆盖已有结果」后再开始分析。"
    return None


def plan_or_delete(
    filename: str | None, pending: str | None
) -> tuple[str, str | None, list[str]]:
    """Two-step delete: first click arms, second click on the same item removes files."""
    stem = normalize_result_stem(filename)
    if not stem:
        return "请先选择要删除的结果。", pending, []
    if pending != stem:
        return (
            "再点一次「删除所选结果」以确认删除该套结果。",
            stem,
            [],
        )
    removed = delete_result_pair(stem)
    if not removed:
        return f"文件不存在或不在 out/：{filename}", None, []
    return f"已删除：{', '.join(removed)}", None, removed


def list_hint_text(count: int | None = None) -> str:
    n = len(list_out_choices()) if count is None else count
    if n == 0:
        return "还没有结果。分析完成后会列在这里。"
    return f"共 {n} 套结果。在列表中选中即可打开；同一项再点一次「删除所选结果」才会删掉。"


def delete_result_pair(stem: str) -> list[str]:
    """Delete matching .md/.json in out/. Returns removed file names."""
    removed: list[str] = []
    md_path, js_path = paths_for_stem(stem)
    for path in (md_path, js_path):
        if not path.is_file():
            continue
        if path.parent.resolve() != OUT.resolve():
            continue
        path.unlink()
        removed.append(path.name)
    return removed


def status_line(msg: str) -> str:
    if msg.startswith(_GUIDE_PREFIXES) or msg.startswith("【"):
        return msg
    return f"出错：{msg}"


def label_for_stem(stem: str, md_path: Path, js_path: Path) -> str:
    code, year = parse_code_year_from_stem(stem)
    name = None
    if js_path.is_file():
        try:
            data = json.loads(js_path.read_text(encoding="utf-8"))
            name = str(data.get("name") or "").strip() or None
            if code is None:
                code = str(data.get("code") or "") or None
            if year is None and data.get("year") is not None:
                try:
                    year = int(data["year"])
                except (TypeError, ValueError):
                    year = None
        except json.JSONDecodeError:
            name = None
    issuer = ""
    if name and code and name != str(code):
        issuer = f"{name}（{code}）"
    elif code:
        issuer = str(code)
    elif name:
        issuer = name
    year_s = f"{year}年报" if year is not None else ""
    head = " ".join(p for p in (issuer, year_s) if p) or stem
    mtimes = [p.stat().st_mtime for p in (md_path, js_path) if p.is_file()]
    if mtimes:
        when = datetime.fromtimestamp(max(mtimes)).strftime("%Y-%m-%d %H:%M:%S")
        return f"{head}　修改于 {when}"
    return head


def list_out_choices() -> list[tuple[str, str]]:
    """Dropdown choices: one row per 代码_年份, value is workpaper stem."""
    if not OUT.is_dir():
        return []
    stems: dict[str, float] = {}
    for p in OUT.iterdir():
        if not p.is_file() or p.suffix.lower() not in {".md", ".json"}:
            continue
        stem = p.stem
        mtime = p.stat().st_mtime
        stems[stem] = max(stems.get(stem, 0.0), mtime)
    ordered = sorted(stems.keys(), key=lambda s: stems[s], reverse=True)
    choices: list[tuple[str, str]] = []
    for stem in ordered:
        md_path, js_path = paths_for_stem(stem)
        choices.append((label_for_stem(stem, md_path, js_path), stem))
    return choices
