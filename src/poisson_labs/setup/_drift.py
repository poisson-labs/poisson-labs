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

One change needs no other evidence than the file: the agent's `paths` named from the setup's own
folder, where they are counted from the top of the git checkout, and so miss the agent's code.
"""

from __future__ import annotations

import json
import os
import tomllib
from pathlib import Path
from typing import Any

from . import _read as reads
from . import _render as render
from . import _toml_text as toml_text

SETUP_FILE = "poisson.toml"
BASIS_FILE = (".poisson", "lab", "basis.json")
BASIS_SCHEMA = "poisson.lab.basis/1"
MEANING = ("scenarios", "outcomes", "system.entry", "system.model")
NOT_PLACED = ("Poisson could not place this change in poisson.toml as it is now. Edit the file, or run "
              "poisson init to propose it again.")
NEVER_ACCEPTED = "never accepted through Poisson"
#: `[sweep]`'s `t_unit` and `horizon` as Poisson writes them for each kind of entry (`_render`).
SWEEP_OF = {"call": {"t_unit": "calls", "horizon": 1}, "conversation": {"t_unit": "turns", "horizon": render.HORIZON}}
#: Said once on a change of the entry's kind whose `[sweep]` holds a person's own values.
SWEEP_LEFT = {
    "conversation": "[sweep] is not as Poisson wrote it, so it is left as it is: a conversation entry is counted with "
                    't_unit = "turns" and horizon equal to [conversation] horizon.',
    "call": '[sweep] is not as Poisson wrote it, so it is left as it is: a call entry is counted with t_unit = "calls" and horizon = 1.',
}


#: The keys of `[conversation]` a proposal writes with Poisson's provisional value: no evidence
#: in the repo bears on them (the turn target is read from the repo, and is not one of them).
PROVISIONAL_TURNS = ("horizon", "simuser_model", "customer_version")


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
        #: The one line a change of the entry's kind says of a `[sweep]` it left alone, or `None`.
        self.sweep_left: str | None = None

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
        if have is None or all(have.get(k) == v for k, v in SWEEP_OF[now].items()):
            return old, new, equal                     # no `[sweep]`, or one that already counts the new kind
        found = toml_text.find(self.tables, "sweep", array=False)
        ours = all(have.get(k) == v for k, v in SWEEP_OF[was].items())
        if not ours or len(found) != 1 or found[0].start < last.own_end:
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
        wanted = {id(t) for t in self.tables if t.path in (first_path, follower, after)}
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
        between: str | None = None
        if run is None and has_rows:
            at = [i for i, t in enumerate(self.tables) if t.path == "scenarios"]
            axis = toml_text.find(self.tables, axes_path, array=False)
            together = at == list(range(at[0], at[-1] + 1))
            if together and len(axis) == 1 and self.tables.index(axis[0]) > at[-1]:
                run = [*self.tables[at[0]:at[-1] + 1], axis[0]]
                between = toml_text.text_of(self.lines, run[-2].own_end, axis[0].start)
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
        if between is not None:
            rows_text = "\n".join(parts[:-1])
            rows_text += "" if rows_text.endswith("\n") else "\n"
            return self.span(run[0], run[-2]) + between + self.span(run[-1], run[-1]), rows_text + between + parts[-1], equal
        return self.span(run[0], run[-1]), "\n".join(parts), equal

    def outcomes(self) -> tuple[str | None, str, bool]:
        want = self.want.get("outcomes") or {}
        have = self.current.get("outcomes") if isinstance(self.current.get("outcomes"), dict) else {}
        rules = self.want.get("rule") or []
        have_rules = self.current.get("rule") if isinstance(self.current.get("rule"), list) else []
        if "success" not in want and isinstance(have.get("success"), str):
            # The repo does not say what success is and the file does, so what each reply counts as
            # is the person's: the file is behind only on a reply or an exception it has no rule for.
            told = [(r.get("when"), r.get("path"), r.get("value")) for r in have_rules if isinstance(r, dict)]
            equal = all((r.get("when"), r.get("path"), r.get("value")) in told for r in rules)
        else:
            equal = all(have.get(k) == v for k, v in want.items()) and have_rules == rules
        run = self.group("outcomes", "rule")
        if run is None or run[0].path != "outcomes" or len([t for t in run if t.path == "outcomes"]) != 1:
            return None, "", equal
        changed = [(k, v) for k, v in want.items() if have.get(k) != v]
        parts = [toml_text.set_keys(self.lines, run[0], changed)]
        parts += [one.text() for one in render.rule_sections(self.found)]
        return self.span(run[0], run[-1]), "\n".join(parts), equal

    def _depends(self, name: str) -> tuple[dict[str, Any], dict[str, Any]]:
        want = ((self.want.get("depends") or {}).get(name)) or {}
        have = (self.current.get("depends") or {}).get(name) if isinstance(self.current.get("depends"), dict) else None
        return want, have if isinstance(have, dict) else {}

    def paths(self) -> tuple[str | None, str, bool]:
        agent = self.found.agent
        want, have = self._depends(agent)
        equal = have.get("paths") == want.get("paths")
        found = toml_text.find(self.tables, render.join_path("depends", agent), array=False)
        if len(found) != 1:
            return None, "", equal
        table = found[0]
        span = table.keys.get("paths")
        until = span[1] if span is not None else table.own_end
        old = toml_text.text_of(self.lines, table.start, until)
        return old, toml_text.set_keys(self.lines, table, [("paths", want.get("paths"))], until=until), equal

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
        built = [s for s in render.depends_sections(self.found) if s.path == path or s.path.startswith(path + ".")]
        if not have:
            anchor = [t for t in self.tables if t.path and t.path.startswith("depends.")] or toml_text.find(self.tables, "sweep")
            if not anchor:
                return None, "", equal, cites_equal
            last = anchor[-1]
            old = toml_text.text_of(self.lines, last.start, last.own_end)
            return old, old + "\n" + "\n".join(s.text() for s in built), equal, cites_equal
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
        subtables = [s for s in built if s.path != path]
        if (have.get("cites") or {}) != (want.get("cites") or {}) or len(run) > 1:
            parts += [s.text() for s in subtables]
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
        return "the outcomes the entry can end with are not the ones poisson.toml holds."
    if key == "agent.paths" and look.misplaced():
        return (f"the paths of poisson.toml are counted from the top of the git checkout, and {', '.join(look.misplaced())} is counted "
                f"from this folder: the agent's code is in {', '.join(found.from_top(one) for one in found.paths)}.")
    if key == "agent.paths":
        return f"the agent's code is in {', '.join(found.paths)}, and poisson.toml says otherwise."
    if key == f"depends.{found.agent}":
        _, have = look._depends(found.agent)
        named = set(have.get("tools") or [])
        new = [(n, w) for n, w in found.tools if n not in named]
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
        if old is not None and old == new:
            continue
        evidence = list(found.evidence.get(key, []))
        sentence = _sentence(key, look, citation_only)
        if not citation_only and key not in basis:
            sentence = f"{NEVER_ACCEPTED}: {sentence}"
        placed = old is not None and old != "" and text.count(old) == 1
        first = {"what": "change", "value": sentence if placed else NOT_PLACED,
                 "cited": sorted({c for f in evidence for c in f["cited"]}, key=reads._cite_order)}
        if not placed:
            evidence = [{"what": "change", "value": sentence, "cited": first["cited"]}, *evidence]
        if key == "system.entry" and look.sweep_left is not None:
            evidence = [{"what": "sweep", "value": look.sweep_left, "cited": []}, *evidence]
        changes.append({"key": key, "hunk": {"old": old, "new": new} if placed else None, "evidence": [first, *evidence],
                        "alters": "meaning" if key in MEANING else "graph", "citation_only": citation_only})
    return changes
