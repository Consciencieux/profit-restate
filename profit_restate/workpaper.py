"""One-page workpaper export (md + json)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from profit_restate.checker import (
    blocked_from_checker_dict,
    item_detail,
    item_name,
    pending_from_checker_dict,
)
from profit_restate.paths import OUT, wan_round, yuan_to_wan


def _issuer_heading(name: object, code: object, year: object) -> str:
    """公司名与代码并排；无真实公司名（空或与代码相同）时只写代码，避免 300328（300328）。"""
    code_s = str(code).strip()
    name_s = str(name or "").strip()
    if not name_s or name_s == code_s:
        return f"{code_s} {year}"
    return f"{name_s}（{code_s}）{year}"


def export_workpaper(payload: dict[str, Any]) -> tuple[Path, Path]:
    code = payload["code"]
    year = payload["year"]
    stem = f"{code}_{year}_workpaper"
    md_path = OUT / f"{stem}.md"
    json_path = OUT / f"{stem}.json"

    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(_to_markdown(payload), encoding="utf-8")
    return md_path, json_path


def _w(x: float | None) -> str:
    if x is None:
        return "—"
    return f"{wan_round(yuan_to_wan(x)):,.1f}"


def _pct(x: float | None) -> str:
    if x is None:
        return "—"
    return f"{x * 100:.1f}%"


def _per_hundred(ratio: float | None) -> str:
    if ratio is None:
        return "—"
    return f"{ratio * 100:.1f}"


def indicator_meanings(r: dict[str, Any], totals: dict[str, Any] | None = None) -> dict[str, str]:
    """Case-specific reading of restated numbers; no industry ranking."""
    totals = totals or {}
    p_star = r.get("P_star")
    p = r.get("P")
    if p is None:
        p = totals.get("P")
    d_s = r.get("D_S")
    d_s_r = r.get("D_S_R")
    kappa = r.get("kappa")
    rho = r.get("rho_star")
    distorted = r.get("D_S_distorted")
    if distorted is None and p is not None:
        distorted = float(p) <= 0 or (d_s is not None and float(d_s) >= 1.0)

    if p_star is None:
        p_star_text = "还原利润未能计算。"
    else:
        sign = "盈利" if float(p_star) > 0 else ("盈亏平衡" if abs(float(p_star)) < 1 else "亏损")
        p_star_text = f"剔除非经常性政府补助及本期资本化影响后为{sign} {_w(p_star)} 万元。"
        if p is not None and abs(float(p_star) - float(p)) >= 0.5:
            if float(p) > 0 and float(p_star) <= 0:
                p_star_text += "账面利润总额为盈利，剔除后转为亏损，账面盈利依赖本期非经常补助或资本化。"
            elif float(p_star) < float(p):
                p_star_text += f"较调整前利润总额 {_w(p)} 万元下降。"
            elif float(p_star) > float(p):
                p_star_text += f"较调整前利润总额 {_w(p)} 万元上升。"

    if d_s is None:
        d_s_text = "未能计算。"
    elif distorted:
        d_s_text = (
            f"按利润总额计算为 {_pct(d_s)}，但本期利润总额为负或补助已不小于利润，"
            "该比例不能用于判断对补助的依赖程度。"
        )
    else:
        d_s_text = f"非经常性政府补助相当于利润总额的 {_pct(d_s)}。"

    if d_s_r is None:
        d_s_r_text = "未能计算。"
    else:
        d_s_r_text = (
            f"非经常性政府补助相当于营业收入的 {_pct(d_s_r)}，"
            f"即每百元营业收入对应补助约 {_per_hundred(d_s_r)} 元。"
        )

    if kappa is None:
        kappa_text = "未能计算。"
    elif abs(float(kappa)) < 5e-4:
        kappa_text = "本期研发投入全部计入费用，无资本化。"
    else:
        kappa_text = (
            f"本期研发投入中 {_pct(kappa)} 予以资本化，未于当期全部计入费用。"
        )

    if rho is None:
        rho_text = "未能计算。"
    else:
        rho_text = (
            f"研发投入相当于营业收入的 {_pct(rho)}，"
            f"即每百元营业收入对应研发投入约 {_per_hundred(rho)} 元。"
        )

    return {
        "P_star": p_star_text,
        "D_S": d_s_text,
        "D_S_R": d_s_r_text,
        "kappa": kappa_text,
        "rho_star": rho_text,
    }


def _to_markdown(p: dict[str, Any]) -> str:
    t = p.get("totals") or {}
    f = p.get("footnote") or {}
    r = p.get("restate")  # may be None when inputs incomplete / blocked
    c = p.get("checker") or {}
    cites = p.get("citations") or []
    pending = pending_from_checker_dict(c)
    blocked = blocked_from_checker_dict(c)

    layer = "尚未完成"
    layer_note = "（行业分位 / 四象限未纳入主路径）"
    if blocked or r is None:
        layer = "无法还原（输入不全）"
        layer_note = ""

    lines = [
        f"# 科创企业盈利质量审查底稿 · {_issuer_heading(p.get('name'), p['code'], p['year'])}",
        "",
        f"- 数据来源（合计）：`{t.get('source')}`",
        f"- 分层口径：`{layer}`{layer_note}",
        "",
        "## 调整前（直读，不经模型）",
        "",
        "| 字段 | 万元 |",
        "| --- | ---: |",
        f"| 利润总额 $P$ | {_w(t.get('P'))} |",
        f"| 营业收入 $R$ | {_w(t.get('R'))} |",
        f"| 费用化研发 $E$ | {_w(t.get('E'))} |",
        "",
        "## 调整项（附注层）",
        "",
        "| 字段 | 万元 | 页码/说明 |",
        "| --- | ---: | --- |",
        f"| 非经常补助 $S_{{\\mathrm{{nr}}}}$ | {_w(f.get('S_nr_yuan'))} | {f.get('S_nr_page', '—')} |",
        f"| 本期资本化 $C$ | {_w(f.get('C_yuan'))} | {f.get('C_page', '—')} |",
        f"| 摊销 $A$（抽出） | {_w(f.get('A_yuan'))} | {f.get('A_page', '—')} |",
    ]

    if isinstance(r, dict) and "A_applied" in r:
        a_applied = r.get("A_applied")
        a_accepted = bool(r.get("A_accepted", True))
    else:
        a_extracted = f.get("A_yuan")
        a_applied = a_extracted if a_extracted is not None else 0
        a_accepted = True
    a_note = "已采信" if a_accepted else "未采信，不加回"
    lines.append(f"| 摊销计入还原 | {_w(a_applied)} | {a_note} |")
    deferred_amt = f.get("asset_related_other_income_yuan")
    deferred_page = f.get("asset_related_other_income_page")
    deferred_note = ""
    if deferred_amt is not None:
        deferred_note = "与资产相关计入其他收益"
        if deferred_page is not None:
            deferred_note = f"{deferred_page}；{deferred_note}"
    else:
        deferred_amt = f.get("deferred_transfer_yuan")
        deferred_page = f.get("deferred_page", "—")
        deferred_note = str(deferred_page)
    lines += [
        f"| 计入损益补助合计（另列） | {_w(f.get('pl_grant_total_yuan'))} | {f.get('pl_grant_page', '—')} |",
        f"| 递延转入（另列） | {_w(deferred_amt)} | {deferred_note} |",
        "",
    ]
    if not a_accepted and f.get("A_yuan") is not None:
        lines += [
            (
                f"> 抽出摊销 {_w(f.get('A_yuan'))} 万元未采信，不加入还原；"
                "「抽出」列保留原值便于回查，还原按不加回摊销计算。"
            ),
            "",
        ]
    lines += [
        "## 调整后",
        "",
    ]

    if isinstance(r, dict) and r.get("P_star") is not None:
        meaning = indicator_meanings(r, t)
        lines += [
            "| 指标 | 值 | 含义 |",
            "| --- | ---: | --- |",
            f"| 还原利润 $P^{{\\ast}}$ | {_w(r.get('P_star'))} 万元 | {meaning['P_star']} |",
            f"| $D_S$ | {_pct(r.get('D_S'))} | {meaning['D_S']} |",
            f"| $D_S^{{R}}$ | {_pct(r.get('D_S_R'))} | {meaning['D_S_R']} |",
            f"| $\\kappa$ | {_pct(r.get('kappa'))} | {meaning['kappa']} |",
            f"| $\\rho^{{\\ast}}$ | {_pct(r.get('rho_star'))} | {meaning['rho_star']} |",
            "",
        ]
    else:
        lines += [
            "**无法还原（输入不全）** — 核对器已拦截或缺 $S_{\\mathrm{nr}}$ / $C$ 等必要字段；见「待人工」。",
            "",
        ]

    lines += ["## 项目级补助", ""]
    projects = f.get("grant_projects") or []
    if not projects:
        lines.append("附注未单列项目级清单（或未抽出）→ **待人工**。")
    else:
        lines.append("| 项目 | 金额（万元） | 页码 |")
        lines.append("| --- | ---: | --- |")
        for g in projects:
            lines.append(
                f"| {g.get('name','')} | {_w(g.get('amount_yuan'))} | {g.get('page','—')} |"
            )

    lines += [
        "",
        "## 政策 / 问询",
        "",
        f"- 资本化政策：{f.get('policy_text') or '（未抽出）'}",
        f"- 问询函：{f.get('inquiry_text') or '无'}",
        "",
        "## 引用链",
        "",
    ]
    if not cites:
        lines.append("（无）")
    else:
        for cite in cites:
            lines.append(f"- {cite}")

    lines += ["", "## 待人工", ""]
    if not pending:
        lines.append("（无）")
    else:
        for item in pending:
            lines.append(f"- **{item_name(item)}**：{item_detail(item)}")

    lines += ["", "## 简要参考意见", ""]
    opinion = p.get("reference_opinion")
    _withheld = "核对未通过或数据未齐，暂不形成意见。"
    if isinstance(opinion, dict):
        status = opinion.get("status") or "withheld"
        body = (opinion.get("text") or "").strip()
        if status == "ready" and body:
            lines.append(body)
        else:
            lines.append(body or _withheld)
    elif isinstance(opinion, str) and opinion.strip():
        lines.append(opinion.strip())
    else:
        lines.append(_withheld)

    lines.append("")
    return "\n".join(lines)
