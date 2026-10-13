"""Markdown section builders for the one-page workpaper.

``workpaper.export`` remains the public assembler (``export_workpaper`` / ``_to_markdown``).
"""

from __future__ import annotations

import re
from typing import Any

from profit_restate.agent.synthesis import strip_leaked_payload
from profit_restate.checker import (
    item_detail,
    item_name,
    pending_from_checker_dict,
)
from profit_restate.judgment import (
    build_judgment,
    render_capex_item,
    render_grant_item,
)
from profit_restate.paths import wan_round, yuan_to_wan


def issuer_heading(name: object, code: object, year: object) -> str:
    """公司名与代码并排；无真实公司名（空或与代码相同）时只写代码，避免 300328（300328）。"""
    code_s = str(code).strip()
    name_s = str(name or "").strip()
    if not name_s or name_s == code_s:
        return f"{code_s} {year}年报"
    return f"{name_s}（{code_s}）{year}年报"


def w(x: float | None) -> str:
    if x is None:
        return "—"
    return f"{wan_round(yuan_to_wan(x)):,.1f}"


def _same_amount(a: Any, b: Any) -> bool:
    """两个金额是否指同一笔：绝对 1 元与相对 0.1% 取较大者为容差。"""
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return False
    return abs(float(a) - float(b)) <= max(1.0, 0.001 * abs(float(b)))


def pct(x: float | None) -> str:
    if x is None:
        return "—"
    return f"{x * 100:.1f}%"


_SOURCE_ZH = {
    "eastmoney_tabular": "利润总额与营业收入取自公开财务数据平台的表格化披露，费用化研发取自年报附注",
    "statement_parse": "利润总额与营业收入取自年报合并利润表，费用化研发取自年报附注",
    "mixed": "利润总额或营业收入取自年报合并利润表，其余取自公开财务数据平台",
    "audited_statement": "利润总额、营业收入与费用化研发由调用方按经审计财务报表提供，不经年报下载或模型改写",
}


def source_label(source: Any) -> str:
    key = str(source or "").strip()
    return _SOURCE_ZH.get(key, "合计来源未标明")


def page_str(page: Any) -> str:
    """展示层页码统一为「第 X 页」；内部字段仍是纯数字。"""
    if page is None or page == "" or page == "—":
        return "—"
    return f"第 {page} 页"


_P_DOT = re.compile(r"(?<![A-Za-z0-9])[pP]\.?\s*(\d+)")
_PAGE_CN = re.compile(r"第\s*(\d+)\s*页")


def norm_pages(text: Any) -> str:
    """把引用里的 p.11 / p11 / 第11页 统一成「第 11 页」。"""
    s = _P_DOT.sub(r"第 \1 页", str(text or ""))
    return _PAGE_CN.sub(r"第 \1 页", s)


def page_note(page: Any) -> str:
    if page is None or page == "" or page == "—":
        return ""
    return f"摘自年报第 {page} 页。"


def inquiry_empty(text: Any) -> bool:
    s = str(text or "").strip()
    return s in {"", "无", "（未抽出）", "未抽出"}


_PAGE_NUM = re.compile(r"第\s*(\d+)\s*页")


def evidence_lines(f: dict[str, Any], cites: list[Any]) -> list[str]:
    """事实出处以附注字段带金额回查；citations 只补尚未覆盖的页。"""
    lines: list[str] = []
    covered: set[str] = set()

    def add(page: Any, body: str) -> None:
        page_s = page_str(page)
        if page_s != "—":
            covered.add(page_s)
            lines.append(f"{page_s} {body}")
        else:
            lines.append(body)

    s_nr, s_nr_page = f.get("S_nr_yuan"), f.get("S_nr_page")
    if s_nr is not None:
        add(s_nr_page, f"非经常性损益：计入当期损益的政府补助（非经常口径）{w(s_nr)} 万元")
    c, c_page = f.get("C_yuan"), f.get("C_page")
    if c is not None:
        add(c_page, f"研发投入情况表：本期资本化研发 {w(c)} 万元")
    a, a_page = f.get("A_yuan"), f.get("A_page")
    if a is not None:
        add(a_page, f"研发支出／开发支出：摊销抽出 {w(a)} 万元")
    pl, pl_page = f.get("pl_grant_total_yuan"), f.get("pl_grant_page")
    projects = [g for g in (f.get("grant_projects") or []) if isinstance(g, dict)]
    asset = next((g for g in projects if "资产相关" in str(g.get("name") or "")), None)
    benefit = next((g for g in projects if "收益相关" in str(g.get("name") or "")), None)
    if pl is not None:
        extra = ""
        if asset is not None and benefit is not None:
            extra = (
                f"：与资产相关 {w(asset.get('amount_yuan'))} 万元、"
                f"与收益相关 {w(benefit.get('amount_yuan'))} 万元、"
            )
            extra += f"合计 {w(pl)} 万元"
            add(pl_page or asset.get("page") or benefit.get("page"), f"计入当期损益的政府补助{extra}")
        else:
            add(pl_page, f"计入当期损益的政府补助合计 {w(pl)} 万元")
    deferred_amt = f.get("asset_related_other_income_yuan")
    deferred_page = f.get("asset_related_other_income_page")
    if deferred_amt is not None:
        # 补助结构项带同一金额的工具页码时以工具为准：模型可能填该附注起始页而非金额所在页
        for g in f.get("grant_projects") or []:
            if g.get("page") and _same_amount(g.get("amount_yuan"), deferred_amt):
                deferred_page = g["page"]
                break
        add(deferred_page, f"与资产相关计入其他收益（递延转入）{w(deferred_amt)} 万元")
    elif f.get("deferred_transfer_yuan") is not None:
        add(f.get("deferred_page"), f"负债项目本期转入其他收益 {w(f.get('deferred_transfer_yuan'))} 万元")
    if f.get("deferred_balance_yuan") is not None:
        add(
            f.get("deferred_balance_page"),
            f"递延收益—政府补助期末余额 {w(f.get('deferred_balance_yuan'))} 万元",
        )
    if f.get("unearned_grant_yuan") is not None:
        add(
            f.get("unearned_grant_page"),
            f"尚未满足政府补助条件的款项 {w(f.get('unearned_grant_yuan'))} 万元",
        )
    if f.get("vat_refund_yuan") is not None:
        add(f.get("vat_refund_page"), f"增值税返还（附注单列）{w(f.get('vat_refund_yuan'))} 万元")
    policy = str(f.get("policy_text") or "").strip()
    if policy:
        add(f.get("policy_page"), "研发支出资本化会计政策")

    for cite in cites:
        text = norm_pages(cite).strip()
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


def amort_status(r: dict[str, Any] | None, f: dict[str, Any]) -> tuple[Any, bool, str]:
    if isinstance(r, dict) and "A_applied" in r:
        a_applied = r.get("A_applied")
        a_accepted = bool(r.get("A_accepted", True))
    else:
        a_extracted = f.get("A_yuan")
        a_applied = a_extracted if a_extracted is not None else 0
        a_accepted = True
    return a_applied, a_accepted, ("已采信" if a_accepted else "未采信，不加回")


def deferred_structure(f: dict[str, Any]) -> tuple[Any, str]:
    deferred_amt = f.get("asset_related_other_income_yuan")
    if deferred_amt is not None:
        dp = f.get("asset_related_other_income_page")
        note = f"{page_str(dp)}；与资产相关计入其他收益" if dp is not None else "与资产相关计入其他收益"
        other = f.get("deferred_transfer_yuan")
        if other is not None:
            try:
                differs = abs(float(other) - float(deferred_amt)) > 1.0
            except (TypeError, ValueError):
                differs = True
            if differs:
                note += "；负债项目转入口径仅见事实出处"
        return deferred_amt, note
    return f.get("deferred_transfer_yuan"), page_str(f.get("deferred_page"))


def project_rows(f: dict[str, Any]) -> tuple[list[str], str | None]:
    projects = f.get("grant_projects") or []
    pl_total, s_nr = f.get("pl_grant_total_yuan"), f.get("S_nr_yuan")
    rows: list[str] = []
    note = None
    for g in projects:
        rows.append(
            f"| {g.get('name','')} | {w(g.get('amount_yuan'))} 万元 | {page_str(g.get('page'))} | 补助结构 |"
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


def policy_brief(text: str, *, limit: int = 180) -> str:
    """业务摘要，不是原文截断。"""
    del limit
    raw = " ".join(str(text).split())
    if not raw:
        return ""
    parts = ["研究阶段支出计入当期损益；开发阶段支出在满足规定条件后资本化。"]
    if any(k in raw for k in ("技术可行", "经济可行", "可行性研究")):
        parts.append("公司以技术可行性及经济可行性研究作为研究阶段与开发阶段的划分标准。")
    elif "划分" in raw and ("研究" in raw and "开发" in raw):
        parts.append("年报披露了研究阶段与开发阶段的划分标准。")
    return "".join(parts)


def review_judgment(p: dict[str, Any]) -> Any:
    raw = p.get("judgment")
    if isinstance(raw, dict) and raw.get("grant") and raw.get("capitalization"):
        from profit_restate.judgment import (
            CapitalizationJudgment,
            GrantJudgment,
            OverallJudgment,
            ReviewJudgment,
        )

        g, c, o = raw["grant"], raw["capitalization"], raw.get("overall") or {}
        return ReviewJudgment(
            grant=GrantJudgment(**{k: g[k] for k in GrantJudgment.__dataclass_fields__ if k in g}),
            capitalization=CapitalizationJudgment(
                **{k: c[k] for k in CapitalizationJudgment.__dataclass_fields__ if k in c}
            ),
            overall=OverallJudgment(
                direction_changed=o.get("direction_changed"),
                attention_items=list(o.get("attention_items") or []),
                verification_state=str(o.get("verification_state") or "unknown"),
                metrics=dict(o.get("metrics") or {}),
            ),
        )
    checker = p.get("checker") or {}
    return build_judgment(
        restate=p.get("restate") if isinstance(p.get("restate"), dict) else None,
        footnote=p.get("footnote") or {},
        pending=pending_from_checker_dict(checker),
        blocked=bool(checker.get("是否阻断") or checker.get("blocked")),
        conclusion_verified=checker.get("结论已核对"),
    )


def grant_judgment_from(review: Any, r: dict[str, Any] | None, f: dict[str, Any]) -> str:
    del r, f
    return render_grant_item(review.grant)


def capex_judgment_from(review: Any, a_note: str) -> str:
    return render_capex_item(review.capitalization, a_note=a_note)


def section_header(p: dict[str, Any], t: dict[str, Any]) -> list[str]:
    lines = [
        f"# 科创企业盈利质量审查底稿 · {issuer_heading(p.get('name'), p['code'], p['year'])}",
        "",
        f"- 数据来源（合计）：{source_label(t.get('source'))}",
    ]
    if t.get("source") == "audited_statement":
        lines.append(
            "- 说明：合计与附注金额由调用方提供，不经年报下载或模型改写；"
            "此入口尚未用真实非上市样本验证。"
        )
    lines.append("")
    return lines


def section_verification(
    pending: list[Any],
    *,
    blocked: bool = False,
    block_items: list[Any] | None = None,
) -> list[str]:
    if blocked:
        lines = [
            "## 核对状态",
            "",
            "核对状态：核对阻断｜无法还原",
            "",
            "下列事项被程序核对阻断，不生成调整结果，须人工处理。",
            "",
        ]
        for item in block_items or []:
            lines.append(f"- **{item_name(item)}**：{norm_pages(item_detail(item))}")
        if pending:
            lines += ["", "另有待人工核验事项：", ""]
            for item in pending:
                lines.append(f"- **{item_name(item)}**：{norm_pages(item_detail(item))}")
        lines.append("")
        return lines
    if not pending:
        return [
            "## 核对状态",
            "",
            "核对状态：已通过｜无需人工核验",
            "",
        ]
    lines = [
        "## 核对状态",
        "",
        "核对状态：待人工核验",
        "",
        "下列事项未通过程序核对，调整后数字仅供对照，不能写成已核对通过。",
        "",
    ]
    for item in pending:
        lines.append(f"- **{item_name(item)}**：{norm_pages(item_detail(item))}")
    lines.append("")
    return lines


def section_basics(t: dict[str, Any]) -> list[str]:
    return [
        "## 基础数据",
        "",
        "| 指标 | 万元 |",
        "| --- | ---: |",
        f"| 利润总额 $P$ | {w(t.get('P'))} |",
        f"| 营业收入 $R$ | {w(t.get('R'))} |",
        f"| 费用化研发 $E$ | {w(t.get('E'))} |",
        "",
    ]


def section_grant_contrast_rows(
    *,
    show_contrast: bool,
    r: dict[str, Any] | None,
    pl_total: Any,
    pl_page: Any,
) -> list[str]:
    """Sensitivity / near-S_nr grant contrast table rows."""
    if show_contrast:
        rest = r if isinstance(r, dict) else {}
        d_pl = rest.get("D_pl")
        d_def = rest.get("D_def")
        return [
            f"| 计入当期损益的政府补助 | {w(pl_total)} 万元 | {page_str(pl_page)} | 敏感性对照 |",
            f"| 计入损益补助 / 利润 | {pct(d_pl if isinstance(d_pl, (int, float)) else None)} | 计算值 | 敏感性对照 |",
            f"| 当年递延转入 / 利润 | {pct(d_def if isinstance(d_def, (int, float)) else None)} | 计算值 | 敏感性对照 |",
        ]
    if pl_total is not None:
        return [
            f"| 计入当期损益的政府补助 | {w(pl_total)} 万元 | {page_str(pl_page)} | 与非经常接近 |"
        ]
    return []


def section_deferred_balance_notes(
    f: dict[str, Any],
    *,
    deferred_amt: Any,
    deferred_note: str,
    proj_rows: list[str],
) -> list[str]:
    """Other related info under grant review (deferred balance, unearned, VAT)."""
    lines: list[str] = ["", "其他相关信息："]
    bal = f.get("deferred_balance_yuan")
    if bal is None:
        lines.append("- 递延收益—政府补助期末余额：未抽出，不推断")
    else:
        bal_page = f.get("deferred_balance_page")
        bal_page_s = f"（{page_str(bal_page)}）" if bal_page not in {None, "", "—"} else ""
        lines.append(f"- 递延收益—政府补助期末余额：{w(bal)} 万元{bal_page_s}")
    unearned = f.get("unearned_grant_yuan")
    if unearned is not None:
        u_page = f.get("unearned_grant_page")
        u_page_s = f"（{page_str(u_page)}）" if u_page not in {None, "", "—"} else ""
        lines.append(
            f"- 尚未满足政府补助条件的款项：{w(unearned)} 万元{u_page_s}；不并入递延余额、不计入还原"
        )
    vat = f.get("vat_refund_yuan")
    if vat is not None:
        vat_page = f.get("vat_refund_page")
        vat_page_s = f"（{page_str(vat_page)}）" if vat_page not in {None, "", "—"} else ""
        lines.append(f"- 增值税返还（附注单列）：{w(vat)} 万元{vat_page_s}；不计入还原")
    if deferred_amt is not None and not proj_rows:
        dline = f"- 递延转入：{w(deferred_amt)} 万元"
        if deferred_note and deferred_note != "—":
            dline += f"（{deferred_note}）"
        lines.append(dline)
    return lines


def section_grant_review(
    *,
    f: dict[str, Any],
    r: dict[str, Any] | None,
    review: Any,
    show_contrast: bool,
) -> list[str]:
    lines = [
        "## 政府补助审查",
        "",
        "| 项目 | 数值 | 来源 | 用途 |",
        "| --- | ---: | --- | --- |",
        f"| 非经常性补助 $S_{{\\mathrm{{nr}}}}$ | {w(f.get('S_nr_yuan'))} 万元 | {page_str(f.get('S_nr_page'))} | 核心还原 |",
    ]
    if isinstance(r, dict):
        lines += [
            f"| 非经常性补助 / 利润 $D_{{S}}$ | {pct(r.get('D_S'))} | 计算值 | 核心还原 |",
            f"| 非经常性补助 / 收入 $D_{{S}}^{{R}}$ | {pct(r.get('D_S_R'))} | 计算值 | 核心还原 |",
        ]
    proj_rows, proj_note = project_rows(f)
    lines += proj_rows
    deferred_amt, deferred_note = deferred_structure(f)
    pl_total, pl_page = f.get("pl_grant_total_yuan"), f.get("pl_grant_page")
    lines += section_grant_contrast_rows(
        show_contrast=show_contrast,
        r=r if isinstance(r, dict) else None,
        pl_total=pl_total,
        pl_page=pl_page,
    )
    if proj_note:
        lines += ["", proj_note]
    lines += section_deferred_balance_notes(
        f,
        deferred_amt=deferred_amt,
        deferred_note=deferred_note,
        proj_rows=proj_rows,
    )
    lines += [
        "",
        "### 本项结论",
        "",
        grant_judgment_from(review, r if isinstance(r, dict) else None, f),
    ]
    return lines


def section_capex_review(
    *,
    f: dict[str, Any],
    r: dict[str, Any] | None,
    review: Any,
    a_applied: Any,
    a_accepted: bool,
    a_note: str,
) -> list[str]:
    lines = [
        "",
        "## 研发资本化审查",
        "",
        "| 项目 | 抽取值 | 计入还原 | 来源 | 状态 |",
        "| --- | ---: | ---: | --- | --- |",
        f"| 本期资本化研发 $C$ | {w(f.get('C_yuan'))} 万元 | {w(f.get('C_yuan'))} 万元 | {page_str(f.get('C_page'))} | 已采信 |",
    ]
    if isinstance(r, dict):
        lines.append(
            f"| 资本化研发 / 研发投入 $\\kappa$ | {pct(r.get('kappa'))} | — | 计算值 | — |"
        )
    lines.append(
        f"| 摊销 $A$ | {w(f.get('A_yuan'))} 万元 | {w(a_applied)} 万元 | {page_str(f.get('A_page'))} | {a_note} |"
    )
    if isinstance(r, dict):
        lines.append(
            f"| 研发投入强度 $\\rho^{{\\ast}}$ | {pct(r.get('rho_star'))} | — | 计算值 | — |"
        )
    if not a_accepted and f.get("A_yuan") is not None:
        lines += [
            "",
            (
                f"> 抽出摊销 {w(f.get('A_yuan'))} 万元未采信，不加入还原；"
                "抽取列保留原值便于回查。"
            ),
        ]

    policy = str(f.get("policy_text") or "").strip()
    if policy:
        page = f.get("policy_page")
        page_bit = f"（{page_str(page)}）" if page not in {None, "", "—"} else ""
        lines += [
            "",
            f"资本化政策：{policy_brief(policy).rstrip('。')}{page_bit}。原文见「关键事实与来源」。",
        ]
    lines += [
        "",
        "### 本项结论",
        "",
        capex_judgment_from(review, a_note),
    ]
    return lines


def section_combined_result(
    *,
    t: dict[str, Any],
    f: dict[str, Any],
    r: dict[str, Any] | None,
    a_applied: Any,
) -> list[str]:
    lines = ["", "## 综合调整结果", ""]
    if isinstance(r, dict) and r.get("P_star") is not None:
        lines += [
            "| 项目 | 万元 |",
            "| --- | ---: |",
            f"| 利润总额 $P$ | {w(t.get('P'))} |",
            f"| $-$ 非经常性补助 $S_{{\\mathrm{{nr}}}}$ | {w(f.get('S_nr_yuan'))} |",
            f"| $-$ 本期资本化研发 $C$ | {w(f.get('C_yuan'))} |",
            f"| $+$ 采信摊销 $A$ | {w(a_applied)} |",
            f"| 调整后利润 $P^{{\\ast}}$ | {w(r.get('P_star'))} |",
        ]
        lines.append("")
    else:
        lines += [
            "**无法还原（输入不全）** — 核对器已拦截或缺必要字段；见核对状态。",
            "",
        ]
    return lines


def section_inquiry(f: dict[str, Any]) -> list[str]:
    inquiry = f.get("inquiry_text")
    if inquiry_empty(inquiry):
        return [
            "",
            "## 年报问询",
            "",
            "本年年报正文中，未披露与政府补助或研发资本化有关的问询及回复。",
            "",
        ]
    lines = ["", "## 年报问询", ""]
    note = page_note(f.get("inquiry_page"))
    if note:
        lines.append(
            f"年报第 {f.get('inquiry_page')} 页披露了与政府补助或研发资本化有关的问询及回复。"
        )
    else:
        lines.append("年报正文披露了与政府补助或研发资本化有关的问询及回复。")
    if note:
        lines.append(note)
    lines.append(norm_pages(inquiry))
    lines.append("")
    return lines


def section_evidence(f: dict[str, Any], cites: list[Any]) -> list[str]:
    lines = ["", "## 关键事实与来源", ""]
    evidence = evidence_lines(f, cites)
    if not evidence:
        lines.append("无")
    else:
        for item in evidence:
            lines.append(f"- {item}")
    return lines


def section_quality(p: dict[str, Any]) -> list[str]:
    lines = ["", "", "## 盈利质量审查", ""]
    quality = strip_leaked_payload((p.get("quality_review") or "").strip())
    if quality:
        lines.append(norm_pages(quality))
    else:
        lines.append("无")
    lines.append("")
    return lines
