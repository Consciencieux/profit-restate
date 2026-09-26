"""Unit tests for deterministic reference opinion (no network / API key)."""

from __future__ import annotations

from profit_restate.reference_opinion import build_reference_opinion
from profit_restate.restate import restate


def _complete_restate() -> dict:
    """Synthetic complete restatement (yuan)."""
    return restate(
        P=50_000_000.0,  # 5,000.0 万元
        S_nr=8_000_000.0,  # 800.0 万元
        C=2_000_000.0,  # 200.0 万元
        A=500_000.0,  # 50.0 万元
        E=18_000_000.0,
        R=200_000_000.0,
    ).to_dict()


def test_ready_includes_key_numbers_and_disclaimer():
    rest = _complete_restate()
    out = build_reference_opinion(
        code="688000",
        year=2023,
        name="示例科技",
        totals={"P": rest["P"], "R": rest["R"], "E": rest["E"]},
        footnote={},
        checker={"blocked": False, "pending_human": []},
        restate=rest,
        pending_human=[],
    )
    assert out["status"] == "ready"
    text = out["text"]
    assert "示例科技（688000）2023年" in text
    assert "5,000.0万元" in text  # P
    assert "800.0万元" in text  # S_nr
    assert "200.0万元" in text  # C
    assert "50.0万元" in text  # A
    # P* = 5000 - 800 - 200 + 50 = 4,050.0 万元
    assert "4,050.0万元" in text
    assert "不构成信用评级、信用分或授信决定" in text
    assert "供审查人员与自身判断对照" in text
    assert "暂不形成意见" not in text
    assert "生成逻辑尚未实现" not in text


def test_ready_mentions_non_degrading_pending_human():
    rest = _complete_restate()
    pending = [
        {"name": "项目级政府补助清单", "detail": "附注未单列", "ok": False, "action": "pending_human"},
    ]
    out = build_reference_opinion(
        code="688000",
        year=2023,
        name="示例科技",
        checker={"blocked": False},
        restate=rest,
        pending_human=pending,
    )
    assert out["status"] == "ready"
    assert "待人工" in out["text"]
    assert "项目级政府补助清单" in out["text"]


def test_pending_human_argument_degrades_when_name_conflicts():
    rest = _complete_restate()
    pending = [
        {"name": "项目级政府补助清单", "detail": "附注未单列", "ok": False, "action": "pending_human"},
        {"name": "资本化摊销", "detail": "未单独披露", "ok": False, "action": "pending_human"},
    ]
    out = build_reference_opinion(
        code="688000",
        year=2023,
        name="示例科技",
        checker={"blocked": False, "结论已核对": True},
        restate=rest,
        pending_human=pending,
    )
    assert out["status"] == "degraded"
    assert "资本化摊销" in out["text"]


def test_withheld_when_blocked():
    rest = _complete_restate()
    out = build_reference_opinion(
        code="688000",
        year=2023,
        checker={"blocked": True, "pending_human": []},
        restate=rest,
        pending_human=[],
    )
    assert out["status"] == "withheld"
    assert out["text"] == "核对未通过或数据未齐，暂不形成意见。"


def test_withheld_when_restate_missing():
    out = build_reference_opinion(
        code="688000",
        year=2023,
        checker={"blocked": False},
        restate=None,
        pending_human=[],
    )
    assert out["status"] == "withheld"
    assert "暂不形成意见" in out["text"]
    assert "信用评级" not in out["text"]



def test_ready_with_chinese_checker_keys():
    """New export keys 待人工 / 是否阻断 still drive opinion text."""
    rest = _complete_restate()
    out = build_reference_opinion(
        code="688000",
        year=2023,
        name="示例科技",
        checker={
            "是否阻断": False,
            "待人工": [
                {"名称": "项目级政府补助清单", "说明": "附注未单列", "是否通过": False, "处理": "待人工"},
            ],
        },
        restate=rest,
    )
    assert out["status"] == "ready"
    assert "待人工" in out["text"]
    assert "项目级政府补助清单" in out["text"]


def test_withheld_with_chinese_blocked_key():
    rest = _complete_restate()
    out = build_reference_opinion(
        code="688000",
        year=2023,
        checker={"是否阻断": True, "待人工": []},
        restate=rest,
    )
    assert out["status"] == "withheld"


def test_ready_when_name_is_code_avoids_duplicate():
    rest = _complete_restate()
    out = build_reference_opinion(
        code="300328",
        year=2023,
        name="300328",
        totals={"P": rest["P"], "R": rest["R"], "E": rest["E"]},
        footnote={},
        checker={"blocked": False, "pending_human": []},
        restate=rest,
        pending_human=[],
    )
    assert out["status"] == "ready"
    text = out["text"]
    assert "300328（300328）" not in text
    assert "对300328 2023年" in text


def test_ready_when_amortization_not_accepted_downgrades_wording():
    rest = restate(
        P=-20_672_917.64,
        S_nr=50_444_662.25,
        C=10_890_323.44,
        A=0.0,
        E=92_807_338.71,
        R=1_706_920_158.93,
    ).to_dict()
    rest["A_extracted"] = 103_697_662.15
    rest["A_applied"] = 0.0
    rest["A_accepted"] = False
    rest["A_reject_reason"] = "looks_like_rd_total"
    out = build_reference_opinion(
        code="300328",
        year=2023,
        name="宜安科技",
        checker={
            "是否阻断": False,
            "待人工": [
                {
                    "名称": "摊销疑似抽成研发投入合计",
                    "说明": "未采信",
                    "是否通过": False,
                    "处理": "待人工",
                }
            ],
        },
        restate=rest,
    )
    assert out["status"] == "degraded"
    text = out["text"]
    assert "摊销未采信" in text
    assert "未加入还原" in text
    assert "加回摊销10,369.8万元" not in text
    assert "结论降级" in text


def test_degraded_when_two_grant_measures_pending():
    rest = _complete_restate()
    out = build_reference_opinion(
        code="688000",
        year=2023,
        name="示例科技",
        checker={
            "是否阻断": False,
            "结论已核对": False,
            "待人工": [
                {
                    "名称": "两套政府补助口径",
                    "说明": "不一致",
                    "是否通过": False,
                    "处理": "待人工",
                }
            ],
        },
        restate=rest,
    )
    assert out["status"] == "degraded"
    assert "不得写成已核对通过" in out["text"]
    assert "试算" in out["text"]

