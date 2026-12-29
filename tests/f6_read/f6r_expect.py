"""What F5 says of the same documents: the test's own reading of the stand-in server, worded by
`poisson_labs.words` in the test's process, for the MCP server's answers to be held against.

Each function asks the stand-in server what a tool would ask it (through `Lab.direct`, which
leaves no trace in the server's record) and calls the F5 function for that kind of answer, in
the reference form (`names=False`) or the chat's (`names=True`).
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from f6r_support import Lab


def lab_words() -> Any:
    import poisson_labs.words as words

    return words


def q(name: str) -> str:
    return quote(name, safe="")


def comparison(lab: Lab, name: str) -> tuple[bytes, dict[str, Any]]:
    return lab.direct(f"/comparisons/{q(name)}")


def verdict(lab: Lab, name: str, *, names: bool = False) -> Any:
    _, o33 = comparison(lab, name)
    _, o35 = lab.direct(f"/comparisons/{q(name)}/check")
    _, o44 = lab.direct(f"/comparisons/{q(name)}/rows")
    return lab_words().verdict(o33, names=names, check=o35, flips=o44)


def change(lab: Lab, name: str, *, earlier: list[Any], names: bool = False) -> Any:
    """`verdict` with what the changes before this one say beside it, newest first."""
    _, o33 = comparison(lab, name)
    _, o35 = lab.direct(f"/comparisons/{q(name)}/check")
    return lab_words().change(o33, names=names, check=o35, earlier=earlier)


def the_step(side: dict[str, Any]) -> tuple[int | None, int, int]:
    """The step with the most conversations that ended there without resolving, the earliest on
    a tie; how many; and how many did not resolve in all."""
    steps = (side.get("where") or {}).get("steps") or []
    died = [(one["ends"]["died"], one["step"]) for one in steps]
    total = sum(count for count, _ in died)
    if not total:
        return None, 0, 0
    most = max(count for count, _ in died)
    return min(step for count, step in died if count == most), most, total


def worth(lab: Lab, run: str, scenario: str | None, step: int) -> dict[str, Any] | None:
    """The conversation worth opening, by the tools' rule: the first by seed of the run's rows
    for the scenario that ended at the step without resolving."""
    rows = [r for r in lab.world.rows.get(run, []) if (scenario is None or r["scenario"] == scenario)
            and r["outcome"] != "resolved" and lab.world.ended.get(r["id"]) == step - 1]
    return min(rows, key=lambda r: r["seed"]) if rows else None


def where(lab: Lab, *, change: str | None = None, run: str | None = None, scenario: str | None = None,
          chosen: str | None = None, hazard_ratio: str | None = None, names: bool = False) -> tuple[Any, dict[str, Any], dict[str, Any] | None]:
    """F5's where answer, the O36 or O37 document it was built from, and the row worth opening."""
    query: dict[str, str] = {}
    if scenario is not None:
        query["scenario"] = scenario
    if hazard_ratio is not None:
        query["max_mde_hr"] = hazard_ratio
    o33 = None
    if change is not None:
        _, o33 = comparison(lab, change)
        path, read = f"/comparisons/{q(change)}/where", o33["runs"]["after"]["name"]
    else:
        assert run is not None
        path, read = f"/runs/{q(run)}/where", run
    _, doc = lab.direct(path, **query)
    side = doc["after"] if change is not None else doc
    step, _, total = the_step(side) if side["captured"] else (None, 0, 0)
    held = None
    if step is not None and total:
        row = worth(lab, read, scenario, step)
        if row is not None:
            _, doc = lab.direct(path, **query, timings_of=f"{row['config_hash']}:{row['replicate']}")
            pair = None
            if change is not None:
                _, pairs = lab.direct(f"/comparisons/{q(change)}/rows", scenario=row["scenario"])
                pair = next((p for p in pairs["items"] if p["seed"] == row["seed"] and p["scenario"] == row["scenario"]), None)
            held = {"row": row, "pair": pair}
    answer = lab_words().where(doc, comparison=o33, chosen=chosen, worth=held, scenario=scenario, names=names)
    return answer, doc, None if held is None else held["row"]


def systems(lab: Lab, *, names: bool = False) -> Any:
    _, o6 = lab.direct("/systems")
    return lab_words().systems(o6, names=names)


def said(answer: Any) -> list[str]:
    return [line.text for line in answer.lines]
