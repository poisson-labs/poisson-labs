"""The drift check: what the repo's evidence now proposes for each decision key, against the
basis and the file as it stands.

| the evidence | the file's value | result |
|---|---|---|
| the basis's digest | anything | nothing, but a citation that moved |
| another digest | what the evidence proposes | nothing, but a citation that moved |
| another digest, or no basis | something else | one pending change |

A change's `old` is the key's own lines in the file as it stands, found exactly once; `new` is the
same lines with only that key's values set. A change whose every difference is inside a `cited`
list or a `cites` table is citation-only. The cap is never the subject of a change.

Two keys hold what a person adds by hand, and a change of them is what the evidence moved, worked
into what the file holds: the agent's `paths` keep each path that is still there, and the outcomes
keep each rule and name that is not one of a reply the code no longer gives. Where that would take
out a comment a person wrote, the change is not placed. The agent's `tools` are kept too, while the
code gives some that no read of it can name.

Nothing is proposed that another part of the file already has. The read sees one agent, and a file a
person wrote may split it into parts, each with its own prompts and tools: a path another part
declares, a folder that holds one and a tool another part serves would join them again, and an edit
of one part would reach every part's tools. A model that is only an environment variable's default
is proposed to a file that names none, and to no other.

A customer of the repo that the file lacks is the person's own choice only where it was there when
the file was last accepted (`accepted`). One that came later is proposed, however often the file is
accepted for another line of it, until the change is taken or skipped.

One change needs no other evidence than the file: the agent's `paths` named from the setup's own
folder, where they are counted from the top of the git checkout, and so miss the agent's code.
"""

from __future__ import annotations

import ast
import itertools
import json
import os
import re
import tomllib
from pathlib import Path
from typing import Any

from . import _listing as listing
from . import _must_refuse as must_refuse
from . import _read as reads
from . import _render as render
from . import _toml_text as toml_text

SETUP_FILE = "poisson.toml"
BASIS_FILE = (".poisson", "lab", "basis.json")
BASIS_SCHEMA = "poisson.lab.basis/1"
MEANING = ("scenarios", "outcomes", "system.entry", "system.model")
NOT_PLACED = ("Poisson could not place this change in poisson.toml as it is now. Edit the file, or run "
              "poisson init to propose it again.")
#: The keys whose change is never placed where it would take out a comment a person wrote.
KEEPS_COMMENTS = ("outcomes", "agent.paths")
NEVER_ACCEPTED = "never accepted through Poisson"
#: `[sweep]`'s `t_unit` and `horizon` as Poisson writes them for each kind of entry (`_render`).
SWEEP_OF = {"call": {"t_unit": "calls", "horizon": render.MODEL_CALLS}, "conversation": {"t_unit": "turns", "horizon": render.HORIZON}}
#: What earlier versions wrote for a call. A file that holds it is as Poisson wrote it, and is left.
SWEEP_BEFORE = {"call": {"t_unit": "calls", "horizon": 1}}
#: Said once on a change of the entry's kind whose `[sweep]` holds a person's own values.
SWEEP_LEFT = {
    "conversation": "[sweep] is not as Poisson wrote it, so it is left as it is: a conversation entry is counted with "
                    't_unit = "turns" and horizon equal to [conversation] horizon.',
    "call": '[sweep] is not as Poisson wrote it, so it is left as it is: a call entry is counted with t_unit = "calls" '
            f"and horizon = {render.MODEL_CALLS}.",
}


#: The keys of `[conversation]` a proposal writes with Poisson's provisional value: no evidence
#: in the repo bears on them (the turn target is read from the repo, and is not one of them).
PROVISIONAL_TURNS = ("horizon", "simuser_model", "customer_version")


def _as_written(sweep: dict[str, Any], kind: str) -> bool:
    """Whether `[sweep]` counts this kind of entry the way Poisson writes it, now or before."""
    return any(all(sweep.get(k) == v for k, v in one.items()) for one in (SWEEP_OF[kind], SWEEP_BEFORE.get(kind, SWEEP_OF[kind])))


def read_basis(folder: Path) -> dict[str, str]:
    """Each decision key's digest as last accepted, or nothing."""
    try:
        with open(folder.joinpath(*BASIS_FILE), "rb") as handle:
            held = json.loads(handle.read().decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return {}
    if not isinstance(held, dict) or held.get("schema") != BASIS_SCHEMA or not isinstance(held.get("keys"), dict):
        return {}
    return {k: v["evidence_sha256"] for k, v in held["keys"].items()
            if isinstance(v, dict) and isinstance(v.get("evidence_sha256"), str)}


#: How many sets of customers are tried for the ones that are new since the last accept.
TRIES = 500
#: What a scenario's row in the file holds of what the evidence says of it.
TOLD = ("id", "input", "persona", "goal", "facts", "steps")


def _new_since(told: dict[str, list[str]], lacking: list[str], was: str) -> set[str] | None:
    """The customers that are new since a digest of the scenarios was kept: those without which
    what is told of them has that digest. The ones the file lacks are tried first. `None` where
    no set tried gives it."""
    sets = itertools.chain([(), tuple(lacking)], *(itertools.combinations(told, n) for n in range(1, len(told) + 1)))
    for some in itertools.islice(sets, TRIES):
        if reads.digest_of(line for one, held in told.items() if one not in some for line in held) == was:
            return set(some)
    return None


def accepted(folder: str | os.PathLike[str]) -> dict[str, str]:
    """Each decision key's digest to keep when `poisson.toml` is accepted as it stands. The
    scenarios' one leaves out a customer the file lacks that came into the repo since the last
    accept: nobody has decided on it, so it stays a pending change. One that was there already is
    one a person left out, and so is one missing from the first file accepted. Where a customer's
    words changed too, the file's own row says what they were; where that does not tell which
    customers are new, none is taken for new."""
    root = Path(os.path.abspath(folder))
    found = reads.read(root)
    digests, was = found.digests(), read_basis(root).get("scenarios")
    text = _setup_text(root)
    if was is None or text is None or "scenarios" not in digests:
        return digests
    try:
        rows = tomllib.loads(text).get("scenarios")
    except tomllib.TOMLDecodeError:
        return digests
    held = {row["id"]: {key: row[key] for key in TOLD if key in row}
            for row in (rows if isinstance(rows, list) else []) if isinstance(row, dict) and isinstance(row.get("id"), str)}
    now: dict[str, list[str]] = {}
    before: dict[str, list[str]] = {}
    for one in found.evidence["scenarios"]:
        name = one["value"]["id"]
        now.setdefault(name, []).append(reads.told(one))
        before.setdefault(name, []).append(reads.told({**one, "value": held.get(name, one["value"])}))
    lacking = [one for one in now if one not in held]
    if lacking:
        new = _new_since(now, lacking, was)
        if new is None and before != now:
            new = _new_since(before, lacking, was)
        waiting = (new or set()).intersection(lacking)
        digests["scenarios"] = reads.digest_of(line for one, lines in now.items() if one not in waiting for line in lines)
    return digests


def _reply(rule: Any) -> str | None:
    """The fixed reply, or the guardrail's answer, that a rule tells the way Poisson writes one;
    `None` for any other rule."""
    held = dict(rule) if isinstance(rule, dict) else {}
    word, when = held.get("outcome"), held.get("when")
    if not isinstance(word, str) or not isinstance(held.get("value"), str):
        return None
    if when == "result_path_equals" and set(held) == {"outcome", "when", "path", "value"} and held["value"] == word:
        return word
    if set(held) != {"outcome", "when", "value"}:
        return None
    if when == "result_regex" and held["value"] == "^" + re.escape(word) + "$":
        return word
    return held["value"] if when == "result_contains" and word == reads.GUARDRAIL_BLOCKED else None


def _told(rule: Any) -> tuple[Any, Any, Any]:
    """What a rule tells, whatever it is called."""
    return (rule.get("when"), rule.get("path"), rule.get("value")) if isinstance(rule, dict) else (None, None, None)


def persons_comments(text: str) -> list[str]:
    """The comments of a piece of the file that Poisson did not write."""
    return [one for one in toml_text.comments(text) if one not in (render.CONFIRM, render.PROVISIONAL)]


def _setup_text(folder: Path) -> str | None:
    try:
        with open(folder / SETUP_FILE, "rb") as handle:
            return handle.read().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


class _Look:
    """One look: the file as it stands, and what the evidence would write."""

    def __init__(self, found: reads.Read, text: str) -> None:
        self.found = found
        self.text = text
        self.current = tomllib.loads(text)
        self.want = tomllib.loads(render.text(found))
        self.lines, self.tables = toml_text.scan(text)
        #: The tools read that another part of the file serves, and the agent's paths but theirs.
        self.others_tools: set[str] = set()
        self.agents_paths = found.paths
        self._leave_to_others()
        if found.tools_unread:
            self._keep_tools()
        have = self.current.get("model")
        if found.model_default and isinstance(have, dict) and isinstance(have.get("requested"), str) and "model" in self.want:
            self.want["model"]["requested"] = have["requested"]
        #: The one line a change of the entry's kind says of a `[sweep]` it left alone, or `None`.
        self.sweep_left: str | None = None
        #: The replies a change of the outcomes counts as failures that the file did not hold.
        self.new_failures: list[str] = []

    def span(self, first: toml_text.Table, last: toml_text.Table) -> str:
        return toml_text.text_of(self.lines, first.start, last.own_end)

    # ---- each key: (old, new, values_equal), old `None` when the key's lines cannot be found

    def table_key(self, path: str) -> tuple[str | None, str, bool]:
        want = self.want.get(path) or {}
        have = self.current.get(path) if isinstance(self.current.get(path), dict) else {}
        equal = all(have.get(k) == v for k, v in want.items())
        found = toml_text.find(self.tables, path, array=False)
        if len(found) != 1:
            return None, "", equal
        table = found[0]
        old = self.span(table, table)
        changed = [(k, v) for k, v in want.items() if have.get(k) != v]
        return old, toml_text.set_keys(self.lines, table, changed), equal

    def entry(self) -> tuple[str | None, str, bool]:
        """How the system is called (`_entry_tables`), and `[sweep]` with it when the entry's
        kind moved: a call is counted in calls and a conversation in turns, so a `[sweep]` that
        holds what Poisson writes for the kind the file has is set to the new kind's, in the
        same hunk, with every line between the two tables kept. A `[sweep]` a person set to
        something else, or one the hunk cannot reach, is left, and `sweep_left` says so."""
        old, new, equal, last = self._entry_tables()
        self.sweep_left = None
        was = "conversation" if isinstance(self.current.get("conversation"), dict) else self._kind_of(self.current.get("entry"))
        now = "conversation" if self.want.get("conversation") is not None else self._kind_of(self.want.get("entry"))
        if old is None or last is None or equal or None in (was, now) or was == now:
            return old, new, equal
        have = self.current.get("sweep") if isinstance(self.current.get("sweep"), dict) else None
        if have is None or _as_written(have, now):
            return old, new, equal                     # no `[sweep]`, or one that already counts the new kind
        found = toml_text.find(self.tables, "sweep", array=False)
        if not _as_written(have, was) or len(found) != 1 or found[0].start < last.own_end:
            self.sweep_left = SWEEP_LEFT[now]
            return old, new, equal
        sweep = found[0]
        between = toml_text.text_of(self.lines, last.own_end, sweep.start)
        changed = [(k, v) for k, v in SWEEP_OF[now].items() if have.get(k) != v]
        return old + between + self.span(sweep, sweep), new + between + toml_text.set_keys(self.lines, sweep, changed), equal

    @staticmethod
    def _kind_of(entry: Any) -> str | None:
        """The kind an `[entry]` table with no `[conversation]` beside it has: a call's, when it
        says so or names a `target`."""
        if not isinstance(entry, dict):
            return None
        return "call" if entry.get("kind") == "call" or "target" in entry else None

    def _entry_tables(self) -> tuple[str | None, str, bool, toml_text.Table | None]:
        """`[entry]` and, for an entry that plays a conversation, `[conversation]` after it. A
        key the other kind of entry has and this one must not (`target` beside a conversation,
        `[conversation]` beside a call) is taken out. With the hunk, the last table it covers."""
        want, turns = self.want.get("entry") or {}, self.want.get("conversation")
        have = self.current.get("entry") if isinstance(self.current.get("entry"), dict) else {}
        have_turns = self.current.get("conversation") if isinstance(self.current.get("conversation"), dict) else None
        gone = tuple(k for k in ("target", "result_kind") if k in have and k not in want) if turns is not None else ()
        # A `[conversation]` key Poisson writes as provisional is read from nothing in the repo,
        # so a value the file holds for it is the file's own: it is neither compared nor set.
        moved = [] if turns is None or have_turns is None else \
            [(k, v) for k, v in turns.items() if have_turns.get(k) != v and not (k in PROVISIONAL_TURNS and k in have_turns)]
        equal = all(have.get(k) == v for k, v in want.items()) and not gone and \
            (have_turns is None if turns is None else have_turns is not None and not moved)
        found = toml_text.find(self.tables, "entry", array=False)
        held = toml_text.find(self.tables, "conversation", array=False)
        if len(found) != 1 or len(held) > 1:
            return None, "", equal, None
        table = found[0]
        new = toml_text.set_keys(self.lines, table, [(k, v) for k, v in want.items() if have.get(k) != v], dropped=gone)
        if not held:
            if turns is None:
                return self.span(table, table), new, equal, table
            built = next(one for one in render.entry_sections(self.found) if one.path == "conversation")
            return self.span(table, table), new + "\n" + built.text(), equal, table
        if self.tables.index(held[0]) != self.tables.index(table) + 1:
            return None, "", equal, None
        old = self.span(table, held[0])
        if turns is None:
            return old, new, equal, held[0]
        between = toml_text.text_of(self.lines, table.own_end, held[0].start)
        return old, new + between + toml_text.set_keys(self.lines, held[0], moved), equal, held[0]

    def group(self, first_path: str, follower: str, after: str | None = None) -> list[toml_text.Table] | None:
        """Consecutive tables: those named `first_path`, then those named `follower`, then one
        named `after`; `None` when they are not one run in the file."""
        at = [i for i, t in enumerate(self.tables) if t.path == first_path]
        if not at:
            return None
        start = at[0]
        run = [self.tables[start]]
        i = start + 1
        while i < len(self.tables) and self.tables[i].path in (first_path, follower):
            run.append(self.tables[i])
            i += 1
        if after is not None and i < len(self.tables) and self.tables[i].path == after:
            run.append(self.tables[i])
        # The keys above the first table are a table with no path, and are never part of a group.
        wanted = {id(t) for t in self.tables if t.path is not None and t.path in (first_path, follower, after)}
        return run if {id(t) for t in run} == wanted else None

    def scenarios(self) -> tuple[str | None, str, bool]:
        want_rows = self.want.get("scenarios") or []
        have_rows = self.current.get("scenarios") if isinstance(self.current.get("scenarios"), list) else []
        axes = (self.want.get("axes") or {}).get("scenario") or {}
        have_axes = ((self.current.get("axes") or {}).get("scenario") or {}) if isinstance(self.current.get("axes"), dict) else {}
        # A row holds what the evidence proposes when every key the proposal writes for it is
        # there with that value: its input, its own files, and what its customer plays.
        equal = len(have_rows) == len(want_rows) and all(
            isinstance(h, dict) and all(h.get(k) == v for k, v in w.items()) for h, w in zip(have_rows, want_rows)) \
            and have_axes.get("values") == axes.get("values")
        axes_path = render.join_path("axes", "scenario")
        has_rows = any(t.path == "scenarios" for t in self.tables)
        run = self.group("scenarios", "scenarios", axes_path) if has_rows else self.group(axes_path, axes_path)
        # The rows in one run and `[axes.scenario]` further down, other tables between them (a
        # file a person laid out: its outcomes and rules under the rows, say). The hunk runs from
        # the first row to the axis, and every line between the two is kept as it is.
        between = False
        if run is None and has_rows:
            at = [i for i, t in enumerate(self.tables) if t.path == "scenarios"]
            axis = toml_text.find(self.tables, axes_path, array=False)
            together = at == list(range(at[0], at[-1] + 1))
            if together and len(axis) == 1 and self.tables.index(axis[0]) > at[-1]:
                run, between = [*self.tables[at[0]:at[-1] + 1], axis[0]], True
        if run is None:
            return None, "", equal
        rows = {}
        for table in run:
            if table.path == "scenarios":
                held = tomllib.loads(toml_text.text_of(self.lines, table.start + 1, table.own_end) or "")
                rows.setdefault(held.get("id"), (table, held))
        parts = []
        for row in want_rows:
            found = rows.get(row["id"])
            if found is None:
                parts.append(render.Section("scenarios", "scenarios", array=True, lines=[(k, v, None) for k, v in row.items()]).text())
            else:
                table, held = found
                changed = [(k, v) for k, v in row.items() if k != "id" and held.get(k) != v]
                parts.append(toml_text.set_keys(self.lines, table, changed))
        axes_table = next((t for t in run if t.path == axes_path), None)
        if axes_table is None:
            parts.append(render.Section(axes_path, "scenarios", lines=[("type", "categorical", None),
                                                                       ("values", axes.get("values", []), None)]).text())
        else:
            changed = [(k, v) for k, v in axes.items() if have_axes.get(k) != v]
            parts.append(toml_text.set_keys(self.lines, axes_table, changed))
        # A rule for a customer that is gone goes with it, and one for several loses its name. The
        # hunk reaches as far as they stand, and every line between is kept as it is.
        gone = {one for one in rows if isinstance(one, str)} - {row["id"] for row in want_rows}
        theirs = must_refuse.naming(self.lines, self.tables, gone)
        in_list = must_refuse.unlisted(self.text, gone)
        if in_list is not None and in_list[2] is None:
            return None, "", equal
        start = min([run[0].start, *(one.start for one, _ in theirs), *([in_list[0]] if in_list else [])])
        end = max([run[-1].own_end, *(one.own_end for one, _ in theirs)])
        if between:
            rows_text = "\n".join(parts[:-1])
            edits = [(run[0].start, run[-2].own_end, rows_text + ("" if rows_text.endswith("\n") else "\n")), (run[-1].start, run[-1].own_end, parts[-1])]
        else:
            edits = [(run[0].start, run[-1].own_end, "\n".join(parts))]
        if in_list is not None:
            edits.append(in_list)
        for one, alone in theirs:
            until, text = must_refuse.without(self.lines, one, alone, gone, end)
            edits.append((one.start, until, text))
        new, at = "", start
        for first, last, text in sorted(edits):
            new, at = new + toml_text.text_of(self.lines, at, first) + text, last
        return toml_text.text_of(self.lines, start, end), new + toml_text.text_of(self.lines, at, end), equal

    def outcomes(self) -> tuple[str | None, str, bool]:
        want = self.want.get("outcomes") or {}
        have = self.current.get("outcomes") if isinstance(self.current.get("outcomes"), dict) else {}
        rules = self.want.get("rule") or []
        have_rules = self.current.get("rule") if isinstance(self.current.get("rule"), list) else []
        # The customers a person said must be refused keep the rules of their own, above these.
        refused = must_refuse.refused(have, have_rules) or [] if any(one["when"] == "ended" for one in rules) else []
        replies = must_refuse.replies_in(rules)
        if "success" not in want and isinstance(have.get("success"), str):
            # The repo does not say what success is and the file does, so what each reply counts as
            # is the person's: the file is behind only on a reply or an exception it has no rule for.
            told = [_told(one) for one in have_rules]
            equal = all(_told(one) in told for one in rules)
        else:
            equal = all(have.get(k) == v for k, v in want.items()) and have_rules == [*must_refuse.rules(refused, replies), *rules]
        run = self.group("outcomes", "rule")
        if run is None or run[0].path != "outcomes" or len([t for t in run if t.path == "outcomes"]) != 1:
            return None, "", equal
        old = self.span(run[0], run[-1])
        if len(have_rules) != len(run) - 1:
            return None, "", equal
        if "success" in want and self._as_poisson_wrote(have, have_rules) and not persons_comments(old):
            changed = [(k, v) for k, v in want.items() if have.get(k) != v]
            parts = [toml_text.set_keys(self.lines, run[0], changed)]
            parts += [one.text() for one in [*must_refuse.sections(refused, replies), *render.rule_sections(self.found)]]
            self.new_failures = [w for w in want.get("failure") or [] if w not in (have.get("success"), *(have.get("failure") or []))]
            return old, "\n".join(parts), equal
        if any(one["when"] == "ended" for one in rules):
            refused = refused or must_refuse.among(have, have_rules)
        new = self._merged_outcomes(run, want, have, rules, have_rules, refused)
        return (old, new, equal) if new is not None else (None, "", equal)

    def _still_written(self, word: str) -> bool:
        """Whether the entry's module still holds this text. A rule for it may then be a person's
        own, for a reply this read does not see."""
        if self.found.entry is None:
            return False
        return any(isinstance(one, ast.Constant) and one.value == word for one in ast.walk(self.found.entry.module.tree))

    def _as_poisson_wrote(self, have: dict[str, Any], have_rules: list[Any]) -> bool:
        """Whether the block holds only what Poisson writes for some set of replies, so that the
        whole of it can be written again."""
        wanted = [_told(one) for one in self.want.get("rule") or []]
        if have_rules[-len(must_refuse.ENDINGS):] == must_refuse.ENDINGS:
            return must_refuse.refused(have, have_rules) is not None
        words = [_reply(one) for one in have_rules]
        success, failure, default = reads.counted([one for one in words if one is not None])
        if have != {k: v for k, v in (("success", success), ("failure", failure), ("default", default)) if v is not None}:
            return False
        for word, rule in zip(words, have_rules):
            if word is None and (rule != {"outcome": default or "app_error", "when": "exception", "value": rule.get("value")}
                                 or _told(rule) not in wanted):
                return False                           # a rule a person wrote, or one that may be
            if word is not None and _told(rule) not in wanted and self._still_written(word):
                return False
        return True

    def _merged_outcomes(self, run: list[toml_text.Table], want: dict[str, Any], have: dict[str, Any], rules: list[Any],
                         have_rules: list[Any], refused: list[str]) -> str | None:
        """The block with the rule of each reply that is gone taken out, one for each new reply put
        in, and the names changed that no rule tells any more; every other line as it is. `None`
        where what a reply counts as would have to be guessed. `refused` are the customers that
        must be refused: each has a rule of its own for a guardrail's reply, a success, as Poisson
        writes them. A person's rule for one of them stays where it is."""
        failure = have.get("failure") or []
        if not isinstance(failure, list) or not all(isinstance(one, str) for one in failure):
            return None
        wanted, held = [_told(one) for one in rules], [_told(one) for one in have_rules]
        if any(one[0] == "ended" for one in wanted) and not any(one[0] == "ended" for one in held):
            return None                                # a call that became a conversation, in a file a person wrote in
        rows: list[tuple[Any, dict[str, Any], toml_text.Table, str]] = []
        gone: list[str] = []
        unsaid: set[str] = set()                       # the replies whose rule is taken out
        at = run[0].own_end
        for rule, table in zip(have_rules, run[1:]):
            before, at = toml_text.text_of(self.lines, at, table.start), table.own_end
            word = _reply(rule)
            if word is not None and _told(rule) not in wanted and not self._still_written(word):
                gone.append(rule["outcome"])
                unsaid.add(word)
            else:
                # A rule for some customers alone is no mark of where a rule for every one goes.
                rows.append((None if "scenarios" in rule else _told(rule), rule, table, before))
        # A name another rule still tells is kept, and a guardrail's where its reply is another
        # now. An exception's rule follows the reply it was counted with.
        if must_refuse.replies_in(rules):
            gone = [one for one in gone if one != reads.GUARDRAIL_BLOCKED]
        gone = [one for one in dict.fromkeys(gone) if not any(rule.get("outcome") == one and rule.get("when") != "exception"
                                                              for _, rule, _, _ in rows)]
        fresh = [one for one in rules if _told(one) not in held and one["when"] != "ended"]
        known = {have.get("success"), *failure}
        new = [one for one in dict.fromkeys(rule["outcome"] for rule in fresh if rule["when"] != "exception") if one not in known]
        success = have.get("success", want.get("success"))
        if success in gone:
            success = want.get("success")
            if success not in new:
                return None                            # which reply is the success is the person's to say again
        self.new_failures = [one for one in new if one != success]
        failure = [one for one in failure if one not in gone] + self.new_failures
        names = [*failure, "app_error", *([success] if success is not None else [])]

        def instead() -> str | None:
            one = self.new_failures[0] if len(gone) == len(new) == 1 and self.new_failures else want.get("default")
            return one if one in names else None

        default = have.get("default", want.get("default"))
        if default in gone:
            default = instead()
            if default is None:
                return None
        table = {"success": success, "failure": failure, "default": default}
        out = [toml_text.set_keys(self.lines, run[0], [(k, v) for k, v in table.items() if v is not None and have.get(k) != v])]
        texts: list[tuple[Any, str]] = []
        replies = must_refuse.replies_in(rules)
        said: dict[tuple[str, str], str] = {}
        for told, rule, where, before in rows:
            changed = []
            if rule.get("outcome") in gone:
                changed = [("outcome", instead())]
                if changed[0][1] is None:
                    return None
            text = before + toml_text.set_keys(self.lines, where, changed)
            one = next((one for one in refused if rule.get("scenarios") == [one]), None)
            if one is not None:
                _, *for_replies, gave_up = must_refuse.rules([one], [*replies, *unsaid])
                if rule in for_replies:
                    said[one, rule["value"]] = text    # put back above "it gave up", those the code still gives
                    continue
                if rule == gave_up:
                    for reply, section in zip(replies, must_refuse.sections([one], replies)[1:]):
                        texts.append((None, said.get((one, reply), "\n" + section.text())))
            texts.append((told, text))
        for rule in fresh:
            named = rule if rule["outcome"] in names else {**rule, "outcome": default if default in names else "app_error"}
            text = "\n" + render.Section("rule", "outcomes", array=True, lines=[(k, v, None) for k, v in named.items()]).text()
            index = wanted.index(_told(rule))
            order = [told for told, _ in texts]
            earlier = next((order.index(one) for one in reversed(wanted[:index]) if one in order), None)
            later = next((order.index(one) for one in wanted[index + 1:] if one in order), None)
            texts.insert(earlier + 1 if earlier is not None else later if later is not None else len(texts), (_told(rule), text))
        return "".join([*out, *[text for _, text in texts]])

    def _depends(self, name: str) -> tuple[dict[str, Any], dict[str, Any]]:
        want = ((self.want.get("depends") or {}).get(name)) or {}
        have = (self.current.get("depends") or {}).get(name) if isinstance(self.current.get("depends"), dict) else None
        return want, have if isinstance(have, dict) else {}

    def _leave_to_others(self) -> None:
        """Takes out of what is proposed for the agent the paths and the tools other parts have."""
        want, have = self._depends(self.found.agent)
        parts = self.current.get("depends")
        others = [part for name, part in parts.items() if name != self.found.agent and isinstance(part, dict)] if isinstance(parts, dict) else []

        def texts(part: dict[str, Any], key: str) -> list[str]:
            return [one for one in part[key] if isinstance(one, str)] if isinstance(part.get(key), list) else []

        repo = have.get("repo", want.get("repo"))
        paths = [os.path.normpath(path) for part in others if part.get("repo", repo) == repo for path in texts(part, "paths")]
        if want and paths:
            self.agents_paths = reads.beside_others(self.found, paths)
            want["paths"] = [self.found.from_top(one) for one in self.agents_paths]
        self.others_tools = {tool for part in others for tool in texts(part, "tools")} - set(texts(have, "tools"))
        tools = [tool for tool in want.get("tools") or [] if tool not in self.others_tools]
        if tools != want.get("tools", tools):
            for key, left in (("tools", tools), ("cites", {name: want["cites"][name] for name in tools})):
                if left:
                    want[key] = left
                else:
                    del want[key]

    def evidence(self, key: str) -> list[dict[str, Any]]:
        """The findings shown with a change of a key: those of what is proposed."""
        out = []
        for one in self.found.evidence.get(key, []):
            if one["what"] == "tool" and one["value"] in self.others_tools:
                continue
            if key == "agent.paths" and one["what"] == "paths":
                one = {**one, "value": self.agents_paths}
            elif key == "agent.paths" and one["value"] not in self.agents_paths:
                continue
            out.append(one)
        return out

    def _keep_tools(self) -> None:
        """The agent's tools as the file names them, with the ones read that it does not. Some that
        the code gives were not read, so one the file names may be one of those."""
        want, have = self._depends(self.found.agent)
        named = [one for one in have.get("tools") or [] if isinstance(one, str)] if isinstance(have.get("tools"), list) else []
        cites = {k: v for k, v in have["cites"].items() if isinstance(v, dict)} if isinstance(have.get("cites"), dict) else {}
        read = want.get("tools") or []
        if want and named:
            want["tools"] = [*named, *[one for one in read if one not in named]]
            want["cites"] = {name: want["cites"][name] if name in read else cites[name] for name in want["tools"] if name in read or name in cites}

    def _sections(self, name: str) -> list[render.Section]:
        """One `[depends]` table and its `cites` as the evidence would write them."""
        want, _ = self._depends(name)
        path = render.join_path("depends", name)
        out = [render.Section(path, "system", lines=[(k, v, None) for k, v in want.items() if k != "cites"])]
        return out + [render.Section(render.join_path("depends", name, "cites", one), "system", lines=[(k, v, None) for k, v in held.items()])
                      for one, held in (want.get("cites") or {}).items()]

    def _is_there(self, name: str) -> bool:
        """Whether a path counted from the checkout's top is a file, or a folder that holds one.
        What Python or an editor leaves of a folder that moved is not one."""
        root = Path(os.path.realpath(self.found.folder))
        top = root.parents[self.found.place.count("/")] if self.found.place else root
        path = top / name
        if os.path.isabs(name) or not os.path.isdir(path):
            return not os.path.isabs(name) and os.path.isfile(path)
        for _, folders, files in os.walk(path):
            folders[:] = [one for one in folders if one not in listing.SKIPPED]
            if any(one != ".DS_Store" for one in files):
                return True
        return False

    def moved_paths(self) -> tuple[list[str], list[str], list[str]]:
        """The agent's paths as the file should hold them, those that are new to it, and those of
        the file that are no longer there. A path of the file that is there is kept, whoever wrote
        it; one that is there only from the system's folder is written from the checkout's top."""
        want, have = self._depends(self.found.agent)
        held = have.get("paths") if isinstance(have.get("paths"), list) else []
        misplaced = self.misplaced()
        kept: list[str] = []
        gone: list[str] = []
        for one in held:
            if not isinstance(one, str):
                continue
            inside = self.found.from_top(one)
            if one.rstrip("/") not in misplaced and self._is_there(one):
                kept.append(one)
            elif self.found.place and self._is_there(inside):
                kept.append(inside)
            else:
                gone.append(one)
        new = [one for one in want.get("paths") or [] if not reads.under(one, kept)]
        return list(dict.fromkeys([*kept, *new])), new, gone

    def paths(self) -> tuple[str | None, str, bool]:
        agent = self.found.agent
        _, have = self._depends(agent)
        moved = self.moved_paths()[0]
        equal = have.get("paths") == moved
        found = toml_text.find(self.tables, render.join_path("depends", agent), array=False)
        if len(found) != 1:
            return None, "", equal
        table = found[0]
        span = table.keys.get("paths")
        until = span[1] if span is not None else table.own_end
        old = toml_text.text_of(self.lines, table.start, until)
        return old, toml_text.set_keys(self.lines, table, [("paths", moved)], until=until), equal

    def misplaced(self) -> list[str]:
        """The agent's `paths` that name its code from the setup's own folder, in a file whose
        paths, counted from the checkout's top as they are, do not hold all of that code."""
        want, have = self._depends(self.found.agent)
        held = [one.rstrip("/") for one in have.get("paths") or [] if isinstance(one, str)] if isinstance(have.get("paths"), list) else []
        if all(any(one == h or one.startswith(h + "/") for h in held) for one in want.get("paths") or []):
            return []
        return [one for one in self.found.paths if self.found.place and one in held]

    def depends(self, name: str) -> tuple[str | None, str, bool, bool]:
        """`(old, new, values_equal, citations_equal)` for one `[depends]` table and its `cites`."""
        want, have = self._depends(name)
        own = {"cited", "cites"} | ({"paths"} if name == self.found.agent else set())
        equal = bool(have) == bool(want) and all(have.get(k) == v for k, v in want.items() if k not in own)
        cites_equal = have.get("cited") == want.get("cited") and (have.get("cites") or {}) == (want.get("cites") or {})
        path = render.join_path("depends", name)
        found = toml_text.find(self.tables, path, array=False)
        if not have:
            anchor = [t for t in self.tables if t.path and t.path.startswith("depends.")] or toml_text.find(self.tables, "sweep")
            if not anchor:
                return None, "", equal, cites_equal
            last = anchor[-1]
            old = toml_text.text_of(self.lines, last.start, last.own_end)
            return old, old + "\n" + "\n".join(s.text() for s in self._sections(name)), equal, cites_equal
        if len(found) != 1:
            return None, "", equal, cites_equal
        index = self.tables.index(found[0])
        run = [found[0]]
        for table in self.tables[index + 1:]:
            if not (table.path and table.path.startswith(path + ".")):
                break
            run.append(table)
        if not want:
            return self.span(run[0], run[-1]), "", equal, cites_equal
        if equal:
            changed = [("cited", want.get("cited"))] if have.get("cited") != want.get("cited") else []
        else:
            changed = [(k, v) for k, v in want.items() if k not in ("cites", *(["paths"] if name == self.found.agent else []))
                       and have.get(k) != v]
        parts = [toml_text.set_keys(self.lines, run[0], changed)]
        if (have.get("cites") or {}) != (want.get("cites") or {}) or len(run) > 1:
            parts += [s.text() for s in self._sections(name)[1:]]
        else:
            parts += [toml_text.text_of(self.lines, t.start, t.own_end) for t in run[1:]]
        return self.span(run[0], run[-1]), "\n".join(parts), equal, cites_equal


def _sentence(key: str, look: _Look, citation_only: bool) -> str:
    found = look.found
    if citation_only:
        return "a line poisson.toml cites has moved, or its file was renamed with the same content."
    if key == "system.model":
        return f"the model the entry calls is `{found.model}` at {', '.join(found.model_cites)}, and poisson.toml says otherwise."
    if key == "system.entry" and found.entry is not None:
        return f"the entry is `{found.entry.symbol}` at {found.agent_cite}, and poisson.toml says otherwise."
    if key == "scenarios":
        have = {r.get("id") for r in look.current.get("scenarios") or [] if isinstance(r, dict)}
        new = [s for s in found.scenarios or [] if s.id not in have]
        if new:
            return f"scenario `{new[0].id}` is in {reads.cite(new[0].rel, new[0].line)} and is not in poisson.toml."
        return "the scenarios in the repo are not the ones poisson.toml holds."
    if key == "outcomes":
        said = "the outcomes the entry can end with are not the ones poisson.toml holds."
        if look.new_failures:
            replies = ", ".join(json.dumps(one, ensure_ascii=False) for one in look.new_failures)
            said += f" new here, and counted as a failure until you say otherwise: {replies}."
        return said
    if key == "agent.paths" and look.misplaced():
        return (f"the paths of poisson.toml are counted from the top of the git checkout, and {', '.join(look.misplaced())} is counted "
                f"from this folder: the agent's code is in {', '.join(found.from_top(one) for one in found.paths)}.")
    if key == "agent.paths":
        _, new, gone = look.moved_paths()
        said = [f"the agent uses {', '.join(new)}, which the paths of poisson.toml do not name."] if new else []
        said += [f"the paths of poisson.toml name {', '.join(gone)}, which is no longer there."] if gone else []
        return " ".join(said) or "the paths of poisson.toml are counted from the top of the git checkout, and one is counted from this folder."
    if key == f"depends.{found.agent}":
        _, have = look._depends(found.agent)
        named = set(have.get("tools") or [])
        new = [(n, w) for n, w in found.tools if n not in named and n not in look.others_tools]
        if new:
            return f"tool `{new[0][0]}` is defined at {new[0][1]} and is not in poisson.toml."
        return "the agent's tools or the parts it calls are not the ones poisson.toml holds."
    return f"the part `{key.split('.', 1)[1]}` is not in poisson.toml as the repo has it."


def pending(folder: str | os.PathLike[str], accepted: str | None) -> list[dict[str, Any]]:
    """The changes the repo's evidence proposes now, against `poisson.toml` as it stands. Reads
    the repo afresh, holds nothing over, writes nothing."""
    del accepted  # the server decides what is accepted; the evidence decides what is proposed
    root = Path(os.path.abspath(folder))
    text = _setup_text(root)
    if text is None:
        return []
    found = reads.read(root)
    try:
        look = _Look(found, text)
    except tomllib.TOMLDecodeError:
        return []
    basis = read_basis(root)
    digests = found.digests()
    keys = set(found.evidence)
    keys |= {k for k in basis if k.startswith("depends.") and k not in keys}
    changes = []
    for key in sorted(keys):
        citation_only = False
        if key == "system.entry":
            old, new, equal = look.entry()
        elif key == "system.model":
            old, new, equal = look.table_key("model")
        elif key == "scenarios":
            old, new, equal = look.scenarios()
        elif key == "outcomes":
            old, new, equal = look.outcomes()
        elif key == "agent.paths":
            old, new, equal = look.paths()
        else:
            old, new, equal, cites_equal = look.depends(key.split(".", 1)[1])
            citation_only = equal and not cites_equal
        if equal and not citation_only:
            continue                                   # the file holds what the evidence proposes
        if not citation_only and key in basis and basis[key] == digests.get(key) and not (key == "agent.paths" and look.misplaced()):
            continue                                   # the person's own value, the repo unchanged
        new = toml_text.ended_as(text, new)
        if old is not None and old == new:
            continue
        placed = old is not None and old != "" and text.count(old) == 1
        if placed and key in KEEPS_COMMENTS:
            left, held = persons_comments(new), persons_comments(old)
            placed = all(left.count(one) >= held.count(one) for one in held)
        if not placed:
            look.new_failures = []                     # nothing is counted as anything
        evidence = look.evidence(key)
        sentence = _sentence(key, look, citation_only)
        if not citation_only and key not in basis:
            sentence = f"{NEVER_ACCEPTED}: {sentence}"
        first = {"what": "change", "value": sentence if placed else NOT_PLACED,
                 "cited": sorted({c for f in evidence for c in f["cited"]}, key=reads._cite_order)}
        if not placed:
            evidence = [{"what": "change", "value": sentence, "cited": first["cited"]}, *evidence]
        if key == "system.entry" and look.sweep_left is not None:
            evidence = [{"what": "sweep", "value": look.sweep_left, "cited": []}, *evidence]
        changes.append({"key": key, "hunk": {"old": old, "new": new} if placed else None, "evidence": [first, *evidence],
                        "alters": "meaning" if key in MEANING else "graph", "citation_only": citation_only})
    return changes
