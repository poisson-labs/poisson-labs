"""Every sentence the lab's downstream layer can say. This is the text the package ships.

The sentences are fixed. A slot holds a count, a time poisson-graph wrote, or a fixed word, and
nothing else: no name, path, citation or text read from a file ever enters a sentence. Sentences
are plain ASCII.

The notation:

- `{n things}` is a count and its noun, the noun in the plural unless the count is 1.
- `{a|b}` is the first form for one thing and the second otherwise.
- `{name}` is a named slot: the subject, the kinds, a count, a time, a field's own word.
"""

from __future__ import annotations

import re
from typing import Any

# --- the commands a line may give as its next step ----------------------------------------------

HERE_COMMAND = "poisson mcp install --here NAME"
REPO_COMMAND = "poisson mcp install --repo NAME=FOLDER"
ACCEPT_COMMAND = "poisson mcp install --accept"
INSTALL_COMMAND = "poisson mcp install"

# --- nouns --------------------------------------------------------------------------------------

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

#: The ten kinds of part in poisson-graph's order: poisson-graph's key, the noun, its plural.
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
NO_OTHER_PART = "no other part"

# --- the subject --------------------------------------------------------------------------------

SUBJECTS = {
    "node": "This part",
    "working_tree": "The uncommitted changes",
    "pull_request": "This pull request",
}
FILES_SUBJECT_ONE = "This file"
FILES_SUBJECT_MORE = "These {n} files"

# --- the headline -------------------------------------------------------------------------------
# `{es}` and `{s}` follow the subject: they are there when the subject is one thing.

H1 = (
    "What {this file reaches|these files reach} is not known: {it lies|they lie} in no repo "
    "Poisson has been told about on this machine."
)
H2 = (
    "What {subject, lower case} reach{es} is not known: {n files} changed in a repo that "
    "poisson.toml does not describe."
)
H3 = "That name is not on the map."
H4_WORKING_TREE = "Nothing has changed in the repos Poisson read."
H4_PULL_REQUEST = "This pull request changes no file."
_OF_SCENARIOS = (
    "Of {n scenarios}: {reached} reached, {not_seen} not seen in recorded runs, "
    "{unknown} not known."
)
H5 = "{Subject} reach{es} {kinds}. " + _OF_SCENARIOS
H5_NO_PART = "{Subject} change{s} no part of the map. " + _OF_SCENARIOS
H6 = (
    "{Subject} change{s} {n parts} of the map, and the map shows no path from {it|them} to "
    "the agent."
)

# --- the lines, in the order they come ----------------------------------------------------------

#: about word: (sentence, next). The order here is the order of the lines in an answer.
LINES: dict[str, tuple[str, str | None]] = {
    # Any of these five means the answer is not the whole answer.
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
    # The rest say what the answer covers and how far its counts go.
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

#: The about words of the first five lines. An answer with any of them is not the whole answer.
NOT_WHOLE = (
    "repo_not_described",
    "unplaced",
    "not_looked_at_not_known",
    "not_looked_at_not_a_checkout",
    "not_looked_at_other_repo",
)

# --- the refusals -------------------------------------------------------------------------------
# (whose word, the word): (sentence, next). "lab" marks a word of the lab's own. One word may
# have two sentences (`not_found`, `other_environment`), told apart by whose it is.

_RUNS_DAMAGED = (
    "The file of recorded runs is damaged or is not in a format this version reads. It was not "
    "treated as 'no runs'."
)
NEWER_FORMAT = "A file here was written by a newer version of Poisson. Upgrade poisson-labs."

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
    ("lab", "newer_format"): (NEWER_FORMAT, None),
    ("lab", "lab_folder_not_own"): (
        "The folder .poisson/lab/ holds files that are not Poisson's, so nothing was written "
        "there.",
        None,
    ),
}

# --- the lab's record of a checkout -------------------------------------------------------------

#: A record poisson-graph would refuse as a wrong argument. One sentence for the writer and for
#: a question; a question adds the command that names a repo's folder again.
FOLDERS_OVERLAP = (
    "Each repo needs a folder of its own on this machine: two names were given one folder, one "
    "name was given two, or one folder is inside another."
)
#: A `registration.json` that cannot be read as a record.
RECORD_DAMAGED = (
    "The record of this checkout in .poisson/lab/ could not be read, so it was not used and was "
    "left as it is."
)

# --- a question, or a write, that is itself wrong -----------------------------------------------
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

# --- filling a sentence -------------------------------------------------------------------------

_SLOT = re.compile(r"\{([^{}]*)\}")


def counted(count: int, things: str) -> str:
    """A count and its noun: `1 changed part`, `3 changed parts`."""
    head, _, last = things.rpartition(" ")
    word = NOUNS[last] if count == 1 else last
    return f"{count} {head} {word}" if head else f"{count} {word}"


def fill(sentence: str, *, n: int | None = None, one: bool | None = None, **named: Any) -> str:
    """A sentence with its slots filled. `n` is the count of its `{n things}` slot and decides
    each `{a|b}`, unless `one` says which form to take."""
    first = (n == 1) if one is None else one

    def put(slot: re.Match[str]) -> str:
        text = slot.group(1)
        if "|" in text:
            left, right = text.split("|", 1)
            return (left if first else right).strip()
        if text.startswith("n "):
            if n is None:
                raise KeyError(text)
            return counted(n, text[2:])
        return str(named[text])

    return _SLOT.sub(put, sentence)


def kinds_reached(reaches: Any) -> str:
    """`1 agent and 2 tools`: each kind reached, in poisson-graph's order, joined with commas and an
    "and" before the last. With none, "no other part"."""
    parts = []
    for key, single, plural in KINDS:
        count = reaches.get(key, 0)
        if count > 0:
            parts.append(f"{count} {single if count == 1 else plural}")
    if not parts:
        return NO_OTHER_PART
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]
