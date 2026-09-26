"""核对器待人工说明应为中文书面语。"""

from __future__ import annotations

from profit_restate.checker import (
    blocked_from_checker_dict,
    check_pipeline,
    item_name,
    pending_from_checker_dict,
)


def test_grant_projects_pending_is_chinese():
    report = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1e6,
            "S_nr_page": 10,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "grant_projects": [],
        },
        restate_ok=True,
    )
    pending = report.pending_human
    assert pending
    names = " ".join(i.name for i in pending)
    details = " ".join(i.detail for i in pending)
    assert "项目级政府补助清单" in names
    assert "grant_projects" not in names
    assert "project-level" not in details
    assert "pending human" not in details
    assert "需人工" in details


def test_two_measures_pending_is_chinese():
    report = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1_000_000.0,
            "S_nr_page": 10,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "pl_grant_total_yuan": 2_000_000.0,
            "grant_projects": [{"name": "某项", "amount_yuan": 1.0, "page": 1}],
        },
        restate_ok=True,
    )
    hit = [i for i in report.pending_human if i.name == "两套政府补助口径"]
    assert hit
    assert "不作改数凑平" in hit[0].detail
    assert "S_nr" not in hit[0].detail
    assert "≠" not in hit[0].detail



def test_to_dict_uses_chinese_keys():
    report = check_pipeline(
        totals={"P": 1e8, "R": 5e8, "E": 1e7},
        footnote={
            "S_nr_yuan": 1e6,
            "S_nr_page": 10,
            "C_yuan": 0.0,
            "C_page": 20,
            "A_yuan": 0.0,
            "grant_projects": [],
        },
        restate_ok=True,
    )
    d = report.to_dict()
    assert "待人工" in d
    assert "是否阻断" in d
    assert "核对项" in d
    assert "pending_human" not in d
    assert "blocked" not in d
    assert "items" not in d
    assert d["是否阻断"] is False
    assert d["待人工"]
    item = d["待人工"][0]
    assert set(item) >= {"名称", "是否通过", "说明", "处理"}
    assert item["处理"] == "待人工"
    assert "pending_human" not in item
    # 核对项中处理映射
    actions = {i["处理"] for i in d["核对项"]}
    assert "通过" in actions
    assert "待人工" in actions


def test_legacy_checker_dict_fallback():
    legacy = {
        "items": [{"name": "x", "ok": False, "detail": "d", "action": "pending_human"}],
        "pending_human": [
            {"name": "项目级政府补助清单", "ok": False, "detail": "需人工", "action": "pending_human"}
        ],
        "blocked": True,
    }
    pending = pending_from_checker_dict(legacy)
    assert blocked_from_checker_dict(legacy) is True
    assert item_name(pending[0]) == "项目级政府补助清单"

    modern = {
        "核对项": [{"名称": "x", "是否通过": False, "说明": "d", "处理": "待人工"}],
        "待人工": [{"名称": "资本化摊销", "是否通过": False, "说明": "未披露", "处理": "待人工"}],
        "是否阻断": False,
    }
    pending2 = pending_from_checker_dict(modern)
    assert blocked_from_checker_dict(modern) is False
    assert item_name(pending2[0]) == "资本化摊销"
