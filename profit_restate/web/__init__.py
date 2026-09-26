"""Local Gradio web UI package: results files, summary card, Blocks app."""

from profit_restate.web.app import build_app, main
from profit_restate.web.results import (
    delete_result_pair,
    list_hint_text,
    list_out_choices,
    normalize_result_stem,
    overwrite_block_reason,
    parse_code_year_from_stem,
    parse_inputs,
    plan_or_delete,
    status_line,
)
from profit_restate.web.summary import (
    conclusion_for_summary,
    summary_from_files,
    summary_from_payload,
    summary_markdown,
)

# 测试与旧导入名
_parse_inputs = parse_inputs
_status_line = status_line
_conclusion_for_summary = conclusion_for_summary
_summary_from_files = summary_from_files
_summary_from_payload = summary_from_payload

__all__ = [
    "build_app",
    "conclusion_for_summary",
    "delete_result_pair",
    "list_hint_text",
    "list_out_choices",
    "main",
    "normalize_result_stem",
    "overwrite_block_reason",
    "parse_code_year_from_stem",
    "parse_inputs",
    "plan_or_delete",
    "status_line",
    "summary_from_files",
    "summary_from_payload",
    "summary_markdown",
]
