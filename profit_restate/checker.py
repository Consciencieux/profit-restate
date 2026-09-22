"""Code gate: never let the model reconcile amounts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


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
        return {
            "items": [i.__dict__ for i in self.items],
            "pending_human": [i.__dict__ for i in self.pending_human],
            "blocked": self.blocked,
        }


def check_pipeline(
    *,
    totals: dict,
    footnote: dict,
    restate_ok: bool,
) -> CheckReport:
    """
    Rules:
    - Missing required totals → block
    - S_nr missing → pending_human (or block if no fallback)
    - P&L grant total vs S_nr differ → pending_human note, NOT force-equal
    - Project-level grant list absent → pending_human
    - A missing when C>0 → pending_human, A defaults to 0 for trial calc only
    """
    rep = CheckReport()

    for k in ("P", "R", "E"):
        if totals.get(k) is None:
            rep.items.append(
                CheckItem(k, False, f"direct-read missing {k}", "block")
            )
        else:
            rep.items.append(CheckItem(k, True, f"{k}={totals[k]}", "pass"))

    s_nr = footnote.get("S_nr_yuan")
    if s_nr is None:
        rep.items.append(
            CheckItem("S_nr", False, "non-recurring grant not extracted", "block")
        )
    else:
        rep.items.append(
            CheckItem(
                "S_nr",
                True,
                f"S_nr={s_nr} page={footnote.get('S_nr_page')}",
                "pass",
            )
        )

    c = footnote.get("C_yuan")
    if c is None:
        rep.items.append(
            CheckItem("C", False, "capitalization C not found; treat as pending", "pending_human")
        )
    else:
        rep.items.append(CheckItem("C", True, f"C={c} page={footnote.get('C_page')}", "pass"))

    a = footnote.get("A_yuan")
    if c and c > 0 and a is None:
        rep.items.append(
            CheckItem(
                "A",
                False,
                "C>0 but amortization A not separately disclosed; trial A=0",
                "pending_human",
            )
        )
    else:
        rep.items.append(
            CheckItem("A", True, f"A={a if a is not None else 0}", "pass")
        )

    pl_total = footnote.get("pl_grant_total_yuan")
    if s_nr is not None and pl_total is not None:
        if abs(pl_total - s_nr) > 1.0:
            rep.items.append(
                CheckItem(
                    "grant_two_measures",
                    True,
                    (
                        f"P&L grant total {pl_total} ≠ non-recurring S_nr {s_nr}; "
                        "list both, do not reconcile"
                    ),
                    "pending_human",
                )
            )
        else:
            rep.items.append(
                CheckItem("grant_two_measures", True, "two measures equal", "pass")
            )

    projects = footnote.get("grant_projects")
    if not projects:
        rep.items.append(
            CheckItem(
                "grant_projects",
                False,
                "project-level grant list not in note (or not extracted); pending human",
                "pending_human",
            )
        )
    else:
        rep.items.append(
            CheckItem("grant_projects", True, f"{len(projects)} projects", "pass")
        )

    if not restate_ok:
        rep.items.append(CheckItem("restate", False, "restate inputs incomplete", "block"))
    else:
        rep.items.append(CheckItem("restate", True, "inputs complete", "pass"))

    return rep
