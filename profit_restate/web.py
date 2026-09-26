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
from profit_restate.paths import OUT
from profit_restate.pipeline import run as pipeline_run
from profit_restate.workpaper import indicator_meanings

# Gradio DownloadButton 无文件时用 None；有文件时传路径字符串
_NO_FILE = None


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


def _result_paths(code: str, year: int) -> tuple[Path, Path]:
    stem = f"{code}_{year}_workpaper"
    return OUT / f"{stem}.md", OUT / f"{stem}.json"


def _indicator_how_to_read(rest: dict[str, Any], totals: dict[str, Any] | None = None) -> dict[str, Any]:
    meaning = indicator_meanings(rest, totals)
    return {
        "还原利润_元": rest.get("P_star"),
        "还原利润含义": meaning["P_star"],
        "D_S": rest.get("D_S"),
        "D_S含义": meaning["D_S"],
        "D_S_R": rest.get("D_S_R"),
        "D_S_R含义": meaning["D_S_R"],
        "kappa": rest.get("kappa"),
        "kappa含义": meaning["kappa"],
        "rho_star": rest.get("rho_star"),
        "rho_star含义": meaning["rho_star"],
    }


def _summary_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    checker = payload["checker"]
    rest = payload.get("restate") or {}
    return {
        "证券代码": payload["code"],
        "年份": payload["year"],
        "名称": payload.get("name"),
        "核对是否阻断": blocked_from_checker_dict(checker),
        "结论已核对": conclusion_verified_from_checker_dict(checker),
        "待人工核验": [item_name(i) for i in pending_from_checker_dict(checker)],
        **_indicator_how_to_read(rest, payload.get("totals")),
        "结果说明文件": payload.get("workpaper_md"),
        "结果数据文件": payload.get("workpaper_json"),
        "综合判断": payload.get("synthesis"),
        "盈利质量审查": payload.get("quality_review"),
    }


def _summary_from_files(
    code: str, year: int, md_path: Path, js_path: Path
) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "证券代码": code,
        "年份": year,
        "结果说明文件": str(md_path),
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
                    "结论已核对": conclusion_verified_from_checker_dict(checker),
                    "待人工核验": [item_name(i) for i in pending],
                    **_indicator_how_to_read(rest, data.get("totals")),
                    "综合判断": data.get("synthesis"),
                    "盈利质量审查": data.get("quality_review"),
                }
            )
        except json.JSONDecodeError:
            summary["说明"] = "配套 JSON 无法解析，仅展示 Markdown 全文。"
    return summary


def _mtime_label(path: Path) -> str:
    ts = datetime.fromtimestamp(path.stat().st_mtime)
    return ts.strftime("%Y-%m-%d %H:%M:%S")


def list_out_choices() -> list[tuple[str, str]]:
    """Return Dropdown choices: (显示名, 文件名)."""
    if not OUT.is_dir():
        return []
    files = sorted(
        (p for p in OUT.iterdir() if p.is_file() and p.suffix in {".md", ".json"}),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return [(f"{p.name}　修改于 {_mtime_label(p)}", p.name) for p in files]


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


def _error_outputs(msg: str) -> tuple[Any, ...]:
    """summary, md, dl_md, dl_json, status, file_choices."""
    import gradio as gr

    dl_md, dl_json = _empty_downloads()
    return (
        {"error": msg},
        msg,
        dl_md,
        dl_json,
        f"出错：{msg}",
        gr.update(choices=list_out_choices()),
    )


def do_run(
    code: str, year: Any, force_fetch: bool
) -> tuple[Any, ...]:
    """Run pipeline; never raise — return friendly Chinese errors for the UI."""
    import gradio as gr

    try:
        code_s, year_i, err = _parse_inputs(code, year)
        if err:
            return _error_outputs(err)
        assert code_s is not None and year_i is not None
        payload = pipeline_run(code_s, year_i, force_fetch=bool(force_fetch))
        summary = _summary_from_payload(payload)
        md_path = Path(payload["workpaper_md"])
        js_path = Path(payload.get("workpaper_json") or "")
        md = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
        dl_md, dl_json = _download_updates(
            md_path if md_path.is_file() else None,
            js_path if js_path.is_file() else None,
        )
        status = (
            f"分析完成。结果已保存为 out/{code_s}_{year_i}_workpaper.md"
            f"（及同名 .json）。可下载或从下方列表打开。"
        )
        return (
            summary,
            md,
            dl_md,
            dl_json,
            status,
            gr.update(choices=list_out_choices(), value=md_path.name),
        )
    except Exception as exc:  # noqa: BLE001 — surface to UI, keep process alive
        # 分类文案（【配置】/【模型】/…）原样展示，不加二次包装
        return _error_outputs(str(exc))


def do_show(code: str, year: Any) -> tuple[Any, ...]:
    """Load existing result by code/year; fast path — should not share run queue."""
    import gradio as gr

    try:
        code_s, year_i, err = _parse_inputs(code, year)
        if err:
            # 查看路径：缺代码/年份时引导用下方列表，避免只报「请填写证券代码」
            if err in ("请填写证券代码。", "请填写有效年份。"):
                tip = (
                    "请填写证券代码和年份后再点「查看已有结果」；"
                    "也可直接在下方「本地已有结果」中选择文件，再点「打开所选文件」。"
                )
                return _error_outputs(tip)
            return _error_outputs(err)
        assert code_s is not None and year_i is not None

        md_path, js_path = _result_paths(code_s, year_i)
        if not md_path.is_file():
            msg = (
                f"未找到已有结果说明：{md_path}\n"
                f"请先「开始分析」，或从下方「本地已有结果」列表中选择文件打开。"
            )
            return _error_outputs(msg)

        md = md_path.read_text(encoding="utf-8")
        summary = _summary_from_files(code_s, year_i, md_path, js_path)
        dl_md, dl_json = _download_updates(md_path, js_path)
        status = f"已打开本地结果：{md_path.name}"
        return (
            summary,
            md,
            dl_md,
            dl_json,
            status,
            gr.update(choices=list_out_choices(), value=md_path.name),
        )
    except Exception as exc:  # noqa: BLE001 — surface to UI, keep process alive
        return _error_outputs(str(exc))


def do_refresh_list() -> Any:
    import gradio as gr

    choices = list_out_choices()
    return gr.update(choices=choices, value=None), f"已刷新列表，共 {len(choices)} 个文件。"


def do_open_selected(filename: str | None) -> tuple[Any, ...]:
    """Open a file picked from out/ list."""
    import gradio as gr

    try:
        if not filename:
            return _error_outputs("请先在列表中选择一个结果文件。")
        path = OUT / Path(filename).name  # 防路径穿越
        if not path.is_file() or path.parent.resolve() != OUT.resolve():
            return _error_outputs(f"文件不存在或不在 out/ 目录：{filename}")

        if path.suffix == ".md":
            md_path = path
            # 688696_2023_workpaper.md → companion json
            js_path = path.with_suffix(".json")
            stem = path.stem  # e.g. 688696_2023_workpaper
            parts = stem.rsplit("_", 2)
            code_s, year_i = None, None
            if len(parts) >= 3 and parts[-1] == "workpaper":
                code_s, year_s = parts[0], parts[1]
                try:
                    year_i = int(year_s)
                except ValueError:
                    year_i = None
            md = md_path.read_text(encoding="utf-8")
            if code_s and year_i is not None:
                summary = _summary_from_files(code_s, year_i, md_path, js_path)
            else:
                summary = {
                    "结果说明文件": str(md_path),
                    "已找到": True,
                }
                if js_path.is_file():
                    summary["结果数据文件"] = str(js_path)
            dl_md, dl_json = _download_updates(
                md_path, js_path if js_path.is_file() else None
            )
            status = f"已打开：{md_path.name}"
            return (
                summary,
                md,
                dl_md,
                dl_json,
                status,
                gr.update(choices=list_out_choices(), value=md_path.name),
            )

        # .json：尽量读摘要，Markdown 区提示去打开配套 .md
        if path.suffix == ".json":
            md_path = path.with_suffix(".md")
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                return _error_outputs(f"JSON 无法解析：{exc}")
            code_s = str(data.get("code") or "")
            year_i = data.get("year")
            summary: dict[str, Any] = {
                "结果数据文件": str(path),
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
                    "结论已核对": conclusion_verified_from_checker_dict(checker),
                    "待人工核验": [item_name(i) for i in pending],
                    **_indicator_how_to_read(rest, data.get("totals")),
                    "综合判断": data.get("synthesis"),
                    "盈利质量审查": data.get("quality_review"),
                }
            )
            if md_path.is_file():
                md = md_path.read_text(encoding="utf-8")
                summary["结果说明文件"] = str(md_path)
                dl_md, dl_json = _download_updates(md_path, path)
                status = f"已打开：{path.name}（并载入配套 Markdown）"
            else:
                md = (
                    f"（仅打开了 JSON：`{path.name}`。"
                    f"同名的结果说明 `.md` 不存在，无法展示全文。）"
                )
                dl_md, dl_json = _download_updates(None, path)
                status = f"已打开：{path.name}（无配套 Markdown）"
            return (
                summary,
                md,
                dl_md,
                dl_json,
                status,
                gr.update(choices=list_out_choices(), value=path.name),
            )

        return _error_outputs(f"不支持的文件类型：{path.suffix}")
    except Exception as exc:  # noqa: BLE001
        return _error_outputs(str(exc))


def do_delete_selected(
    filename: str | None, confirm: bool
) -> tuple[Any, ...]:
    """Delete selected local result; optionally companion pair."""
    import gradio as gr

    try:
        if not filename:
            return (
                gr.update(choices=list_out_choices()),
                "请先选择要删除的文件。",
            )
        if not confirm:
            return (
                gr.update(),
                "未勾选「确认删除」。请勾选后再点删除。",
            )
        path = OUT / Path(filename).name
        if not path.is_file() or path.parent.resolve() != OUT.resolve():
            return (
                gr.update(choices=list_out_choices()),
                f"文件不存在或不在 out/：{filename}",
            )
        removed: list[str] = []
        path.unlink()
        removed.append(path.name)
        companion = path.with_suffix(".json" if path.suffix == ".md" else ".md")
        if companion.is_file() and companion.parent.resolve() == OUT.resolve():
            companion.unlink()
            removed.append(companion.name)
        choices = list_out_choices()
        return (
            gr.update(choices=choices, value=None),
            f"已删除：{', '.join(removed)}",
        )
    except Exception as exc:  # noqa: BLE001
        return (
            gr.update(choices=list_out_choices()),
            f"删除失败：{exc}",
        )


def _busy_ui() -> tuple[Any, ...]:
    """Disable run while analysis runs; keep show usable; enable cancel."""
    import gradio as gr

    return (
        "正在分析…请稍候。完成后可查看结果。"
        "若要中断排队或当前任务，请点「取消分析」。"
        "「查看已有结果」与文件管理不走同一长任务队列，仍可立刻使用。",
        gr.update(interactive=False),  # btn_run
        gr.update(interactive=True),  # btn_show：分析中仍可查看已有结果
        gr.update(interactive=True),  # btn_cancel
    )


def _idle_ui(status_msg: str | None = None) -> tuple[Any, ...]:
    import gradio as gr

    return (
        status_msg or "空闲。可开始分析，或查看 / 管理本地已有结果。",
        gr.update(interactive=True),
        gr.update(interactive=True),
        gr.update(interactive=False),
    )


def build_app():
    import gradio as gr

    with gr.Blocks(title="profit-restate 本地演示") as demo:
        gr.Markdown(
            """
# profit-restate 本地演示

本页仅供**本地演示**与结果复核，**不是信用评级**，也不输出违约概率或授信结论。

运行前须配置接口密钥：请在仓库根目录 `.env` 填写 `OPENAI_API_KEY`；如使用兼容接口，还需配置 `OPENAI_BASE_URL`。未配置时无法运行智能体抽取。

**说明**
- 「开始分析」可能较久（首次下载年报并抽取 PDF 时尤其如此，可能数分钟）。请耐心等待，勿重复点击。
- 结果会保存为 `out/代码_年份_workpaper.md`（及同名 `.json`）。
- 「查看已有结果」只读本地文件，**不会**排在长时间分析后面卡住；分析进行中也可查看已有结果或取消分析。
            """.strip()
        )

        status = gr.Textbox(
            label="当前状态",
            value="空闲。可开始分析，或查看 / 管理本地已有结果。",
            interactive=False,
            lines=2,
        )

        with gr.Row():
            code = gr.Textbox(label="证券代码", placeholder="例如 688696", scale=2)
            year = gr.Number(label="年份", value=2023, precision=0, scale=1)
            force_fetch = gr.Checkbox(label="强制重新下载年报", value=False, scale=1)

        with gr.Row():
            btn_run = gr.Button("开始分析", variant="primary")
            btn_cancel = gr.Button("取消分析", variant="stop", interactive=False)
            btn_show = gr.Button("查看已有结果")

        summary = gr.JSON(label="结果摘要")
        workpaper = gr.Markdown(label="完整结果说明（Markdown）")

        with gr.Row():
            dl_md = gr.DownloadButton(
                label="下载结果说明（.md）", value=_NO_FILE, interactive=False
            )
            dl_json = gr.DownloadButton(
                label="下载结果数据（.json）", value=_NO_FILE, interactive=False
            )

        gr.Markdown("### 本地已有结果（`out/` 目录）")
        file_list = gr.Dropdown(
            label="已有结果文件（文件名 + 修改时间）",
            choices=list_out_choices(),
            value=None,
            interactive=True,
        )
        with gr.Row():
            btn_refresh = gr.Button("刷新列表")
            btn_open = gr.Button("打开所选文件")
            btn_delete = gr.Button("删除所选文件", variant="stop")
        confirm_delete = gr.Checkbox(
            label="确认删除（勾选后，「删除所选文件」才会真正删除；会同时删除配套的 .md / .json）",
            value=False,
        )
        manage_note = gr.Textbox(label="管理操作提示", interactive=False)

        result_outputs = [summary, workpaper, dl_md, dl_json, status, file_list]

        # —— 排队策略 ——
        # 长任务「开始分析」走默认队列（concurrency_limit=1）。
        # 「查看 / 打开 / 刷新 / 删除」全部 queue=False，不与分析抢队，避免等待页卡死。
        # 「取消分析」cancels 分析事件，可从排队/运行态回到可操作。
        run_prep = btn_run.click(
            fn=_busy_ui,
            inputs=None,
            outputs=[status, btn_run, btn_show, btn_cancel],
            queue=False,
            show_progress="hidden",
        )
        run_job = run_prep.then(
            fn=do_run,
            inputs=[code, year, force_fetch],
            outputs=result_outputs,
            concurrency_limit=1,
            concurrency_id="pipeline_run",
            show_progress="full",
        )
        run_job.then(
            fn=lambda st: _idle_ui(st),
            inputs=[status],
            outputs=[status, btn_run, btn_show, btn_cancel],
            queue=False,
            show_progress="hidden",
        )

        btn_cancel.click(
            fn=None,
            cancels=[run_job],
            queue=False,
        ).then(
            fn=lambda: _idle_ui("已取消分析（若任务已在执行中，当前这一步可能仍会跑完）。"),
            outputs=[status, btn_run, btn_show, btn_cancel],
            queue=False,
            show_progress="hidden",
        )

        btn_show.click(
            fn=do_show,
            inputs=[code, year],
            outputs=result_outputs,
            queue=False,
            show_progress="minimal",
        )

        btn_refresh.click(
            fn=do_refresh_list,
            inputs=None,
            outputs=[file_list, manage_note],
            queue=False,
            show_progress="hidden",
        )
        btn_open.click(
            fn=do_open_selected,
            inputs=[file_list],
            outputs=result_outputs,
            queue=False,
            show_progress="minimal",
        )
        btn_delete.click(
            fn=do_delete_selected,
            inputs=[file_list, confirm_delete],
            outputs=[file_list, manage_note],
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
