"""Saved workpaper files under out/: pairing, list, delete, input parse."""

from __future__ import annotations

import json
from dataclasses import dataclass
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
    md_path, js_path = paths_for_stem(result_stem(code, year))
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
    return f"共 {n} 套结果。选中一项即可打开并写回代码和报告期年份。"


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



@dataclass
class PreparedView:
    """Gradio-free result of open/run/delete prep. ``kind`` drives UI updates."""

    kind: str  # hold | error | filled | cleared
    status: str = ""
    summary: str = ""
    md: str = ""
    md_path: Path | None = None
    js_path: Path | None = None
    list_value: str | None = None
    code: str | None = None
    year: int | None = None
    sync_inputs: bool = False
    pending_delete: str | None = None
    clear_overwrite: bool = False


def prepare_open_result(filename: str | None) -> PreparedView:
    """Load a saved result pair for the UI (no Gradio)."""
    from profit_restate.web.summary import summary_from_files, summary_markdown

    stem = normalize_result_stem(filename)
    if not stem:
        return PreparedView(kind="hold")
    md_path, js_path = paths_for_stem(stem)
    if md_path.parent.resolve() != OUT.resolve() or js_path.parent.resolve() != OUT.resolve():
        return PreparedView(kind="error", status=f"文件不存在或不在 out/ 目录：{filename}")
    if not md_path.is_file() and not js_path.is_file():
        return PreparedView(kind="error", status=f"文件不存在或不在 out/ 目录：{filename}")

    code_s, year_i = parse_code_year_from_stem(stem)
    if js_path.is_file() and (not code_s or year_i is None):
        try:
            data = json.loads(js_path.read_text(encoding="utf-8"))
            code_s = code_s or str(data.get("code") or "") or None
            if year_i is None and data.get("year") is not None:
                year_i = int(data["year"])
        except (json.JSONDecodeError, TypeError, ValueError):
            pass

    if md_path.is_file():
        md = md_path.read_text(encoding="utf-8")
        status = f"已打开：{md_path.name}"
    else:
        md = (
            f"（仅打开了 JSON：`{js_path.name}`。"
            f"同名的结果说明 `.md` 不存在，无法展示全文。）"
        )
        status = f"已打开：{js_path.name}（无配套 Markdown）"

    if code_s and year_i is not None:
        card = summary_markdown(summary_from_files(code_s, year_i, md_path, js_path))
    else:
        card = summary_markdown({"已找到": True, "证券代码": code_s, "年份": year_i})

    return PreparedView(
        kind="filled",
        summary=card,
        md=md,
        md_path=md_path if md_path.is_file() else None,
        js_path=js_path if js_path.is_file() else None,
        status=status,
        list_value=stem,
        code=code_s,
        year=year_i,
        sync_inputs=bool(code_s and year_i is not None),
    )


def prepare_run_result(
    code: str, year: Any, force_fetch: bool, allow_overwrite: bool
) -> PreparedView:
    """Validate inputs, run pipeline, and assemble view data (no Gradio)."""
    from profit_restate.pipeline import run as pipeline_run
    from profit_restate.web.summary import summary_from_payload, summary_markdown

    code_s, year_i, err = parse_inputs(code, year)
    if err:
        return PreparedView(kind="error", status=err)
    assert code_s is not None and year_i is not None
    blocked = overwrite_block_reason(code_s, year_i, bool(allow_overwrite))
    if blocked:
        return PreparedView(kind="error", status=blocked)
    payload = pipeline_run(code_s, year_i, force_fetch=bool(force_fetch))
    summary = summary_markdown(summary_from_payload(payload))
    md_path = Path(payload["workpaper_md"])
    js_path = Path(payload.get("workpaper_json") or "")
    md = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
    stem = result_stem(code_s, year_i)
    status = (
        f"分析完成。结果已保存为 out/{stem}.md"
        f"（及同名 .json）。可从下方列表再次打开。"
    )
    return PreparedView(
        kind="filled",
        summary=summary,
        md=md,
        md_path=md_path if md_path.is_file() else None,
        js_path=js_path if js_path.is_file() else None,
        status=status,
        list_value=stem,
        code=code_s,
        year=year_i,
        sync_inputs=True,
        clear_overwrite=True,
    )


def prepare_delete_result(
    filename: str | None, pending: str | None
) -> PreparedView:
    """Two-step delete prep (no Gradio)."""
    msg, new_pending, removed = plan_or_delete(filename, pending)
    if not removed:
        return PreparedView(kind="hold", status=msg, pending_delete=new_pending)
    return PreparedView(
        kind="cleared",
        status=msg,
        pending_delete=new_pending,
        md_path=None,
        js_path=None,
    )
