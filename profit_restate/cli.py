"""CLI: python -m profit_restate run|show CODE YEAR"""

from __future__ import annotations

import argparse
import json
import sys

from profit_restate.checker import (
    blocked_from_checker_dict,
    item_name,
    pending_from_checker_dict,
)
from profit_restate.paths import OUT
from profit_restate.pipeline import run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="profit-restate", description="Profit restate local CLI (agent extract requires API key)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="Fetch, extract, restate, export workpaper")
    p_run.add_argument("code")
    p_run.add_argument("year", type=int)
    p_run.add_argument("--force-fetch", action="store_true")

    p_show = sub.add_parser("show", help="Print existing workpaper markdown")
    p_show.add_argument("code")
    p_show.add_argument("year", type=int)

    args = parser.parse_args(argv)

    if args.cmd == "run":
        try:
            payload = run(args.code, args.year, force_fetch=args.force_fetch)
        except Exception as exc:  # noqa: BLE001 — surface a concise Chinese CLI error
            print(str(exc), file=sys.stderr)
            return 1
        checker = payload["checker"]
        print(json.dumps({
            "证券代码": payload["code"],
            "年份": payload["year"],
            "结果说明文件": payload["workpaper_md"],
            "是否阻断": blocked_from_checker_dict(checker),
            "待人工项": [item_name(i) for i in pending_from_checker_dict(checker)],
            "还原利润_元": (payload.get("restate") or {}).get("P_star"),
            "D_S": (payload.get("restate") or {}).get("D_S"),
            "D_S_R": (payload.get("restate") or {}).get("D_S_R"),
        }, ensure_ascii=False, indent=2))
        return 1 if blocked_from_checker_dict(checker) else 0

    if args.cmd == "show":
        path = OUT / f"{args.code}_{args.year}_workpaper.md"
        if not path.exists():
            print(f"missing {path}", file=sys.stderr)
            return 1
        print(path.read_text(encoding="utf-8"))
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
