"""The fixed sentences of the downstream layer, held word for word, and what an answer must say.

`HEADLINES`, `LINES` and `REFUSALS` are the tables of sentences, in this notation (F7.23's
fixture):

- `{n things}` is a count and its noun, the noun in the plural unless the count is 1.
- `{a|b}` is the first form for a count of 1 and the second otherwise.
- `{name}` is one of the few named slots: the subject, the kinds, a count, a time, a count of
  conversations, one UTC day or a first and a last.

`expected_words` and `expected_lists` work out, from DWN1's own document and nothing else, the
words and the lists F7 must return for it. They are the tests' own reading of the lists and the
sentences, and share no code with the lab.

Nothing here imports `poisson_labs`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

LIST_CAP = 40
ITEM_STRING_CAP = 256
STAND_IN = "1970-01-01T00:00:00Z"

# --- the nouns -----------------------------------------------------------------------------------

#: plural to singular, for every noun a `{n things}` slot ends with.
NOUNS = {
    "scenarios": "scenario",
    "files": "file",
    "repos": "repo",
    "parts": "part",
    "names": "name",
    "runs": "run",
    "changes": "change",
    "conversations": "conversation",
}

#: The ten kinds of part in poisson-graph's order: DWN1's key, the noun, its plural.
KINDS = (
    ("agent", "agent", "agents"),
    ("service", "service", "services"),
    ("job", "job", "jobs"),
    ("channel", "channel", "channels"),
    ("shared", "shared part", "shared parts"),
    ("memory", "memory store", "memory stores"),
    ("index", "index", "indexes"),
    ("model", "model", "models"),
    ("prompt", "prompt", "prompts"),
    ("tool", "tool", "tools"),
)

# --- the subject ----------------------------------------------------------------------------------

#: A `files` question's subject is "This file" for one entry given and "These {n} files" for more.
SUBJECTS = {
    "node": "This part",
    "working_tree": "The uncommitted changes",
    "pull_request": "This pull request",
}
FILES_SUBJECT_ONE = "This file"
FILES_SUBJECT_MORE = "These {n} files"

# --- the headline ---------------------------------------------------------------------------------
# `{es}` and `{s}` follow the subject: they are there when the subject is one thing.

HEADLINES = {
    "H1": (
        "What {this file reaches|these files reach} is not known: {it lies|they lie} in no repo "
        "Poisson has been told about on this machine."
    ),
    "H2": (
        "What {subject, lower case} reach{es} is not known: {n files} changed in a repo that "
        "poisson.toml does not describe."
    ),
    "H3": "That name is not on the map.",
    "H4_working_tree": "Nothing has changed in the repos Poisson read.",
    "H4_pull_request": "This pull request changes no file.",
    "H5": (
        "{Subject} reach{es} {kinds}. Of {n scenarios}: {reached} reached, {not_seen} not seen "
        "in recorded runs, {unknown} not known."
    ),
    "H5_no_part": (
        "{Subject} change{s} no part of the map. Of {n scenarios}: {reached} reached, "
        "{not_seen} not seen in recorded runs, {unknown} not known."
    ),
    "H6": (
        "{Subject} change{s} {n parts} of the map, and the map shows no path from {it|them} "
        "to the agent."
    ),
}
NO_OTHER_PART = "no other part"

# --- the lines, in the order they come ------------------------------------------------------------

HERE_COMMAND = "poisson mcp install --here NAME"
REPO_COMMAND = "poisson mcp install --repo NAME=FOLDER"
ACCEPT_COMMAND = "poisson mcp install --accept"
INSTALL_COMMAND = "poisson mcp install"

#: about word: (sentence, next). The first five say the answer is not whole: any of them makes
#: `whole` false.
LINES: dict[str, tuple[str, str | None]] = {
    "repo_not_described": (
        "What {n files} reach{es|} is not known: {it lies|they lie} in a repo that poisson.toml "
        "does not describe.",
        None,
    ),
    "unplaced": (
        "{n files} could not be placed in any repo Poisson knows on this machine, so what "
        "{it reaches|they reach} is not known.",
        HERE_COMMAND,
    ),
    "not_looked_at_not_known": (
        "{n declared repos} {is|are} not on this machine as far as Poisson has been told, so "
        "changes there were not seen.",
        REPO_COMMAND,
    ),
    "not_looked_at_not_a_checkout": (
        "{n repos} {is|are} a folder inside a larger git repository, which Poisson does not "
        "read with git, so changes there were not seen. Ask about files there by name.",
        None,
    ),
    "not_looked_at_other_repo": (
        "A pull request covers one repo. {n other repos} {was|were} not looked at.",
        None,
    ),
    # the lines that say what was found
    "not_on_map_no_match": (
        "{n names} match{es|} no part of the map. Nearest names are listed where there are any.",
        None,
    ),
    "not_on_map_other_environment": (
        "{n changes} name{s|} another environment than this map's.",
        None,
    ),
    "core": (
        "The change is on every run's path, so every scenario is reached whether or not a run "
        "has been recorded.",
        None,
    ),
    "reached": ("{n scenarios} {is|are} reached.", None),
    "not_seen": (
        "{n scenarios} {was|were} not seen to reach this change, in {conversations} recorded "
        "{days}. That is what those runs showed, and they may be of older code.",
        None,
    ),
    "unknown_no_runs": ("{n scenarios}: not known. No run has been recorded.", None),
    "unknown_too_few_runs": (
        "{n scenarios}: not known. Fewer than 30 recorded runs, and none reached.",
        None,
    ),
    "unknown_stale": (
        "{n scenarios}: not known. The recorded runs are from before the agent or a core part "
        "last changed.",
        None,
    ),
    "unknown_not_observed": (
        "{n scenarios}: not known. The agent uses the changed part in a way recorded runs "
        "cannot show; a run records tool calls only.",
        None,
    ),
    "unknown_undeclared_tool": (
        "{n scenarios}: not known. Recorded runs called a tool the map places on no part.",
        None,
    ),
    "unknown_stale_map": (
        "{n scenarios}: not known. A link on the path is marked out of date.",
        None,
    ),
    "unknown_dead_end": (
        "{n scenarios}: not known. The change reaches a worker, and the map does not show what "
        "the worker writes.",
        None,
    ),
    "unknown_unmatched_path": (
        "{n scenarios}: not known. A changed file matches no part of the map.",
        None,
    ),
    "status_dead_end": (
        "{n changed parts} reach{es|} a worker, and the map does not show what the worker "
        "writes.",
        None,
    ),
    "status_pending_only": (
        "{n changed parts} wait{s|} on each user's own update before anything of the agent "
        "picks {it|them} up.",
        None,
    ),
    # "no part of the agent", so the sentence does not hold the word F7.27 bans.
    "status_no_path": (
        "{n changed parts} {is|are} on the map, and no part of the agent depends on {it|them}.",
        None,
    ),
    "unmatched_in_described": (
        "{n changed files} match{es|} no part of the map. No nearest name is offered for a "
        "file.",
        None,
    ),
    "layer_none": (
        "No run has been recorded here, so how often a scenario reaches a part is not known.",
        None,
    ),
    "layer_read": (
        "Run counts come from {n runs} recorded between {since} and {last_at}. They are "
        "history, not runs of this change.",
        None,
    ),
    # A file of recorded runs that holds no run has no first and last time to print.
    "layer_empty": (
        "The file of recorded runs holds no run, so how often a scenario reaches a part is "
        "not known.",
        None,
    ),
    "layer_in_map": ("Run counts come from the map file's own rows.", None),
    "core_time_unknown": (
        "When the agent last changed is not known, so no recorded run is treated as too old.",
        None,
    ),
    "core_time_now": (
        "The agent or a core part has uncommitted changes, or that could not be checked, so "
        "runs recorded before now are not taken as proof of 'not seen'.",
        None,
    ),
    "since_home_only": (
        "Only the repo that holds poisson.toml was compared from the commit named. Every other "
        "repo shows uncommitted changes only.",
        None,
    ),
    "base_default": (
        "The base is the remote's default branch as this clone last recorded it. Nothing was "
        "fetched.",
        None,
    ),
    "declaration_changed": (
        "This change edits poisson.toml's own map tables. The answer uses the tables as they "
        "are {on disk | at the pull request's head}.",
        None,
    ),
    "setup_changed": (
        "poisson.toml has changed since it was accepted on this machine.",
        ACCEPT_COMMAND,
    ),
    "setup_not_accepted": (
        "poisson.toml has not been accepted on this machine.",
        INSTALL_COMMAND,
    ),
}
NOT_WHOLE = (
    "repo_not_described",
    "unplaced",
    "not_looked_at_not_known",
    "not_looked_at_not_a_checkout",
    "not_looked_at_other_repo",
)
LINE_ORDER = tuple(LINES)

#: The three lines poisson-graph 0.1.0 cannot produce. Their sentences are fixed all the same.
NOT_AT_STAGE_1 = ("not_on_map_other_environment", "unknown_stale_map", "layer_in_map")

# --- the refusals ---------------------------------------------------------------------------------
# (whose error, reason word): (sentence, next). "lab" is the lab's own word.

_RUNS_DAMAGED = (
    "The file of recorded runs is damaged or is not in a format this version reads. It was not "
    "treated as 'no runs'."
)
REFUSALS: dict[tuple[str, str], tuple[str, str | None]] = {
    ("lab", "no_setup"): (
        "There is no poisson.toml in this project, so there is no map to answer from.",
        None,
    ),
    ("SetupError", "not_found"): ("poisson.toml could not be found.", None),
    ("SetupError", "not_toml"): ("poisson.toml could not be read as TOML.", None),
    ("SetupError", "no_system_name"): ("poisson.toml has no [system] name.", None),
    ("SetupError", "not_at_head"): (
        "The pull request's head commit holds no poisson.toml.",
        None,
    ),
    ("lab", "invalid_map"): ("The [depends] tables in poisson.toml were refused.", None),
    ("RepoError", "repo_unknown"): (
        "Poisson does not know which repo this checkout is, so it will not answer from the "
        "working tree or a pull request. It does not guess from a folder's name.",
        HERE_COMMAND,
    ),
    ("RepoError", "not_a_checkout"): (
        "The folder that holds poisson.toml is not the top of a git checkout, so there is no "
        "working tree or pull request to read. Ask about files, or about a part by name.",
        None,
    ),
    ("RepoError", "no_git"): (
        "git 2.24 or later was not found. Questions about files, or about a part by name, "
        "still work.",
        None,
    ),
    ("RepoError", "git_failed"): (
        "git could not answer in one of the repos. Nothing was changed.",
        None,
    ),
    ("RepoError", "rev_unknown"): (
        "A commit named in the question could not be found in this clone.",
        None,
    ),
    ("RepoError", "base_unknown"): (
        "No base was named, and this clone records no default branch for its remote. Name the "
        "base.",
        None,
    ),
    ("RepoError", "no_merge_base"): (
        "The base and the head share no history in this clone. A shallow clone may not hold "
        "it; use a full clone.",
        None,
    ),
    ("RepoError", "partial_clone"): (
        "This is a partial clone, made without its full contents. Reading it could send git to "
        "the network, which Poisson never does. Use a full clone. git 2.44 or later reads a "
        "partial clone only as far as it is already on disk.",
        None,
    ),
    ("LayerError", "not_found"): (_RUNS_DAMAGED, None),
    ("LayerError", "damaged"): (_RUNS_DAMAGED, None),
    ("LayerError", "other_system"): (
        "The file of recorded runs belongs to another system.",
        None,
    ),
    ("LayerError", "other_environment"): (
        "The file of recorded runs belongs to another environment.",
        None,
    ),
    ("LayerError", "too_many_runs"): (
        "The file of recorded runs counts more than 1,000,000 runs.",
        None,
    ),
    ("LayerError", "folder_not_own"): (
        "The folder .poisson/upstream/ holds files that are not Poisson's, so the recorded runs "
        "were not written there. Poisson keeps that folder to itself, because it hides "
        "everything in it from git.",
        None,
    ),
    ("lab", "newer_format"): (
        "A file here was written by a newer version of Poisson. Upgrade poisson-labs.",
        None,
    ),
    ("lab", "lab_folder_not_own"): (
        "The folder .poisson/lab/ holds files that are not Poisson's, so nothing was written "
        "there.",
        None,
    ),
}
LAB_REASONS = ("no_setup", "invalid_map", "newer_format", "lab_folder_not_own")

# --- a question that is itself wrong --------------------------------------------------------------
# `{key}` is one of the lab's own field words, never a value.

BAD_REQUEST: dict[str, str] = {
    "missing_field": "The question has no {key}.",
    "wrong_field": "{key} does not belong to this kind of question.",
    "bad_value": "The value given for {key} cannot be used.",
}
BAD_REQUEST_KEYS = (
    "ask",
    "node",
    "change_kind",
    "files",
    "since",
    "base",
    "head",
    "repo",
    "here",
    "repos",
)

#: F7.27: what no sentence may say of an answer that is not known or not whole.
NEVER_NOTHING = ("nothing", "no scenario", "reaches none")

# --- filling a template ---------------------------------------------------------------------------

_SLOT = re.compile(r"\{([^{}]*)\}")


def _noun(count: int, things: str) -> str:
    head, _, last = things.rpartition(" ")
    one = NOUNS[last]
    word = one if count == 1 else last
    return f"{count} {head} {word}" if head else f"{count} {word}"


def fill(template: str, *, n: int | None = None, one: bool | None = None, **named: Any) -> str:
    """A template with its slots filled. `n` is the count of its `{n things}` slot and
    decides each `{a|b}`, unless `one` says which form to take."""
    first = (n == 1) if one is None else one

    def put(slot: re.Match[str]) -> str:
        text = slot.group(1)
        if "|" in text:
            left, right = text.split("|", 1)
            return (left if first else right).strip()
        if text.startswith("n "):
            assert n is not None, f"no count for {text!r}"
            return _noun(n, text[2:])
        key = {"subject, lower case": "subject_lower", "Subject": "subject"}.get(text, text)
        assert key in named, f"no value for the slot {text!r}"
        return str(named[key])

    return _SLOT.sub(put, template)


_NUMBER = r"(?:0|[1-9][0-9]*)"
_TIME = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?Z"
_DAY = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
_MORE = r"(?:[2-9]|[1-9][0-9]+)"
_SUBJECT = rf"(?:This part|This file|These {_MORE} files|The uncommitted changes|This pull request)"
_SUBJECT_LOWER = rf"(?:this part|this file|these {_MORE} files|the uncommitted changes|this pull request)"
_ONE_KIND = "(?:" + "|".join(
    rf"1 {re.escape(one)}|{_MORE} {re.escape(more)}" for _, one, more in KINDS
) + ")"
_KINDS = rf"(?:{re.escape(NO_OTHER_PART)}|{_ONE_KIND}(?:, {_ONE_KIND})*(?: and {_ONE_KIND})?)"
_NAMED = {
    "Subject": _SUBJECT,
    "subject, lower case": _SUBJECT_LOWER,
    "kinds": _KINDS,
    "reached": _NUMBER,
    "not_seen": _NUMBER,
    "unknown": _NUMBER,
    "since": _TIME,
    "last_at": _TIME,
    "conversations": rf"(?:1 conversation|(?:0|{_MORE}) conversations)",
    "days": rf"{_DAY}(?: to {_DAY})?",
    "es": "(?:es)?",
    "s": "s?",
    "key": "(?:" + "|".join(BAD_REQUEST_KEYS) + ")",
}


def pattern(template: str) -> re.Pattern[str]:
    """What any filling of a template looks like, for F7.23."""
    out, at = [], 0
    for slot in _SLOT.finditer(template):
        out.append(re.escape(template[at : slot.start()]))
        text = slot.group(1)
        if "|" in text:
            left, right = text.split("|", 1)
            out.append(f"(?:{re.escape(left.strip())}|{re.escape(right.strip())})")
        elif text.startswith("n "):
            head, _, last = text[2:].rpartition(" ")
            lead = re.escape(head + " ") if head else ""
            out.append(rf"{_NUMBER} {lead}(?:{NOUNS[last]}|{last})")
        else:
            out.append(_NAMED[text])
        at = slot.end()
    out.append(re.escape(template[at:]))
    return re.compile("".join(out))


def every_template() -> dict[str, str]:
    """Every sentence F7 can say, by a name: the headlines, the lines, the refusals."""
    held = dict(HEADLINES)
    held.update({f"line:{about}": sentence for about, (sentence, _) in LINES.items()})
    held.update({f"refusal:{who}:{why}": text for (who, why), (text, _) in REFUSALS.items()})
    held.update({f"bad_request:{why}": text for why, text in BAD_REQUEST.items()})
    return held


def is_a_sentence_of_the_spec(sentence: str) -> bool:
    return any(pattern(text).fullmatch(sentence) for text in every_template().values())


# --- what an answer must say ----------------------------------------------------------------------


def subject_of(doc: Mapping[str, Any]) -> tuple[str, bool]:
    """The subject of the answer and whether it is one thing."""
    ask = doc["asked"]["ask"]
    if ask == "files":
        given = doc["asked"]["files"]["given"]
        if given == 1:
            return FILES_SUBJECT_ONE, True
        return FILES_SUBJECT_MORE.format(n=given), False
    return SUBJECTS[ask], ask != "working_tree"


def kinds_of(reaches: Mapping[str, int]) -> str:
    """`1 agent and 2 tools`: each kind reached, in poisson-graph's order, joined with commas
    and an "and" before the last."""
    parts = [
        f"{reaches[key]} {one if reaches[key] == 1 else more}"
        for key, one, more in KINDS
        if reaches[key] > 0
    ]
    if not parts:
        return NO_OTHER_PART
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def headline_of(doc: Mapping[str, Any]) -> tuple[str, str]:
    """The headline row that holds first, and its sentence."""
    asked, counts = doc["asked"], doc["counts"]
    subject, single = subject_of(doc)
    lower = subject[0].lower() + subject[1:]
    scenarios = counts["scenarios"]
    tail = {
        "n": scenarios["total"],
        "reached": scenarios["reached"],
        "not_seen": scenarios["not_seen"],
        "unknown": scenarios["unknown"],
    }
    if asked["ask"] == "files" and counts["files"]["placed"] == 0:
        return "H1", fill(HEADLINES["H1"], one=asked["files"]["given"] == 1)
    # H2 also holds when a part changed and the walk is not connected, so that with a
    # file in a repo the setup file does not describe the headline is never H6 (F7.26).
    if counts["unmatched_no_node"] > 0 and (counts["changed"] == 0 or not counts["connected"]):
        return "H2", fill(
            HEADLINES["H2"],
            n=counts["unmatched_no_node"],
            subject_lower=lower,
            es="es" if single else "",
        )
    if counts["changed"] == 0 and counts["not_on_map"] > 0:
        return "H3", HEADLINES["H3"]
    if counts["changed"] == 0 and counts["unmatched_paths"] == 0:
        if asked["ask"] == "pull_request":
            return "H4", HEADLINES["H4_pull_request"]
        return "H4", HEADLINES["H4_working_tree"]
    if counts["connected"]:
        if counts["changed"] == 0:
            return "H5", fill(
                HEADLINES["H5_no_part"], subject=subject, s="s" if single else "", **tail
            )
        return "H5", fill(
            HEADLINES["H5"],
            subject=subject,
            es="es" if single else "",
            kinds=kinds_of(counts["reaches"]),
            **tail,
        )
    return "H6", fill(
        HEADLINES["H6"], n=counts["changed"], subject=subject, s="s" if single else ""
    )


def not_seen_of(doc: Mapping[str, Any]) -> dict[str, Any] | None:
    """The scenarios the walk says were not seen, how many conversations their recorded runs
    are, and the UTC days of the first of those runs and the last. `None` when there is none."""
    rows = {row["scenario"]: row for row in doc["walk"]["scenarios"] if row["outcome"] == "not_seen"}
    if not rows:
        return None
    held = {row["scenario"]: row for row in doc["map"]["scenarios"] if row["scenario"] in rows}
    return {
        "scenarios": list(rows),
        "conversations": sum(row["runs"] for row in rows.values()),
        # The document writes every time in UTC, so its first ten characters are the day.
        "first_day": min(row["since"] for row in held.values())[:10],
        "last_day": max(row["last_at"] for row in rows.values())[:10],
    }


def days(first: str, last: str) -> str:
    """One day, or the first and the last."""
    return first if first == last else f"{first} to {last}"


def _line(about: str, **slots: Any) -> tuple[str, str, str | None]:
    sentence, then = LINES[about]
    return about, fill(sentence, **slots), then


def lines_of(doc: Mapping[str, Any], *, setup_changed: bool = False) -> list[tuple[str, str, str | None]]:
    """The lines that say the answer is not whole, then the others, in their order, as
    `(about, sentence, next)`."""
    asked, counts, layer, walk = doc["asked"], doc["counts"], doc["layer"], doc["walk"]
    reads_git = asked["ask"] in ("working_tree", "pull_request")
    out: list[tuple[str, str, str | None]] = []

    def some(about: str, n: int, **slots: Any) -> None:
        if n > 0:
            out.append(_line(about, n=n, **slots))

    def when(about: str, holds: bool, **slots: Any) -> None:
        if holds:
            out.append(_line(about, **slots))

    def not_looked(reason: str) -> int:
        if not reads_git:
            return 0
        return sum(1 for repo in asked["repos"] if not repo["looked_at"] and repo["reason"] == reason)

    # the answer is not whole
    some("repo_not_described", counts["unmatched_no_node"])
    some("unplaced", counts["files"]["repo_unknown"])
    some("not_looked_at_not_known", not_looked("not_known"))
    some("not_looked_at_not_a_checkout", not_looked("not_a_checkout"))
    some("not_looked_at_other_repo", not_looked("other_repo") if asked["ask"] == "pull_request" else 0)
    # what was found
    for reason in ("no_match", "other_environment"):
        some(f"not_on_map_{reason}", sum(1 for one in walk["not_on_map"] if one["reason"] == reason))
    when("core", counts["core"])
    some("reached", counts["scenarios"]["reached"])
    unseen = not_seen_of(doc)
    if unseen is not None:
        assert len(unseen["scenarios"]) == counts["scenarios"]["not_seen"]
        some(
            "not_seen",
            len(unseen["scenarios"]),
            conversations=_noun(unseen["conversations"], "conversations"),
            days=days(unseen["first_day"], unseen["last_day"]),
        )
    for reason in (
        "no_runs",
        "too_few_runs",
        "stale",
        "not_observed",
        "undeclared_tool",
        "stale_map",
        "dead_end",
        "unmatched_path",
    ):
        some(f"unknown_{reason}", counts["scenarios"]["unknown_by_reason"][reason])
    for status in ("dead_end", "pending_only", "no_path"):
        some(f"status_{status}", counts["statuses"][status])
    some("unmatched_in_described", counts["unmatched_paths"] - counts["unmatched_no_node"])
    when("layer_none", layer["state"] == "none")
    if layer["state"] == "read":
        if layer["runs"] == 0:
            out.append(_line("layer_empty"))
        else:
            out.append(
                _line("layer_read", n=layer["runs"], since=layer["since"], last_at=layer["last_at"])
            )
    when("layer_in_map", layer["state"] == "in_map")
    when("core_time_unknown", layer["state"] == "read" and not layer["core_changed_at_known"])
    when("core_time_now", layer["core_changed_at_from"] == "given")
    when(
        "since_home_only",
        asked["ask"] == "working_tree"
        and asked["since"] is not None
        and counts["repos"]["looked_at"] > 1,
    )
    when("base_default", asked["ask"] == "pull_request" and asked["base_from"] == "default")
    when(
        "declaration_changed",
        walk["input"]["declaration_changed"],
        one=asked["declaration_from"] != "head",
    )
    accepted = asked["as_of"] != STAND_IN
    when("setup_changed", accepted and setup_changed)
    when("setup_not_accepted", not accepted)
    return out


def expected_words(doc: Mapping[str, Any], *, setup_changed: bool = False) -> dict[str, Any]:
    """`{whole, headline, lines}` for one of DWN1's documents, as plain values."""
    lines = lines_of(doc, setup_changed=setup_changed)
    return {
        "whole": not any(about in NOT_WHOLE for about, _, _ in lines),
        "headline": headline_of(doc)[1],
        "lines": [{"about": a, "sentence": s, "next": n} for a, s, n in lines],
    }


# --- the lists ------------------------------------------------------------------------------------

LIST_NAMES = (
    "changed",
    "reaches",
    "scenarios",
    "not_on_map",
    "unmatched_paths",
    "not_looked_at",
    "unplaced",
    "declared",
)


def _too_long(value: Any) -> bool:
    if isinstance(value, str):
        return len(value) > ITEM_STRING_CAP
    if isinstance(value, Mapping):
        return any(_too_long(held) for held in value.values())
    if isinstance(value, (list, tuple)):
        return any(_too_long(held) for held in value)
    return False


def _capped(items: list[dict[str, Any]]) -> dict[str, Any]:
    kept = [item for item in items if not _too_long(item)][:LIST_CAP]
    return {"items": kept, "left_out": len(items) - len(kept)}


def every_item(doc: Mapping[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """The lists before the cap: every item, in the walk's own order."""
    asked, walk = doc["asked"], doc["walk"]
    kind = {node["id"]: node["kind"] for node in doc["map"]["nodes"]}
    changed: list[dict[str, Any]] = []
    for entry in walk["changed"]:
        if all(entry["node"] != held["node"] for held in changed):
            changed.append({"node": entry["node"], "status": entry["status"]})
    changed_ids = {entry["node"] for entry in changed}
    described = {repo["repo"]: repo["holds_node"] for repo in asked["repos"]}
    scenarios = []
    for row in walk["scenarios"]:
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
    reads_git = asked["ask"] in ("working_tree", "pull_request")
    declared = doc["declared"] or {}
    return {
        "changed": changed,
        "reaches": [
            {"node": entry["node"], "kind": kind[entry["node"]]}
            for entry in walk["downstream"]
            if entry["node"] not in changed_ids
        ],
        "scenarios": scenarios,
        "not_on_map": [
            {"name": one["name"], "reason": one["reason"], "nearest": list(one["nearest"])}
            for one in walk["not_on_map"]
        ],
        "unmatched_paths": [
            {"path": path, "repo_described": described[path.split(":", 1)[0]]}
            for path in (walk["input"]["unmatched_paths"] or [])
        ],
        "not_looked_at": [
            {"repo": repo["repo"], "reason": repo["reason"]}
            for repo in asked["repos"]
            if reads_git and not repo["looked_at"]
        ],
        "unplaced": [{"position": one["position"]} for one in asked["unplaced"]],
        "declared": [
            {"node": entry["node"], "cited": list(declared[entry["node"]])}
            for entry in changed
            if entry["node"] in declared
        ],
    }


def expected_lists(doc: Mapping[str, Any]) -> dict[str, Any]:
    """The eight lists for one of DWN1's documents, each `{items, left_out}`."""
    return {name: _capped(items) for name, items in every_item(doc).items()}
