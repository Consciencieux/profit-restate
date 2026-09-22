"""One-page workpaper export (md + json)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from profit_restate.paths import OUT, wan_round, yuan_to_wan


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


def _to_markdown(p: dict[str, Any]) -> str:
    t = p.get("totals", {})
    f = p.get("footnote", {})
    r = p.get("restate", {})
    c = p.get("checker", {})
    cites = p.get("citations", [])
    pending = c.get("pending_human") or []

    lines = [
        f"# 补研还原底稿 · {p.get('name', '')}（{p['code']}）{p['year']}",
        "",
        f"- 数据来源（合计）：`{t.get('source')}`",
        f"- 分层口径：`{r.get('layer_metric')}`"
        + ("（$D_S$ 失真，改用 $D_S^{R}$）" if r.get("D_S_distorted") else ""),
        "",
        "## 调整前（直读，不经模型）",
        "",
        f"| 字段 | 万元 |",
        f"| --- | ---: |",
        f"| 利润总额 $P$ | {_w(t.get('P'))} |",
        f"| 营业收入 $R$ | {_w(t.get('R'))} |",
        f"| 费用化研发 $E$ | {_w(t.get('E'))} |",
        "",
        "## 调整项（附注层）",
        "",
        f"| 字段 | 万元 | 页码 |",
        f"| --- | ---: | --- |",
        f"| 非经常补助 $S_{{\\mathrm{{nr}}}}$ | {_w(f.get('S_nr_yuan'))} | {f.get('S_nr_page', '—')} |",
        f"| 本期资本化 $C$ | {_w(f.get('C_yuan'))} | {f.get('C_page', '—')} |",
        f"| 摊销 $A$ | {_w(f.get('A_yuan') if f.get('A_yuan') is not None else 0)} | {f.get('A_page', '—')} |",
        f"| 计入损益补助合计（另列） | {_w(f.get('pl_grant_total_yuan'))} | {f.get('pl_grant_page', '—')} |",
        f"| 递延转入（另列） | {_w(f.get('deferred_transfer_yuan'))} | {f.get('deferred_page', '—')} |",
        "",
        "## 调整后",
        "",
        f"| 指标 | 值 |",
        f"| --- | ---: |",
        f"| 还原利润 $P^{{\\ast}}$ | {_w(r.get('P_star'))} 万元 |",
        f"| $D_S$ | {_pct(r.get('D_S'))} |",
        f"| $D_S^{{R}}$ | {_pct(r.get('D_S_R'))} |",
        f"| $\\kappa$ | {_pct(r.get('kappa'))} |",
        f"| $\\rho^{{\\ast}}$ | {_pct(r.get('rho_star'))} |",
        "",
        "## 项目级补助",
        "",
    ]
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
            lines.append(f"- **{item.get('name')}**：{item.get('detail')}")

    lines.append("")
    return "\n".join(lines)
