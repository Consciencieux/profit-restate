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


def grant_contrast_material(restate: dict[str, Any] | None, footnote: dict[str, Any] | None = None) -> bool:
    """对照表只在计入损益口径相对利润有信息量时展开。不用「差额≥1000万」单判。"""
    r = restate or {}
    f = footnote or {}
    p = r.get("P")
    s_nr = r.get("S_nr", f.get("S_nr_yuan"))
    s_pl = r.get("S_pl", f.get("pl_grant_total_yuan"))
    d_pl = r.get("D_pl")
    try:
        if d_pl is not None and float(d_pl) >= 0.20:
            return True
    except (TypeError, ValueError):
        pass
    if s_nr is None or s_pl is None or p is None:
        return False
    try:
        diff = abs(float(s_pl) - float(s_nr))
        denom = max(abs(float(p)), 1.0)
    except (TypeError, ValueError):
        return False
    return (diff / denom) >= 0.10


def _amort_status(r: dict[str, Any] | None, f: dict[str, Any]) -> tuple[Any, bool, str]:
    if isinstance(r, dict) and "A_applied" in r:
        a_applied = r.get("A_applied")
        a_accepted = bool(r.get("A_accepted", True))
    else:
        a_extracted = f.get("A_yuan")
        a_applied = a_extracted if a_extracted is not None else 0
        a_accepted = True
    return a_applied, a_accepted, ("已采信" if a_accepted else "未采信，不加回")


def _deferred_structure(f: dict[str, Any]) -> tuple[Any, str]:
    deferred_amt = f.get("asset_related_other_income_yuan")
    if deferred_amt is not None:
        dp = f.get("asset_related_other_income_page")
        note = f"{_page_str(dp)}；与资产相关计入其他收益" if dp is not None else "与资产相关计入其他收益"
        other = f.get("deferred_transfer_yuan")
        if other is not None:
            try:
                differs = abs(float(other) - float(deferred_amt)) > 1.0
            except (TypeError, ValueError):
                differs = True
            if differs:
                note += "；负债项目转入口径仅见事实出处"
        return deferred_amt, note
    return f.get("deferred_transfer_yuan"), _page_str(f.get("deferred_page"))


def _project_rows(f: dict[str, Any]) -> tuple[list[str], str | None]:
    projects = f.get("grant_projects") or []
    pl_total, s_nr = f.get("pl_grant_total_yuan"), f.get("S_nr_yuan")
    rows: list[str] = []
    note = None
    for g in projects:
        rows.append(
            f"| {g.get('name','')} | {_w(g.get('amount_yuan'))} 万元 | {_page_str(g.get('page'))} | 补助结构 |"
        )
    ref_total = pl_total if pl_total is not None else s_nr
    if projects and ref_total is not None:
        try:
            disp_sum = sum(
                wan_round(yuan_to_wan(float(g.get("amount_yuan") or 0.0)))
                for g in projects
            )
            diff = round(disp_sum - wan_round(yuan_to_wan(float(ref_total))), 1)
        except (TypeError, ValueError):
            diff = 0.0
        if abs(diff) >= 0.05:
            note = f"*注：项目行展示值之和与合计存在 {abs(diff):,.1f} 万元差异，系展示值四舍五入造成。*"
    return rows, note


def _policy_brief(text: str, *, limit: int = 180) -> str:
    """业务摘要，不是原文截断。"""
    raw = " ".join(str(text).split())
    if not raw:
        return ""
    parts = ["研究阶段支出计入当期损益；开发阶段支出在满足规定条件后资本化。"]
    if any(k in raw for k in ("技术可行", "经济可行", "可行性研究")):
        parts.append("公司以技术可行性或经济可行性作为研究阶段与开发阶段的划分标准。")
    elif "划分" in raw and ("研究" in raw and "开发" in raw):
        parts.append("年报披露了研究阶段与开发阶段的划分标准。")
    return "".join(parts)


def _grant_judgment(r: dict[str, Any] | None, f: dict[str, Any], show_contrast: bool) -> str:
    s_nr = _w(f.get("S_nr_yuan"))
    d_s = _pct((r or {}).get("D_S")) if r else "—"
    d_sr = _pct((r or {}).get("D_S_R")) if r else "—"
    if show_contrast and r:
        pl = _w(r.get("S_pl", f.get("pl_grant_total_yuan")))
        d_pl = _pct(r.get("D_pl"))
        p_pl = _w(r.get("P_star_pl"))
        p_pl_sign = ""
        try:
            raw = r.get("P_star_pl")
            if raw is not None:
                p_pl_sign = "仍为正" if float(raw) > 0 else "转为亏损"
        except (TypeError, ValueError):
            p_pl_sign = ""
        text = (
            "本项结论：年报同时披露两套政府补助口径，不能混用。"
            f"核心还原只扣非经常性补助 {s_nr} 万元，占利润 {d_s}、占收入 {d_sr}，"
            "这一口径下补助不是扭转盈亏的主要力量。"
            f"计入当期损益的政府补助合计 {pl} 万元，占利润 {d_pl}；"
            f"在同一套资本化调整下把扣除项换成该口径，对照利润 {p_pl} 万元"
            + (f"，{p_pl_sign}。" if p_pl_sign else "。")
            + "对照只作敏感性观察，不改核心还原。"
        )
        bal = f.get("deferred_balance_yuan")
        if bal is not None:
            text += (
                f"期末递延收益—政府补助余额 {_w(bal)} 万元是存量，"
                "不计入本期还原，也不据此推断以后各期利润。"
            )
        return text
    return (
        "本项结论：核心还原只扣非经常性补助 "
        f"{s_nr} 万元，占利润 {d_s}、占收入 {d_sr}。"
        "计入损益合计与非经常口径接近或占利润不高，政府补助不是本期主要调整因素。"
    )


def _capex_judgment(r: dict[str, Any] | None, f: dict[str, Any], a_applied: Any, a_note: str) -> str:
    c = f.get("C_yuan")
    kappa = _pct((r or {}).get("kappa")) if r else "—"
    rho = _pct((r or {}).get("rho_star")) if r else "—"
    try:
        zero_c = c is None or abs(float(c)) < 0.05
    except (TypeError, ValueError):
        zero_c = True
    if zero_c:
        return (
            "本项结论：本期资本化研发为 0，摊销抽取与计入还原一致，状态为"
            f"{a_note}。不存在因研发资本化把费用确认后移到以后期间的情况。"
            f"还原后研发投入强度为 {rho}。"
        )
    return (
        f"本项结论：本期资本化研发 {_w(c)} 万元，占研发投入 {kappa}，"
        f"已按规则从利润中计回费用；摊销抽取 {_w(f.get('A_yuan'))} 万元，"
        f"计入还原 {_w(a_applied)} 万元，{a_note}。"
        f"还原后研发投入强度为 {rho}。"
    )


def _to_markdown(p: dict[str, Any]) -> str:
    t = p.get("totals") or {}
    f = p.get("footnote") or {}
    r = p.get("restate")
    c = p.get("checker") or {}
    cites = p.get("citations") or []
    pending = pending_from_checker_dict(c)
    a_applied, a_accepted, a_note = _amort_status(r if isinstance(r, dict) else None, f)
    meaning = indicator_meanings(r, t) if isinstance(r, dict) else {}
    show_contrast = isinstance(r, dict) and grant_contrast_material(r, f)

    lines = [
        f"# 科创企业盈利质量审查底稿 · {_issuer_heading(p.get('name'), p['code'], p['year'])}",
        "",
        f"- 数据来源（合计）：{_source_label(t.get('source'))}",
        "",
    ]
    if not pending:
        lines += [
            "## 核对状态",
            "",
            "程序核对通过，没有需要人工补看的抽取或对账问题。",
            "",
        ]
    else:
        lines += [
            "## 核对状态",
            "",
            "下列事项未通过程序核对，调整后数字仅供对照，不能写成已核对通过。",
            "",
        ]
        for item in pending:
            lines.append(f"- **{item_name(item)}**：{_norm_pages(item_detail(item))}")
        lines.append("")
    lines += [
        "## 基础数据",
        "",
        "| 指标 | 万元 |",
        "| --- | ---: |",
        f"| 利润总额 $P$ | {_w(t.get('P'))} |",
        f"| 营业收入 $R$ | {_w(t.get('R'))} |",
        f"| 费用化研发 $E$ | {_w(t.get('E'))} |",
        "",
        "## 政府补助审查",
        "",
        "| 项目 | 数值 | 来源 | 用途 |",
        "| --- | ---: | --- | --- |",
        f"| 非经常性补助 $S_{{\\mathrm{{nr}}}}$ | {_w(f.get('S_nr_yuan'))} 万元 | {_page_str(f.get('S_nr_page'))} | 核心还原 |",
    ]
    if isinstance(r, dict):
        lines += [
            f"| 非经常性补助 / 利润 $D_{{S}}$ | {_pct(r.get('D_S'))} | 计算值 | 核心还原 |",
            f"| 非经常性补助 / 收入 $D_{{S}}^{{R}}$ | {_pct(r.get('D_S_R'))} | 计算值 | 核心还原 |",
        ]
    proj_rows, proj_note = _project_rows(f)
    lines += proj_rows
    deferred_amt, deferred_note = _deferred_structure(f)
    pl_total, pl_page = f.get("pl_grant_total_yuan"), f.get("pl_grant_page")
    if show_contrast:
        lines += [
            f"| 计入当期损益的政府补助 | {_w(pl_total)} 万元 | {_page_str(pl_page)} | 敏感性对照 |",
            f"| 计入损益补助 / 利润 | {_pct(r.get('D_pl'))} | 计算值 | 敏感性对照 |",
            f"| 当年递延转入 / 利润 | {_pct(r.get('D_def'))} | 计算值 | 敏感性对照 |",
        ]
    elif pl_total is not None:
        lines.append(
            f"| 计入当期损益的政府补助 | {_w(pl_total)} 万元 | {_page_str(pl_page)} | 与非经常接近 |"
        )
    if proj_note:
        lines += ["", proj_note]

    lines += ["", "其他相关信息："]
    bal = f.get("deferred_balance_yuan")
    if bal is None:
        lines.append("- 递延收益—政府补助期末余额：未抽出，不推断")
    else:
        bal_page = f.get("deferred_balance_page")
        bal_page_s = f"（{_page_str(bal_page)}）" if bal_page not in {None, "", "—"} else ""
        lines.append(f"- 递延收益—政府补助期末余额：{_w(bal)} 万元{bal_page_s}")
    unearned = f.get("unearned_grant_yuan")
    if unearned is not None:
        u_page = f.get("unearned_grant_page")
        u_page_s = f"（{_page_str(u_page)}）" if u_page not in {None, "", "—"} else ""
        lines.append(
            f"- 尚未满足政府补助条件的款项：{_w(unearned)} 万元{u_page_s}；不并入递延余额、不计入还原"
        )
    vat = f.get("vat_refund_yuan")
    if vat is not None:
        vat_page = f.get("vat_refund_page")
        vat_page_s = f"（{_page_str(vat_page)}）" if vat_page not in {None, "", "—"} else ""
        lines.append(f"- 增值税返还（附注单列）：{_w(vat)} 万元{vat_page_s}；不计入还原")
    if deferred_amt is not None and not proj_rows:
        dline = f"- 递延转入：{_w(deferred_amt)} 万元"
        if deferred_note and deferred_note != "—":
            dline += f"（{deferred_note}）"
        lines.append(dline)

    lines += [
        "",
        "### 本项结论",
        "",
        _grant_judgment(r if isinstance(r, dict) else None, f, show_contrast),
    ]

    lines += [
        "",
        "## 研发资本化审查",
        "",
        "| 项目 | 抽取值 | 计入还原 | 来源 | 状态 |",
        "| --- | ---: | ---: | --- | --- |",
        f"| 本期资本化研发 $C$ | {_w(f.get('C_yuan'))} 万元 | {_w(f.get('C_yuan'))} 万元 | {_page_str(f.get('C_page'))} | 已采信 |",
    ]
    if isinstance(r, dict):
        lines.append(
            f"| 资本化研发 / 研发投入 $\\kappa$ | {_pct(r.get('kappa'))} | — | 计算值 | — |"
        )
    lines.append(
        f"| 摊销 $A$ | {_w(f.get('A_yuan'))} 万元 | {_w(a_applied)} 万元 | {_page_str(f.get('A_page'))} | {a_note} |"
    )
    if isinstance(r, dict):
        lines.append(
            f"| 研发投入强度 $\\rho^{{\\ast}}$ | {_pct(r.get('rho_star'))} | — | 计算值 | — |"
        )
    if not a_accepted and f.get("A_yuan") is not None:
        lines += [
            "",
            (
                f"> 抽出摊销 {_w(f.get('A_yuan'))} 万元未采信，不加入还原；"
                "抽取列保留原值便于回查。"
            ),
        ]

    policy = str(f.get("policy_text") or "").strip()
    if policy:
        page = f.get("policy_page")
        page_bit = f"（{_page_str(page)}）" if page not in {None, "", "—"} else ""
        lines += [
            "",
            f"资本化政策：{_policy_brief(policy).rstrip('。')}{page_bit}。原文见「关键事实与来源」。",
        ]
    lines += [
        "",
        "### 本项结论",
        "",
        _capex_judgment(r if isinstance(r, dict) else None, f, a_applied, a_note),
    ]
    lines += ["", "## 综合调整结果", ""]
    if isinstance(r, dict) and r.get("P_star") is not None:
        lines += [
            "| 项目 | 万元 |",
            "| --- | ---: |",
            f"| 利润总额 $P$ | {_w(t.get('P'))} |",
            f"| $-$ 非经常性补助 $S_{{\\mathrm{{nr}}}}$ | {_w(f.get('S_nr_yuan'))} |",
            f"| $-$ 本期资本化研发 $C$ | {_w(f.get('C_yuan'))} |",
            f"| $+$ 采信摊销 $A$ | {_w(a_applied)} |",
            f"| 调整后利润 $P^{{\\ast}}$ | {_w(r.get('P_star'))} |",
        ]
        table_syn = (p.get("synthesis") or "").strip()
        if not table_syn:
            table_syn = "已还原指标，但核心结论未生成。"
        table_syn = _norm_pages(table_syn)
        if table_syn.startswith("综合判断"):
            table_syn = table_syn.split("：", 1)[-1].lstrip()
        lines += ["", table_syn, ""]
    else:
        lines += [
            "**无法还原（输入不全）** — 核对器已拦截或缺必要字段；见核对状态。",
            "",
        ]

    inquiry = f.get("inquiry_text")
    if _inquiry_empty(inquiry):
        lines += [
            "",
            "## 年报问询",
            "",
            "本年年报正文中，未披露与政府补助或研发资本化有关的问询及回复。",
            "",
        ]
    else:
        lines += ["", "## 年报问询", ""]
        page_note = _page_note(f.get("inquiry_page"))
        if page_note:
            lines.append(
                f"年报第 {f.get('inquiry_page')} 页披露了与政府补助或研发资本化有关的问询及回复。"
            )
        else:
            lines.append("年报正文披露了与政府补助或研发资本化有关的问询及回复。")
        if page_note:
            lines.append(page_note)
        lines.append(_norm_pages(inquiry))
        lines.append("")

    lines += ["", "## 关键事实与来源", ""]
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
