"""Local Gradio web UI: run pipeline / view & manage saved results."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from profit_restate.checker import (
    blocked_from_checker_dict,
    conclusion_verified_from_checker_dict,
    item_name,
    pending_from_checker_dict,
)
from profit_restate.paths import OUT, wan_round, yuan_to_wan
from profit_restate.pipeline import run as pipeline_run

# Gradio DownloadButton 无文件时用 None；有文件时传路径字符串
_NO_FILE = None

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


def _parse_inputs(code: str, year: Any) -> tuple[str | None, int | None, str | None]:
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


def _result_paths(code: str, year: int) -> tuple[Path, Path]:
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
    md_path, js_path = _result_paths(code, year)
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


def _fmt_wan(value: Any) -> str | None:
    if value is None:
        return None
    try:
        return f"{wan_round(yuan_to_wan(float(value))):,.1f}万元"
    except (TypeError, ValueError):
        return None


def _fmt_pct(value: Any) -> str | None:
    if value is None:
        return None
    try:
        return f"{float(value) * 100:.1f}%"
    except (TypeError, ValueError):
        return None


def _conclusion_for_summary(checker: dict[str, Any], *, live: bool) -> Any:
    """Live pipeline JSON always has 结论已核对; old files must not be guessed as True."""
    if live or "结论已核对" in checker:
        return conclusion_verified_from_checker_dict(checker)
    return "未知（旧结果）"


def _indicator_how_to_read(rest: dict[str, Any], totals: dict[str, Any] | None = None) -> dict[str, Any]:
    _ = totals
    return {
        "还原利润": _fmt_wan(rest.get("P_star")),
        "D_S": _fmt_pct(rest.get("D_S")),
        "D_S_R": _fmt_pct(rest.get("D_S_R")),
        "kappa": _fmt_pct(rest.get("kappa")),
        "rho_star": _fmt_pct(rest.get("rho_star")),
    }


def _summary_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    checker = payload["checker"]
    rest = payload.get("restate") or {}
    out: dict[str, Any] = {
        "证券代码": payload["code"],
        "年份": payload["year"],
        "名称": payload.get("name"),
        "核对是否阻断": blocked_from_checker_dict(checker),
        "结论已核对": _conclusion_for_summary(checker, live=True),
        "待人工核验": [item_name(i) for i in pending_from_checker_dict(checker)],
        **_indicator_how_to_read(rest, payload.get("totals")),
        "结果说明文件": payload.get("workpaper_md"),
        "结果数据文件": payload.get("workpaper_json"),
    }
    return out


def _summary_from_files(
    code: str, year: int, md_path: Path, js_path: Path
) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "证券代码": code,
        "年份": year,
        "结果说明文件": str(md_path) if md_path.is_file() else None,
        "已找到": True,
    }
    if js_path.is_file():
        summary["结果数据文件"] = str(js_path)
        try:
            data = json.loads(js_path.read_text(encoding="utf-8"))
            checker = data.get("checker") or {}
            rest = data.get("restate") or {}
            pending = pending_from_checker_dict(checker)
            summary.update(
                {
                    "名称": data.get("name"),
                    "核对是否阻断": blocked_from_checker_dict(checker),
                    "结论已核对": _conclusion_for_summary(checker, live=False),
                    "待人工核验": [item_name(i) for i in pending],
                    **_indicator_how_to_read(rest, data.get("totals")),
                }
            )
        except json.JSONDecodeError:
            summary["说明"] = "配套 JSON 无法解析，仅展示 Markdown 全文。"
    return summary


def _zh_flag(value: Any) -> str:
    if value is True:
        return "是"
    if value is False:
        return "否"
    if value is None:
        return "—"
    return str(value)


def summary_markdown(summary: dict[str, Any] | None) -> str:
    """Short card for the UI; full text stays in the workpaper Markdown."""
    if not summary:
        return ""
    if summary.get("error"):
        return str(summary["error"])
    name = str(summary.get("名称") or "").strip()
    code = summary.get("证券代码")
    year = summary.get("年份")
    if name and code and name != str(code):
        head = f"{name}（{code}）{year}年报"
    elif code:
        head = f"{code} {year}年报"
    else:
        head = "结果摘要"
    pending = summary.get("待人工核验") or []
    pending_s = "、".join(str(x) for x in pending if x) or "无"
    lines = [
        f"**{head}**",
        "",
        f"- 核对阻断：{_zh_flag(summary.get('核对是否阻断'))}；结论已核对：{_zh_flag(summary.get('结论已核对'))}",
        f"- 待人工：{pending_s}",
    ]
    if summary.get("还原利润"):
        lines.append(f"- 还原利润：{summary['还原利润']}")
    for key, label in (
        ("D_S", "$D_S$"),
        ("D_S_R", "$D_S^{R}$"),
        ("kappa", r"$\kappa$"),
        ("rho_star", r"$\rho^{*}$"),
    ):
        if summary.get(key):
            lines.append(f"- {label}：{summary[key]}")
    if summary.get("说明"):
        lines.append(f"- {summary['说明']}")
    return "\n".join(lines)


def _label_for_stem(stem: str, md_path: Path, js_path: Path) -> str:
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
        choices.append((_label_for_stem(stem, md_path, js_path), stem))
    return choices


def _download_updates(
    md_path: Path | None, js_path: Path | None
) -> tuple[Any, Any]:
    import gradio as gr

    md_val = str(md_path) if md_path and md_path.is_file() else _NO_FILE
    js_val = str(js_path) if js_path and js_path.is_file() else _NO_FILE
    return (
        gr.update(value=md_val, interactive=bool(md_val)),
        gr.update(value=js_val, interactive=bool(js_val)),
    )


def _empty_downloads() -> tuple[Any, Any]:
    import gradio as gr

    return (
        gr.update(value=_NO_FILE, interactive=False),
        gr.update(value=_NO_FILE, interactive=False),
    )


def _status_line(msg: str) -> str:
    if msg.startswith(_GUIDE_PREFIXES) or msg.startswith("【"):
        return msg
    return f"出错：{msg}"


def _hold_view() -> tuple[Any, ...]:
    import gradio as gr

    return tuple(gr.update() for _ in range(9))


def _error_outputs(msg: str) -> tuple[Any, ...]:
    """summary, md, downloads, status, list, code, year, hint — 报错不写入底稿区。"""
    import gradio as gr

    dl_md, dl_json = _empty_downloads()
    choices = list_out_choices()
    return (
        "",
        "",
        dl_md,
        dl_json,
        _status_line(msg),
        gr.update(choices=choices),
        gr.update(),
        gr.update(),
        list_hint_text(len(choices)),
    )


def _filled_view(
    *,
    summary: str,
    md: str,
    dl_md: Any,
    dl_json: Any,
    status: str,
    list_value: str | None,
    code: str | None = None,
    year: int | None = None,
    sync_inputs: bool = False,
) -> tuple[Any, ...]:
    import gradio as gr

    choices = list_out_choices()
    return (
        summary,
        md,
        dl_md,
        dl_json,
        status,
        gr.update(choices=choices, value=list_value),
        gr.update(value=code) if sync_inputs else gr.update(),
        gr.update(value=year) if sync_inputs else gr.update(),
        list_hint_text(len(choices)),
    )


def do_run(
    code: str, year: Any, force_fetch: bool, allow_overwrite: bool
) -> tuple[Any, ...]:
    """Run pipeline; never raise — return friendly Chinese errors for the UI."""
    import gradio as gr

    try:
        code_s, year_i, err = _parse_inputs(code, year)
        if err:
            return _error_outputs(err) + (gr.update(),)
        assert code_s is not None and year_i is not None
        blocked = overwrite_block_reason(code_s, year_i, bool(allow_overwrite))
        if blocked:
            return _error_outputs(blocked) + (gr.update(),)
        payload = pipeline_run(code_s, year_i, force_fetch=bool(force_fetch))
        summary = summary_markdown(_summary_from_payload(payload))
        md_path = Path(payload["workpaper_md"])
        js_path = Path(payload.get("workpaper_json") or "")
        md = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
        dl_md, dl_json = _download_updates(
            md_path if md_path.is_file() else None,
            js_path if js_path.is_file() else None,
        )
        stem = result_stem(code_s, year_i)
        status = (
            f"分析完成。结果已保存为 out/{stem}.md"
            f"（及同名 .json）。可从下方列表再次打开。"
        )
        view = _filled_view(
            summary=summary,
            md=md,
            dl_md=dl_md,
            dl_json=dl_json,
            status=status,
            list_value=stem,
            code=code_s,
            year=year_i,
            sync_inputs=True,
        )
        return view + (gr.update(value=False),)
    except Exception as exc:  # noqa: BLE001
        return _error_outputs(str(exc)) + (gr.update(),)


def do_show(code: str, year: Any) -> tuple[Any, ...]:
    """Load existing result by code/year; fast path — should not share run queue."""
    try:
        code_s, year_i, err = _parse_inputs(code, year)
        if err:
            if err in ("请填写证券代码。", "请填写有效年份。"):
                return _error_outputs(
                    "请填写证券代码和年份后再点「查看已有结果」，"
                    "或直接在下方列表中点选一套结果。"
                )
            return _error_outputs(err)
        assert code_s is not None and year_i is not None

        md_path, js_path = _result_paths(code_s, year_i)
        if not md_path.is_file():
            return _error_outputs(
                f"未找到已有结果说明：{md_path.name}。"
                "请先「开始分析」，或从下方列表中点选。"
            )

        md = md_path.read_text(encoding="utf-8")
        summary = summary_markdown(_summary_from_files(code_s, year_i, md_path, js_path))
        dl_md, dl_json = _download_updates(md_path, js_path)
        return _filled_view(
            summary=summary,
            md=md,
            dl_md=dl_md,
            dl_json=dl_json,
            status=f"已打开本地结果：{md_path.name}",
            list_value=result_stem(code_s, year_i),
            code=code_s,
            year=year_i,
            sync_inputs=True,
        )
    except Exception as exc:  # noqa: BLE001
        return _error_outputs(str(exc))


def do_refresh_list() -> tuple[Any, Any]:
    import gradio as gr

    choices = list_out_choices()
    return (
        gr.update(choices=choices, value=None),
        list_hint_text(len(choices)),
    )


def do_open_selected(filename: str | None) -> tuple[Any, ...]:
    """Open a result pair; empty selection from list-change is ignored."""
    try:
        stem = normalize_result_stem(filename)
        if not stem:
            return _hold_view()
        md_path, js_path = paths_for_stem(stem)
        if md_path.parent.resolve() != OUT.resolve() or js_path.parent.resolve() != OUT.resolve():
            return _error_outputs(f"文件不存在或不在 out/ 目录：{filename}")
        if not md_path.is_file() and not js_path.is_file():
            return _error_outputs(f"文件不存在或不在 out/ 目录：{filename}")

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
            if code_s and year_i is not None:
                card = summary_markdown(
                    _summary_from_files(code_s, year_i, md_path, js_path)
                )
            else:
                card = summary_markdown({"已找到": True, "证券代码": code_s, "年份": year_i})
            dl_md, dl_json = _download_updates(
                md_path, js_path if js_path.is_file() else None
            )
            return _filled_view(
                summary=card,
                md=md,
                dl_md=dl_md,
                dl_json=dl_json,
                status=f"已打开：{md_path.name}",
                list_value=stem,
                code=code_s,
                year=year_i,
                sync_inputs=bool(code_s and year_i is not None),
            )

        try:
            data = json.loads(js_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            return _error_outputs(f"JSON 无法解析：{exc}")
        code_s = str(data.get("code") or "") or code_s
        year_i = data.get("year") if data.get("year") is not None else year_i
        summary: dict[str, Any] = {
            "结果数据文件": str(js_path),
            "证券代码": code_s or None,
            "年份": year_i,
            "名称": data.get("name"),
        }
        checker = data.get("checker") or {}
        rest = data.get("restate") or {}
        pending = pending_from_checker_dict(checker)
        summary.update(
            {
                "核对是否阻断": blocked_from_checker_dict(checker),
                "结论已核对": _conclusion_for_summary(checker, live=False),
                "待人工核验": [item_name(i) for i in pending],
                **_indicator_how_to_read(rest, data.get("totals")),
            }
        )
        md = (
            f"（仅打开了 JSON：`{js_path.name}`。"
            f"同名的结果说明 `.md` 不存在，无法展示全文。）"
        )
        dl_md, dl_json = _download_updates(None, js_path)
        return _filled_view(
            summary=summary_markdown(summary),
            md=md,
            dl_md=dl_md,
            dl_json=dl_json,
            status=f"已打开：{js_path.name}（无配套 Markdown）",
            list_value=stem,
            code=code_s,
            year=int(year_i) if year_i is not None else None,
            sync_inputs=bool(code_s and year_i is not None),
        )
    except Exception as exc:  # noqa: BLE001
        return _error_outputs(str(exc))


def do_open_button(filename: str | None) -> tuple[Any, ...]:
    if not normalize_result_stem(filename):
        return _error_outputs("请先在列表中选择一套结果。")
    return do_open_selected(filename)


def do_delete_selected(
    filename: str | None, pending: str | None
) -> tuple[Any, ...]:
    """Two-step delete; status is the only feedback channel."""
    import gradio as gr

    try:
        msg, new_pending, removed = plan_or_delete(filename, pending)
        if not removed:
            held = list(_hold_view())
            held[4] = msg
            return tuple(held) + (new_pending,)
        dl_md, dl_json = _empty_downloads()
        choices = list_out_choices()
        return (
            "",
            "",
            dl_md,
            dl_json,
            msg,
            gr.update(choices=choices, value=None),
            gr.update(),
            gr.update(),
            list_hint_text(len(choices)),
            new_pending,
        )
    except Exception as exc:  # noqa: BLE001
        return (*_hold_view()[:4], f"删除失败：{exc}", *_hold_view()[5:], pending)


def _busy_ui() -> tuple[Any, ...]:
    import gradio as gr

    return (
        "正在分析…请稍候。"
        "点「取消排队」可取消尚未开始的任务；已经开始的下载或抽取可能仍会跑完。"
        "完成前不能打开或删除结果。",
        gr.update(interactive=False),
        gr.update(interactive=False),
        gr.update(interactive=False),
        gr.update(interactive=False),
        gr.update(interactive=True),
    )


def _idle_ui(status_msg: str | None = None) -> tuple[Any, ...]:
    import gradio as gr

    return (
        status_msg or "空闲。可开始分析，或从下方列表打开已有结果。",
        gr.update(interactive=True),
        gr.update(interactive=True),
        gr.update(interactive=True),
        gr.update(interactive=True),
        gr.update(interactive=False),
    )


def build_app():
    import gradio as gr

    with gr.Blocks(title="科创企业盈利质量审查") as demo:
        pending_delete = gr.State(None)
        gr.Markdown("# 科创企业盈利质量审查 · 本地演示")
        gr.Markdown(
            "本地复核底稿用，**不是信用评级**。运行前在仓库根目录 `.env` 填写 `OPENAI_API_KEY`。"
        )
        with gr.Accordion("使用说明", open=False):
            gr.Markdown(
                """
- 「开始分析」可能较久（首次下载年报时尤其如此）。请勿重复点击。
- 已有同一代码和年份的结果时，须勾选「允许覆盖已有结果」才会重跑。
- 下方列表选中即可打开，并写回上面的代码和年份。删除须对同一项点两次。
- 「取消排队」只取消还没开始的任务。
                """.strip()
            )

        status = gr.Textbox(
            label="当前状态",
            value="空闲。可开始分析，或从下方列表打开已有结果。",
            interactive=False,
            lines=2,
        )

        with gr.Row():
            code = gr.Textbox(label="证券代码", placeholder="例如 688696", scale=2)
            year = gr.Number(label="年份", value=None, precision=0, scale=1)
            force_fetch = gr.Checkbox(label="强制重新下载年报", value=False, scale=1)
            allow_overwrite = gr.Checkbox(label="允许覆盖已有结果", value=False, scale=1)

        with gr.Row():
            btn_run = gr.Button("开始分析", variant="primary")
            btn_cancel = gr.Button("取消排队", variant="stop", interactive=False)
            btn_show = gr.Button("查看已有结果")

        summary = gr.Markdown(label="结果摘要")
        workpaper = gr.Markdown(label="完整结果说明")

        with gr.Row():
            dl_md = gr.DownloadButton(
                label="下载结果说明（.md）", value=_NO_FILE, interactive=False
            )
            dl_json = gr.DownloadButton(
                label="下载结果数据（.json）", value=_NO_FILE, interactive=False
            )

        gr.Markdown("### 本地已有结果")
        list_hint = gr.Markdown(list_hint_text())
        file_list = gr.Dropdown(
            label="已有结果（公司 / 年份 + 修改时间）",
            choices=list_out_choices(),
            value=None,
            interactive=True,
        )
        with gr.Row():
            btn_refresh = gr.Button("刷新列表")
            btn_open = gr.Button("打开所选结果")
            btn_delete = gr.Button("删除所选结果", variant="stop")

        view_outputs = [
            summary,
            workpaper,
            dl_md,
            dl_json,
            status,
            file_list,
            code,
            year,
            list_hint,
        ]

        run_prep = btn_run.click(
            fn=_busy_ui,
            inputs=None,
            outputs=[status, btn_run, btn_show, btn_open, btn_delete, btn_cancel],
            queue=False,
            show_progress="hidden",
        )
        run_job = run_prep.then(
            fn=do_run,
            inputs=[code, year, force_fetch, allow_overwrite],
            outputs=view_outputs + [allow_overwrite],
            concurrency_limit=1,
            concurrency_id="pipeline_run",
            show_progress="full",
        )
        run_job.then(
            fn=lambda st: _idle_ui(st),
            inputs=[status],
            outputs=[status, btn_run, btn_show, btn_open, btn_delete, btn_cancel],
            queue=False,
            show_progress="hidden",
        )

        btn_cancel.click(
            fn=None,
            cancels=[run_job],
            queue=False,
        ).then(
            fn=lambda: _idle_ui("已取消排队（若任务已在执行中，当前这一步可能仍会跑完）。"),
            outputs=[status, btn_run, btn_show, btn_open, btn_delete, btn_cancel],
            queue=False,
            show_progress="hidden",
        )

        btn_show.click(
            fn=do_show,
            inputs=[code, year],
            outputs=view_outputs,
            queue=False,
            show_progress="minimal",
        )

        btn_refresh.click(
            fn=do_refresh_list,
            inputs=None,
            outputs=[file_list, list_hint],
            queue=False,
            show_progress="hidden",
        )
        file_list.change(
            fn=do_open_selected,
            inputs=[file_list],
            outputs=view_outputs,
            queue=False,
            show_progress="minimal",
        )
        btn_open.click(
            fn=do_open_button,
            inputs=[file_list],
            outputs=view_outputs,
            queue=False,
            show_progress="minimal",
        )
        btn_delete.click(
            fn=do_delete_selected,
            inputs=[file_list, pending_delete],
            outputs=view_outputs + [pending_delete],
            queue=False,
            show_progress="hidden",
        )

    demo.queue(default_concurrency_limit=1)
    return demo


def main() -> None:
    demo = build_app()
    demo.launch(
        server_name="127.0.0.1",
        show_error=True,
    )


if __name__ == "__main__":
    main()
