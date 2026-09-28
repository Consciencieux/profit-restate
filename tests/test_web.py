"""Web UI helpers: pairing, summary units, old JSON flags, path safety (no Gradio server)."""

from __future__ import annotations

import json

import pytest

from profit_restate.web import (
    conclusion_for_summary,
    delete_result_pair,
    list_hint_text,
    list_out_choices,
    normalize_result_stem,
    overwrite_block_reason,
    parse_code_year_from_stem,
    parse_inputs,
    plan_or_delete,
    status_line,
    summary_from_files,
    summary_from_payload,
    summary_markdown,
)


def test_parse_inputs():
    assert parse_inputs("", 2023)[2] == "请填写证券代码。"
    assert parse_inputs("688696", None)[2] == "请填写有效年份。"
    assert parse_inputs("688696", "x")[2] == "请填写有效年份。"
    assert parse_inputs("688696", 1980)[2] == "年份超出合理范围。"
    code, year, err = parse_inputs("688696", 2023.0)
    assert (code, year, err) == ("688696", 2023, None)


def test_normalize_stem_strips_dirs_and_suffix():
    assert normalize_result_stem("688696_2023_workpaper.md") == "688696_2023_workpaper"
    assert normalize_result_stem("688696_2023_workpaper") == "688696_2023_workpaper"
    assert normalize_result_stem("../688696_2023_workpaper.json") == "688696_2023_workpaper"
    assert normalize_result_stem("") is None
    assert parse_code_year_from_stem("688696_2023_workpaper") == ("688696", 2023)


def test_list_pairs_one_row_per_stem(tmp_path, monkeypatch):
    monkeypatch.setattr("profit_restate.web.results.OUT", tmp_path)
    (tmp_path / "688696_2023_workpaper.md").write_text("# md", encoding="utf-8")
    (tmp_path / "688696_2023_workpaper.json").write_text(
        json.dumps(
            {
                "name": "极米科技",
                "code": "688696",
                "year": 2023,
                "checker": {"结论已核对": False, "是否阻断": False, "待人工": []},
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "300328_2023_workpaper.md").write_text("# md2", encoding="utf-8")
    choices = list_out_choices()
    values = [v for _, v in choices]
    assert values.count("688696_2023_workpaper") == 1
    assert "300328_2023_workpaper" in values
    assert len(choices) == 2
    label = next(lbl for lbl, v in choices if v == "688696_2023_workpaper")
    assert "极米科技" in label
    assert "688696" in label
    assert "2023年报" in label
    code_only = next(lbl for lbl, v in choices if v == "300328_2023_workpaper")
    assert "300328 2023年报" in code_only


def test_delete_pair_only_in_out(tmp_path, monkeypatch):
    monkeypatch.setattr("profit_restate.web.results.OUT", tmp_path)
    md = tmp_path / "688696_2023_workpaper.md"
    js = tmp_path / "688696_2023_workpaper.json"
    md.write_text("md", encoding="utf-8")
    js.write_text("{}", encoding="utf-8")
    assert delete_result_pair("../etc/passwd") == []
    assert md.is_file() and js.is_file()
    removed = delete_result_pair("688696_2023_workpaper")
    assert set(removed) == {md.name, js.name}
    assert not md.exists() and not js.exists()


def test_old_json_conclusion_not_guessed_true(tmp_path):
    checker_old = {"items": [], "blocked": False}  # no 结论已核对 → 未知
    assert conclusion_for_summary(checker_old, live=False) == "未知（旧结果）"
    checker_new = {"是否阻断": False, "结论已核对": False, "待人工": []}
    assert conclusion_for_summary(checker_new, live=False) is False
    md = tmp_path / "600196_2025_workpaper.md"
    js = tmp_path / "600196_2025_workpaper.json"
    md.write_text("# old", encoding="utf-8")
    js.write_text(
        json.dumps(
            {
                "name": "600196",
                "checker": checker_old,
                "restate": {"P_star": 89_700_431_439.1, "D_S": 0.03},
            }
        ),
        encoding="utf-8",
    )
    summary = summary_from_files("600196", 2025, md, js)
    assert summary["结论已核对"] == "未知（旧结果）"
    assert summary["还原利润"] == "8,970,043.1万元"
    assert summary["D_S"] == "3.0%"


def test_live_summary_formats_units():
    payload = {
        "code": "688696",
        "year": 2023,
        "name": "极米科技",
        "checker": {
            "是否阻断": False,
            "结论已核对": False,
            "待人工": [{"名称": "资本化摊销"}],
        },
        "restate": {"P_star": -12_453_886.709999997, "D_S": 1.4119, "D_S_R": 0.012, "kappa": 0.0, "rho_star": 0.107},
        "totals": {"P": 30_233_123.8},
        "workpaper_md": "/tmp/x.md",
        "workpaper_json": "/tmp/x.json",
        "synthesis": "试算",
        "quality_review": "审查",
    }
    summary = summary_from_payload(payload)
    assert summary["还原利润"] == "-1,245.4万元"
    assert summary["D_S"] == "141.2%"
    assert "还原利润_元" not in summary
    assert "简要参考意见" not in summary
    assert summary["待人工核验"] == ["资本化摊销"]
    md = summary_markdown(summary)
    assert "极米科技（688696）" in md
    assert "-1,245.4万元" in md
    assert "待人工核验：资本化摊销" in md
    assert "待人工：" not in md.replace("待人工核验", "")
    assert "$D_S$" not in md
    assert "D_S" not in md
    assert "kappa" not in md
    assert "rho_star" not in md
    assert r"$\kappa$" not in md
    assert "综合判断" not in md
    assert "盈利质量审查" not in md
    assert "试算" not in md


def test_summary_pending_includes_kind_prefix():
    payload = {
        "code": "688696",
        "year": 2023,
        "name": "极米科技",
        "checker": {
            "是否阻断": False,
            "结论已核对": False,
            "待人工": [
                {
                    "名称": "资本化摊销",
                    "是否通过": False,
                    "说明": "年报口径：有资本化但未披露摊销。",
                    "处理": "待人工",
                },
                {
                    "名称": "本期资本化缺页码",
                    "是否通过": False,
                    "说明": "抽取未完成：金额有数但缺页码。",
                    "处理": "待人工",
                },
            ],
        },
        "restate": {"P_star": 1_000_000.0},
        "workpaper_md": "/tmp/x.md",
        "workpaper_json": "/tmp/x.json",
    }
    summary = summary_from_payload(payload)
    assert summary["待人工核验"] == ["年报口径：资本化摊销", "抽取未完成：本期资本化缺页码"]
    md = summary_markdown(summary)
    assert "年报口径：资本化摊销" in md
    assert "抽取未完成：本期资本化缺页码" in md
    assert "待人工核验：" in md
    assert "$D_S$" not in md



def test_overwrite_and_two_step_delete(tmp_path, monkeypatch):
    monkeypatch.setattr("profit_restate.web.results.OUT", tmp_path)
    (tmp_path / "688696_2023_workpaper.md").write_text("# md", encoding="utf-8")
    assert overwrite_block_reason("688696", 2023, False)
    assert overwrite_block_reason("688696", 2023, True) is None
    assert overwrite_block_reason("000000", 2099, False) is None
    msg, pending, removed = plan_or_delete("688696_2023_workpaper", None)
    assert "再点一次" in msg and pending == "688696_2023_workpaper" and removed == []
    msg, pending, removed = plan_or_delete("688696_2023_workpaper", pending)
    assert "已删除" in msg and pending is None and removed
    assert list_hint_text(0) == "还没有结果。分析完成后会列在这里。"
    assert "选中一项即可打开" in list_hint_text(2)
    assert "删除所选结果" not in list_hint_text(2)
    assert status_line("请填写证券代码。") == "请填写证券代码。"
    assert status_line("【配置】未配置 OPENAI_API_KEY") == "【配置】未配置 OPENAI_API_KEY"
    assert status_line("boom") == "出错：boom"


def test_run_progress_covers_status_only():
    pytest.importorskip("gradio")
    from profit_restate.web import build_app

    demo = build_app()
    run_fns = [
        fn
        for fn in demo.fns.values()
        if getattr(fn, "fn", None) is not None and getattr(fn.fn, "__name__", "") == "do_run"
    ]
    assert len(run_fns) == 1
    run_fn = run_fns[0]
    assert run_fn.show_progress == "full"
    assert run_fn.show_progress_on is not None
    assert [c.elem_id for c in run_fn.show_progress_on] == ["run-status"]

    labels = [
        getattr(block, "value", None)
        for block in demo.blocks.values()
    ]
    assert "开始分析" in labels
    assert "删除所选结果" in labels
    assert "查看已有结果" not in labels
    assert "打开所选结果" not in labels

    field_labels = [
        getattr(block, "label", None)
        for block in demo.blocks.values()
    ]
    assert "报告期年份" in field_labels
    assert "年份" not in field_labels
    assert any(
        isinstance(lbl, str) and "报告期年份" in lbl for lbl in field_labels
    )

    busy_fns = [
        fn
        for fn in demo.fns.values()
        if getattr(fn, "fn", None) is not None
        and getattr(fn.fn, "__name__", "") == "_busy_ui"
    ]
    assert len(busy_fns) == 1
    busy_out_ids = [getattr(c, "elem_id", None) for c in busy_fns[0].outputs]
    assert "saved-results" in busy_out_ids
    assert "run-status" in busy_out_ids


def test_summary_shows_sensitivity_when_material():
    payload = {
        "code": "688696",
        "year": 2025,
        "name": "极米科技",
        "checker": {"是否阻断": False, "结论已核对": True, "待人工": []},
        "restate": {
            "P": 133_170_331.94,
            "S_nr": 22_872_811.93,
            "S_pl": 91_501_456.78,
            "P_star": 110_297_520.01,
            "D_S": 0.171756,
            "D_pl": 0.687101,
            "P_star_pl": 41_668_875.16,
        },
        "workpaper_md": "/tmp/x.md",
        "workpaper_json": "/tmp/x.json",
    }
    summary = summary_from_payload(payload)
    assert summary["显示敏感性对照"] is True
    assert summary["计入损益补助占利润"] == "68.7%"
    md = summary_markdown(summary)
    assert "敏感性对照：计入损益补助占利润 68.7%" in md
    assert "对照利润 4,166.9万元（不改变还原）" in md


def test_summary_hides_sensitivity_when_low():
    payload = {
        "code": "600196",
        "year": 2025,
        "checker": {"是否阻断": False, "结论已核对": True, "待人工": []},
        "restate": {
            "P": 5_111_983_263.87,
            "S_nr": 154_940_119.96,
            "S_pl": 169_802_882.70,
            "P_star": 3_880_316_288.21,
            "D_pl": 0.033217,
            "P_star_pl": 3_865_453_525.47,
        },
        "workpaper_md": "/tmp/x.md",
        "workpaper_json": "/tmp/x.json",
    }
    summary = summary_from_payload(payload)
    assert summary["显示敏感性对照"] is False
    md = summary_markdown(summary)
    assert "敏感性对照" not in md
