"""One read of a folder: the findings for each block, the evidence behind each decision key, the
keys a run needs and whether the system can be recorded.

A finding is `{what, value, cited}`, each citation `path:line` relative to the folder. A finding
with no citation is never made. A decision key's evidence is the findings behind it; its digest
leaves line numbers out, so a line that only moved does not change it.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import _data as data
from . import _listing as listing
from . import _python as python
from . import _used as used

ROUTE = "poisson mcp install --for claude-code --skill"
ROUTE_SENTENCE = f"{ROUTE} gives the setup to your coding agent, which can write what this read cannot."
LOOKED_FOR = {
    "entry": ("a module-level function that starts one conversation through the OpenAI client's chat calls, "
              "the OpenAI Agents SDK's runner or the Anthropic client's message calls"),
    "model": "the model's name, given as text to one of those calls or to an Agents SDK Agent",
    "scenarios": ("records that each hold an id and an input, in JSON, JSON lines, YAML or TOML, under a folder "
                  "named scenarios, evals, tests/scenarios or examples"),
    "outcomes": "a status the entry returns as text, or an exception it raises",
    "success": "a reply that is a word for the work being done, such as \"resolved\", \"success\" or \"done\"",
    "entry_kind": ("an entry that takes one argument, the scenario's input, or two, the conversation so far and "
                   "the customer's message"),
    "plays": "persona and goal: what the simulated customer plays",
    "turn_outcomes": "a guardrail tripwire the entry catches and answers with text",
    "tools": "the names of all the tools given at {lines}, each a function's name or text in the tool's JSON",
}
#: What is said of a model call this read saw and could not follow, where no entry is found.
UNFOLLOWED = {
    "place": "{where} calls the model, and makes its client in a way this read does not follow. Make the client at the top of the file.",
    "wrapped": ("{where} calls the model on a client that another call makes or wraps, which this read does not follow. "
                "Make the client at the top of the file with {client}(...) alone."),
    "elsewhere": "{where} calls the model from a place this read does not look. Make the call in a function at the top of the file.",
}
#: What a conversation's simulated customer can end with, and the outcome each gives: the open
#: harness's own endings, not read from the repo.
ENDINGS = (("goal_met", "resolved"), ("gave_up", "unresolved"), ("unknown", "unresolved"))
GUARDRAIL_BLOCKED = "guardrail_blocked"
SUCCESS_WORDS = ("resolved", "success", "succeeded", "solved", "ok", "done", "completed", "complete")
#: What a file or a folder of `paths` the entry brings in is called in a finding.
FILE_FOUND, FOLDER_FOUND = "file found", "folder found"
SLUG = re.compile(r"[^a-z0-9]+")
#: A name the lab can use for a system as it stands: the form `[system] name` takes.
NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
SETUP_NAME = "poisson.toml"


def slug(name: str) -> str:
    return SLUG.sub("-", name.lower()).strip("-") or "system"


def named(root: Path) -> str:
    """The system's name: the name the folder's own `poisson.toml` already gives it, when
    the folder holds one and that name is a slug, so a proposal for a system a person has named
    keeps its name and can be accepted for it; else the folder's name made a slug. Only
    `[system] name` is read from the file here."""
    name = _table(_written(root), "system").get("name")
    return name if isinstance(name, str) and NAME.fullmatch(name) else slug(root.name)


def _written(root: Path) -> dict[str, Any]:
    """The folder's own `poisson.toml`, or nothing where there is none that parses."""
    text = listing.read_text(root, SETUP_NAME)
    try:
        return tomllib.loads(text) if text is not None else {}
    except (tomllib.TOMLDecodeError, RecursionError):
        return {}


def _table(held: dict[str, Any], name: str) -> dict[str, Any]:
    table = held.get(name)
    return table if isinstance(table, dict) else {}


def entry_written(root: Path) -> tuple[str | None, list[str]]:
    """The function the folder's own `poisson.toml` names as its entry, the one a conversation's
    turns are given to, else the one a call is made of; and the folders it says imports start from."""
    held = _written(root)
    name = _table(held, "conversation").get("turn_target", _table(held, "entry").get("target"))
    roots = _table(held, "entry").get("pythonpath")
    return name if isinstance(name, str) else None, \
        [one.rstrip("/") for one in roots if isinstance(one, str)] if isinstance(roots, list) else []


def cite(rel: str, line: int) -> str:
    return f"{rel}:{line}"


def finding(what: str, value: Any, cited: list[str]) -> dict[str, Any]:
    return {"what": what, "value": value, "cited": sorted(dict.fromkeys(cited), key=_cite_order)}


def _cite_order(text: str) -> tuple[str, int]:
    path, _, line = text.rpartition(":")
    return path, int(line) if line.isdigit() else 0


def digest(findings: list[dict[str, Any]]) -> str:
    """A decision key's evidence digest: each finding's `what`, `value` and cited paths,
    sorted, line numbers left out."""
    return digest_of(told(f) for f in findings)


def told(one: dict[str, Any]) -> str:
    """A finding as a digest holds it."""
    return json.dumps([one["what"], one["value"], sorted({c.rpartition(":")[0] for c in one["cited"]})], sort_keys=True)


def digest_of(held: Iterable[str]) -> str:
    return hashlib.sha256(json.dumps(sorted(held)).encode("utf-8")).hexdigest()


@dataclass
class Read:
    folder: Path
    name: str
    whole: bool
    stopped: str | None
    #: Where the folder is in its git checkout, from the top. Everything read is named from the
    #: folder; the `[depends]` tables name it from the checkout's top (`from_top`).
    place: str = ""
    entries: list[python.Function] = field(default_factory=list)
    entry: python.Function | None = None
    #: How the harness calls the entry: `call` with the scenario's input alone, `conversation`
    #: with the conversation so far and the customer's message, `None` when it is neither.
    entry_kind: str | None = None
    #: The package roots the entry's imports are followed under, as `[entry] pythonpath` holds them.
    pythonpath: list[str] = field(default_factory=list)
    root_findings: list[dict[str, Any]] = field(default_factory=list)
    #: Two models or more a conversation runs on: each shown, none requested.
    models_shown: list[tuple[str, list[str]]] = field(default_factory=list)
    #: The models the guardrails' own agents run, each with its lines: shown, never requested.
    guardrail_models: dict[str, list[str]] = field(default_factory=dict)
    client: str | None = None             # the [model] client word
    provider: str | None = None
    model: str | None = None
    model_cites: list[str] = field(default_factory=list)
    #: The environment variables the entry's calls read a model's name from.
    model_variables: set[str] = field(default_factory=set)
    #: Whether `model` is only what such a variable falls back to: what runs when nobody chose one.
    model_default: bool = False
    result_kind: str | None = None
    tools: list[tuple[str, str]] = field(default_factory=list)          # (name, citation)
    #: The lines that give tools the read could not name all of.
    tools_unread: list[str] = field(default_factory=list)
    #: Where no entry is found: the model call seen that was not followed, and what to change there.
    unfollowed: str | None = None
    providers: list[tuple[str, str]] = field(default_factory=list)      # (provider, citation of the client)
    services: list[tuple[str, str]] = field(default_factory=list)       # (host, citation)
    paths: list[str] = field(default_factory=list)
    #: Every file of the folder the entry is found to use, the files read in the folder, and those of
    #: them no path is named for (`_brought`).
    used: list[str] = field(default_factory=list)
    listed: tuple[str, ...] = ()
    apart: set[str] = field(default_factory=set)
    #: The files `paths` names beyond the entry's own and its tools', and the folders named in their
    #: place: `(the path, whether it is a folder, the lines it was read at)`. One outside this
    #: folder, elsewhere in the checkout, starts with `..`.
    brought: list[tuple[str, bool, list[str]]] = field(default_factory=list)
    agent_cite: str | None = None
    groups: dict[str, list[data.Scenario]] = field(default_factory=dict)
    scenarios: list[data.Scenario] | None = None
    outcomes: dict[str, Any] | None = None
    recordable: dict[str, Any] = field(default_factory=dict)
    #: The variable the first client `recordable` cites should read its address from.
    address_variable: str | None = None
    keys: list[str] = field(default_factory=list)
    blocks: dict[str, dict[str, list[dict[str, Any]]]] = field(default_factory=dict)
    evidence: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    @property
    def agent(self) -> str:
        return self.name

    def from_top(self, named: str) -> str:
        """A path, or a `path:line`, of the folder as it is named from the checkout's top."""
        return os.path.normpath(f"{self.place}/{named}") if self.place else named

    @property
    def conversation(self) -> bool:
        return self.entry is not None and self.entry_kind == "conversation"

    def digests(self) -> dict[str, str]:
        """Each decision key's digest. The outcomes' one holds the text of each guardrail's reply
        too, which the finding only cites: a rule tells the reply by its text, so another text is
        another rule. An agent with no guardrail has the digest of its findings alone."""
        held = {key: digest(found) for key, found in sorted(self.evidence.items())}
        replies = sorted(one["value"] for one in (self.outcomes or {}).get("rules", ()) if one["outcome"] == GUARDRAIL_BLOCKED)
        if replies and "outcomes" in held:
            held["outcomes"] = hashlib.sha256(json.dumps([held["outcomes"], replies]).encode("utf-8")).hexdigest()
        return held


def read(folder: str | os.PathLike[str], *, entry: str | None = None) -> Read:
    """One read of the folder. `entry` names the entry a person chose among several that fit,
    as `module:function`, and where it is not given the folder's own `poisson.toml` names it; a
    name that is none of them chooses nothing."""
    files = listing.listing(folder)
    root = files.folder
    found = Read(root, named(root), files.whole, files.stopped, place=listing.place(root))
    texts: dict[str, str] = {}
    scenario_files: list[tuple[str, str]] = []
    env_files: list[str] = []
    for rel in files.files:
        base = rel.rsplit("/", 1)[-1]
        if listing.env_like(base):
            env_files.append(rel)
            continue
        if rel.endswith(".py"):
            text = listing.read_text(root, rel)
            if text is not None:
                texts[rel] = text
        elif data.folder_of(rel) is not None and listing.wanted(rel):
            text = listing.read_text(root, rel)
            if text is not None:
                scenario_files.append((rel, text))
    _scenarios(found, scenario_files)
    reader = _fitting(found, python.read(texts), entry, *entry_written(root))
    _entry(found, reader)
    _brought(found, reader, files)
    _outcomes(found)
    _recordable(found, reader)
    _keys(found, reader, root, env_files)
    _blocks(found)
    return found


# ---- the scenarios


def _scenarios(found: Read, files: list[tuple[str, str]]) -> None:
    for rel, text in sorted(files):
        group = data.folder_of(rel) or ""
        for row in data.scenarios(rel, text):
            held = found.groups.setdefault(group, [])
            if all(one.id != row.id for one in held):      # an id given twice is the first one
                held.append(row)
    if len(found.groups) == 1:
        found.scenarios = next(iter(found.groups.values()))


# ---- how the system is called, and its parts


def _fitting(found: Read, reader: Any, chosen: str | None, written: str | None, roots: list[str]) -> Any:
    """Sets the functions that fit as the entry, and gives the reader they are read with. The first
    read follows every folder an import of the repo's is held under. One that no file the entry
    reaches needs may hold a file named like a library, so the files are read again without it.
    `written` and `roots` are the setup file's own entry and the folders it names: the one its entry
    is named from is kept."""
    found.entries = _candidates(found, reader, chosen if chosen is not None else written)
    if not found.entries:
        return reader

    def named_from(function: python.Function, folder: str) -> bool:
        rel = function.module.rel
        return rel.startswith(folder + "/") and written == f"{python.path_name(rel[len(folder) + 1:])}:{function.name}"

    kept = [folder for folder in roots if any(named_from(function, folder) for function in found.entries)]
    needed = reader.needed({function.module.rel for function in found.entries}, kept)
    if needed == reader.roots:
        return reader
    again = reader.again(needed)
    one = found.entries[0] if len(found.entries) == 1 else None
    entries = _candidates(found, again, f"{python.path_name(one.module.rel)}:{one.name}" if one is not None else chosen)
    if not entries:
        return reader
    found.entries = entries
    return again


def _candidates(found: Read, reader: Any, chosen: str | None) -> list[python.Function]:
    customers = {s.customer for rows in found.groups.values() for s in rows if s.customer}
    tools_named: set[tuple[str, str]] = set()
    candidates = []
    for module in reader.modules.values():
        for function in module.functions.values():
            for call in function.calls:
                for home, tool in call.tools.named:
                    tools_named |= {(module.name, tool), (home.name, tool)}
    for module in sorted(reader.modules.values(), key=lambda m: m.rel):
        for function in sorted(module.functions.values(), key=lambda f: f.line):
            if function.calls and not function.is_tool and not function.is_guardrail and function.symbol not in customers \
                    and (module.name, function.name) not in tools_named:
                candidates.append(function)
    # The harness calls an entry with one argument or with two. A function that takes neither
    # number (a terminal loop's `main()`) is no entry while another function fits.
    fits = [function for function in candidates if function.required in (1, 2)]
    if fits:
        candidates = fits
    # Several fit: the one a person chose is the entry, and the read is of it alone. Its module may
    # be named from any folder above it.
    module, _, name = (chosen or "").partition(":")
    picked = [one for one in candidates if one.name == name and f".{python.path_name(one.module.rel)}".endswith(f".{module}")] if module else []
    exact = [one for one in picked if one.symbol == chosen]
    return exact or (picked if len(picked) == 1 else candidates)


def _entry(found: Read, reader: Any) -> None:
    """How the system is called and its parts, for the functions `_fitting` set; asked for by itself,
    for every function that fits."""
    if not found.entries:
        found.entries = _candidates(found, reader, None)
    candidates = found.entries
    if len(candidates) == 1:
        found.entry = candidates[0]
        found.entry_kind = {1: "call", 2: "conversation"}.get(candidates[0].required)
    models = []
    defaults = []
    shapes = set()
    several = False
    for function in candidates:
        for call in function.calls:
            shapes.add(call.shape)
            reads = [call.model, *[agent.read for _, agent in reader.runs(call)]]
            found.model_variables |= {one.env for one in reads if one is not None and one.env is not None}
            if call.starts:
                held, guards = _conversation_models(reader, call)
                several = several or len(held) > 1
                models += held
                for name, cites in guards:
                    found.guardrail_models.setdefault(name, []).extend(cites)
            elif call.model is not None:
                (models if call.model.env is None else defaults).append((call.model.text, [cite(*one) for one in call.model.cited]))
    # A model written as text is the one a call runs on. What a variable's default names is asked
    # for where no call says more.
    models = models or defaults
    named = list(dict.fromkeys(m for m, _ in models))
    if len(named) == 1:
        found.model = models[0][0]
        found.model_default = all(_defaults_only(reader, call) for function in candidates for call in function.calls)
        found.model_cites = sorted({c for _, cites in models for c in cites}, key=_cite_order)
    elif several:
        found.models_shown = [(name, sorted({c for m, cites in models if m == name for c in cites}, key=_cite_order)) for name in named]
    _roots(found, reader)
    if len(shapes) == 1:
        shape = next(iter(shapes))
        found.client = shape
        found.provider = python.BY_SHAPE[shape]["provider"]
    entry = found.entry
    if not found.entries:
        calls = [(used.a_test(rel), python.UNFOLLOWED.index(why), rel, line, client) for why, rel, line, client in reader.unfollowed()]
        for _, why, rel, line, client in sorted(calls)[:1]:
            found.unfollowed = UNFOLLOWED[python.UNFOLLOWED[why]].format(where=cite(rel, line), client=client)
    if entry is None:
        return
    found.agent_cite = cite(entry.module.rel, entry.line)
    kinds = entry.shapes_returned
    found.result_kind = "dict" if kinds == {"dict"} else "str" if kinds == {"str"} else None
    tools: dict[str, str] = {}
    modules = {entry.module.rel}

    def take(given: python.Tools) -> None:
        for home, name in given.named:
            where = reader.tool_line(home, name)
            if where is not None:
                modules.add(where[0])
            tools.setdefault(name, cite(*(where or given.line)))
        for name, where in given.written:
            tools.setdefault(name, cite(*where))
        if given.unread and cite(*given.line) not in found.tools_unread:
            found.tools_unread.append(cite(*given.line))

    for call in entry.calls:
        if call.agent is None:
            take(call.tools)
            continue
        agents = reader.reached(call)
        for home, agent in agents:
            modules.add(home.rel)
            take(agent.tools)
        if call.starts:
            modules |= {home.rel for home, _ in reader.guards(agents)}
    for function in entry.module.functions.values():
        if function.is_tool and function.name not in tools:
            tools[function.name] = cite(entry.module.rel, function.line)
    found.tools = sorted(tools.items())
    providers: dict[str, str] = {}
    for call in entry.calls:
        provider = python.BY_SHAPE[call.shape]["provider"]
        where = cite(call.client.rel, call.client.line) if call.client is not None else \
            cite(call.agent[0].rel, call.agent[1].line) if call.agent is not None else cite(entry.module.rel, call.line)
        providers.setdefault(provider, where)
    found.providers = sorted(providers.items())
    services: dict[str, str] = {}
    for function in [entry, *[f for m in reader.modules.values() for f in m.functions.values()
                              if any(c == cite(m.rel, f.line) for c in tools.values())]]:
        for host, line in function.http:
            services.setdefault(host, cite(function.module.rel, line))
    found.services = sorted(services.items())
    found.used = sorted(modules)
    found.paths = sorted({rel.split("/", 1)[0] for rel in modules})


#: A folder is named in the place of its files when more than this many of them are found, and they
#: are more than half of what it holds.
FEW = 3


def _brought(found: Read, reader: Any, files: listing.Listing) -> None:
    """The files the entry plainly brings in that `paths` does not hold yet: each module of the
    repo its imports reach, and each file those modules open to read by a name written out. Each is
    named with the line it was read at. Never one the listing leaves out (git ignores it, or it is in
    a folder never read), an environment file, a file outside the checkout, the setup file, or a
    scenario's own file, which is what the agent is measured with."""
    if found.entry is None:
        return
    root = files.folder
    listed = set(files.files)
    apart = {SETUP_NAME} | {row.rel for rows in found.groups.values() for row in rows}
    held: dict[str, list[str]] = {}
    far: dict[str, list[str]] = {}

    def take(rel: str, cites: list[str]) -> None:
        if rel in listed and rel not in apart and listing.may_be_named(root, rel):
            held.setdefault(rel, cites)
            led = os.path.relpath(os.path.realpath(root / rel), os.path.realpath(root)).replace(os.sep, "/")
            if led != rel and led in listed and led not in apart:
                held.setdefault(led, cites)

    uses = used.Used(reader, str(root))
    for module, line in uses.modules(found.entry.module):
        if line is not None:
            take(module.rel, [cite(*line)])
        for path, lines in uses.opened(module):
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            cites = sorted(dict.fromkeys(cite(*one) for one in lines), key=_cite_order)
            if not rel.startswith("../"):
                take(rel, cites)
            elif found.place and not found.from_top(rel).startswith("../"):
                far.setdefault(rel, cites)
    own = found.paths
    found.used, found.listed, found.apart = sorted({*found.used, *held}), files.files, apart
    held = {rel: cites for rel, cites in held.items() if not under(rel, own)}
    beside = listing.beside(root, found.place, [found.from_top(rel) for rel in far]) if far else set()
    for name in _named(sorted(held), files.files, apart):
        # A folder is cited with the lines of as many files as it takes to name one.
        lines = [c for rel in sorted(held) if under(rel, [name]) for c in held[rel][:1]][:FEW + 1] if name not in held else held[name]
        found.brought.append((name, name not in held, list(dict.fromkeys(lines))))
    found.brought += [(rel, False, cites) for rel, cites in sorted(far.items()) if found.from_top(rel) in beside]
    found.paths = sorted([*own, *[name for name, _, _ in found.brought]], key=found.from_top)


def beside_others(found: Read, theirs: list[str]) -> list[str]:
    """`paths` without what other parts declare, `theirs` as counted from the checkout's top. A
    folder that holds a file of theirs is named by the files in it that the agent uses and no other
    part has."""
    out: list[str] = []
    for one in found.paths if "." not in theirs else []:
        name = found.from_top(one)
        if under(name, theirs):
            continue
        if not any(under(path, [name]) for path in theirs):
            out.append(one)
            continue
        others = {rel for rel in found.listed if under(rel, [one]) and under(found.from_top(rel), theirs)}
        out += _named([rel for rel in found.used if under(rel, [one]) and rel not in others], found.listed, found.apart | others)
    return sorted(dict.fromkeys(out), key=found.from_top)


def under(rel: str, paths: list[str]) -> bool:
    """Whether a file is one of these paths or in a folder that is."""
    return any(rel == one or rel.startswith(one.rstrip("/") + "/") for one in paths)


def _named(names: list[str], listed: tuple[str, ...], apart: set[str], top: str = "") -> list[str]:
    """How the files found under `top` are named: each by itself, so that an edit to a file beside
    them is no edit of the agent; or a whole folder, where the agent uses most of it and a file put
    there is most likely the agent's too. A folder that holds a test, an environment file or a
    scenario is never named whole."""
    out: list[str] = []
    for part in sorted({name[len(top):].split("/", 1)[0] for name in names}):
        path = top + part
        if path in names:
            out.append(path)
            continue
        mine = [name for name in names if name.startswith(path + "/")]
        there = [name for name in listed if name.startswith(path + "/")]
        whole = len(mine) > FEW and 2 * len(mine) > len(there) and not any(
            name in apart or used.a_test(name) or listing.env_like(name.rsplit("/", 1)[-1]) for name in there)
        out += [path] if whole else _named(mine, listed, apart, path + "/")
    return out


def _models_of(agents: list[Any]) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """The models these agents are given, each with the lines that say so: those given as text,
    and the text fallbacks of a read of a variable the open harness sets to the requested model."""
    texts: dict[str, list[str]] = {}
    fallbacks: dict[str, list[str]] = {}
    for _, agent in agents:
        held = agent.read
        if held is None:
            continue
        into = fallbacks if held.env in python.SDK["model_env"] else texts
        into.setdefault(held.text, []).append(cite(*held.cited[-1]))
    return texts, fallbacks


def _conversation_models(reader: Any, call: Any) -> tuple[list[tuple[str, list[str]]], list[tuple[str, list[str]]]]:
    """The models a conversation runs on, each with the lines that say so, and the models its
    guardrails run on. The conversation's own agents are the ones it can reach: the entry's
    agent and those handed to. A model given as text runs whatever the environment says; one
    read from a variable the open harness sets to the requested model is only that read's
    fallback. One model given as text is the conversation's model, cited at the text and at the
    variable; with none, the one fallback; two of either are both given back.

    The agents the guardrail functions run are no part of that: a run sets the variable to the
    requested model, so requesting a guardrail's model would run every agent on it. Their
    models are given back apart, to be shown."""
    agents = reader.reached(call)
    guards = [one for one in reader.guards(agents) if all(one[1] is not seen for _, seen in agents)]
    guard_texts, guard_fallbacks = _models_of(guards)
    shown = list({**guard_fallbacks, **guard_texts}.items()) if guard_texts else []
    texts, fallbacks = _models_of(agents)
    variables = [c for cites in fallbacks.values() for c in cites]
    if len(texts) == 1:
        return [(name, cites + variables) for name, cites in texts.items()], shown
    if texts:
        return list(texts.items()), shown
    if fallbacks:
        return list(fallbacks.items()), shown
    # No agent of the conversation's own names a model: what its guardrails' agents run is all
    # the code says, and is read as before.
    if len(guard_texts) == 1:
        return [(name, cites + [c for cs in guard_fallbacks.values() for c in cs]) for name, cites in guard_texts.items()], []
    return list((guard_texts or guard_fallbacks).items()), []


def _defaults_only(reader: Any, call: Any) -> bool:
    """Whether the models of a call are each only what an environment variable falls back to. A
    conversation's are its own agents', and its guardrails' where none of its own names one."""
    agents = reader.reached(call) if call.starts else []
    reads = [agent.read for _, agent in agents if agent.read is not None] or \
        [agent.read for _, agent in reader.guards(agents) if agent.read is not None] if call.starts else [call.model]
    return all(one is None or one.env is not None for one in reads)


def _roots(found: Read, reader: Any) -> None:
    """The package roots: the ones the entry's own imports are followed under, which the file
    holds as `[entry] pythonpath`, each import cited with the first line of the module it
    resolves to; and, for an import two folders hold, both folders shown and neither taken."""
    def first_line(rel: str) -> list[str]:
        return [cite(rel, 1)] if reader.lines.get(rel, 0) >= 1 else []

    reach = [module for function in ([found.entry] if found.entry is not None else found.entries)
             for module in reader.closure(function.module)]
    rels = {module.rel for module in reach}
    taken = set(reader.roots)
    if found.entry is not None:
        found.pythonpath = sorted({module.root for module in reach if module.root is not None})
        cited: list[str] = []
        for one in reader.root_imports:
            folders = {folder for folder, _ in one.held}
            if one.rel in rels and len(folders) == 1 and folders <= taken and folders <= set(found.pythonpath):
                cited += [cite(one.rel, one.line), *first_line(one.held[0][1])]
        if found.pythonpath and cited:
            found.root_findings.append(finding("pythonpath", list(found.pythonpath), cited))
        elif found.pythonpath:
            found.root_findings.append(finding("pythonpath", list(found.pythonpath), [cite(found.entry.module.rel, found.entry.line)]))
    shown: dict[str, list[str]] = {}
    for one in reader.root_imports:
        if len({folder for folder, _ in one.held}) > 1 and (one.rel in rels or not found.entries):
            for folder, rel in one.held:
                shown.setdefault(folder, []).extend([cite(one.rel, one.line), *first_line(rel)])
    found.root_findings += [finding("pythonpath", folder, cited) for folder, cited in sorted(shown.items())]


# ---- what counts as not resolved


def _turn_outcomes(found: Read, entry: Any) -> None:
    """A conversation entry's outcomes. From the code, cited: a guardrail tripwire the entry
    catches and answers with text is `guardrail_blocked`, told by that text in the reply, and
    its rule comes first so a refusal is a refusal whatever the customer says next. Then the
    harness's own endings for a customer that says why it ended, which the repo gives no
    evidence for."""
    refusals: dict[str, list[str]] = {}
    for handler, returned, text, where in entry.tripwires:
        refusals.setdefault(text, []).extend([cite(entry.module.rel, handler), cite(entry.module.rel, returned), cite(*where)])
    rules = [{"outcome": GUARDRAIL_BLOCKED, "when": "result_contains", "value": text} for text in refusals]
    findings = [finding("outcome", GUARDRAIL_BLOCKED, [c for cites in refusals.values() for c in cites])] if refusals else []
    found.outcomes = {
        "success": "resolved", "failure": [*([GUARDRAIL_BLOCKED] if refusals else []), "unresolved", "max_turns", "app_error"],
        "default": "max_turns", "cited_rules": len(rules), "provisional": True,
        "rules": rules + [{"outcome": outcome, "when": "ended", "value": ended} for ended, outcome in ENDINGS],
        "findings": findings}


def counted(words: list[str]) -> tuple[str | None, list[str], str | None]:
    """What each fixed reply is proposed as: `(success, failures, default)`. The first that is a
    word known to mean success is the success. Fixed replies beside the model's own are most often
    what the agent says on giving up, so where none is such a word each is a failure, and what
    success is, with what a reply no rule names counts as, is the person's to say: neither is
    proposed."""
    success = next((w for w in words if w.lower() in SUCCESS_WORDS), None)
    failure = [w for w in words if w != success]
    return success, failure, None if success is None else failure[0] if failure else "app_error"


def _outcomes(found: Read) -> None:
    entry = found.entry
    if entry is None:
        return
    if found.conversation:
        _turn_outcomes(found, entry)
        return
    literals: dict[str, list[str]] = {}
    paths: dict[str, str | None] = {}
    for word, key, line in entry.returns:
        literals.setdefault(word, []).append(cite(entry.module.rel, line))
        paths.setdefault(word, key)
    raised: dict[str, list[str]] = {}
    for name, line in entry.raises:
        raised.setdefault(name, []).append(cite(entry.module.rel, line))
    if not literals and not raised:
        return
    words = list(literals)
    success, failure, default = counted(words)
    rules = []
    for word in words:
        if paths[word] is not None:
            rules.append({"outcome": word, "when": "result_path_equals", "path": paths[word], "value": word})
        else:
            rules.append({"outcome": word, "when": "result_regex", "value": "^" + re.escape(word) + "$"})
    for name in raised:
        rules.append({"outcome": default or "app_error", "when": "exception", "value": name})
    found.outcomes = {"success": success, "failure": failure, "default": default, "rules": rules,
                      "findings": [finding("outcome", w, c) for w, c in literals.items()] +
                                  [finding("exception", n, c) for n, c in raised.items()]}


# ---- whether it can be recorded


def _recordable(found: Read, reader: Any) -> None:
    """Whether every model client the system uses, and the simulated customer's, takes its
    address from the variable a run sets to the gateway. When one does not, `value` is false,
    `which` says whose client it is, `why` is the first word of `python.ADDRESS_WORDS` met, and
    `cited` holds that word's lines first, then the others', each by path and line."""
    # (why or None, the line to cite, the variable the client should read)
    system: list[tuple[str | None, str, str]] = []
    for function in found.entries:
        for call in function.calls:
            if call.client is not None:
                system.append(_client_row(call.client))
            elif call.agent is not None:
                system.append((None, cite(call.agent[0].rel, call.agent[1].line), ""))
                # An agent given a model object that makes its own calls is not reached by the
                # base-address variable, whatever the runner's own shape reads.
                for home, agent in reader.runs(call):
                    system += [(why, cite(rel, line), variable) for rel, line, why, variable in reader.unrecorded_model(home, agent)]
            else:
                system.append((None, cite(function.module.rel, call.line), ""))
    customer: list[tuple[str | None, str, str]] = []
    for symbol in sorted({s.customer for rows in found.groups.values() for s in rows if s.customer}):
        function = reader.function(symbol)
        for call in function.calls if function is not None else []:
            if call.client is not None:
                customer.append(_client_row(call.client))
    if not system and not customer:
        found.recordable = {"value": None, "which": None, "cited": []}
        return
    for which, rows in (("system", system), ("customer", customer)):
        held = [row for row in rows if row[0] is not None]
        if not held:
            continue
        why = min((row[0] for row in held), key=python.ADDRESS_WORDS.index)
        first = sorted({c for w, c, _ in held if w == why}, key=_cite_order)
        rest = sorted({c for w, c, _ in held if w != why} - set(first), key=_cite_order)
        found.recordable = {"value": False, "which": which, "why": why, "cited": first + rest}
        found.address_variable = next(v for w, c, v in held if w == why and c == first[0])
        return
    found.recordable = {"value": True, "which": None, "cited": sorted({c for _, c, _ in system + customer}, key=_cite_order)}


def _client_row(client: Any) -> tuple[str | None, str, str]:
    """A client's word, the line to cite (its address's when the word is there), and its variable."""
    if client.why is None:
        return None, cite(client.rel, client.line), client.variable
    return client.why, cite(client.rel, client.address_line), client.variable


# ---- the keys a run needs


#: The variables a client reads its model's name from. A run sets them itself, to the setup's
#: requested model: they are read like a key and are none, so `keys` never names one.
MODEL_NAME_VARIABLES = frozenset(name for row in python.SHAPES for name in row.get("model_env", ()))


def _keys(found: Read, reader: Any, root: Path, env_files: list[str]) -> None:
    names: set[str] = set()
    for function in found.entries:
        for call in function.calls:
            names.add(python.BY_SHAPE[call.shape]["key_env"])
    for module in reader.modules.values():
        names |= {n for n in module.env_names if n}
    for rel in env_files:
        text = listing.read_text(root, rel)
        if text is not None:
            names |= set(data.env_names(text))
            del text
    found.keys = sorted(names - MODEL_NAME_VARIABLES - found.model_variables)


# ---- the four blocks' findings, and each decision key's evidence


def _not_found(what: str) -> dict[str, Any]:
    return {"what": what, "looked_for": LOOKED_FOR[what], "route": ROUTE_SENTENCE}


def _blocks(found: Read) -> None:
    system: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    for function in found.entries:
        system.append(finding("entry", function.symbol, [cite(function.module.rel, function.line)]))
    if not found.entries:
        said = _not_found("entry")
        missing.append({**said, "looked_for": f"{said['looked_for']}. {found.unfollowed}"} if found.unfollowed else said)
    if found.entry is not None and found.entry_kind is None:
        missing.append(_not_found("entry_kind"))
    elif found.conversation and found.agent_cite:
        system.append(finding("entry_kind", "conversation", [found.agent_cite]))
    system += found.root_findings
    if found.model is not None:
        system.append(finding("model", found.model, found.model_cites))
    elif found.models_shown:
        system += [finding("model", name, cites) for name, cites in found.models_shown]
    else:
        missing.append(_not_found("model"))
    system += [finding("guardrail_model", name, cites) for name, cites in found.guardrail_models.items()]
    for provider, where in found.providers:
        system.append(finding("client", found.client if found.client else provider, [where]))
    if found.entry is not None and found.result_kind is not None:
        lines = [cite(found.entry.module.rel, line) for _, _, line in found.entry.returns] or [found.agent_cite or ""]
        system.append(finding("result_kind", found.result_kind, [c for c in lines if c]))
    for name, where in found.tools:
        system.append(finding("tool", name, [where]))
    if found.tools_unread:
        missing.append({**_not_found("tools"), "looked_for": LOOKED_FOR["tools"].format(lines=", ".join(found.tools_unread))})
    for host, where in found.services:
        system.append(finding("service", host, [where]))
    if found.paths and found.agent_cite:
        system.append(finding("paths", found.paths, [found.agent_cite]))
        system += [finding(FOLDER_FOUND if folder else FILE_FOUND, name, cites) for name, folder, cites in found.brought]
    customers = sorted({(s.customer, cite(s.rel, s.line)) for rows in found.groups.values() for s in rows if s.customer})
    for symbol in sorted({c for c, _ in customers}):
        system.append(finding("customer", symbol, [w for c, w in customers if c == symbol]))
    if found.recordable.get("cited"):
        system.append(finding("recordable", found.recordable["value"], found.recordable["cited"]))
    # What the simulated customer plays is a conversation's alone, and is read, never made up.
    scenario_findings = [finding("scenario", {"id": s.id, "input": s.input, **(dict(s.plays) if found.conversation else {})},
                                 [cite(s.rel, s.line)])
                         for group in sorted(found.groups) for s in found.groups[group]]
    scenarios_missing = [] if found.groups else [_not_found("scenarios")]
    if found.conversation and any(not s.plays for rows in found.groups.values() for s in rows):
        scenarios_missing.append({"what": "persona and goal", "looked_for": LOOKED_FOR["plays"], "route": ROUTE_SENTENCE})
    outcome_findings = list(found.outcomes["findings"]) if found.outcomes else []
    outcomes_missing = [] if outcome_findings else [{**_not_found("outcomes"), "looked_for": LOOKED_FOR["turn_outcomes"]}] \
        if found.conversation else [_not_found("outcomes")]
    if found.entry is not None and not found.conversation and (found.outcomes or {}).get("success") is None:
        outcomes_missing.append(_not_found("success"))
    found.blocks = {
        "system": {"findings": system, "not_found": missing},
        "scenarios": {"findings": scenario_findings, "not_found": scenarios_missing},
        "outcomes": {"findings": outcome_findings, "not_found": outcomes_missing},
        "cap": {"findings": [], "not_found": []},
    }
    evidence: dict[str, list[dict[str, Any]]] = {}
    if found.entry is not None:
        evidence["system.entry"] = [f for f in system if f["what"] in ("entry", "result_kind", "entry_kind", "pythonpath")]
    if found.model is not None:
        evidence["system.model"] = [f for f in system if f["what"] in ("model", "client")]
    if found.scenarios is not None:
        evidence["scenarios"] = [f for f in scenario_findings]
    if found.outcomes is not None:
        evidence["outcomes"] = outcome_findings
    if found.entry is not None and found.agent_cite:
        evidence["agent.paths"] = [f for f in system if f["what"] in ("paths", FILE_FOUND, FOLDER_FOUND)]
        evidence[f"depends.{found.agent}"] = [finding("agent", found.agent, [found.agent_cite])] + \
            [f for f in system if f["what"] in ("tool", "service")] + \
            [finding("calls", provider, [where]) for provider, where in found.providers]
        for provider, where in found.providers:
            evidence[f"depends.{provider}"] = [finding("model_api", provider, [where])]
        for host, where in found.services:
            evidence[f"depends.{part_name(host)}"] = [finding("service", host, [where])]
    found.evidence = evidence


def part_name(host: str) -> str:
    return slug(host)
