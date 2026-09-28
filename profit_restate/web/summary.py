"""Short result card shown above the full workpaper Markdown."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from profit_restate.checker import (
    blocked_from_checker_dict,
    conclusion_verified_from_checker_dict,
    item_detail,
    item_name,
    pending_from_checker_dict,
)
from profit_restate.judgment import grant_contrast_material
from profit_restate.paths import wan_round, yuan_to_wan

_PENDING_KIND_PREFIXES = ("年报口径：", "抽取未完成：")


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


def conclusion_for_summary(checker: dict[str, Any], *, live: bool) -> Any:
    """Live pipeline JSON always has 结论已核对; old files must not be guessed as True."""
    if live or "结论已核对" in checker:
        return conclusion_verified_from_checker_dict(checker)
    return "未知（旧结果）"


def indicator_how_to_read(rest: dict[str, Any]) -> dict[str, Any]:
    return {
        "还原利润": _fmt_wan(rest.get("P_star")),
        "D_S": _fmt_pct(rest.get("D_S")),
        "D_S_R": _fmt_pct(rest.get("D_S_R")),
        "kappa": _fmt_pct(rest.get("kappa")),
        "rho_star": _fmt_pct(rest.get("rho_star")),
        "计入损益补助占利润": _fmt_pct(rest.get("D_pl")),
        "对照利润": _fmt_wan(rest.get("P_star_pl")),
    }


def pending_summary_label(item: Any) -> str:
    """Short pending line for the web card: kind prefix + name when detail has it."""
    name = item_name(item).strip()
    detail = item_detail(item).strip()
    for prefix in _PENDING_KIND_PREFIXES:
        if detail.startswith(prefix):
            kind = prefix.rstrip("：")
            if name:
                return f"{kind}：{name}"
            # No name — keep a short slice of the detail after the prefix.
            rest = detail[len(prefix) :].strip()
            if not rest:
                return kind
            short = rest if len(rest) <= 40 else rest[:40].rstrip() + "…"
            return f"{kind}：{short}"
    return name or detail or ""


def pending_labels_for_summary(pending: list) -> list[str]:
    return [label for i in pending if (label := pending_summary_label(i))]


def summary_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    checker = payload["checker"]
    rest = payload.get("restate") or {}
    return {
        "证券代码": payload["code"],
        "年份": payload["year"],
        "名称": payload.get("name"),
        "核对是否阻断": blocked_from_checker_dict(checker),
        "结论已核对": conclusion_for_summary(checker, live=True),
        "待人工核验": pending_labels_for_summary(pending_from_checker_dict(checker)),
        **indicator_how_to_read(rest),
        "显示敏感性对照": grant_contrast_material(rest, payload.get("footnote")),
        "结果说明文件": payload.get("workpaper_md"),
        "结果数据文件": payload.get("workpaper_json"),
    }


def summary_from_files(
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
                    "结论已核对": conclusion_for_summary(checker, live=False),
                    "待人工核验": pending_labels_for_summary(pending),
                    **indicator_how_to_read(rest),
                    "显示敏感性对照": grant_contrast_material(rest, data.get("footnote")),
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
        f"- 待人工核验：{pending_s}",
    ]
    if summary.get("还原利润"):
        lines.append(f"- 还原利润：{summary['还原利润']}")
    if summary.get("显示敏感性对照") and summary.get("计入损益补助占利润"):
        line = f"- 敏感性对照：计入损益补助占利润 {summary['计入损益补助占利润']}"
        if summary.get("对照利润"):
            line += f"；全额扣除后对照利润 {summary['对照利润']}（不改变还原）"
        lines.append(line)
    if summary.get("说明"):
        lines.append(f"- {summary['说明']}")
    return "\n".join(lines)
