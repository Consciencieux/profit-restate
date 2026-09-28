"""One-page workpaper export (md + json)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from profit_restate.checker import (
    item_detail,
    item_name,
    pending_from_checker_dict,
)
from profit_restate.paths import OUT, wan_round, yuan_to_wan
from profit_restate.restate import d_pl_band


def _issuer_heading(name: object, code: object, year: object) -> str:
    """公司名与代码并排；无真实公司名（空或与代码相同）时只写代码，避免 300328（300328）。"""
    code_s = str(code).strip()
    name_s = str(name or "").strip()
    if not name_s or name_s == code_s:
        return f"{code_s} {year}年报"
    return f"{name_s}（{code_s}）{year}年报"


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


# 本工具自定参考区间，用于单户高低判断。
_DS_BANDS = [(0.10, "较低"), (0.30, "中等"), (1.0, "较高")]
_DSR_BANDS = [(0.01, "很低"), (0.05, "不高"), (0.15, "中等"), (1.0, "较高")]
_KAPPA_BANDS = [(0.10, "较低"), (0.30, "中等"), (1.0, "较高")]
_RHO_BANDS = [(0.05, "较低"), (0.15, "中等"), (0.30, "较高"), (10.0, "很高")]


def indicator_meanings(r: dict[str, Any], totals: dict[str, Any] | None = None) -> dict[str, str]:
    """Short band labels for the workpaper table."""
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
            p_star_text = "剔除后仍为亏损"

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

    d_pl = r.get("D_pl")
    if d_pl is None:
        d_pl_text = "未抽出计入损益补助合计，无法对照。"
    else:
        level = d_pl_band(float(d_pl))
        if float(d_pl) >= 0.50:
            d_pl_text = f"{level}。当期利润对计入损益补助较为敏感"
        elif level == "偏高":
            d_pl_text = f"{level}。计入损益补助占利润偏高"
        else:
            d_pl_text = f"{level}。计入损益补助占利润不高"

    d_def = r.get("D_def")
    if d_def is None:
        d_def_text = "未抽出当年递延转入，无法对照。"
    else:
        d_def_text = "已计入当期损益，不在核心还原扣除项"

    p_star_pl = r.get("P_star_pl")
    if p_star_pl is None:
        p_pl_text = "未抽出计入损益补助合计，无法对照。"
    else:
        pspl = float(p_star_pl)
        if pspl > 0:
            p_pl_text = "对照后仍为盈利；压力测试口径，不改变核心还原"
        elif abs(pspl) < 1:
            p_pl_text = "对照后接近盈亏平衡；压力测试口径，不改变核心还原"
        else:
            p_pl_text = "对照后转为亏损；压力测试口径，不改变核心还原"

    return {
        "P_star": p_star_text,
        "D_S": d_s_text,
        "D_S_R": d_s_r_text,
        "kappa": kappa_text,
        "rho_star": rho_text,
        "D_pl": d_pl_text,
        "D_def": d_def_text,
        "P_star_pl": p_pl_text,
    }


_SOURCE_ZH = {
    "eastmoney_tabular": "利润与收入取自东方财富利润表，费用化研发取自年报",
    "statement_parse": "利润、收入与费用化研发均取自年报",
    "mixed": "利润或收入取自东方财富利润表，其余取自年报",
}


def _source_label(source: Any) -> str:
    key = str(source or "").strip()
    return _SOURCE_ZH.get(key, "合计来源未标明")


def _page_str(page: Any) -> str:
    """展示层页码统一为「第 X 页」；内部字段仍是纯数字。"""
    if page is None or page == "" or page == "—":
        return "—"
    return f"第 {page} 页"


_P_DOT = re.compile(r"(?<![A-Za-z0-9])[pP]\.?\s*(\d+)")
_PAGE_CN = re.compile(r"第\s*(\d+)\s*页")


def _norm_pages(text: Any) -> str:
    """把引用里的 p.11 / p11 / 第11页 统一成「第 11 页」。"""
    s = _P_DOT.sub(r"第 \1 页", str(text or ""))
    return _PAGE_CN.sub(r"第 \1 页", s)


def _page_note(page: Any) -> str:
    if page is None or page == "" or page == "—":
        return ""
    return f"摘自年报第 {page} 页。"


def _inquiry_empty(text: Any) -> bool:
    s = str(text or "").strip()
    return s in {"", "无", "（未抽出）", "未抽出"}


_PAGE_NUM = re.compile(r"第\s*(\d+)\s*页")


def _evidence_lines(f: dict[str, Any], cites: list[Any]) -> list[str]:
    """事实出处以附注字段带金额回查；citations 只补尚未覆盖的页。"""
    lines: list[str] = []
    covered: set[str] = set()

    def add(page: Any, body: str) -> None:
        page_s = _page_str(page)
        if page_s != "—":
            covered.add(page_s)
            lines.append(f"{page_s} {body}")
        else:
            lines.append(body)

    s_nr, s_nr_page = f.get("S_nr_yuan"), f.get("S_nr_page")
    if s_nr is not None:
        add(s_nr_page, f"非经常性损益：计入当期损益的政府补助（非经常口径）{_w(s_nr)} 万元")
    c, c_page = f.get("C_yuan"), f.get("C_page")
    if c is not None:
        add(c_page, f"研发投入情况表：本期资本化研发 {_w(c)} 万元")
    a, a_page = f.get("A_yuan"), f.get("A_page")
    if a is not None:
        add(a_page, f"研发支出／开发支出：摊销抽出 {_w(a)} 万元")
    pl, pl_page = f.get("pl_grant_total_yuan"), f.get("pl_grant_page")
    projects = [g for g in (f.get("grant_projects") or []) if isinstance(g, dict)]
    asset = next((g for g in projects if "资产相关" in str(g.get("name") or "")), None)
    benefit = next((g for g in projects if "收益相关" in str(g.get("name") or "")), None)
    if pl is not None:
        extra = ""
        if asset is not None and benefit is not None:
            extra = (
                f"：与资产相关 {_w(asset.get('amount_yuan'))} 万元、"
                f"与收益相关 {_w(benefit.get('amount_yuan'))} 万元、"
            )
            extra += f"合计 {_w(pl)} 万元"
            add(pl_page or asset.get("page") or benefit.get("page"), f"计入当期损益的政府补助{extra}")
        else:
            add(pl_page, f"计入当期损益的政府补助合计 {_w(pl)} 万元")
    deferred_amt = f.get("asset_related_other_income_yuan")
    deferred_page = f.get("asset_related_other_income_page")
    if deferred_amt is not None:
        add(deferred_page, f"与资产相关计入其他收益（递延转入）{_w(deferred_amt)} 万元")
    elif f.get("deferred_transfer_yuan") is not None:
        add(f.get("deferred_page"), f"负债项目本期转入其他收益 {_w(f.get('deferred_transfer_yuan'))} 万元")
    if f.get("deferred_balance_yuan") is not None:
        add(
            f.get("deferred_balance_page"),
            f"递延收益—政府补助期末余额 {_w(f.get('deferred_balance_yuan'))} 万元",
        )
    if f.get("unearned_grant_yuan") is not None:
        add(
            f.get("unearned_grant_page"),
            f"尚未满足政府补助条件的款项 {_w(f.get('unearned_grant_yuan'))} 万元",
        )
    if f.get("vat_refund_yuan") is not None:
        add(f.get("vat_refund_page"), f"增值税返还（附注单列）{_w(f.get('vat_refund_yuan'))} 万元")
    policy = str(f.get("policy_text") or "").strip()
    if policy:
        add(f.get("policy_page"), "研发支出资本化会计政策")

    for cite in cites:
        text = _norm_pages(cite).strip()
        if not text:
            continue
        m = _PAGE_NUM.search(text)
        page_s = f"第 {m.group(1)} 页" if m else ""
        if page_s and page_s in covered:
            continue
        if any(text == line or text in line or line in text for line in lines):
            continue
        lines.append(text)
        if page_s:
            covered.add(page_s)
    return lines


def _to_markdown(p: dict[str, Any]) -> str:
    t = p.get("totals") or {}
    f = p.get("footnote") or {}
    r = p.get("restate")  # may be None when inputs incomplete / blocked
    c = p.get("checker") or {}
    cites = p.get("citations") or []
    pending = pending_from_checker_dict(c)

    lines = [
        f"# 科创企业盈利质量审查底稿 · {_issuer_heading(p.get('name'), p['code'], p['year'])}",
        "",
        f"- 数据来源（合计）：{_source_label(t.get('source'))}",
        "",
        "## 调整前",
        "",
        "| 字段 | 万元 |",
        "| --- | ---: |",
        f"| 利润总额 $P$ | {_w(t.get('P'))} |",
        f"| 营业收入 $R$ | {_w(t.get('R'))} |",
        f"| 费用化研发 $E$ | {_w(t.get('E'))} |",
        "",
        "",
        "## 调整项（附注层）",
        "",
        "| 字段 | 万元 | 页码/说明 |",
        "| --- | ---: | --- |",
        f"| 非经常补助 $S_{{\\mathrm{{nr}}}}$ | {_w(f.get('S_nr_yuan'))} | {_page_str(f.get('S_nr_page'))} |",
        f"| 本期资本化 $C$ | {_w(f.get('C_yuan'))} | {_page_str(f.get('C_page'))} |",
        f"| 摊销 $A$（抽出） | {_w(f.get('A_yuan'))} | {_page_str(f.get('A_page'))} |",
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
    # 备查递延：优先「与资产相关计入其他收益」，否则负债项目转入
    deferred_amt = f.get("asset_related_other_income_yuan")
    if deferred_amt is not None:
        dp = f.get("asset_related_other_income_page")
        deferred_note = f"{_page_str(dp)}；与资产相关计入其他收益" if dp is not None else "与资产相关计入其他收益"
        other = f.get("deferred_transfer_yuan")
        if other is not None:
            try:
                differs = abs(float(other) - float(deferred_amt)) > 1.0
            except (TypeError, ValueError):
                differs = True
            if differs:
                deferred_note += "；负债项目转入口径仅见事实出处"
    else:
        deferred_amt = f.get("deferred_transfer_yuan")
        deferred_note = _page_str(f.get("deferred_page"))
    pl_total, pl_page = f.get("pl_grant_total_yuan"), f.get("pl_grant_page")
    s_nr, s_nr_page = f.get("S_nr_yuan"), f.get("S_nr_page")
    pl_page_s = f"（{_page_str(pl_page)}）" if pl_page not in {None, "", "—"} else ""
    s_nr_page_s = f"（{_page_str(s_nr_page)}）" if s_nr_page not in {None, "", "—"} else ""
    beicha = ["", "### 备查信息", ""]
    beicha.append(
        f"- 计入损益补助合计：{_w(pl_total)} 万元{pl_page_s}；不计入还原"
        if pl_total is not None
        else "- 计入损益补助合计：—；不计入还原"
    )
    beicha.append(
        f"- 非经常补助：{_w(s_nr)} 万元{s_nr_page_s}；还原用此口径"
        if s_nr is not None
        else "- 非经常补助：—；还原用此口径"
    )
    deferred_line = f"- 递延转入：{_w(deferred_amt)} 万元"
    if deferred_note and deferred_note != "—":
        deferred_line += f"（{deferred_note}）"
    beicha.append(deferred_line)
    bal = f.get("deferred_balance_yuan")
    bal_page = f.get("deferred_balance_page")
    if bal is None:
        beicha.append("- 递延收益—政府补助期末余额：未抽出，不推断")
    else:
        bal_page_s = f"（{_page_str(bal_page)}）" if bal_page not in {None, "", "—"} else ""
        beicha.append(f"- 递延收益—政府补助期末余额：{_w(bal)} 万元{bal_page_s}")
    unearned = f.get("unearned_grant_yuan")
    if unearned is not None:
        u_page = f.get("unearned_grant_page")
        u_page_s = f"（{_page_str(u_page)}）" if u_page not in {None, "", "—"} else ""
        beicha.append(
            f"- 尚未满足政府补助条件的款项：{_w(unearned)} 万元{u_page_s}；不并入递延余额、不计入还原"
        )
    vat = f.get("vat_refund_yuan")
    if vat is not None:
        vat_page = f.get("vat_refund_page")
        vat_page_s = f"（{_page_str(vat_page)}）" if vat_page not in {None, "", "—"} else ""
        beicha.append(f"- 增值税返还（附注单列）：{_w(vat)} 万元{vat_page_s}；不计入还原")
    beicha.append("")
    lines += beicha
    if not a_accepted and f.get("A_yuan") is not None:
        lines += [
            (
                f"> 抽出摊销 {_w(f.get('A_yuan'))} 万元未采信，不加入还原；"
                "「抽出」列保留原值便于回查，还原按不加回摊销计算。"
            ),
            "",
        ]
    lines += [
        "",
        "## 项目级补助",
        "",
    ]
    projects = f.get("grant_projects") or []
    if not projects:
        lines.append("无")
    else:
        lines.append("| 项目 | 金额（万元） | 页码 |")
        lines.append("| --- | ---: | --- |")
        for g in projects:
            lines.append(
                f"| {g.get('name','')} | {_w(g.get('amount_yuan'))} | {_page_str(g.get('page'))} |"
            )
        ref_total = pl_total if pl_total is not None else s_nr
        if ref_total is not None:
            try:
                disp_sum = sum(
                    wan_round(yuan_to_wan(float(g.get("amount_yuan") or 0.0)))
                    for g in projects
                )
                diff = round(disp_sum - wan_round(yuan_to_wan(float(ref_total))), 1)
            except (TypeError, ValueError):
                diff = 0.0
            if abs(diff) >= 0.05:
                lines += [
                    "",
                    f"*注：项目行展示值之和与合计存在 {abs(diff):,.1f} 万元差异，系展示值四舍五入造成。*",
                ]

    lines += [
        "",
        "## 调整后",
        "",
    ]

    if isinstance(r, dict) and r.get("P_star") is not None:
        meaning = indicator_meanings(r, t)
        lines += [
            "| 指标 | 值 | 含义 |",
            "| --- | ---: | --- |",
            f"| 调整后利润 | {_w(r.get('P_star'))} 万元 | {meaning['P_star']} |",
            f"| 非经常补助 / 利润 | {_pct(r.get('D_S'))} | {meaning['D_S']} |",
            f"| 非经常补助 / 收入 | {_pct(r.get('D_S_R'))} | {meaning['D_S_R']} |",
            f"| 本期资本化研发 / 研发投入 | {_pct(r.get('kappa'))} | {meaning['kappa']} |",
            f"| 研发投入强度 | {_pct(r.get('rho_star'))} | {meaning['rho_star']} |",
            "",
        ]
        lines += [
            "### 补充分析：政府补助敏感性对照（不改变核心还原）",
            "",
            "| 指标 | 值 | 含义 |",
            "| --- | ---: | --- |",
            f"| 计入损益补助 / 利润 | {_pct(r.get('D_pl'))} | {meaning['D_pl']} |",
            f"| 当年递延转入 / 利润 | {_pct(r.get('D_def'))} | {meaning['D_def']} |",
            f"| 对照利润（全额扣除计入损益补助） | {_w(r.get('P_star_pl'))} 万元 | {meaning['P_star_pl']} |",
            "",
        ]
        table_syn = (p.get("synthesis") or "").strip()
        if not table_syn:
            table_syn = "已还原指标，但核心结论未生成。"
        table_syn = _norm_pages(table_syn)
        if table_syn.startswith("综合判断"):
            table_syn = table_syn.split("：", 1)[-1].lstrip()
        lines += [table_syn, ""]
    else:
        lines += [
            "**无法还原（输入不全）** — 核对器已拦截或缺必要字段；见「待人工核验」。",
            "",
        ]

    if not pending:
        lines += ["", "", "## 待人工核验：无", ""]
    else:
        lines += ["", "", "## 待人工核验", ""]
        for item in pending:
            lines.append(f"- **{item_name(item)}**：{_norm_pages(item_detail(item))}")
        lines.append("")

    lines += ["", "## 资本化依据", ""]
    policy = str(f.get("policy_text") or "").strip()
    if policy:
        note = _page_note(f.get("policy_page"))
        if note:
            lines.append(note)
        lines.append(policy)
    else:
        lines.append("无")

    lines += ["", "", "## 年报中的问询回复", ""]
    inquiry = f.get("inquiry_text")
    if _inquiry_empty(inquiry):
        lines.append("无")
    else:
        note = _page_note(f.get("inquiry_page"))
        if note:
            lines.append(note)
        lines.append(_norm_pages(inquiry))

    lines += ["", "", "## 事实出处", ""]
    evidence = _evidence_lines(f, cites)
    if not evidence:
        lines.append("无")
    else:
        for item in evidence:
            lines.append(f"- {item}")

    lines += ["", "", "## 盈利质量审查", ""]
    quality = (p.get("quality_review") or "").strip()
    if quality:
        lines.append(_norm_pages(quality))
    else:
        lines.append("无")

    lines.append("")
    return "\n".join(lines)
