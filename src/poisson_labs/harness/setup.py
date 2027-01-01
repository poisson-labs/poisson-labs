"""A system's setup file, `poisson.toml`, read and checked for the rollout.

`load_setup(path, repo=None)` reads a `poisson.setup/2` file into a `Setup`: every table and
key, with its type, each field named as its TOML key (`async` as `Entry.async_`). The file
names no folder and no commit: the code folder is given to the loader, or is the folder the
file sits in, and the commit is read from that folder when a run is built. `[system]` is a
table (`name`, `id`, and optionally `version` and `parent`), `[cap]` holds the most one run
may spend, `[model.price]` may carry the price of the model `requested` names, which a run is
counted at where the lab's price table has no row for that model, and every path is relative to
the code folder. No other schema is read.

Two top-level tables are accepted and not read here: `[cloud]`, and `[depends]` with whatever
it holds. The `Setup` is the same with or without them. Any other top-level name the loader
does not know is refused.

A conversation setup may ask for the version 2 simulated customer (`[conversation]
customer_version = 2`), give a scenario the later lines its customer wants (`steps`) and the
guard it tests (`probe`), and scope any rule to named scenarios (`scenarios`). `load_setup`
records the folder the file is in (`Setup.directory`): when the turn target's module is a file
there (`poisson_turn.py` beside `poisson.toml`), the rollout imports it from that file, under
its own module name, before anything on the path is tried.

Every refusal is a `SetupError` (a `ValueError`): one line naming the table and the key and
saying what to do. Nothing of the system's code is imported to load a file, and this module
imports the standard library alone, but for the lab's one module for git, whose environment
the one `git rev-parse HEAD` here is started with.
"""

from __future__ import annotations

import contextlib
import difflib
import importlib
import importlib.util
import json
import math
import re
import subprocess
import sys
import tomllib
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Literal, cast

from .frameworks import FRAMEWORKS
from .rules import ADAPTERS, ENDED, RULE_KINDS, WHICH

#: The one schema the loader reads: the portable `poisson.toml`, with no folder, no commit and
#: no machine path in it.
SETUP_SCHEMA = "poisson.setup/2"
DEFAULT_DATE_FORMAT = "%Y-%m-%d"
#: The outcome every vocabulary holds: the entry raised and no `exception` rule matched.
APP_ERROR = "app_error"

Location = Literal["header", "query", "body"]
#: The keys of a host row, every one a non-empty string.
HOST_FIELDS: tuple[str, ...] = ("name", "url", "location", "field", "format", "env")
_TOML_LINE = re.compile(r"\(at line (\d+)")


class SetupError(ValueError):
    """A setup file that cannot be used as written; the message names the table and the key.
    `row` is the place, from 0, of the `[[table]]` row refused, when a row is."""

    row: int | None = None


@dataclass(frozen=True)
class HostRow:
    """One host the gateway may reach: where it is, and where its key goes (`location`,
    `field`, and `format` with `{key}`), the key read from the variable `env` names."""

    name: str
    url: str
    location: Location
    field: str
    format: str
    env: str

    @property
    def credential(self) -> tuple[str, str, str, str]:
        """Where the row's key goes: `(location, field, format, env)`."""
        return (self.location, self.field, self.format, self.env)


@dataclass(frozen=True)
class Entry:
    """`[entry]`: what the rollout calls, and the shapes it takes and gives."""

    kind: str
    target: str | None
    async_: bool
    input_kind: str
    result_kind: str
    pythonpath: tuple[str, ...]


@dataclass(frozen=True)
class Conversation:
    """`[conversation]`: the turn function, the most turns, and the simulated customer."""

    turn_target: str
    horizon: int
    simuser_model: str
    customer_version: int = 1


@dataclass(frozen=True)
class Price:
    """`[model.price]`: US dollars per million tokens; `cached_input` is `input` when the file
    gives none; `read_on` is the date the price was read, when given."""

    input: float
    output: float
    cached_input: float
    read_on: str | None


@dataclass(frozen=True)
class ModelSpec:
    """`[model]`: the client the system uses, the model it asks for, and the variable the
    system reads its model from, when it has one."""

    client: str
    requested: str
    model_env: str | None
    price: Price | None = None


@dataclass(frozen=True)
class Cap:
    """`[cap]`: the most one run of this system may spend, in US dollars."""

    usd: float


class SystemName(str):
    """`Setup.system`: equal to the system's name, and carrying the rest of the `[system]`
    table: `id`, which names the agent the same way on every machine, and `version` and
    `parent`, each None when the file gives none."""

    __slots__ = ("id", "name", "parent", "version")

    name: str
    id: str | None
    version: str | None
    parent: str | None

    def __new__(cls, name: str, id: str | None = None, version: str | None = None,
                parent: str | None = None) -> SystemName:
        obj = super().__new__(cls, name)
        obj.name, obj.id, obj.version, obj.parent = name, id, version, parent
        return obj


@dataclass(frozen=True)
class CaptureSpec:
    """`[capture]`: what Prove's capture instruments and how much it keeps."""

    instrument: tuple[str, ...]
    packages: tuple[str, ...]
    content: bool
    max_observation_bytes: str | int


@dataclass(frozen=True)
class Scenario:
    """One `[[scenarios]]` row: the input, what the rules may read, and, for a conversation,
    what the simulated customer is told."""

    id: str
    input: str | Mapping[str, Any]
    expected: str | None
    context: tuple[str, ...]
    persona: str | None
    goal: str | None
    facts: Mapping[str, Any]
    forbidden_tools: tuple[str, ...]
    steps: tuple[str, ...] = ()
    probe: str | None = None
    #: The patterns of the scenario's own files, from the setup file's folder (`files`).
    files: tuple[str, ...] = ()


@dataclass(frozen=True)
class Outcomes:
    """`[outcomes]`: the success, the failures (`app_error` always among them) and the outcome
    of a conversation no rule matched."""

    success: str
    failure: tuple[str, ...]
    default: str

    @property
    def vocabulary(self) -> tuple[str, ...]:
        """Every outcome a conversation may end with: the success, then the failures."""
        return (self.success, *self.failure)


@dataclass(frozen=True)
class Rule:
    """One `[[rule]]` row: the outcome it gives, its kind (`when`), and the keys its kind reads."""

    outcome: str
    when: str
    value: Any = None
    path: str | None = None
    target: str | None = None
    adapter: str | None = None
    metric: str | None = None
    model: str | None = None
    cut: float | None = None
    below: bool | None = None
    params: Mapping[str, Any] = field(default_factory=dict)
    scenarios: tuple[str, ...] = ()


@dataclass(frozen=True)
class Pin:
    """`[pin]`: the date every conversation runs on, the symbols that give the system its
    date, and how the date is written for them."""

    date: str | None
    date_symbols: tuple[str, ...]
    date_format: str


@dataclass(frozen=True)
class Axis:
    """One `[axes.<name>]` table: its values, and for an axis other than `scenario` the
    variable or symbol each value is applied to."""

    type: str
    values: tuple[Any, ...]
    apply: Mapping[str, str] | None


@dataclass(frozen=True)
class SweepSpec:
    """`[sweep]`: the name Prove files the runs under, what `t` counts, the horizon and the
    replicates."""

    target_id: str
    t_unit: str
    horizon: int
    replicates: int


@dataclass(frozen=True)
class Setup:
    """The setup file, read and checked. `repo` is the code folder the run reads, resolved; it
    is never written into a row, a tape or a document. `directory` is the folder the file was
    loaded from, where its turn file is looked for; it is not part of what the setup says, so
    two copies of one file compare equal."""

    system: SystemName
    repo: Path
    entry: Entry
    conversation: Conversation | None
    model: ModelSpec
    capture: CaptureSpec
    hosts: tuple[HostRow, ...]
    scenarios: tuple[Scenario, ...]
    outcomes: Outcomes
    rules: tuple[Rule, ...]
    env: Mapping[str, str]
    pin: Pin
    axes: Mapping[str, Axis]
    sweep: SweepSpec
    cap: Cap | None
    directory: Path | None = field(default=None, compare=False)

    @property
    def extra_axes(self) -> tuple[str, ...]:
        """The axes other than `scenario`, in file order."""
        return tuple(name for name in self.axes if name != "scenario")

    def scenario(self, scenario_id: str) -> Scenario:
        """The scenario of that id; `KeyError` when the file has none."""
        for card in self.scenarios:
            if card.id == scenario_id:
                return card
        raise KeyError(scenario_id)


# ---------- the schema ----------

TOP_TABLES = (
    "entry",
    "model",
    "capture",
    "hosts",
    "scenarios",
    "outcomes",
    "rule",
    "axes",
    "sweep",
)
TOP_OPTIONAL = ("conversation", "env", "pin", "check")
#: Top-level tables the loader accepts and does not read: the lab's other parts read them.
TOP_IGNORED = ("cloud", "depends", "agent", "audit")
#: What every file holds at its top level: no folder, no commit.
TOP_REQUIRED = ("schema", "system", "cap", *TOP_TABLES)
TOP_KEYS = frozenset((*TOP_REQUIRED, *TOP_OPTIONAL, *TOP_IGNORED))
#: What a comparison is made to fail on, in the words Prove's `check` takes for its `--fail-on`.
FAIL_ON = ("worse", "any", "higher", "lower")
SYSTEM_KEYS = ("name", "id", "version", "parent")
PRICE_KEYS = ("input", "output", "cached_input", "read_on")
#: The keys each rule kind requires and may carry, beyond `outcome` and `when`.
RULE_KEYS: Mapping[str, tuple[frozenset[str], frozenset[str]]] = {
    "result_contains": (frozenset({"value"}), frozenset()),
    "result_regex": (frozenset({"value"}), frozenset()),
    "result_path_equals": (frozenset({"path", "value"}), frozenset()),
    "tool_called": (frozenset(), frozenset({"value"})),
    "tool_not_called": (frozenset(), frozenset({"value"})),
    "exception": (frozenset({"value"}), frozenset()),
    "turns_at_most": (frozenset({"value"}), frozenset()),
    "custom": (frozenset({"target"}), frozenset()),
    "metric": (frozenset({"adapter", "metric", "model", "cut", "below"}), frozenset({"params"})),
    "ended": (frozenset({"value"}), frozenset()),
    "reply_contains": (frozenset({"value", "which"}), frozenset()),
}
#: The key every rule kind may carry: the scenarios the rule applies to.
RULE_SCOPE = "scenarios"
#: `[conversation] customer_version`: the customer that ends on `[DONE]`, or the one that says
#: why it ended.
CUSTOMER_VERSIONS = (1, 2)
#: The keys a scenario may carry beyond `id` and `input`; the last five a conversation's only.
SCENARIO_OPTIONAL = (
    "expected",
    "context",
    "forbidden_tools",
    "persona",
    "goal",
    "facts",
    "steps",
    "probe",
)
#: A scenario's own files: a list of patterns, each from the setup file's folder. Any entry kind
#: may carry it. Nothing here opens a file: the loader holds the key's shape alone.
SCENARIO_FILES = "files"
INPUT_KINDS = ("str", "dict")
RESULT_KINDS = ("str", "dict", "object")
ENTRY_KINDS = ("call", "conversation")
T_UNITS = ("calls", "turns")
HOST_LOCATIONS = ("header", "query", "body")
SYMBOL = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*:[A-Za-z_][A-Za-z0-9_.]*")
COMMIT = re.compile(r"[0-9a-f]{40}")


def _choices(values: Sequence[str]) -> str:
    """`"a", "b" or "c"`: the values a key may take, as a sentence reads them."""
    quoted = [json.dumps(v) for v in values]
    return quoted[0] if len(quoted) == 1 else f"{', '.join(quoted[:-1])} or {quoted[-1]}"


def _unknown(key: str, allowed: Sequence[str]) -> str:
    """Why a key is refused: it is not one, and the one it is nearest to when there is one,
    else the keys there are."""
    near = difflib.get_close_matches(key, list(allowed), n=1, cutoff=0.6)
    if near:
        return f"{json.dumps(key)} is not a key; did you mean {json.dumps(near[0])}?"
    return f"{json.dumps(key)} is not a key; the keys are {_choices(sorted(allowed))}"


def _plain(text: object) -> str:
    """A message from Python or a library as a sentence reads it: its single quotes made
    double, so no value is printed in Python's own form."""
    return re.sub(r"'([^']*)'", r'"\1"', str(text))


def refusal(table: str, key: str, why: str) -> SetupError:
    """The refusal of one key, naming its table: `[table] key: why`."""
    return SetupError(f"[{table}] {key}: {why}" if table else f"{key}: {why} (top level)")


class _Table:
    """One TOML table with typed reads, each refusal naming the table and the key."""

    def __init__(self, name: str, raw: Any) -> None:
        if not isinstance(raw, dict):
            raise SetupError(f"[{name}] is not a table")
        self.name = name
        self.raw: dict[str, Any] = raw

    def only(self, required: Sequence[str], optional: Sequence[str] = ()) -> None:
        allowed = set(required) | set(optional)
        for key in self.raw:
            if key not in allowed:
                raise SetupError(f"[{self.name}] {_unknown(key, sorted(allowed))}")
        for key in required:
            if key not in self.raw:
                raise refusal(self.name, key, "missing")

    def has(self, key: str) -> bool:
        return key in self.raw

    def string(self, key: str, default: Any = ...) -> Any:
        return self._typed(key, "a string", lambda v: isinstance(v, str), default)

    def integer(self, key: str, default: Any = ..., *, at_least: int | None = None) -> Any:
        value = self._typed(
            key, "an integer", lambda v: isinstance(v, int) and not isinstance(v, bool), default
        )
        if at_least is not None and value is not None and value < at_least:
            raise refusal(self.name, key, f"must be at least {at_least}")
        return value

    def number(self, key: str, default: Any = ...) -> Any:
        return self._typed(
            key,
            "a number",
            lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
            default,
        )

    def boolean(self, key: str, default: Any = ...) -> Any:
        return self._typed(key, "true or false", lambda v: isinstance(v, bool), default)

    def strings(self, key: str, default: Any = ...) -> Any:
        value = self._typed(
            key,
            "an array of strings",
            lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v),
            default,
        )
        return tuple(value) if value is not None else value

    def mapping(self, key: str, default: Any = ...) -> Any:
        return self._typed(key, "a table", lambda v: isinstance(v, dict), default)

    def _typed(self, key: str, kind: str, ok: Callable[[Any], bool], default: Any) -> Any:
        if key not in self.raw:
            if default is ...:
                raise refusal(self.name, key, "missing")
            return default
        value = self.raw[key]
        if not ok(value):
            raise refusal(self.name, key, f"must be {kind}")
        return value


def _symbol(table: _Table, key: str, default: Any = ...) -> Any:
    value = table.string(key, default)
    if value is not None and not SYMBOL.fullmatch(value):
        head = value.split(":", 1)[0]
        if head.startswith("/") or ".." in head.split("/"):
            raise refusal(
                table.name,
                key,
                f"{json.dumps(value)} is a path; name a symbol as module:function, imported "
                f"from the code folder",
            )
        raise refusal(table.name, key, "must be module:function")
    return value


@contextlib.contextmanager
def _at_row(index: int) -> Iterator[None]:
    """A refusal raised inside, marked with the place of the `[[table]]` row it refuses."""
    try:
        yield
    except SetupError as error:
        if error.row is None:
            error.row = index
        raise


def _rows(doc: Mapping[str, Any], name: str) -> list[_Table]:
    raw = doc.get(name)
    if not isinstance(raw, list) or not raw:
        raise SetupError(f"[[{name}]] is missing: at least one row")
    return [_Table(name, row) for row in raw]


# ---------- the loader ----------


def _entry(doc: Mapping[str, Any]) -> Entry:
    table = _Table("entry", doc.get("entry"))
    table.only(["kind"], ["target", "async", "input_kind", "result_kind", "pythonpath"])
    kind = table.string("kind")
    if kind not in ENTRY_KINDS:
        raise refusal("entry", "kind", f"must be one of {_choices(ENTRY_KINDS)}")
    target = _symbol(table, "target", None)
    if kind == "call" and target is None:
        raise refusal("entry", "target", "missing: a call entry names module:function")
    input_kind = table.string("input_kind", "str")
    if input_kind not in INPUT_KINDS:
        raise refusal("entry", "input_kind", f"must be one of {_choices(INPUT_KINDS)}")
    result_kind = table.string("result_kind", "str")
    if result_kind not in RESULT_KINDS:
        raise refusal("entry", "result_kind", f"must be one of {_choices(RESULT_KINDS)}")
    return Entry(
        kind,
        target,
        table.boolean("async", False),
        input_kind,
        result_kind,
        _relative_paths("entry", "pythonpath", table.strings("pythonpath", ())),
    )


def _relative_paths(table: str, key: str, values: tuple[str, ...]) -> tuple[str, ...]:
    """`values` when each is a path relative to the code folder: no leading `/` and no
    `..` component (a name that only starts with two dots is a name). The file travels
    between machines, so a machine's path has no place in it."""
    for value in values:
        if value.startswith("/"):
            raise refusal(
                table, key, f"{json.dumps(value)} is absolute; paths are relative to the code folder"
            )
        if ".." in value.split("/"):
            raise refusal(
                table,
                key,
                f"{json.dumps(value)} leaves the code folder; paths are relative to it and never "
                f"hold a .. component",
            )
    return values


def _conversation(doc: Mapping[str, Any], kind: str, target: str | None) -> Conversation | None:
    if kind != "conversation":
        if "conversation" in doc:
            raise refusal(
                "conversation", "conversation", "only a conversation entry has this table"
            )
        return None
    if "conversation" not in doc:
        raise SetupError("[conversation] is missing: a conversation entry needs it")
    if target is not None:
        raise refusal("entry", "target", "only a call entry has this key")
    table = _Table("conversation", doc["conversation"])
    table.only(["turn_target", "horizon", "simuser_model"], ["customer_version"])
    version = table.raw.get("customer_version", 1)
    if type(version) is not int or version not in CUSTOMER_VERSIONS:
        raise refusal(
            "conversation",
            "customer_version",
            f"must be 1 (the simulated customer that ends on [DONE]) or 2 (the one that says why it ended); "
            f"got {json.dumps(version)}",
        )
    return Conversation(
        _symbol(table, "turn_target"),
        table.integer("horizon", at_least=1),
        table.string("simuser_model"),
        version,
    )


def _dollars(table: _Table, key: str, default: Any = ...) -> Any:
    """A price or a cap: a finite number, 0 or more, in US dollars."""
    value = table.number(key, default)
    if value is not None and (not math.isfinite(value) or value < 0):
        raise refusal(table.name, key, f"is {value}; give a finite number of dollars, 0 or more")
    return value


def _price(raw: Any) -> Price:
    table = _Table("model.price", raw)
    for key in table.raw:
        if key not in PRICE_KEYS:
            raise refusal(
                "model.price", key, f"unknown key; the keys are {', '.join(PRICE_KEYS)}"
            )
    for key in ("input", "output"):
        if key not in table.raw:
            raise refusal("model.price", key, "missing; US dollars per million tokens")
    input_ = float(_dollars(table, "input"))
    output = float(_dollars(table, "output"))
    cached_input = float(_dollars(table, "cached_input", input_))
    read_on = table.string("read_on", None)
    if read_on is not None:
        try:
            date.fromisoformat(read_on)
        except ValueError:
            raise refusal(
                "model.price", "read_on", "must be the date the price was read, YYYY-MM-DD"
            ) from None
    return Price(input_, output, cached_input, read_on)


def _model(doc: Mapping[str, Any]) -> ModelSpec:
    table = _Table("model", doc.get("model"))
    table.only(["client", "requested"], ["model_env", "price"])
    client = table.string("client")
    if client not in FRAMEWORKS:
        raise refusal("model", "client", f"must be one of {_choices(list(FRAMEWORKS))}")
    price = _price(table.raw["price"]) if "price" in table.raw else None
    return ModelSpec(client, table.string("requested"), table.string("model_env", None), price)


def _cap(doc: Mapping[str, Any]) -> Cap:
    if "cap" not in doc:
        raise SetupError("[cap] is missing: usd, the most one run may spend in US dollars")
    table = _Table("cap", doc["cap"])
    for key in table.raw:
        if key != "usd":
            raise refusal("cap", key, "unknown key; the only key is usd")
    if "usd" not in table.raw:
        raise refusal("cap", "usd", "missing; the most one run may spend in US dollars")
    usd = float(_dollars(table, "usd"))
    if usd == 0:
        raise refusal("cap", "usd", "must be more than 0; a run that may spend nothing cannot "
                      "start")
    return Cap(usd)


def _system(raw: Any) -> SystemName:
    """`[system]`: `name` and `id`, optionally `version` and `parent`; nothing in it
    is read from the code folder."""
    if not isinstance(raw, dict):
        raise refusal("", "system", "must be a [system] table with name and id")
    table = _Table("system", raw)
    for key in table.raw:
        if key not in SYSTEM_KEYS:
            why = f"unknown key; the keys are {', '.join(SYSTEM_KEYS)}"
            if key == "commit":
                why += " (the commit is recorded on every run, never in this file)"
            raise refusal("system", key, why)
    values: dict[str, str | None] = {}
    for key in SYSTEM_KEYS:
        if key not in table.raw:
            values[key] = None
            continue
        value = table.raw[key]
        if not isinstance(value, str):
            raise refusal("system", key, f"must be a string; quote it ({json.dumps(str(value))})")
        if not value.strip():
            raise refusal(
                "system", key, "is empty; give this agent a name that stays the same on every "
                "machine" if key == "id" else "is empty; the system's name, the slug",
            )
        values[key] = value
    if values["name"] is None:
        raise refusal("system", "name", "missing; the system's name, the slug")
    if values["id"] is None:
        raise refusal(
            "system", "id", "missing; give this agent a name that stays the same on every machine"
        )
    if values["parent"] is not None and values["version"] is None:
        raise refusal(
            "system", "parent", "needs version; parent is the version this one came from"
        )
    return SystemName(values["name"], values["id"], values["version"], values["parent"])


def _capture(doc: Mapping[str, Any]) -> CaptureSpec:
    table = _Table("capture", doc.get("capture"))
    table.only(["instrument"], ["packages", "content", "max_observation_bytes"])
    cap = table.raw.get("max_observation_bytes", "none")
    if cap != "none" and (isinstance(cap, bool) or not isinstance(cap, int) or cap < 0):
        raise refusal("capture", "max_observation_bytes", 'must be "none" or a byte count')
    return CaptureSpec(
        table.strings("instrument"),
        table.strings("packages", ()),
        table.boolean("content", True),
        cap,
    )


def _hosts(doc: Mapping[str, Any], provider: str) -> tuple[HostRow, ...]:
    rows: list[HostRow] = []
    for index, table in enumerate(_rows(doc, "hosts")):
        with _at_row(index):
            table.only(["name", "url", "location", "field", "format", "env"])
            location = table.string("location")
            if location not in HOST_LOCATIONS:
                raise refusal("hosts", "location", f"must be one of {_choices(HOST_LOCATIONS)}")
            row = HostRow(
                table.string("name"),
                table.string("url"),
                cast(Location, location),
                table.string("field"),
                table.string("format"),
                table.string("env"),
            )
            if row.name in {r.name for r in rows}:
                raise refusal("hosts", "name", f"{json.dumps(row.name)} is given twice")
            if "{key}" not in row.format:
                raise refusal("hosts", "format", "must hold {key}")
            rows.append(row)
    if provider not in {r.name for r in rows}:
        raise refusal(
            "hosts",
            "name",
            f"the model host {json.dumps(provider)} is missing for the client's provider",
        )
    return tuple(rows)


def _scenarios(doc: Mapping[str, Any], entry: Entry) -> tuple[Scenario, ...]:
    cards: list[Scenario] = []
    conversational = entry.kind == "conversation"
    for index, table in enumerate(_rows(doc, "scenarios")):
        with _at_row(index):
            table.only(["id", "input"], [*SCENARIO_OPTIONAL, SCENARIO_FILES])
            card_id = table.string("id")
            if not card_id:
                raise refusal("scenarios", "id", "must not be empty")
            if card_id in {c.id for c in cards}:
                raise refusal("scenarios", "id", f"{json.dumps(card_id)} is given twice")
            value = table.raw["input"]
            if entry.input_kind == "dict" and not isinstance(value, dict):
                raise refusal("scenarios", "input", "must be a table when [entry] input_kind is dict")
            if entry.input_kind == "str" and not isinstance(value, str):
                raise refusal("scenarios", "input", "must be a string when [entry] input_kind is str")
            for key in SCENARIO_OPTIONAL[3:]:
                if not conversational and table.has(key):
                    raise refusal("scenarios", key, "only a conversation scenario has this key")
            persona = table.string("persona") if conversational else None
            goal = table.string("goal") if conversational else None
            facts = table.mapping("facts", {}) if conversational else {}
            patterns = table.strings(SCENARIO_FILES, ())
            if any(one.startswith("!") for one in patterns):
                raise refusal("scenarios", SCENARIO_FILES, "a pattern must not start with '!': there are no exclusions")
            cards.append(
                Scenario(
                    card_id,
                    value,
                    table.string("expected", None),
                    table.strings("context", ()),
                    persona,
                    goal,
                    dict(facts),
                    table.strings("forbidden_tools", ()),
                    table.strings("steps", ()) if conversational else (),
                    table.string("probe", None) if conversational else None,
                    patterns,
                )
            )
    return tuple(cards)


def _outcomes(doc: Mapping[str, Any]) -> Outcomes:
    table = _Table("outcomes", doc.get("outcomes"))
    table.only(["success", "failure", "default"])
    success = table.string("success")
    failure = list(table.strings("failure"))
    if APP_ERROR not in failure:
        failure.append(APP_ERROR)
    if success in failure:
        raise refusal("outcomes", "success", f"{json.dumps(success)} is also in failure")
    if len(set(failure)) != len(failure):
        raise refusal("outcomes", "failure", "an outcome is given twice")
    outcomes = Outcomes(success, tuple(failure), table.string("default"))
    if outcomes.default not in outcomes.vocabulary:
        raise refusal("outcomes", "default", f"{json.dumps(outcomes.default)} is not an outcome")
    return outcomes


def _scope(table: _Table, scenario_ids: Sequence[str]) -> tuple[str, ...]:
    """A rule's `scenarios`: a non-empty array of the file's scenario ids, or `()`."""
    scenarios: tuple[str, ...] = table.strings(RULE_SCOPE, ())
    if RULE_SCOPE in table.raw and not scenarios:
        raise refusal(
            "rule", RULE_SCOPE, "is empty; name the scenarios the rule applies to, or remove it"
        )
    for scenario_id in scenarios:
        if scenario_id not in scenario_ids:
            near = difflib.get_close_matches(scenario_id, list(scenario_ids), n=1, cutoff=0.6)
            if near:
                hint = f"did you mean {json.dumps(near[0])}?"
            else:
                hint = f"the scenarios are {_choices(scenario_ids)}"
            raise refusal(
                "rule", RULE_SCOPE, f"{json.dumps(scenario_id)} is not a scenario id; {hint}"
            )
    return scenarios


def _rule(table: _Table, vocabulary: Sequence[str], scenario_ids: Sequence[str]) -> Rule:
    when = table.string("when")
    if when not in RULE_KINDS:
        raise refusal("rule", "when", f"{json.dumps(when)} is not one of {_choices(RULE_KINDS)}")
    required, optional = RULE_KEYS[when]
    table.only(["outcome", "when", *sorted(required)], [*sorted(optional), RULE_SCOPE])
    outcome = table.string("outcome")
    if outcome not in vocabulary:
        raise refusal("rule", "outcome", f"{json.dumps(outcome)} is not in [outcomes]")
    if when in ("result_contains", "result_regex", "exception"):
        table.string("value")
    if when == "result_regex":
        try:
            re.compile(table.raw["value"])
        except re.error as exc:
            raise refusal(
                "rule",
                "value",
                f"{json.dumps(table.raw['value'])} is not a regular expression ({_plain(exc)})",
            ) from None
    if when == "result_path_equals":
        path = table.string("path")
        if not path or isinstance(table.raw["value"], (dict, list)):
            raise refusal("rule", "value", "must be a scalar at a non-empty dotted path")
    if when in ("tool_called", "tool_not_called"):
        table.string("value", None)
    if when == "turns_at_most":
        table.integer("value", at_least=0)
    if when == "custom":
        _symbol(table, "target")
    if when == "ended":
        value = table.raw["value"]
        if not isinstance(value, str) or value not in ENDED:
            raise refusal(
                "rule",
                "value",
                f"{json.dumps(value)} is not why a conversation ends; one of {_choices(ENDED)}",
            )
    params = dict(table.raw.get("params") or {})
    if when == "reply_contains":
        if not table.string("value"):
            raise refusal("rule", "value", "must be a text the replies can hold, not empty")
        which = table.raw["which"]
        if not isinstance(which, str) or which not in WHICH:
            raise refusal(
                "rule",
                "which",
                f"{json.dumps(which)} is not which replies to read; one of {_choices(WHICH)}",
            )
        # Carried in `params`, so `Rule` needs no field of its own for it.
        params = {"which": which}
    scenarios = _scope(table, scenario_ids)
    cut: float | None = None
    if when == "metric":
        for key in ("adapter", "metric", "model"):
            table.string(key)
        if table.raw["adapter"] not in ADAPTERS:
            raise refusal(
                "rule",
                "adapter",
                f"{json.dumps(table.raw['adapter'])} is not a metric adapter; one of {_choices(ADAPTERS)}",
            )
        cut = float(table.number("cut"))
        table.boolean("below")
        table.mapping("params", {})
    return Rule(
        outcome=outcome,
        when=when,
        value=table.raw.get("value"),
        path=table.raw.get("path"),
        target=table.raw.get("target"),
        adapter=table.raw.get("adapter"),
        metric=table.raw.get("metric"),
        model=table.raw.get("model"),
        cut=cut,
        below=table.raw.get("below"),
        params=params,
        scenarios=scenarios,
    )


#: The rollout's own variables: where the gateway is and its mode. The rollout reads them from
#: the environment it is started in; a setup may not set them, or each later conversation would
#: go to the setup's address instead of the gateway the rollout was given.
RUNTIME_VARIABLES: tuple[str, ...] = ("POISSON_LABS_GATEWAY", "POISSON_LABS_MODE")


def _env(doc: Mapping[str, Any]) -> dict[str, str]:
    table = _Table("env", doc.get("env", {}))
    for key, value in table.raw.items():
        if not isinstance(value, str):
            raise refusal("env", key, "must be a string")
        if key in RUNTIME_VARIABLES:
            raise refusal("env", key, "is the rollout's own (where the gateway is); remove it")
    return dict(table.raw)


def _pin(doc: Mapping[str, Any]) -> Pin:
    table = _Table("pin", doc.get("pin", {}))
    table.only([], ["date", "date_symbols", "date_format"])
    pinned = table.string("date", None)
    if pinned is not None:
        try:
            date.fromisoformat(pinned)
        except ValueError:
            raise refusal("pin", "date", "must be YYYY-MM-DD") from None
    symbols = table.strings("date_symbols", ())
    for symbol in symbols:
        if not SYMBOL.fullmatch(symbol):
            head = symbol.split(":", 1)[0]
            if head.startswith("/") or ".." in head.split("/"):
                raise refusal(
                    "pin",
                    "date_symbols",
                    f"{json.dumps(symbol)} is a path; name a symbol as module:function, "
                    f"imported from the code folder",
                )
            raise refusal("pin", "date_symbols", f"{json.dumps(symbol)} is not module:function")
    fmt = table.string("date_format", DEFAULT_DATE_FORMAT)
    try:
        date(2026, 1, 1).strftime(fmt)
    except ValueError as exc:
        raise refusal("pin", "date_format", f"not a strftime format ({_plain(exc)})") from None
    return Pin(pinned, symbols, fmt)



def _axes(doc: Mapping[str, Any], scenario_ids: Sequence[str]) -> dict[str, Axis]:
    raw = doc.get("axes")
    if not isinstance(raw, dict):
        raise SetupError("[axes] is missing")
    if "scenario" not in raw:
        raise SetupError("[axes.scenario] is missing")
    axes: dict[str, Axis] = {}
    for name, body in raw.items():
        table = _Table(f"axes.{name}", body)
        if name == "scenario":
            table.only(["type", "values"])
        else:
            table.only(["type", "values", "apply"])
        if table.string("type") != "categorical":
            raise refusal(table.name, "type", "must be categorical")
        values = table.raw["values"]
        if not isinstance(values, list) or not values:
            raise refusal(table.name, "values", "must be a non-empty array")
        apply: dict[str, str] | None = None
        if name == "scenario":
            missing = [v for v in values if v not in scenario_ids]
            if missing:
                raise refusal(table.name, "values", f"{missing} are not scenario ids")
        else:
            if any(isinstance(v, (dict, list)) for v in values):
                raise refusal(table.name, "values", "must be scalars")
            apply = table.mapping("apply")
            if len(apply) != 1 or not set(apply) <= {"env", "symbol"}:
                raise refusal(table.name, "apply", "exactly one of env or symbol")
            ((how, target),) = apply.items()
            if not isinstance(target, str) or not target:
                raise refusal(table.name, "apply", f"{how} must be a string")
            if how == "symbol" and not SYMBOL.fullmatch(target):
                raise refusal(table.name, "apply", "symbol must be module:name")
            if how == "env" and target in RUNTIME_VARIABLES:
                raise refusal(
                    table.name,
                    "apply",
                    f"env {target} is the rollout's own (where the gateway is); apply the axis "
                    f"to the app's own variable",
                )
        axes[name] = Axis("categorical", tuple(values), dict(apply) if apply else None)
    return axes


def _sweep(doc: Mapping[str, Any], conversation: Conversation | None) -> SweepSpec:
    table = _Table("sweep", doc.get("sweep"))
    table.only(["target_id", "t_unit", "horizon", "replicates"])
    sweep = SweepSpec(
        table.string("target_id"),
        table.string("t_unit"),
        table.integer("horizon", at_least=1),
        table.integer("replicates", at_least=1),
    )
    if sweep.t_unit not in T_UNITS:
        raise refusal("sweep", "t_unit", f"must be one of {_choices(T_UNITS)}")
    if sweep.t_unit == "turns":
        if conversation is None:
            raise refusal("sweep", "t_unit", "turns needs a conversation entry")
        if sweep.horizon != conversation.horizon:
            raise refusal(
                "sweep", "horizon", "must equal [conversation] horizon when t_unit is turns"
            )
    return sweep


def _check(doc: Mapping[str, Any]) -> None:
    """`[check] fail_on`: a list of the one word Prove's check is run under, or of none. The loader
    keeps nothing of it: the job that runs the check reads the word from the file."""
    if "check" not in doc:
        return
    table = _Table("check", doc["check"])
    table.only([], ["fail_on"])
    words = table.strings("fail_on", ())
    if len(words) > 1 or any(word not in FAIL_ON for word in words):
        raise refusal("check", "fail_on", f"must be a list of one word: {_choices(FAIL_ON)}")


# ---------- the loader, continued ----------


def load_setup(path: Path, *, repo: Path | None = None, cap_typed: bool = True) -> Setup:
    """The setup at `path`, or `SetupError` naming the table and key that refuses it.

    The file names no code folder: it describes `repo` when one is given, else the folder it
    sits in (`poisson.toml` at the folder's top). The file is read and never written.

    With `cap_typed` false, a `[cap]` table that holds nothing is read as no cap, `Setup.cap`
    being `None`: a proposed file's cap is left for a person to type, and a plan is made on it
    before they have. Everything else is refused as it always is.
    """
    path = Path(path)
    try:
        doc = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise SetupError(f"the setup file {path.name} is not TOML: {_plain(exc)}") from None
    except (OSError, UnicodeDecodeError) as exc:
        why = exc.strerror if isinstance(exc, OSError) and exc.strerror else type(exc).__name__
        raise SetupError(f"the setup file {path.name} cannot be read: {why}") from None
    return load_document(doc, path, repo=repo, cap_typed=cap_typed)


def load_document(doc: Mapping[str, Any], path: Path, *, repo: Path | None = None, cap_typed: bool = True) -> Setup:
    """`load_setup` for a file already read as TOML: `path` is where the file is, or would be,
    and nothing is read from it. A text checked before it is written is loaded so."""
    path = Path(path)
    if "schema" in doc and doc["schema"] != SETUP_SCHEMA:
        raise refusal("", "schema", f"must be {json.dumps(SETUP_SCHEMA)}; no other schema is read")
    for key in doc:
        if key in ("repo", "commit"):
            raise refusal(
                "",
                key,
                f"a {SETUP_SCHEMA} file names no {key}; the code folder is the one the file is "
                f"in, or the one given, and the commit is recorded on every run. Remove it",
            )
        if key not in TOP_KEYS:
            raise SetupError(f"{_unknown(key, sorted(TOP_KEYS))} (top level)")
    for key in TOP_REQUIRED:
        if key not in doc:
            if key == "cap":
                _cap(doc)
            raise SetupError(
                f"[{key}] is missing" if key in TOP_TABLES else f"{key}: missing (top level)"
            )
    system = _system(doc["system"])
    cap = None if not cap_typed and doc.get("cap") == {} else _cap(doc)
    where = (Path(repo) if repo is not None else path.parent).resolve()

    entry = _entry(doc)
    conversation = _conversation(doc, entry.kind, entry.target)
    model = _model(doc)
    capture = _capture(doc)
    hosts = _hosts(doc, FRAMEWORKS[model.client].provider)
    scenarios = _scenarios(doc, entry)
    outcomes = _outcomes(doc)
    ids = [card.id for card in scenarios]
    held: list[Rule] = []
    for index, table in enumerate(_rows(doc, "rule")):
        with _at_row(index):
            held.append(_rule(table, outcomes.vocabulary, ids))
            if held[-1].when == "ended" and conversation is not None and conversation.customer_version == 1:
                raise refusal(
                    "rule",
                    "when",
                    "a rule on ended needs customer_version = 2 under [conversation]: a customer of version 1 "
                    "does not say why it ended.",
                )
    rules = tuple(held)
    env = _env(doc)
    pin = _pin(doc)
    axes = _axes(doc, ids)
    sweep = _sweep(doc, conversation)
    _check(doc)
    return Setup(
        system=system,
        repo=where,
        entry=entry,
        conversation=conversation,
        model=model,
        capture=capture,
        hosts=hosts,
        scenarios=scenarios,
        outcomes=outcomes,
        rules=rules,
        env=env,
        pin=pin,
        axes=axes,
        sweep=sweep,
        cap=cap,
        directory=path.parent.resolve(),
    )


# ---------- a file of host rows ----------


def _host_row(doc: Any, number: int, name: str) -> HostRow:
    where = f"{name}, [[host]] {number}"
    if not isinstance(doc, dict):
        raise ValueError(f"{where} is not a table; write each row as a [[host]] table")
    if isinstance(doc.get("name"), str) and doc["name"]:
        where = f"{where} ({doc['name']})"
    unknown = [k for k in doc if k not in HOST_FIELDS]
    if unknown:
        raise ValueError(f"{where}: {json.dumps(unknown[0])} is not a key; the keys are {', '.join(HOST_FIELDS)}")
    for key in HOST_FIELDS:
        value = doc.get(key)
        if not isinstance(value, str) or not value:
            raise ValueError(f"{where} has no {key}; every row names {', '.join(HOST_FIELDS)}")
    if not re.match(r"https?://[^/\s]+", doc["url"]):
        raise ValueError(f"{where}: url {doc['url']!r} is not an http or https URL")
    return HostRow(
        name=doc["name"],
        url=doc["url"],
        location=cast(Location, doc["location"]),
        field=doc["field"],
        format=doc["format"],
        env=doc["env"],
    )


def load_host_rows(path: Path) -> tuple[HostRow, ...]:
    """The rows of a host file, in order: a TOML file of `[[host]]` tables, each with exactly
    `name`, `url`, `location`, `field`, `format` and `env`, all strings, no name given twice.
    Every refusal is a `ValueError` naming the file and the row."""
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ValueError(
            f"cannot read the host file {path.name}: {exc.strerror or type(exc).__name__}"
        ) from None
    try:
        doc = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        at = _TOML_LINE.search(str(exc))
        where = f", line {at.group(1)}" if at else ""
        raise ValueError(f"{path.name}{where} does not parse as TOML; fix it and start again") from None
    unknown = [k for k in doc if k != "host"]
    if unknown:
        raise ValueError(f"{path.name}: {json.dumps(unknown[0])} is not a key; a host file holds [[host]] rows")
    entries = doc.get("host", [])
    if not isinstance(entries, list):
        raise ValueError(f"{path.name}: host must be [[host]] rows")
    rows: list[HostRow] = []
    first: dict[str, int] = {}
    for number, entry in enumerate(entries, 1):
        row = _host_row(entry, number, path.name)
        if row.name in first:
            raise ValueError(
                f"{path.name}, [[host]] {number} ({row.name}) is given again (first at [[host]] "
                f"{first[row.name]}); keep one row"
            )
        first[row.name] = number
        rows.append(row)
    return tuple(rows)


def head_commit(repo: Path) -> str | None:
    """`git rev-parse HEAD` in `repo`: the commit a run records, read when the rollout is
    built; `None` when `repo` is not a git work tree or has no commit yet."""
    try:
        from poisson_labs import _git as gits

        # Written out here, the one program this module starts, and given the short environment
        # every git of the lab's is started with. `rev-parse` reads no working tree, so it runs
        # no program a checkout's configuration names.
        done = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
            env=gits.environment(),
        )
    except OSError:
        return None
    out = done.stdout.strip()
    return out if done.returncode == 0 and COMMIT.fullmatch(out) else None


# ---------- the symbols a setup names ----------


def split_symbol(ref: str) -> tuple[str, str]:
    """`module:attr` as its two halves."""
    module, _, attr = ref.partition(":")
    return module, attr


def resolve_symbol(ref: str) -> Any:
    """The object `module:attr` names; raises what the import or lookup raises."""
    module, attr = split_symbol(ref)
    obj: Any = importlib.import_module(module)
    for part in attr.split("."):
        obj = getattr(obj, part)
    return obj


def search_path(setup: Setup, repo: Path) -> list[str]:
    """What the rollout puts first on `sys.path`: `[entry] pythonpath` under the code
    folder, then the folder itself."""
    repo = Path(repo)
    return [str(repo / rel) for rel in setup.entry.pythonpath] + [str(repo)]


def extend_sys_path(setup: Setup, repo: Path) -> None:
    """Put `search_path`'s entries first on `sys.path`, in their order, each once. One that was
    there already is moved: which of two modules of one name runs is the setup's to say, and not
    what was on the path before."""
    first = list(dict.fromkeys(search_path(setup, repo)))
    sys.path[:] = [*first, *(entry for entry in sys.path if entry not in first)]


# ---------- the turn file beside the setup ----------


def turn_file(setup: Setup) -> Path | None:
    """The file of `[conversation] turn_target`'s module in the setup's own folder
    (`poisson_turn.py` beside `poisson.toml`), or None: no conversation, a dotted module,
    no such file, or a setup not loaded from a file."""
    if setup.conversation is None or setup.directory is None:
        return None
    module = split_symbol(setup.conversation.turn_target)[0]
    if "." in module:
        return None
    where = setup.directory / f"{module}.py"
    return where if where.is_file() else None


def import_turn_file(setup: Setup) -> Path | None:
    """Import the turn module from its file beside the setup, by its location, and register it
    in `sys.modules` under its own name, so that resolving the turn target, and any module of
    the app or a judge that imports it by name, gets this one and not one of the same name on
    the path. The file, or None when there is none (resolution is then the path's). Raises
    what executing the module raises, leaving `sys.modules` as it was."""
    where = turn_file(setup)
    if where is None:
        return None
    assert setup.conversation is not None
    module = split_symbol(setup.conversation.turn_target)[0]
    spec = importlib.util.spec_from_file_location(module, where)
    if spec is None or spec.loader is None:
        raise ImportError(f"{where} cannot be imported as a module")
    loaded = importlib.util.module_from_spec(spec)
    previous = sys.modules.get(module)
    sys.modules[module] = loaded
    try:
        spec.loader.exec_module(loaded)
    except BaseException:
        if previous is None:
            sys.modules.pop(module, None)
        else:
            sys.modules[module] = previous
        raise
    return where
