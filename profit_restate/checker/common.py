"""Shared checker types, export helpers, and formatting."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Internal action codes stay English; export maps to Chinese.
ACTION_ZH = {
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
            "核对项": [item_to_export(i) for i in self.items],
            "待人工": [item_to_export(i) for i in self.pending_human],
            "是否阻断": self.blocked,
            "结论已核对": self.conclusion_verified,
        }

    @property
    def conclusion_verified(self) -> bool:
        """可否写成「已核对通过」。

        待人工中仅 DEGRADE_NAMES / 摊销疑似* 降级；两套政府补助口径差不进待核验、不单独降级。
        """
        if self.blocked:
            return False
        return not any(degrades_conclusion(i.name) for i in self.pending_human)


def item_to_export(item: CheckItem) -> dict[str, Any]:
    return {
        "名称": item.name,
        "是否通过": item.ok,
        "说明": item.detail,
        "处理": ACTION_ZH.get(item.action, item.action),
    }


def pending_from_checker_dict(d: dict[str, Any] | None) -> list:
    """Read 待人工 from checker export (Chinese keys only)."""
    return list((d or {}).get("待人工") or [])


def blocked_from_checker_dict(d: dict[str, Any] | None) -> bool:
    """Read 是否阻断 from checker export (Chinese keys only)."""
    return bool((d or {}).get("是否阻断"))


def block_items_from_checker_dict(d: dict[str, Any] | None) -> list:
    """Read 阻断 items from checker export 核对项 (Chinese keys only)."""
    return [i for i in (d or {}).get("核对项") or [] if isinstance(i, dict) and i.get("处理") == "阻断"]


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
DEGRADE_NAMES = frozenset(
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


def degrades_conclusion(name: str) -> bool:
    n = (name or "").strip()
    return n in DEGRADE_NAMES or n.startswith("摊销疑似")


def conclusion_verified_from_checker_dict(d: dict[str, Any] | None) -> bool:
    """Read 结论已核对 (Chinese key only; live export always has it)."""
    return bool((d or {}).get("结论已核对"))


def yuan_zh(x: float) -> str:
    return f"{float(x):,.2f} 元"


def pending_detail(kind: str, detail: str) -> str:
    """kind: report = 年报口径；extract = 抽取未完成。"""
    prefix = "年报口径：" if kind == "report" else "抽取未完成："
    text = (detail or "").strip()
    if text.startswith("年报口径：") or text.startswith("抽取未完成："):
        return text
    return prefix + text
