"""Local Gradio web UI: run pipeline / show existing workpaper."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from profit_restate.paths import OUT
from profit_restate.pipeline import run as pipeline_run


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


def _summary_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "code": payload["code"],
        "year": payload["year"],
        "name": payload.get("name"),
        "blocked": payload["checker"]["blocked"],
        "pending_human": [i["name"] for i in payload["checker"]["pending_human"]],
        "P_star_yuan": (payload.get("restate") or {}).get("P_star"),
        "D_S": (payload.get("restate") or {}).get("D_S"),
        "D_S_R": (payload.get("restate") or {}).get("D_S_R"),
        "workpaper_md": payload.get("workpaper_md"),
        "workpaper_json": payload.get("workpaper_json"),
        "reference_opinion": payload.get("reference_opinion"),
    }


def do_run(
    code: str, year: Any, force_fetch: bool
) -> tuple[dict[str, Any], str]:
    """Run pipeline; never raise — return friendly Chinese errors for the UI."""
    try:
        code_s, year_i, err = _parse_inputs(code, year)
        if err:
            return {"error": err}, err
        assert code_s is not None and year_i is not None
        payload = pipeline_run(code_s, year_i, force_fetch=bool(force_fetch))
        summary = _summary_from_payload(payload)
        md_path = Path(payload["workpaper_md"])
        md = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
        return summary, md
    except Exception as exc:  # noqa: BLE001 — surface to UI, keep process alive
        # 分类文案（【配置】/【模型】/…）原样展示，不加二次包装
        msg = str(exc)
        return {"error": msg}, msg


def do_show(code: str, year: Any) -> tuple[dict[str, Any], str]:
    """Load existing workpaper; never raise — return friendly Chinese errors."""
    try:
        code_s, year_i, err = _parse_inputs(code, year)
        if err:
            return {"error": err}, err
        assert code_s is not None and year_i is not None

        path = OUT / f"{code_s}_{year_i}_workpaper.md"
        if not path.is_file():
            msg = f"未找到已有底稿：{path}"
            return {"error": msg, "path": str(path)}, msg

        md = path.read_text(encoding="utf-8")
        summary: dict[str, Any] = {
            "code": code_s,
            "year": year_i,
            "workpaper_md": str(path),
            "exists": True,
        }
        js_path = OUT / f"{code_s}_{year_i}_workpaper.json"
        if js_path.is_file():
            try:
                data = json.loads(js_path.read_text(encoding="utf-8"))
                checker = data.get("checker") or {}
                rest = data.get("restate") or {}
                pending = checker.get("pending_human") or []
                summary.update(
                    {
                        "blocked": checker.get("blocked"),
                        "pending_human": [
                            (i.get("name") if isinstance(i, dict) else i) for i in pending
                        ],
                        "P_star_yuan": rest.get("P_star"),
                        "D_S": rest.get("D_S"),
                        "D_S_R": rest.get("D_S_R"),
                        "reference_opinion": data.get("reference_opinion"),
                    }
                )
            except json.JSONDecodeError:
                summary["json_note"] = "配套 JSON 无法解析，仅展示 Markdown。"
        return summary, md
    except Exception as exc:  # noqa: BLE001 — surface to UI, keep process alive
        msg = str(exc)
        return {"error": msg}, msg


def build_app():
    import gradio as gr

    with gr.Blocks(title="profit-restate 本地演示") as demo:
        gr.Markdown(
            """
# profit-restate 本地演示

本页仅供**本地演示**与底稿复核，**不是信用评级**，也不输出违约概率或授信结论。<br>
运行前须配置接口密钥：请在仓库根目录 `.env` 填写 `OPENAI_API_KEY`；如使用兼容接口，还需配置 `OPENAI_BASE_URL`。未配置时无法运行智能体抽取。<br>
**提示：** 首次「运行」会下载年报并抽取 PDF，可能较久（数分钟）；请耐心等待，勿重复点击。已有缓存时会快很多。
            """.strip()
        )
        with gr.Row():
            code = gr.Textbox(label="证券代码", placeholder="例如 688696", scale=2)
            year = gr.Number(label="年份", value=2023, precision=0, scale=1)
            force_fetch = gr.Checkbox(label="强制重新下载年报", value=False, scale=1)
        with gr.Row():
            btn_run = gr.Button("运行", variant="primary")
            btn_show = gr.Button("查看已有底稿")
        summary = gr.JSON(label="结果摘要")
        workpaper = gr.Markdown(label="底稿 Markdown")

        btn_run.click(
            fn=do_run,
            inputs=[code, year, force_fetch],
            outputs=[summary, workpaper],
            concurrency_limit=1,
        )
        btn_show.click(
            fn=do_show,
            inputs=[code, year],
            outputs=[summary, workpaper],
            concurrency_limit=1,
        )
    # Gradio 6：显式 queue，长任务走队列，避免 websocket 空闲断连时进程无状态更新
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
