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
            "结论已核对": self.conclusion_verified,
        }

    @property
    def conclusion_verified(self) -> bool:
        """可否写成「已核对通过」。

        待人工中仅 _DEGRADE_NAMES / 摊销疑似* 降级；两套政府补助口径差不进待核验、不单独降级。
        """
        if self.blocked:
            return False
        return not any(_degrades_conclusion(i.name) for i in self.pending_human)


def _item_to_export(item: CheckItem) -> dict[str, Any]:
    return {
        "名称": item.name,
        "是否通过": item.ok,
        "说明": item.detail,
        "处理": _ACTION_ZH.get(item.action, item.action),
    }


def pending_from_checker_dict(d: dict[str, Any] | None) -> list:
    """Read 待人工 from checker export (Chinese keys only)."""
    return list((d or {}).get("待人工") or [])


def blocked_from_checker_dict(d: dict[str, Any] | None) -> bool:
    """Read 是否阻断 from checker export (Chinese keys only)."""
    return bool((d or {}).get("是否阻断"))


def item_name(item: Any) -> str:
    """Name from exported item 名称 or CheckItem.name."""
    if isinstance(item, dict):
        return str(item.get("名称") or "")
    return str(getattr(item, "name", None) or item or "")


def item_detail(item: Any) -> str:
    """Detail from exported item 说明 or CheckItem.detail."""
    if isinstance(item, dict):
        return str(item.get("说明") or "")
    return str(getattr(item, "detail", None) or "")


# 这些待人工事项进入还原公式或「已核对」口径，意见不得标 ready。
# 两套政府补助口径差不在此列：属正常并列，不进待核验、不单独降级结论。
_DEGRADE_NAMES = frozenset(
    {
        "资本化摊销",
        "项目级补助明细加总",
        "非经常补助缺页码",
        "本期资本化缺页码",
        "摊销缺页码",
        "递延收益余额缺页码",
        "提交与工具结果不符",
    }
)


def _degrades_conclusion(name: str) -> bool:
    n = (name or "").strip()
    return n in _DEGRADE_NAMES or n.startswith("摊销疑似")


def conclusion_verified_from_checker_dict(d: dict[str, Any] | None) -> bool:
    """Read 结论已核对 (Chinese key only; live export always has it)."""
    return bool((d or {}).get("结论已核对"))


def _rollforward_discloses_zero_amortization(footnote: dict) -> bool:
    """开发支出本期减少两栏均为 0/空，视为已披露本期摊销为 0。"""
    if footnote.get("A_rollforward_empty") is True:
        return True
    to_intan = footnote.get("A_to_intangible_yuan")
    to_pnl = footnote.get("A_to_pnl_yuan")
    if to_intan is None or to_pnl is None:
        return False
    return abs(float(to_intan)) <= 1.0 and abs(float(to_pnl)) <= 1.0


_TOTAL_LABELS = {
    "P": "利润总额",
    "R": "营业收入",
    "E": "费用化研发",
}


def _yuan_zh(x: float) -> str:
    return f"{float(x):,.2f} 元"


def _pending_detail(kind: str, detail: str) -> str:
    """kind: report = 年报口径；extract = 抽取未完成。"""
    prefix = "年报口径：" if kind == "report" else "抽取未完成："
    text = (detail or "").strip()
    if text.startswith("年报口径：") or text.startswith("抽取未完成："):
        return text
    return prefix + text


@dataclass
class AmortizationDecision:
    """摊销采信结论：抽出数保留展示；未采信时还原不加回（applied=0）。"""

    extracted: float | None
    applied: float
    accepted: bool
    reject_reason: str | None  # None | missing | disclosed_zero | looks_like_rd_total | looks_like_C | looks_like_E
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
        if _rollforward_discloses_zero_amortization(footnote):
            return AmortizationDecision(
                extracted=0.0,
                applied=0.0,
                accepted=True,
                reject_reason="disclosed_zero",
                page=page or footnote.get("dev_expend_page"),
            )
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
        c_f, e_f = float(c), float(e)
        c_plus_e = c_f + e_f
        for reason, ref in (
            ("looks_like_rd_total", c_plus_e),
            ("looks_like_C", c_f),
            ("looks_like_E", e_f),
        ):
            near, tol = _amount_near(a_f, ref)
            if near:
                return AmortizationDecision(
                    extracted=a_f,
                    applied=0.0,
                    accepted=False,
                    reject_reason=reason,
                    c_plus_e=c_plus_e,
                    tolerance=tol,
                    page=page,
                )

    return AmortizationDecision(
        extracted=a_f,
        applied=a_f,
        accepted=True,
        reject_reason=None,
        page=page,
    )


def check_pipeline(
    *,
    totals: dict,
    footnote: dict,
    restate_ok: bool,
) -> CheckReport:
    """程序核对：阻断 / 待人工 / 通过。两套补助口径差不进待核验。"""
    rep = CheckReport()

    for k in ("P", "R", "E"):
        label = _TOTAL_LABELS[k]
        if totals.get(k) is None:
            rep.items.append(CheckItem(label, False, f"未能直接读到{label}，无法继续核对。", "block"))
        else:
            rep.items.append(CheckItem(label, True, f"{label}为 {_yuan_zh(totals[k])}。", "pass"))

    s_nr = footnote.get("S_nr_yuan")
    if s_nr is None:
        rep.items.append(CheckItem("非经常性政府补助", False, "未能从附注抽出非经常性政府补助金额。", "block"))
    else:
        page = footnote.get("S_nr_page")
        page_note = f"（见第 {page} 页）" if page is not None else ""
        rep.items.append(CheckItem("非经常性政府补助", True, f"非经常性政府补助为 {_yuan_zh(s_nr)}{page_note}。", "pass"))
        if page is None:
            rep.items.append(CheckItem(
                "非经常补助缺页码", False,
                _pending_detail("extract", "已抽出非经常性政府补助金额，但无工具页码，不得写成已核对通过。"),
                "pending_human",
            ))

    c = footnote.get("C_yuan")
    if c is None:
        rep.items.append(CheckItem(
            "本期资本化研发", False,
            _pending_detail("extract", "未能从附注确定本期资本化研发金额。"),
            "pending_human",
        ))
    else:
        page = footnote.get("C_page")
        page_note = f"（见第 {page} 页）" if page is not None else ""
        rep.items.append(CheckItem("本期资本化研发", True, f"本期资本化研发为 {_yuan_zh(c)}{page_note}。", "pass"))
        if page is None:
            rep.items.append(CheckItem(
                "本期资本化缺页码", False,
                _pending_detail("extract", "已抽出本期资本化研发金额，但无工具页码，不得写成已核对通过。"),
                "pending_human",
            ))

    dec = decide_amortization(footnote, totals)
    page = footnote.get("A_page")
    page_note = f"（见第 {page} 页）" if page is not None else ""
    if dec.reject_reason == "missing":
        rep.items.append(CheckItem(
            "资本化摊销", False,
            _pending_detail(
                "report",
                "本期有资本化研发，但附注未单独披露当期摊销；还原不加回摊销，不得写成已核对通过。",
            ),
            "pending_human",
        ))
    elif dec.reject_reason in {"looks_like_rd_total", "looks_like_C", "looks_like_E"}:
        assert dec.extracted is not None
        # looks_like_* 仅在 decide_amortization 判定 C>0（及需要时 E 有值）后出现。
        assert c is not None
        e = totals.get("E")
        assert e is not None
        c_f, e_f = float(c), float(e)
        if dec.reject_reason == "looks_like_rd_total":
            assert dec.c_plus_e is not None and dec.tolerance is not None
            c_page = footnote.get("C_page")
            c_page_note = f"（见第 {c_page} 页）" if c_page is not None else ""
            name = "摊销疑似抽成研发投入合计"
            detail = (
                f"抽出摊销 {_yuan_zh(dec.extracted)}{page_note}，"
                f"与资本化 {_yuan_zh(c_f)}{c_page_note}加费用化 {_yuan_zh(e_f)} "
                f"之和 {_yuan_zh(dec.c_plus_e)} 相差不超过 {_yuan_zh(dec.tolerance)}；"
                "疑似把研发投入合计误当作摊销。"
                "结果说明保留抽出数；还原不加回该笔，不得写成已核对通过。"
            )
        elif dec.reject_reason == "looks_like_C":
            name = "摊销疑似抽成资本化金额"
            detail = (
                f"抽出摊销 {_yuan_zh(dec.extracted)}{page_note} 与本期资本化 "
                f"{_yuan_zh(c_f)} 几乎相等；疑似同一行抄错。"
                "结果说明保留抽出数；还原不加回该笔，不得写成已核对通过。"
            )
        else:
            name = "摊销疑似抽成费用化研发"
            detail = (
                f"抽出摊销 {_yuan_zh(dec.extracted)}{page_note} 与费用化研发 "
                f"{_yuan_zh(e_f)} 几乎相等；疑似同一行抄错。"
                "结果说明保留抽出数；还原不加回该笔，不得写成已核对通过。"
            )
        rep.items.append(CheckItem(name, False, _pending_detail("extract", detail), "pending_human"))
    else:
        if dec.reject_reason == "disclosed_zero":
            amort_detail = "开发支出本期减少「确认为无形资产 / 转入当期损益」为空，按已披露摊销 0 采信，不加回。"
        else:
            amort_detail = f"资本化摊销 {_yuan_zh(dec.applied)} 已采信并计入还原{page_note}。"
        rep.items.append(CheckItem("资本化摊销", True, amort_detail, "pass"))
        if dec.accepted and abs(float(dec.applied)) > 1.0 and page is None:
            rep.items.append(CheckItem(
                "摊销缺页码", False,
                _pending_detail("extract", "摊销已采信并计入还原，但无工具页码，不得写成已核对通过。"),
                "pending_human",
            ))

    bal = footnote.get("deferred_balance_yuan")
    if bal is not None:
        bal_page = footnote.get("deferred_balance_page")
        bal_page_note = f"（见第 {bal_page} 页）" if bal_page is not None else ""
        rep.items.append(CheckItem(
            "递延收益—政府补助期末余额",
            True,
            f"递延收益—政府补助期末余额为 {_yuan_zh(bal)}{bal_page_note}；不改变还原。",
            "pass",
        ))
        if bal_page is None:
            rep.items.append(CheckItem(
                "递延收益余额缺页码",
                False,
                _pending_detail(
                    "extract",
                    "已抽出递延收益—政府补助期末余额，但无工具页码，不得写成已核对通过。",
                ),
                "pending_human",
            ))
    # 缺字段整项不阻断、不降级；结果说明写「未抽出，不推断」。

    pl_total = footnote.get("pl_grant_total_yuan")
    if s_nr is not None and pl_total is not None:
        if abs(pl_total - s_nr) > 1.0:
            detail = "两套不一致；还原用非经常补助；不作改数凑平（金额见调整项备查）。"
        else:
            detail = "计入损益补助合计与非经常性政府补助一致。"
        rep.items.append(CheckItem("两套政府补助口径", True, detail, "pass"))

    projects = footnote.get("grant_projects")
    if projects:
        rep.items.append(CheckItem("项目级政府补助清单", True, f"已抽出 {len(projects)} 个补助项目。", "pass"))
        amounts: list[float] = []
        missing_amount = False
        for p in projects:
            if not isinstance(p, dict):
                continue
            raw = p.get("amount_yuan")
            if raw is None:
                missing_amount = True
                break
            amounts.append(float(raw))
        if missing_amount:
            rep.items.append(CheckItem(
                "项目级补助明细加总", False,
                _pending_detail("extract", "项目级清单中有条目缺少金额，无法与附注合计核对。"),
                "pending_human",
            ))
        else:
            summed = sum(amounts)
            refs: list[tuple[str, float]] = []
            if s_nr is not None:
                refs.append(("非经常性政府补助", float(s_nr)))
            if pl_total is not None:
                refs.append(("计入损益补助合计", float(pl_total)))
            if refs and not any(abs(summed - val) <= 1.0 for _, val in refs):
                shown = "、".join(f"{lab} {_yuan_zh(val)}" for lab, val in refs)
                rep.items.append(CheckItem(
                    "项目级补助明细加总", False,
                    _pending_detail(
                        "report",
                        f"项目明细加总为 {_yuan_zh(summed)}，与{shown}均相差超过 1 元；"
                        "不得改数凑平，调整后利润仅作试算。",
                    ),
                    "pending_human",
                ))
            elif refs:
                matched = next(lab for lab, val in refs if abs(summed - val) <= 1.0)
                rep.items.append(CheckItem(
                    "项目级补助明细加总", True,
                    f"项目明细加总 {_yuan_zh(summed)} 与{matched}一致。",
                    "pass",
                ))

    policy = str(footnote.get("policy_text") or "")
    if policy.strip():
        grantish = any(k in policy for k in ("政府补助", "与资产相关", "与收益相关", "递延收益"))
        rdish = any(k in policy for k in ("开发阶段", "研究阶段", "资本化条件", "开发支出", "内部研究开发"))
        if grantish and not rdish:
            rep.items.append(CheckItem(
                "资本化政策疑似抽成补助政策", False,
                _pending_detail(
                    "extract",
                    "「资本化政策」栏摘到的是政府补助会计政策，不是研发资本化条件；不得采信为资本化政策。",
                ),
                "pending_human",
            ))

    mismatches = footnote.get("submit_mismatches") or []
    if mismatches:
        detail = "；".join(str(x) for x in mismatches)
        rep.items.append(CheckItem(
            "提交与工具结果不符", False,
            _pending_detail("extract", detail + "。提交字段未与本次工具结果对齐，不得写成已核对通过。"),
            "pending_human",
        ))

    if not restate_ok:
        rep.items.append(CheckItem("调整计算", False, "调整所需输入不完整，无法给出调整后结论。", "block"))
    else:
        rep.items.append(CheckItem("调整计算", True, "调整所需输入已齐全。", "pass"))

    return rep
