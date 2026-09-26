"""程序核对：不得由模型改数求表面一致。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# Internal action codes stay English; export maps to Chinese.
_ACTION_ZH = {
    "pass": "通过",
    "pending_human": "待人工",
    "block": "阻断",
}


@dataclass
class CheckItem:
    name: str
    ok: bool
    detail: str
    action: str  # pass | pending_human | block


@dataclass
class CheckReport:
    items: list[CheckItem] = field(default_factory=list)

    @property
    def pending_human(self) -> list[CheckItem]:
        return [i for i in self.items if i.action == "pending_human"]

    @property
    def blocked(self) -> bool:
        return any(i.action == "block" for i in self.items)

    def to_dict(self) -> dict[str, Any]:
        """Export with Chinese public keys (工作底稿 JSON / 网页摘要等)."""
        return {
            "核对项": [_item_to_export(i) for i in self.items],
            "待人工": [_item_to_export(i) for i in self.pending_human],
            "是否阻断": self.blocked,
        }


def _item_to_export(item: CheckItem) -> dict[str, Any]:
    return {
        "名称": item.name,
        "是否通过": item.ok,
        "说明": item.detail,
        "处理": _ACTION_ZH.get(item.action, item.action),
    }


def pending_from_checker_dict(d: dict[str, Any] | None) -> list:
    """Read pending list from checker export; accept new or legacy keys."""
    if not d:
        return []
    if "待人工" in d:
        return list(d.get("待人工") or [])
    return list(d.get("pending_human") or [])


def blocked_from_checker_dict(d: dict[str, Any] | None) -> bool:
    """Read blocked flag from checker export; accept new or legacy keys."""
    if not d:
        return False
    if "是否阻断" in d:
        return bool(d.get("是否阻断"))
    return bool(d.get("blocked"))


def item_name(item: Any) -> str:
    """Name from exported item (名称) or legacy (name) / object."""
    if isinstance(item, dict):
        return str(item.get("名称") or item.get("name") or "")
    return str(getattr(item, "name", None) or item or "")


def item_detail(item: Any) -> str:
    """Detail from exported item (说明) or legacy (detail) / object."""
    if isinstance(item, dict):
        return str(item.get("说明") or item.get("detail") or "")
    return str(getattr(item, "detail", None) or "")


_TOTAL_LABELS = {
    "P": "利润总额",
    "R": "营业收入",
    "E": "费用化研发",
}


def _yuan_zh(x: float) -> str:
    return f"{float(x):,.2f} 元"



@dataclass
class AmortizationDecision:
    """摊销采信结论：抽出数保留展示；未采信时还原不加回（applied=0）。"""

    extracted: float | None
    applied: float
    accepted: bool
    reject_reason: str | None  # None | missing | looks_like_rd_total | looks_like_C | looks_like_E
    c_plus_e: float | None = None
    tolerance: float | None = None
    page: Any = None


def _amount_near(a: float, b: float) -> tuple[bool, float]:
    """绝对 1 元与相对 0.1% 取较大者为容差。"""
    tol = max(1.0, 0.001 * abs(float(b)))
    return abs(float(a) - float(b)) <= tol, tol


def decide_amortization(footnote: dict, totals: dict) -> AmortizationDecision:
    """判定摊销是否采信。比较用附注 C + 合计直读 E；缺一则不做「约等于投入合计」判定。"""
    c = footnote.get("C_yuan")
    a = footnote.get("A_yuan")
    e = totals.get("E")
    page = footnote.get("A_page")

    if c is not None and float(c) > 0 and a is None:
        return AmortizationDecision(
            extracted=None,
            applied=0.0,
            accepted=False,
            reject_reason="missing",
            page=page,
        )

    if a is None:
        return AmortizationDecision(
            extracted=None,
            applied=0.0,
            accepted=True,
            reject_reason=None,
            page=page,
        )

    a_f = float(a)
    # 仅当 C、E 齐全且本期有资本化时，才做「抄成投入合计 / 抄成 C / 抄成 E」检测
    if c is not None and float(c) > 0 and e is not None:
        c_f = float(c)
        e_f = float(e)
        c_plus_e = c_f + e_f
        near_sum, tol_sum = _amount_near(a_f, c_plus_e)
        if near_sum:
            return AmortizationDecision(
                extracted=a_f,
                applied=0.0,
                accepted=False,
                reject_reason="looks_like_rd_total",
                c_plus_e=c_plus_e,
                tolerance=tol_sum,
                page=page,
            )
        near_c, tol_c = _amount_near(a_f, c_f)
        if near_c:
            return AmortizationDecision(
                extracted=a_f,
                applied=0.0,
                accepted=False,
                reject_reason="looks_like_C",
                c_plus_e=c_plus_e,
                tolerance=tol_c,
                page=page,
            )
        near_e, tol_e = _amount_near(a_f, e_f)
        if near_e:
            return AmortizationDecision(
                extracted=a_f,
                applied=0.0,
                accepted=False,
                reject_reason="looks_like_E",
                c_plus_e=c_plus_e,
                tolerance=tol_e,
                page=page,
            )

    return AmortizationDecision(
        extracted=a_f,
        applied=a_f,
        accepted=True,
        reject_reason=None,
        page=page,
    )


def amortization_yuan_for_restate(footnote: dict, totals: dict) -> float:
    """兼容旧调用：返回计入还原的摊销（未采信为 0）。"""
    return decide_amortization(footnote, totals).applied


def check_pipeline(
    *,
    totals: dict,
    footnote: dict,
    restate_ok: bool,
) -> CheckReport:
    """
    规则：
    - 合计缺项 → 阻断
    - 非经常补助未抽出 → 阻断
    - 计入损益补助合计与非经常补助不一致 → 待人工（并列列出，不改数）
    - 无项目级补助清单 → 待人工
    - 有资本化但无摊销 → 待人工「资本化摊销」（还原不加回；底稿仍可写未抽出）
    - 摊销≈C+E（或≈C、≈E）→ 待人工「摊销疑似…」（保留抽出数，还原不加回，不得悄悄改数）
    """
    rep = CheckReport()

    for k in ("P", "R", "E"):
        label = _TOTAL_LABELS[k]
        if totals.get(k) is None:
            rep.items.append(
                CheckItem(
                    label,
                    False,
                    f"未能直接读到{label}，无法继续核对。",
                    "block",
                )
            )
        else:
            rep.items.append(
                CheckItem(label, True, f"{label}为 {_yuan_zh(totals[k])}。", "pass")
            )

    s_nr = footnote.get("S_nr_yuan")
    if s_nr is None:
        rep.items.append(
            CheckItem(
                "非经常性政府补助",
                False,
                "未能从附注抽出非经常性政府补助金额。",
                "block",
            )
        )
    else:
        page = footnote.get("S_nr_page")
        page_note = f"（见第 {page} 页）" if page is not None else ""
        rep.items.append(
            CheckItem(
                "非经常性政府补助",
                True,
                f"非经常性政府补助为 {_yuan_zh(s_nr)}{page_note}。",
                "pass",
            )
        )

    c = footnote.get("C_yuan")
    if c is None:
        rep.items.append(
            CheckItem(
                "本期资本化研发",
                False,
                "未能从附注确定本期资本化研发金额，需人工核对。",
                "pending_human",
            )
        )
    else:
        page = footnote.get("C_page")
        page_note = f"（见第 {page} 页）" if page is not None else ""
        rep.items.append(
            CheckItem(
                "本期资本化研发",
                True,
                f"本期资本化研发为 {_yuan_zh(c)}{page_note}。",
                "pass",
            )
        )

    dec = decide_amortization(footnote, totals)
    a = footnote.get("A_yuan")
    page = footnote.get("A_page")
    page_note = f"（见第 {page} 页）" if page is not None else ""
    if dec.reject_reason == "missing":
        rep.items.append(
            CheckItem(
                "资本化摊销",
                False,
                "本期有资本化研发，但附注未单独披露当期摊销；还原不加回摊销，需人工确认。",
                "pending_human",
            )
        )
    elif dec.reject_reason == "looks_like_rd_total":
        assert dec.extracted is not None and dec.c_plus_e is not None and dec.tolerance is not None
        c_page = footnote.get("C_page")
        c_page_note = f"（见第 {c_page} 页）" if c_page is not None else ""
        rep.items.append(
            CheckItem(
                "摊销疑似抽成研发投入合计",
                False,
                (
                    f"抽出摊销 {_yuan_zh(dec.extracted)}{page_note}，"
                    f"与资本化 {_yuan_zh(float(c))}{c_page_note}加费用化 {_yuan_zh(float(totals['E']))} "
                    f"之和 {_yuan_zh(dec.c_plus_e)} 相差不超过 {_yuan_zh(dec.tolerance)}；"
                    "疑似把研发投入合计误当作摊销。"
                    "结果说明保留抽出数；还原不加回该笔，需人工确认当期摊销。"
                ),
                "pending_human",
            )
        )
    elif dec.reject_reason == "looks_like_C":
        assert dec.extracted is not None
        rep.items.append(
            CheckItem(
                "摊销疑似抽成资本化金额",
                False,
                (
                    f"抽出摊销 {_yuan_zh(dec.extracted)}{page_note} 与本期资本化 "
                    f"{_yuan_zh(float(c))} 几乎相等；疑似同一行抄错。"
                    "结果说明保留抽出数；还原不加回该笔，需人工确认当期摊销。"
                ),
                "pending_human",
            )
        )
    elif dec.reject_reason == "looks_like_E":
        assert dec.extracted is not None
        rep.items.append(
            CheckItem(
                "摊销疑似抽成费用化研发",
                False,
                (
                    f"抽出摊销 {_yuan_zh(dec.extracted)}{page_note} 与费用化研发 "
                    f"{_yuan_zh(float(totals['E']))} 几乎相等；疑似同一行抄错。"
                    "结果说明保留抽出数；还原不加回该笔，需人工确认当期摊销。"
                ),
                "pending_human",
            )
        )
    else:
        a_show = dec.applied
        rep.items.append(
            CheckItem(
                "资本化摊销",
                True,
                f"资本化摊销 {_yuan_zh(a_show)} 已采信并计入还原{page_note}。",
                "pass",
            )
        )

    pl_total = footnote.get("pl_grant_total_yuan")
    if s_nr is not None and pl_total is not None:
        if abs(pl_total - s_nr) > 1.0:
            rep.items.append(
                CheckItem(
                    "两套政府补助口径",
                    True,
                    (
                        f"计入当期损益的政府补助合计为 {_yuan_zh(pl_total)}，"
                        f"非经常性损益中的政府补助为 {_yuan_zh(s_nr)}，二者不一致；"
                        "结果说明中已并列列出，不作改数凑平，需人工判断采用哪一口径。"
                    ),
                    "pending_human",
                )
            )
        else:
            rep.items.append(
                CheckItem(
                    "两套政府补助口径",
                    True,
                    "计入损益补助合计与非经常性政府补助一致。",
                    "pass",
                )
            )

    projects = footnote.get("grant_projects")
    if not projects:
        rep.items.append(
            CheckItem(
                "项目级政府补助清单",
                False,
                "附注未单列项目级政府补助明细，或未能抽出；需人工对照年报核对。",
                "pending_human",
            )
        )
    else:
        rep.items.append(
            CheckItem(
                "项目级政府补助清单",
                True,
                f"已抽出 {len(projects)} 个补助项目。",
                "pass",
            )
        )

    if not restate_ok:
        rep.items.append(
            CheckItem(
                "调整计算",
                False,
                "调整所需输入不完整，无法给出调整后结论。",
                "block",
            )
        )
    else:
        rep.items.append(
            CheckItem("调整计算", True, "调整所需输入已齐全。", "pass")
        )

    return rep
