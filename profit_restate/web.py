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

_GUIDE_PREFIXES = ("请", "未找到", "也可", "不支持", "文件不存在", "未勾选")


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


def _error_outputs(msg: str) -> tuple[Any, ...]:
    """summary, md, dl_md, dl_json, status, file_choices."""
    import gradio as gr

    dl_md, dl_json = _empty_downloads()
    return (
        msg,
        msg,
        dl_md,
        dl_json,
        _status_line(msg),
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
            f"（及同名 .json）。可下载或从下方列表打开。"
        )
        return (
            summary,
            md,
            dl_md,
            dl_json,
            status,
            gr.update(choices=list_out_choices(), value=stem),
        )
    except Exception as exc:  # noqa: BLE001 — surface to UI, keep process alive
        return _error_outputs(str(exc))


def do_show(code: str, year: Any) -> tuple[Any, ...]:
    """Load existing result by code/year; fast path — should not share run queue."""
    import gradio as gr

    try:
        code_s, year_i, err = _parse_inputs(code, year)
        if err:
            if err in ("请填写证券代码。", "请填写有效年份。"):
                tip = (
                    "请填写证券代码和年份后再点「查看已有结果」；"
                    "也可直接在下方「本地已有结果」中选择一套结果，再点「打开所选结果」。"
                )
                return _error_outputs(tip)
            return _error_outputs(err)
        assert code_s is not None and year_i is not None

        md_path, js_path = _result_paths(code_s, year_i)
        if not md_path.is_file():
            msg = (
                f"未找到已有结果说明：{md_path}\n"
                f"请先「开始分析」，或从下方「本地已有结果」列表中选择打开。"
            )
            return _error_outputs(msg)

        md = md_path.read_text(encoding="utf-8")
        summary = summary_markdown(_summary_from_files(code_s, year_i, md_path, js_path))
        dl_md, dl_json = _download_updates(md_path, js_path)
        status = f"已打开本地结果：{md_path.name}"
        return (
            summary,
            md,
            dl_md,
            dl_json,
            status,
            gr.update(choices=list_out_choices(), value=result_stem(code_s, year_i)),
        )
    except Exception as exc:  # noqa: BLE001 — surface to UI, keep process alive
        return _error_outputs(str(exc))


def do_refresh_list() -> Any:
    import gradio as gr

    choices = list_out_choices()
    return gr.update(choices=choices, value=None), f"已刷新列表，共 {len(choices)} 套结果。"


def do_open_selected(filename: str | None) -> tuple[Any, ...]:
    """Open a result pair picked from out/ list (one row per stem)."""
    import gradio as gr

    try:
        stem = normalize_result_stem(filename)
        if not stem:
            return _error_outputs("请先在列表中选择一套结果。")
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
                card = summary_markdown(
                    {
                        "结果说明文件": str(md_path),
                        "已找到": True,
                        **(
                            {"结果数据文件": str(js_path)}
                            if js_path.is_file()
                            else {}
                        ),
                    }
                )
            dl_md, dl_json = _download_updates(
                md_path, js_path if js_path.is_file() else None
            )
            status = f"已打开：{md_path.name}"
            return (
                card,
                md,
                dl_md,
                dl_json,
                status,
                gr.update(choices=list_out_choices(), value=stem),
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
        status = f"已打开：{js_path.name}（无配套 Markdown）"
        return (
            summary_markdown(summary),
            md,
            dl_md,
            dl_json,
            status,
            gr.update(choices=list_out_choices(), value=stem),
        )
    except Exception as exc:  # noqa: BLE001
        return _error_outputs(str(exc))


def do_delete_selected(
    filename: str | None, confirm: bool
) -> tuple[Any, ...]:
    """Delete selected local result pair; clear the view and uncheck confirm."""
    import gradio as gr

    try:
        if not filename:
            dl_md, dl_json = _empty_downloads()
            return (
                "",
                "",
                dl_md,
                dl_json,
                "请先选择要删除的结果。",
                gr.update(choices=list_out_choices()),
                "请先选择要删除的结果。",
                gr.update(),
            )
        if not confirm:
            return (
                gr.update(),
                gr.update(),
                gr.update(),
                gr.update(),
                gr.update(),
                gr.update(),
                "未勾选「确认删除」。请勾选后再点删除。",
                gr.update(),
            )
        stem = normalize_result_stem(filename)
        if not stem:
            dl_md, dl_json = _empty_downloads()
            return (
                "",
                "",
                dl_md,
                dl_json,
                "请先选择要删除的结果。",
                gr.update(choices=list_out_choices()),
                "请先选择要删除的结果。",
                gr.update(value=False),
            )
        md_path, js_path = paths_for_stem(stem)
        if md_path.parent.resolve() != OUT.resolve():
            dl_md, dl_json = _empty_downloads()
            return (
                "",
                "",
                dl_md,
                dl_json,
                f"文件不存在或不在 out/：{filename}",
                gr.update(choices=list_out_choices()),
                f"文件不存在或不在 out/：{filename}",
                gr.update(value=False),
            )
        removed = delete_result_pair(stem)
        if not removed:
            dl_md, dl_json = _empty_downloads()
            note = f"文件不存在或不在 out/：{filename}"
            return (
                "",
                "",
                dl_md,
                dl_json,
                note,
                gr.update(choices=list_out_choices(), value=None),
                note,
                gr.update(value=False),
            )
        dl_md, dl_json = _empty_downloads()
        note = f"已删除：{', '.join(removed)}"
        return (
            "",
            "",
            dl_md,
            dl_json,
            note,
            gr.update(choices=list_out_choices(), value=None),
            note,
            gr.update(value=False),
        )
    except Exception as exc:  # noqa: BLE001
        import gradio as gr

        return (
            gr.update(),
            gr.update(),
            gr.update(),
            gr.update(),
            f"删除失败：{exc}",
            gr.update(choices=list_out_choices()),
            f"删除失败：{exc}",
            gr.update(),
        )


def _busy_ui() -> tuple[Any, ...]:
    """Disable run/show/open while analysis runs so they cannot overwrite the view."""
    import gradio as gr

    return (
        "正在分析…请稍候。完成后可查看结果。"
        "点「取消分析」可取消仍在排队的任务；已经开始的下载或抽取可能仍会跑完。"
        "分析完成前不能打开或删除其他结果。",
        gr.update(interactive=False),  # btn_run
        gr.update(interactive=False),  # btn_show
        gr.update(interactive=False),  # btn_open
        gr.update(interactive=False),  # btn_delete
        gr.update(interactive=True),  # btn_cancel
    )


def _idle_ui(status_msg: str | None = None) -> tuple[Any, ...]:
    import gradio as gr

    return (
        status_msg or "空闲。可开始分析，或查看 / 管理本地已有结果。",
        gr.update(interactive=True),
        gr.update(interactive=True),
        gr.update(interactive=True),
        gr.update(interactive=True),
        gr.update(interactive=False),
    )


def build_app():
    import gradio as gr

    with gr.Blocks(title="科创企业盈利质量审查") as demo:
        gr.Markdown(
            """
# 科创企业盈利质量审查 · 本地演示

本页仅供**本地演示**与结果复核，**不是信用评级**，也不输出违约概率或授信结论。

运行前须配置接口密钥：请在仓库根目录 `.env` 填写 `OPENAI_API_KEY`；如使用兼容接口，还需配置 `OPENAI_BASE_URL`。未配置时无法运行智能体抽取。

**说明**
- 「开始分析」可能较久（首次下载年报并抽取 PDF 时尤其如此，可能数分钟）。请耐心等待，勿重复点击。
- 结果会保存为 `out/代码_年份_workpaper.md`（及同名 `.json`）。下方列表按公司+年份各占一行。
- 「查看已有结果」只读本地文件，不跟长时间分析挤队。分析进行中不能打开或删除结果。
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

        summary = gr.Markdown(label="结果摘要")
        workpaper = gr.Markdown(label="完整结果说明")

        with gr.Row():
            dl_md = gr.DownloadButton(
                label="下载结果说明（.md）", value=_NO_FILE, interactive=False
            )
            dl_json = gr.DownloadButton(
                label="下载结果数据（.json）", value=_NO_FILE, interactive=False
            )

        gr.Markdown("### 本地已有结果（`out/` 目录，一套结果一行）")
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
        confirm_delete = gr.Checkbox(
            label="确认删除（勾选后才会真正删除该套结果的 .md 与 .json）",
            value=False,
        )
        manage_note = gr.Textbox(label="管理操作提示", interactive=False)

        result_outputs = [summary, workpaper, dl_md, dl_json, status, file_list]

        run_prep = btn_run.click(
            fn=_busy_ui,
            inputs=None,
            outputs=[status, btn_run, btn_show, btn_open, btn_delete, btn_cancel],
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
            outputs=[status, btn_run, btn_show, btn_open, btn_delete, btn_cancel],
            queue=False,
            show_progress="hidden",
        )

        btn_cancel.click(
            fn=None,
            cancels=[run_job],
            queue=False,
        ).then(
            fn=lambda: _idle_ui("已取消分析（若任务已在执行中，当前这一步可能仍会跑完）。"),
            outputs=[status, btn_run, btn_show, btn_open, btn_delete, btn_cancel],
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
            outputs=[
                summary,
                workpaper,
                dl_md,
                dl_json,
                status,
                file_list,
                manage_note,
                confirm_delete,
            ],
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
