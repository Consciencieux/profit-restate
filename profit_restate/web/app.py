"""Gradio Blocks: run pipeline, open/delete saved results."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from profit_restate.checker import (
    blocked_from_checker_dict,
    item_name,
    pending_from_checker_dict,
)
from profit_restate.paths import OUT
from profit_restate.pipeline import run as pipeline_run
from profit_restate.web.results import (
    list_hint_text,
    list_out_choices,
    normalize_result_stem,
    overwrite_block_reason,
    parse_code_year_from_stem,
    parse_inputs,
    paths_for_stem,
    plan_or_delete,
    result_paths,
    result_stem,
    status_line,
)
from profit_restate.web.summary import (
    conclusion_for_summary,
    indicator_how_to_read,
    summary_from_files,
    summary_from_payload,
    summary_markdown,
)

# DownloadButton 无文件时用 None；有文件时传路径字符串
_NO_FILE = None

# view_outputs 顺序：摘要、底稿、下载 md/json、状态、列表、代码、年份、列表提示
_VIEW_N = 9
_STATUS_SLOT = 4

_BUSY_STATUS = (
    "正在分析…请稍候。"
    "点「取消排队」可取消尚未开始的任务；已经开始的下载或抽取可能仍会跑完。"
    "完成前不能打开或删除结果。"
)

_LAUNCH_CSS = """
.gradio-container { max-width: 52rem !important; }
#run-status textarea { min-height: 4.5rem; }
"""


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


def _hold_view() -> tuple[Any, ...]:
    import gradio as gr

    return tuple(gr.update() for _ in range(_VIEW_N))


def _error_outputs(msg: str) -> tuple[Any, ...]:
    """报错只写入状态栏，不写入底稿区。"""
    import gradio as gr

    dl_md, dl_json = _empty_downloads()
    choices = list_out_choices()
    return (
        "",
        "",
        dl_md,
        dl_json,
        status_line(msg),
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
        code_s, year_i, err = parse_inputs(code, year)
        if err:
            return _error_outputs(err) + (gr.update(),)
        assert code_s is not None and year_i is not None
        blocked = overwrite_block_reason(code_s, year_i, bool(allow_overwrite))
        if blocked:
            return _error_outputs(blocked) + (gr.update(),)
        payload = pipeline_run(code_s, year_i, force_fetch=bool(force_fetch))
        summary = summary_markdown(summary_from_payload(payload))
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
        code_s, year_i, err = parse_inputs(code, year)
        if err:
            if err in ("请填写证券代码。", "请填写有效年份。"):
                return _error_outputs(
                    "请填写证券代码和年份后再点「查看已有结果」，"
                    "或直接在下方列表中点选一套结果。"
                )
            return _error_outputs(err)
        assert code_s is not None and year_i is not None

        md_path, js_path = result_paths(code_s, year_i)
        if not md_path.is_file():
            return _error_outputs(
                f"未找到已有结果说明：{md_path.name}。"
                "请先「开始分析」，或从下方列表中点选。"
            )

        md = md_path.read_text(encoding="utf-8")
        summary = summary_markdown(summary_from_files(code_s, year_i, md_path, js_path))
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
                    summary_from_files(code_s, year_i, md_path, js_path)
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
                "结论已核对": conclusion_for_summary(checker, live=False),
                "待人工核验": [item_name(i) for i in pending],
                **indicator_how_to_read(rest, data.get("totals")),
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
            held[_STATUS_SLOT] = msg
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
        _BUSY_STATUS,
        gr.update(interactive=False),
        gr.update(interactive=False),
        gr.update(interactive=False),
        gr.update(interactive=False),
        gr.update(interactive=True),
        gr.update(interactive=False),
        gr.update(interactive=False),
        gr.update(interactive=False),
        gr.update(interactive=False),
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
        gr.update(interactive=True),
        gr.update(interactive=True),
        gr.update(interactive=True),
        gr.update(interactive=True),
    )


def _wire_events(
    *,
    status,
    code,
    year,
    force_fetch,
    allow_overwrite,
    btn_run,
    btn_cancel,
    btn_show,
    btn_refresh,
    btn_open,
    btn_delete,
    summary,
    workpaper,
    dl_md,
    dl_json,
    list_hint,
    file_list,
    pending_delete,
) -> None:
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
    control_outputs = [
        status,
        btn_run,
        btn_show,
        btn_open,
        btn_delete,
        btn_cancel,
        code,
        year,
        force_fetch,
        allow_overwrite,
    ]

    run_prep = btn_run.click(
        fn=_busy_ui,
        inputs=None,
        outputs=control_outputs,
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
        show_progress_on=status,
    )
    run_job.then(
        fn=lambda st: _idle_ui(st),
        inputs=[status],
        outputs=control_outputs,
        queue=False,
        show_progress="hidden",
    )

    btn_cancel.click(
        fn=None,
        cancels=[run_job],
        queue=False,
    ).then(
        fn=lambda: _idle_ui(
            "已取消排队（若任务已在执行中，当前这一步可能仍会跑完）。"
        ),
        outputs=control_outputs,
        queue=False,
        show_progress="hidden",
    )

    btn_show.click(
        fn=do_show,
        inputs=[code, year],
        outputs=view_outputs,
        queue=False,
        show_progress="hidden",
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
        show_progress="hidden",
    )
    btn_open.click(
        fn=do_open_button,
        inputs=[file_list],
        outputs=view_outputs,
        queue=False,
        show_progress="hidden",
    )
    btn_delete.click(
        fn=do_delete_selected,
        inputs=[file_list, pending_delete],
        outputs=view_outputs + [pending_delete],
        queue=False,
        show_progress="hidden",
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
- 「开始分析」可能较久（首次下载年报时尤其如此）。进度只显示在「当前状态」；请勿重复点击。
- 已有同一代码和年份的结果时，须勾选「允许覆盖已有结果」才会重跑。
- 下方列表选中即可打开，并写回上面的代码和年份。删除须对同一项点两次。
- 完整底稿在「完整结果说明」里展开。「取消排队」只取消还没开始的任务。
                """.strip()
            )

        status = gr.Textbox(
            label="当前状态",
            value="空闲。可开始分析，或从下方列表打开已有结果。",
            interactive=False,
            lines=3,
            elem_id="run-status",
        )

        with gr.Group():
            gr.Markdown("**本次分析**")
            with gr.Row():
                code = gr.Textbox(label="证券代码", placeholder="例如 688696", scale=2)
                year = gr.Number(label="年份", value=None, precision=0, scale=1)
            with gr.Row():
                force_fetch = gr.Checkbox(label="强制重新下载年报", value=False)
                allow_overwrite = gr.Checkbox(label="允许覆盖已有结果", value=False)
            with gr.Row():
                btn_run = gr.Button("开始分析", variant="primary")
                btn_cancel = gr.Button("取消排队", variant="stop", interactive=False)
                btn_show = gr.Button("查看已有结果")

        with gr.Group():
            gr.Markdown("**结果**")
            summary = gr.Markdown()
            with gr.Accordion("完整结果说明", open=False):
                workpaper = gr.Markdown()
            with gr.Row():
                dl_md = gr.DownloadButton(
                    label="下载结果说明（.md）", value=_NO_FILE, interactive=False
                )
                dl_json = gr.DownloadButton(
                    label="下载结果数据（.json）", value=_NO_FILE, interactive=False
                )

        with gr.Group():
            gr.Markdown("**本地已有结果**")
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

        _wire_events(
            status=status,
            code=code,
            year=year,
            force_fetch=force_fetch,
            allow_overwrite=allow_overwrite,
            btn_run=btn_run,
            btn_cancel=btn_cancel,
            btn_show=btn_show,
            btn_refresh=btn_refresh,
            btn_open=btn_open,
            btn_delete=btn_delete,
            summary=summary,
            workpaper=workpaper,
            dl_md=dl_md,
            dl_json=dl_json,
            list_hint=list_hint,
            file_list=file_list,
            pending_delete=pending_delete,
        )

    demo.queue(default_concurrency_limit=1)
    return demo


def main() -> None:
    import gradio as gr
    from gradio.themes import Base

    demo = build_app()
    demo.launch(
        server_name="127.0.0.1",
        show_error=True,
        theme=Base(
            primary_hue="slate",
            secondary_hue="slate",
            neutral_hue="slate",
        ),
        css=_LAUNCH_CSS,
    )
