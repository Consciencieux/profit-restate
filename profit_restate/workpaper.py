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


def _band(value: float, edges: list[tuple[float, str]]) -> str:
    for upper, label in edges:
        if value < upper:
            return label
    return edges[-1][1]


# 本工具自定参考区间，用于单户高低判断；不是行业分位。
_DS_BANDS = [(0.10, "较低"), (0.30, "中等"), (1.0, "较高")]
_DSR_BANDS = [(0.01, "很低"), (0.05, "不高"), (0.15, "中等"), (1.0, "较高")]
_KAPPA_BANDS = [(0.10, "较低"), (0.30, "中等"), (1.0, "较高")]
_RHO_BANDS = [(0.05, "较低"), (0.15, "中等"), (0.30, "较高"), (10.0, "很高")]


def indicator_meanings(r: dict[str, Any], totals: dict[str, Any] | None = None) -> dict[str, str]:
    """Short band labels for the workpaper table. Not an industry ranking."""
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
        p_star_text = "未能计算。"
    else:
        ps = float(p_star)
        if p is not None and float(p) > 0 and ps <= 0:
            p_star_text = "账面为盈利、剔除后转为亏损，账面盈利依赖本期补助或资本化"
        elif ps > 0:
            p_star_text = "剔除后仍为盈利"
        elif abs(ps) < 1:
            p_star_text = "剔除后接近盈亏平衡"
        else:
            p_star_text = "剔除后仍为亏损，当期自身经营未实现盈利"

    if d_s is None:
        d_s_text = "未能计算。"
    elif distorted:
        d_s_text = "利润总额为负或补助已不小于利润，不能判断对补助依赖高低"
    else:
        level = _band(float(d_s), _DS_BANDS)
        d_s_text = f"{level}。利润对非经常补助的依赖程度属{level}"

    if d_s_r is None:
        d_s_r_text = "未能计算。"
    else:
        level = _band(float(d_s_r), _DSR_BANDS)
        if level in {"很低", "不高"}:
            d_s_r_text = f"{level}。非经常补助不是收入的主要来源"
        elif level == "中等":
            d_s_r_text = f"{level}。补助对收入规模有一定影响"
        else:
            d_s_r_text = f"{level}。补助相对收入规模偏高"

    if kappa is None:
        kappa_text = "未能计算。"
    elif abs(float(kappa)) < 5e-4:
        kappa_text = "无资本化，本期利润未被研发资本化抬高"
    else:
        level = _band(float(kappa), _KAPPA_BANDS)
        if level == "较高":
            kappa_text = f"{level}。资本化把较多研发费用后移"
        else:
            kappa_text = f"{level}。部分研发未计入当期费用"

    if rho is None:
        rho_text = "未能计算。"
    else:
        level = _band(float(rho), _RHO_BANDS)
        if level == "很高":
            if p_star is not None and float(p_star) < 0:
                rho_text = f"{level}。高强度研发与当期亏损同时存在"
            else:
                rho_text = f"{level}。研发投入占收入比重很大"
        else:
            rho_text = f"{level}"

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
            "> 表中高低采用本工具参考区间，不是同业比较。",
            "",
        ]
        synthesis = (p.get("synthesis") or "").strip()
        if synthesis:
            lines += ["## 综合判断", "", synthesis, ""]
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
