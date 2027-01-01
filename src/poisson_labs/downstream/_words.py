"""The lab's sentences and lists for one of poisson-graph's documents.

Both are worked out from the document poisson-graph wrote, read back as plain values, so they can
say nothing the document does not. The lab computes no count: every number here is one of
poisson-graph's.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from datetime import UTC, datetime
from typing import Any

from . import _sentences as text
from ._objects import ITEM_STRING_CAP, LIST_CAP, Line, Lists, NameList, Words

#: poisson-graph's own stand-in for "this setup file was never accepted".
STAND_IN = "1970-01-01T00:00:00Z"

_UNKNOWN_REASONS = (
    "no_runs",
    "too_few_runs",
    "stale",
    "not_observed",
    "undeclared_tool",
    "stale_map",
    "dead_end",
    "unmatched_path",
)
_STATUSES_WITH_A_LINE = ("dead_end", "pending_only", "no_path")
_READS_GIT = ("working_tree", "pull_request")


# --- the subject and the headline ---------------------------------------------------------------


def _subject(doc: Mapping[str, Any]) -> tuple[str, bool]:
    """The subject, and whether it is one thing."""
    ask = doc["asked"]["ask"]
    if ask == "files":
        given = doc["asked"]["files"]["given"]
        if given == 1:
            return text.FILES_SUBJECT_ONE, True
        return text.FILES_SUBJECT_MORE.format(n=given), False
    return text.SUBJECTS[ask], ask != "working_tree"


def _headline(doc: Mapping[str, Any]) -> str:
    """The first headline that holds, tried in order."""
    asked, counts = doc["asked"], doc["counts"]
    subject, single = _subject(doc)
    scenarios = counts["scenarios"]
    of_scenarios = {
        "n": scenarios["total"],
        "reached": scenarios["reached"],
        "not_seen": scenarios["not_seen"],
        "unknown": scenarios["unknown"],
    }
    if asked["ask"] == "files" and counts["files"]["placed"] == 0:
        return text.fill(text.H1, one=asked["files"]["given"] == 1)
    # A file in a repo the setup file does not describe is "not known" unless the walk still
    # connects: the headline is then never "no path to the agent".
    if counts["unmatched_no_node"] > 0 and (counts["changed"] == 0 or not counts["connected"]):
        return text.fill(
            text.H2,
            n=counts["unmatched_no_node"],
            **{"subject, lower case": subject[0].lower() + subject[1:], "es": "es" if single else ""},
        )
    if counts["changed"] == 0 and counts["not_on_map"] > 0:
        return text.H3
    if counts["changed"] == 0 and counts["unmatched_paths"] == 0:
        return text.H4_PULL_REQUEST if asked["ask"] == "pull_request" else text.H4_WORKING_TREE
    if counts["connected"]:
        if counts["changed"] == 0:
            return text.fill(
                text.H5_NO_PART, Subject=subject, s="s" if single else "", **of_scenarios
            )
        return text.fill(
            text.H5,
            Subject=subject,
            es="es" if single else "",
            kinds=text.kinds_reached(counts["reaches"]),
            **of_scenarios,
        )
    return text.fill(text.H6, n=counts["changed"], Subject=subject, s="s" if single else "")


# --- what recorded runs did not show ------------------------------------------------------------


def _day(moment: Any) -> str | None:
    """The UTC day of a time poisson-graph wrote."""
    try:
        at = datetime.fromisoformat(str(moment).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (at if at.tzinfo else at.replace(tzinfo=UTC)).astimezone(UTC).date().isoformat()


def not_seen_of(doc: Mapping[str, Any], among: Collection[str] | None = None) -> dict[str, Any] | None:
    """The scenarios recorded runs did not show reaching the change: their ids, how many
    conversations those runs were, and the UTC days of the first and the last. `None` when there
    is none. The figures are of those scenarios and of no other. `among` asks it of some alone."""
    rows = [row for row in doc["walk"]["scenarios"] if row["outcome"] == "not_seen" and (among is None or row["scenario"] in among)]
    if not rows:
        return None
    ids = {row["scenario"] for row in rows}
    held = [row for row in doc["map"]["scenarios"] if row["scenario"] in ids]
    first = [day for row in held if (day := _day(row["since"])) is not None]
    last = [day for row in rows if (day := _day(row["last_at"])) is not None]
    end = max(last, default=None)
    return {
        "scenarios": [row["scenario"] for row in rows],
        "conversations": sum(row["runs"] for row in rows),
        "first_day": min(first, default=end),
        "last_day": end,
    }


def _days(seen: Mapping[str, Any]) -> str:
    """One day, or the first and the last."""
    first, last = seen["first_day"], seen["last_day"]
    return last if first == last else f"{first} to {last}"


# --- the lines ----------------------------------------------------------------------------------


def _in_the_change(doc: Mapping[str, Any], setup_file: str | None) -> bool:
    """Whether the setup file can be among the files a working tree's change is made of. git lists
    each: one on no part of the map is in the document by its path, and one on a part is not named
    there, so a part whose paths may hold it leaves the question open. A file git was told to
    leave out is in no change, whatever the commit's tables were. `setup_file` is its path in its
    checkout, `None` where that is not known."""
    asked, given = doc["asked"], doc["walk"]["input"]
    if asked["ask"] != "working_tree" or setup_file is None or asked["home"] is None:
        return True
    listed = given["unmatched_paths"]
    if listed is None or f"{asked['home']}:{setup_file}" in listed:
        return True
    return any(
        setup_file == path or setup_file.startswith(path.rstrip("/") + "/") or any(ch in path for ch in "*?[")
        for node in doc["map"]["nodes"]
        if node.get("repo") == asked["home"]
        for path in node.get("paths") or ()
    )


def _lines(doc: Mapping[str, Any], *, setup_changed: bool, setup_file: str | None = None) -> list[Line]:
    asked, counts, layer, walk = doc["asked"], doc["counts"], doc["layer"], doc["walk"]
    reads_git = asked["ask"] in _READS_GIT
    out: list[Line] = []

    def say(about: str, **slots: Any) -> None:
        sentence, then = text.LINES[about]
        out.append(Line(about=about, sentence=text.fill(sentence, **slots), next=then))

    def some(about: str, n: int) -> None:
        if n > 0:
            say(about, n=n)

    def not_looked_at(reason: str) -> int:
        if not reads_git:
            return 0
        return sum(
            1 for repo in asked["repos"] if not repo["looked_at"] and repo["reason"] == reason
        )

    # What makes this not the whole answer comes first.
    some("repo_not_described", counts["unmatched_no_node"])
    some("unplaced", counts["files"]["repo_unknown"])
    some("not_looked_at_not_known", not_looked_at("not_known"))
    some("not_looked_at_not_a_checkout", not_looked_at("not_a_checkout"))
    if asked["ask"] == "pull_request":
        some("not_looked_at_other_repo", not_looked_at("other_repo"))

    # Then what the answer covers and how far its counts go.
    for reason in ("no_match", "other_environment"):
        some(
            f"not_on_map_{reason}",
            sum(1 for one in walk["not_on_map"] if one["reason"] == reason),
        )
    if counts["core"]:
        say("core")
    some("reached", counts["scenarios"]["reached"])
    unseen = not_seen_of(doc)
    if unseen is not None:
        say(
            "not_seen",
            n=len(unseen["scenarios"]),
            conversations=text.counted(unseen["conversations"], "conversations"),
            days=_days(unseen),
        )
    by_reason = counts["scenarios"]["unknown_by_reason"]
    for reason in _UNKNOWN_REASONS:
        some(f"unknown_{reason}", by_reason.get(reason, 0))
    for status in _STATUSES_WITH_A_LINE:
        some(f"status_{status}", counts["statuses"].get(status, 0))
    some("unmatched_in_described", counts["unmatched_paths"] - counts["unmatched_no_node"])
    if layer["state"] == "none":
        say("layer_none")
    elif layer["state"] == "read":
        if layer["runs"] == 0:
            say("layer_empty")
        else:
            say("layer_read", n=layer["runs"], since=layer["since"], last_at=layer["last_at"])
    elif layer["state"] == "in_map":
        say("layer_in_map")
    if layer["state"] == "read" and not layer["core_changed_at_known"]:
        say("core_time_unknown")
    if layer["core_changed_at_from"] == "given":
        say("core_time_now")
    if (
        asked["ask"] == "working_tree"
        and asked["since"] is not None
        and counts["repos"]["looked_at"] > 1
    ):
        say("since_home_only")
    if asked["ask"] == "pull_request" and asked["base_from"] == "default":
        say("base_default")
    if walk["input"]["declaration_changed"] and _in_the_change(doc, setup_file):
        say("declaration_changed", one=asked["declaration_from"] != "head")
    accepted = asked["as_of"] != STAND_IN
    if accepted and setup_changed:
        say("setup_changed")
    if not accepted:
        say("setup_not_accepted")
    return out


def words_of(doc: Mapping[str, Any], *, setup_changed: bool, setup_file: str | None = None) -> Words:
    """The headline and the lines for one of poisson-graph's documents."""
    lines = _lines(doc, setup_changed=setup_changed, setup_file=setup_file)
    return Words(
        whole=not any(line.about in text.NOT_WHOLE for line in lines),
        headline=_headline(doc),
        lines=tuple(lines),
    )


# --- the lists ----------------------------------------------------------------------------------


def _too_long(value: Any) -> bool:
    if isinstance(value, str):
        return len(value) > ITEM_STRING_CAP
    if isinstance(value, Mapping):
        return any(_too_long(held) for held in value.values())
    if isinstance(value, (list, tuple)):
        return any(_too_long(held) for held in value)
    return False


def _capped(items: list[dict[str, Any]]) -> NameList:
    """At most `LIST_CAP` items in their own order. An item that holds a string longer than
    `ITEM_STRING_CAP` is left out, and everything left out is counted."""
    kept = [item for item in items if not _too_long(item)][:LIST_CAP]
    return NameList(items=tuple(kept), left_out=len(items) - len(kept))


def lists_of(doc: Mapping[str, Any]) -> Lists:
    """The lists of names for one of poisson-graph's documents, in the walk's own order."""
    asked, walk = doc["asked"], doc["walk"]
    kind = {node["id"]: node["kind"] for node in doc["map"]["nodes"]}

    changed: list[dict[str, Any]] = []
    seen: set[str] = set()
    for entry in walk["changed"]:
        if entry["node"] not in seen:
            seen.add(entry["node"])
            changed.append({"node": entry["node"], "status": entry["status"]})

    scenarios: list[dict[str, Any]] = []
    for row in walk["scenarios"]:
        # Reached because the change is on every run's path, with no run counted: the counts
        # are not known, and are never written as zero.
        no_count = row["reason"] == "core" and row["runs"] == 0
        scenarios.append(
            {
                "scenario": row["scenario"],
                "outcome": row["outcome"],
                "reason": row["reason"],
                "runs": None if no_count else row["runs"],
                "reaching": None if no_count else row["reaching"],
            }
        )

    described = {repo["repo"]: repo["holds_node"] for repo in asked["repos"]}
    unmatched = [
        {"path": path, "repo_described": bool(described.get(path.split(":", 1)[0], False))}
        for path in (walk["input"]["unmatched_paths"] or [])
    ]

    reads_git = asked["ask"] in _READS_GIT
    declared = doc["declared"] or {}
    return Lists(
        changed=_capped(changed),
        reaches=_capped(
            [
                {"node": entry["node"], "kind": kind.get(entry["node"])}
                for entry in walk["downstream"]
                if entry["node"] not in seen
            ]
        ),
        scenarios=_capped(scenarios),
        not_on_map=_capped(
            [
                {"name": one["name"], "reason": one["reason"], "nearest": tuple(one["nearest"])}
                for one in walk["not_on_map"]
            ]
        ),
        unmatched_paths=_capped(unmatched),
        not_looked_at=_capped(
            [
                {"repo": repo["repo"], "reason": repo["reason"]}
                for repo in asked["repos"]
                if reads_git and not repo["looked_at"]
            ]
        ),
        unplaced=_capped([{"position": one["position"]} for one in asked["unplaced"]]),
        declared=_capped(
            [
                {"node": entry["node"], "cited": tuple(declared[entry["node"]])}
                for entry in changed
                if entry["node"] in declared
            ]
        ),
    )
