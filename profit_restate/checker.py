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
    - 有资本化但无摊销 → 待人工（试算可暂按零，须人工确认）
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

    a = footnote.get("A_yuan")
    if c and c > 0 and a is None:
        rep.items.append(
            CheckItem(
                "资本化摊销",
                False,
                "本期有资本化研发，但附注未单独披露当期摊销；试算暂按零处理，需人工确认。",
                "pending_human",
            )
        )
    else:
        a_show = a if a is not None else 0
        rep.items.append(
            CheckItem(
                "资本化摊销",
                True,
                f"资本化摊销按 {_yuan_zh(a_show)} 计入。",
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
