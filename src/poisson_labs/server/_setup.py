"""A system's setup file and the lab's own files beside it.

Its scenarios are read as the change library reads them, `[[scenarios]]` tables each with an `id`.
Its check (`POST /setup/check`) holds the file to Graph's own reader too, through
`poisson_graph.map.check_setup`, and to the five things the file never holds inside `[depends]`
as well as outside it.

A `poisson.setup/2` file, the form the open harness's loader takes, names
three things differently from the older file, and each is read from either: the key's variable
is the `env` of the `[[hosts]]` row for the model client's provider (was `[model] key_env`);
`[outcomes] failure` is a list of outcomes (was one word); and `[entry] target` is a symbol,
`package.module:function` (was a file's path and a function).

`poisson.toml` is read as bytes and as TOML, and written only by `PUT /systems/{system}/setup`,
`GET /systems/{system}/setup/changes` (a citation that moved), the accept of a change and
`PUT /systems/{system}/send`. The registration stays `poisson.lab.registration/1` with its first
six keys: only `accepted_at` and `setup_sha256` ever move. Skipped changes and consent lines
have files of their own in `.poisson/lab/`.
"""

from __future__ import annotations

import ast
import copy
import datetime
import difflib
import functools
import importlib
import json
import os
import re
import tomllib
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from poisson_labs import __version__
from poisson_labs import scenario_files

from . import _files as files
from . import _wire as wire

REGISTRATION_FORMAT = "poisson.lab.registration/1"
REGISTRATION_NAME = "registration.json"
#: Each decision key's evidence digest as last accepted; and the file as last accepted, kept
#: beside every move of the registration's digest.
BASIS_NAME = "basis.json"
BASIS_SCHEMA = "poisson.lab.basis/1"
ACCEPTED_NAME = "accepted.toml"
SKIPPED_NAME = "skipped.json"
SKIPPED_SCHEMA = "poisson.lab.skipped/1"
CONSENT_NAME = "consent.jsonl"
CONSENT_SCHEMA = "poisson.consent/1"
RESULT_FORMAT = "poisson.api.result/1"
#: A consent line's keys, and the most characters its `by` and each of its `system_ids` hold.
CONSENT_KEYS = ("schema", "install", "system_ids", "switch", "value", "at", "format", "by")
CONSENT_TEXT_LIMIT = 200
CAPTURE_SETTING = "[capture] instrument"
#: The setup key that turns text capture on, named by a row's content call when nothing was
#: captured.
CONTENT_SETTING = "[capture] content"

_HEADER = re.compile(r"^\s*(\[\[?)\s*([^\]]+?)\s*\]\]?\s*(#.*)?$")
_KEY = re.compile(r"^\s*([A-Za-z0-9_\-\"'.]+)\s*=")
_CITE = re.compile(r"#\s*([^\s#]+:\d+)\s*$")
_VARIABLE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_AT_LINE = re.compile(r"at line (\d+)")

#: The fixed sentence of each thing a setup file can get wrong. Each is the lab's own.
#: The providers whose hosts the lab calls models at, each with its key's well-known variable.
#: A provider's key (that variable, and the one its own `[[hosts]]` row names) goes to that
#: provider's own host and to no other row.
PROVIDER_KEY_VARIABLES = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}
PLAIN_HTTP = "[[hosts]] {name}: plain http goes only to this machine; use https."
OTHERS_KEY = "[[hosts]] {name}: a provider's key goes only to that provider's own host."
#: A `[[hosts]]` row that would send a key where nobody has agreed it may go: what a plan says
#: of each such row, a provider's and a tool host's, and how the sentence ends.
ASK_PROVIDER = "This run would send {env} to {url} as {provider}'s key, and that is not {provider}'s own address."
ASK_TOOL = "This run would send {env} from this machine's environment to {url}, the tool host {name}."
ASK_END = "Nothing is sent until you agree: {next}."
#: What a plan says of each such row once a person has agreed.
AGREED_PROVIDER = "{env} goes to {url}, which is not {provider}'s own address: agreed {day}."
AGREED_TOOL = "{env} goes to the tool host {name} at {url}: agreed {day}."
PROVIDER_NAMES = {"openai": "OpenAI", "anthropic": "Anthropic"}
HOSTS_AGREED_SCHEMA = "poisson.lab.hosts_agreed/1"
HOSTS_AGREED_FOLDER = "hosts"
#: `[agent] env`: the key-shaped variables the agent's own processes are given.
AGENT_ENV_NOT_NAMES = "[agent] env is a list of variable names."
AGENT_ENV_PROVIDERS_KEY = "[agent] env: {name} is a provider's key; it stays with the gateway."


def this_machine(host: str | None) -> bool:
    """Whether a host's name is this machine's own: `localhost` or a loopback address."""
    import ipaddress

    if not host:
        return False
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


PROBLEMS = {
    "toml": "This file could not be read as TOML.",
    "system.name": "[system] name is the system's name: lowercase letters and digits, joined by single dashes.",
    "system.name.other": "[system] name is not this system's name.",
    "cloud.send": "[cloud] send is true or false.",
    "cloud.tool_names": '[cloud] tool_names is "clear" or "keyed".',
    "cloud.key_env": "[cloud] key_env is the name of a variable, never a key.",
    "scenarios": "[[scenarios]] is one table for each scenario, each with an id.",
    "sweep.cap_usd": "[sweep] cap_usd is an amount in US dollars, written as text.",
    # Five things the file never holds, outside [depends] and inside it too. The value is never
    # repeated in the sentence.
    "key_value": "This looks like a key's value. poisson.toml holds the name of the variable a key is read from, never the key.",
    "absolute_path": "This is an absolute path. poisson.toml holds paths relative to the repo's top.",
    "dot_dot": "This path climbs out with '..'. poisson.toml holds paths inside the repo.",
    "commit": "This looks like a commit. poisson.toml never holds a commit: Poisson reads it from git.",
    "time": "This is a date and time. poisson.toml never holds a time.",
    "cap.usd": "[cap] usd is an amount in US dollars above zero.",
    # A scenario's `files`: a pattern with nothing to match in the system's folder, and an exclusion.
    # The pattern is never repeated in the sentence.
    "scenarios.files": "A scenario's files pattern matches no file in this repo.",
    "scenarios.files.exclusion": scenario_files.EXCLUSION,
}
_KEY_VALUE = re.compile(r"(?<![A-Za-z0-9])sk-(?:ant-|proj-)?[A-Za-z0-9_-]{6,}")
_ABSOLUTE = re.compile(r"^(?:/|~/|[A-Za-z]:[\\/])")
_COMMIT = re.compile(r"(?<![0-9A-Fa-f])[0-9a-f]{40}(?![0-9A-Fa-f])")
_TIME = re.compile(r"\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[Zz]|[+-]\d{2}:\d{2})")
_CONFIRM = re.compile(r"#[ \t]*confirm[ \t]*\r?$", re.M)
_CAP_LINE = re.compile(r"^\s*usd\s*=\s*([^#\s]+)")


def _never_held(value: Any) -> str | None:
    """Which of the five things the file never holds a value is, or `None`."""
    if isinstance(value, datetime.datetime) or isinstance(value, datetime.time):
        return "time"
    if not isinstance(value, str):
        return None
    if _KEY_VALUE.search(value):
        return "key_value"
    if _ABSOLUTE.match(value):
        return "absolute_path"
    if ".." in re.split(r"[\\/]", value):
        return "dot_dot"
    if _COMMIT.search(value):
        return "commit"
    if _TIME.search(value):
        return "time"
    return None


def _graph_problem(data: bytes) -> Any:
    """Graph's own reader's first refusal of the file, or `None` when it takes the file.
    poisson-graph is the lab's requirement; without it nothing can say whether its
    reader takes the file, and the call is refused as the change library's other calls are."""
    try:
        from poisson_graph.map import check_setup
    except ImportError as error:
        raise wire.Refuse("unavailable", "graph_missing") from error
    problems = check_setup(data)
    return problems[0] if problems else None


def client_provider(client: str) -> str:
    """The model host a model client talks to: its framework row's provider, else the client's
    own name (a client that is no framework is named for its host)."""
    try:
        rows = importlib.import_module("poisson_labs.harness.frameworks").FRAMEWORKS
    except ImportError:
        return client
    row = rows.get(client)
    return str(row.provider) if row is not None else client


def _is_scenario(table: Any) -> bool:
    return isinstance(table, dict) and isinstance(table.get("id"), str) and bool(table["id"])


#: The loader's refusal of a shape it does not read at all.
LOADER_REFUSED = "The harness's loader cannot read this file."
#: What stands in a loader's sentence for a value it quoted from the file: no value from the file is repeated.
THE_VALUE = "the value at this line"
_LOADER_TABLE_KEY = re.compile(r'^\[\[?([^\]]+)\]\]? (?:"((?:[^"\\]|\\.)*)" is not a key|([A-Za-z0-9_]+):)')
_LOADER_TABLE = re.compile(r"^\[\[?([^\]]+)\]\]? (?:is missing|is not a table)")
_LOADER_TOP = re.compile(r'^(?:"((?:[^"\\]|\\.)*)" is not a key|([A-Za-z0-9_]+): ).*\(top level\)$')
_QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"')


def _loader_names(message: str) -> tuple[str | None, str | None]:
    """The table and key a loader's message names: `("rule", "when")`, `("capture", None)` for
    a table that is missing, `("", "schema")` for a key at the top level, `(None, None)` when it
    names neither."""
    found = _LOADER_TABLE_KEY.match(message)
    if found:
        key = found.group(2) if found.group(2) is not None else found.group(3)
        return found.group(1).strip(), json.loads(f'"{key}"') if found.group(2) is not None else key
    found = _LOADER_TABLE.match(message)
    if found:
        return found.group(1).strip(), None
    found = _LOADER_TOP.match(message)
    if found:
        key = json.loads(f'"{found.group(1)}"') if found.group(1) is not None else found.group(2)
        return "", key
    return None, None


def _file_strings(value: Any) -> set[str]:
    """Every string the file holds, as a key or as a value."""
    out: set[str] = set()
    if isinstance(value, dict):
        for key, held in value.items():
            out.add(str(key))
            out |= _file_strings(held)
    elif isinstance(value, list):
        for held in value:
            out |= _file_strings(held)
    elif isinstance(value, str):
        out.add(value)
    elif value is not None and not isinstance(value, bool):
        out.add(str(value))
    return out


@functools.cache
def _loader_words() -> frozenset[str]:
    """The loader's own words: every string its modules write, and each word in one. A word of
    the file's that is also one of these says nothing of the file."""
    words: set[str] = set()
    for name in ("poisson_labs.harness.setup", "poisson_labs.harness.rules", "poisson_labs.harness.frameworks"):
        try:
            source = Path(importlib.import_module(name).__file__ or "").read_text(encoding="utf-8")
        except (ImportError, OSError):
            continue
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                words.add(node.value)
                words.update(re.findall(r"[A-Za-z0-9_.]+", node.value))
    return frozenset(words)


def _loader_sentence(message: str, table: Any) -> str:
    """A loader's message as the setup check's sentence: any value it quotes that is not one of
    the loader's own words, and any value of the file's it names, is "the value at this line",
    and the sentence ends in a full stop."""
    own = _loader_words()
    held = {one for one in _file_strings(table) if one not in own}

    def blank(found: re.Match[str]) -> str:
        try:
            inside = json.loads(found.group(0))
        except ValueError:
            return THE_VALUE
        return found.group(0) if isinstance(inside, str) and inside in own else THE_VALUE

    sentence = _QUOTED.sub(blank, message)
    for one in sorted(held, key=len, reverse=True):
        if len(one) >= 3:
            # Only as a whole word: a value that is also part of one of the loader's names
            # (`tools` in `forbidden_tools`) is not cut out of that name.
            sentence = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(one)}(?![A-Za-z0-9_])", THE_VALUE, sentence)
    sentence = sentence.rstrip()
    return sentence if sentence.endswith((".", "?")) else sentence + "."


class Setup:
    """One setup file's text, read once."""

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.sha256 = wire.sha256_hex(data)
        self.table: dict[str, Any] | None = None
        self.error_line: int | None = None
        try:
            self.text: str | None = data.decode("utf-8")
        except UnicodeDecodeError:
            self.text = None
        if self.text is not None:
            try:
                self.table = tomllib.loads(self.text)
            except (tomllib.TOMLDecodeError, RecursionError) as error:
                found = _AT_LINE.search(str(error))
                self.error_line = int(found.group(1)) if found else None
        self._lines: dict[tuple[str, int, str], tuple[int, str | None]] | None = None

    # ---- where each key is written

    def _scan(self) -> dict[tuple[str, int, str], tuple[int, str | None]]:
        """Each `key =` line of the file by its table, the table's place among `[[tables]]` of
        that name, and the key: its line number and the `file:line` its comment cites."""
        if self._lines is None:
            found: dict[tuple[str, int, str], tuple[int, str | None]] = {}
            table, index, seen = "", 0, {}
            for number, line in enumerate((self.text or "").splitlines(), start=1):
                header = _HEADER.match(line)
                if header:
                    table = header.group(2).strip()
                    if header.group(1) == "[[":
                        seen[table] = seen.get(table, -1) + 1
                        index = seen[table]
                    else:
                        index = 0
                    found.setdefault((table, index, ""), (number, None))
                    continue
                key = _KEY.match(line)
                if key:
                    cite = _CITE.search(line)
                    found.setdefault((table, index, key.group(1).strip("\"'")), (number, cite.group(1) if cite else None))
            self._lines = found
        return self._lines

    def line(self, table: str, key: str = "", index: int = 0) -> int | None:
        held = self._scan().get((table, index, key))
        return held[0] if held else None

    def cite(self, table: str, key: str, index: int = 0) -> str | None:
        held = self._scan().get((table, index, key))
        return held[1] if held else None

    # ---- what the server reads of it

    def get(self, table: str, key: str) -> Any:
        held = (self.table or {}).get(table)
        return held.get(key) if isinstance(held, dict) else None

    @property
    def name(self) -> str | None:
        """The system's name, when it is one the lab can use as a slug."""
        name = self.get("system", "name")
        return name if isinstance(name, str) and wire.SLUG.match(name) else None

    @property
    def scenarios(self) -> list[str]:
        """The file's scenarios as the change library reads them: `[[scenarios]]` tables, each
        with an `id`. No other form names a scenario: the library refuses a file that holds one."""
        tables = (self.table or {}).get("scenarios")
        if not isinstance(tables, list):
            return []
        return [t["id"] for t in tables if _is_scenario(t)]

    @property
    def model_key(self) -> str | None:
        """The variable the model's key is read from: the `env` of the `[[hosts]]` row named for
        the model client's provider (`openai` for a client of `openai_agents`; the client's own
        name when it is no framework), else the older `[model] key_env`. Never a key."""
        client = self.get("model", "client")
        # A framework's client talks to its provider's host, and the row is named for that host.
        provider = client_provider(client) if isinstance(client, str) else None
        hosts = (self.table or {}).get("hosts")
        for row in hosts if isinstance(hosts, list) else []:
            if isinstance(row, dict) and provider is not None and row.get("name") == provider:
                name = row.get("env")
                if isinstance(name, str) and _VARIABLE.match(name):
                    return name
        name = self.get("model", "key_env")
        return name if isinstance(name, str) and _VARIABLE.match(name) else None

    @property
    def failure_event(self) -> str | None:
        """The outcome Prove's `check` is asked about: `[outcomes] failure`, the first of them
        when the file lists several, as it does since `poisson.setup/2`."""
        held = self.get("outcomes", "failure")
        if isinstance(held, list):
            held = next((one for one in held if isinstance(one, str) and one), None)
        return held if isinstance(held, str) and held else None

    @property
    def entry_file(self) -> str | None:
        """The file the entry's code is in, relative to the repo's top: the path before the
        colon of an older `target` (`agent/app.py:answer`), or the module of a symbol
        (`agent.app:answer` is `agent/app.py`)."""
        target = self.get("entry", "target")
        if not isinstance(target, str) or not target:
            return None
        where = target.split(":", 1)[0]
        if not where:
            return None
        if "/" in where or where.endswith(".py"):
            return where
        return where.replace(".", "/") + ".py"

    @property
    def cloud(self) -> dict[str, Any]:
        send = self.get("cloud", "send")
        return {"send": send if isinstance(send, bool) else False, **self.names_form}

    @property
    def names_form(self) -> dict[str, Any]:
        """How a record writes a tool's name, and the variable its key is in. Whether anything is
        sent is not read."""
        names, key_env = self.get("cloud", "tool_names"), self.get("cloud", "key_env")
        return {"tool_names": names if names in ("clear", "keyed") else "clear",
                "key_env": key_env if isinstance(key_env, str) and _VARIABLE.match(key_env) else None}

    def problems(self, own_name: str | None = None, *, folder_files: list[str] | None = None) -> list[dict[str, Any]]:
        """What is wrong with this text as a setup file: `{line, key, sentence}` each, and none
        when it can be used. `folder_files` are the files of the system's folder, as paths from
        it: given them, each pattern of a scenario's `files` must match one; without them no
        pattern is matched, and only an exclusion is a problem. The `[depends]` tables are the
        change library's: Graph's own check says whether its reader takes the file, and its
        problem is placed on the setup check's line and key. The five things the file never holds
        are checked inside `[depends]` too, and where one finds a value Graph's sentence for that
        table is left out, so the value is never repeated."""
        if self.table is None:
            return [{"line": self.error_line, "key": None, "sentence": PROBLEMS["toml"]}]
        graph = _graph_problem(self.data)
        found: list[dict[str, Any]] = []

        def problem(table: str, key: str, word: str | None = None) -> None:
            found.append({"line": self.line(table, key) or self.line(table), "key": f"{table}.{key}",
                          "sentence": PROBLEMS[word or f"{table}.{key}"]})

        if self.name is None:
            problem("system", "name")
        elif own_name is not None and self.name != own_name:
            problem("system", "name", "system.name.other")
        cloud = self.table.get("cloud")
        if cloud is not None and not isinstance(cloud, dict):
            problem("cloud", "send")
        elif isinstance(cloud, dict):
            if "send" in cloud and not isinstance(cloud["send"], bool):
                problem("cloud", "send")
            if "tool_names" in cloud and cloud["tool_names"] not in ("clear", "keyed"):
                problem("cloud", "tool_names")
            if "key_env" in cloud and not (isinstance(cloud["key_env"], str) and _VARIABLE.match(cloud["key_env"])):
                problem("cloud", "key_env")
        scenarios = self.table.get("scenarios")
        if scenarios is not None:
            # One problem, at the first table that is not a scenario; a `[scenarios]` table or a
            # plain `scenarios =` value is the problem itself, at its own line.
            at = next((i for i, one in enumerate(scenarios) if not _is_scenario(one)), None) if isinstance(scenarios, list) else 0
            if at is not None:
                wrong = self.line("scenarios", "", at) or self.line("", "scenarios")
                found.append({"line": wrong, "key": "scenarios", "sentence": PROBLEMS["scenarios"]})
        cap = self.get("sweep", "cap_usd")
        if cap is not None and wire.money(cap) is None:
            problem("sweep", "cap_usd")
        held_cap = self.table.get("cap")
        if isinstance(held_cap, dict) and "usd" in held_cap and self.cap_usd is None:
            problem("cap", "usd")
        for table, key, index, value in self._values():
            word = _never_held(value)
            if word is not None:
                line = self.line(table, key.split(".")[0], index) or self.line(table, "", index)
                found.append({"line": line, "key": f"{table}.{key}" if table else key, "sentence": PROBLEMS[word]})
        found += self._files_problems(folder_files)
        found += self._hosts_problems()
        found += self._agent_env_problems()
        held_in: set[str] = set()
        for part, key, value in self._depends_values():
            word = _never_held(value)
            if word is not None:
                held_in.add(part)
                found.append({"line": self._depends_line(part, key.split(".")[0]), "key": f"depends.{part}.{key}",
                              "sentence": PROBLEMS[word]})
        if graph is not None:
            placed = self._graph_placed(graph, found, held_in)
            if placed is not None:
                found.append(placed)
        return found

    def key_variables(self) -> set[str]:
        """Every variable this file says a key is read from: the model client's, the one tool names
        are keyed with, and each `[[hosts]]` row's. Never a key."""
        named = [self.model_key, self.get("model", "key_env"), self.names_form["key_env"], *(row.get("env") for row in self.host_rows())]
        return {name for name in named if isinstance(name, str) and name}

    def provider_key_variables(self) -> set[str]:
        """Every variable a model provider's key is read from in this file: the two providers'
        well-known ones, the `env` of each provider's own `[[hosts]]` row, and the model
        client's. Never a key."""
        held = set(PROVIDER_KEY_VARIABLES.values())
        held.update(row["env"] for row in self.host_rows() if row.get("name") in PROVIDER_KEY_VARIABLES and isinstance(row.get("env"), str))
        key_env = self.get("model", "key_env")
        held.update(name for name in (self.model_key, key_env) if isinstance(name, str) and name)
        return held

    def _agent_env_given(self) -> list[str] | None:
        """`[agent] env` as written when it is a list of variable names; `[]` with none; `None`
        for anything else."""
        table = (self.table or {}).get("agent")
        if table is None or (isinstance(table, dict) and "env" not in table):
            return []
        held = table.get("env") if isinstance(table, dict) else None
        if not isinstance(held, list) or not all(isinstance(name, str) and _VARIABLE.match(name) for name in held):
            return None
        return list(dict.fromkeys(held))

    def agent_env(self) -> list[str]:
        """The key-shaped variables the agent's own processes are given, in the file's order:
        `[agent] env`, names only. A provider's key is never among them, whatever the file says:
        the gateway holds it."""
        providers = self.provider_key_variables()
        return [name for name in self._agent_env_given() or [] if name not in providers]

    def _agent_env_problems(self) -> list[dict[str, Any]]:
        given = self._agent_env_given()
        line = self.line("agent", "env") or self.line("agent")
        if given is None:
            return [{"line": line, "key": "agent.env", "sentence": AGENT_ENV_NOT_NAMES}]
        providers = self.provider_key_variables()
        return [{"line": line, "key": "agent.env", "sentence": AGENT_ENV_PROVIDERS_KEY.format(name=name)} for name in given if name in providers]

    def host_rows(self) -> list[dict[str, Any]]:
        """The file's `[[hosts]]` rows that are tables, in its order."""
        held = (self.table or {}).get("hosts")
        return [row for row in held if isinstance(row, dict)] if isinstance(held, list) else []

    def _hosts_problems(self) -> list[dict[str, Any]]:
        """What is wrong with the `[[hosts]]` rows where money or a key could leave by them: a
        row that sends plain http to another machine, where its key would be read on the way,
        and a row that names a key that is another provider's to receive."""
        found: list[dict[str, Any]] = []
        held = (self.table or {}).get("hosts")
        rows = held if isinstance(held, list) else []
        own = {row.get("name"): row.get("env") for row in rows
               if isinstance(row, dict) and row.get("name") in PROVIDER_KEY_VARIABLES and isinstance(row.get("env"), str)}
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            name, url, env = row.get("name"), row.get("url"), row.get("env")
            try:
                parts = urlsplit(url) if isinstance(url, str) else None
                plain = parts is not None and parts.scheme.lower() == "http" and not this_machine(parts.hostname)
            except ValueError:
                plain = False
            if plain:
                found.append({"line": self.line("hosts", "url", index) or self.line("hosts", "", index), "key": "hosts.url",
                              "sentence": PLAIN_HTTP.format(name=name)})
            others = any(provider != name and isinstance(env, str) and env in (known, own.get(provider))
                         for provider, known in PROVIDER_KEY_VARIABLES.items())
            if others:
                found.append({"line": self.line("hosts", "env", index) or self.line("hosts", "", index), "key": "hosts.env",
                              "sentence": OTHERS_KEY.format(name=name)})
        return found

    def host_asks(self) -> list[dict[str, str]]:
        """The `[[hosts]]` rows a person is asked about before a live run of this file sends
        anything, in the file's order: `{name, url, env}`, the address as a plan's `hosts` shows
        it. A provider's row at the provider's own address asks nothing. Every other row does:
        a provider's row on another address would send the provider's key there, and a tool
        host's row would send the variable it names."""
        from poisson_labs.tape import _format as fmt

        asks: list[dict[str, str]] = []
        for row in self.host_rows():
            name, url, env = row.get("name"), row.get("url"), row.get("env")
            if not (isinstance(name, str) and isinstance(url, str) and isinstance(env, str)):
                continue        # a row the loader refuses sends nothing
            ask = fmt.host_ask(name, url, env)
            if ask is not None and dict(zip(("name", "url", "env"), ask)) not in asks:
                asks.append(dict(zip(("name", "url", "env"), ask)))
        return asks

    def plan_hosts(self) -> list[dict[str, Any]]:
        """Every host a live run of this file calls, in the file's order: `{name, url, for}`,
        the address with no credential and no query, `for` `model` for a model provider's row
        (the model client's, and each provider the lab calls models at) and `tool` for the
        agent's own."""
        client = self.get("model", "client")
        models = {*PROVIDER_KEY_VARIABLES, client_provider(client) if isinstance(client, str) else None}
        out: list[dict[str, Any]] = []
        for row in self.host_rows():
            name, url = row.get("name"), row.get("url")
            if not isinstance(name, str) or not isinstance(url, str):
                continue
            try:
                parts = urlsplit(url)
                where = parts.hostname or ""
                where = f"[{where}]" if ":" in where else where
                shown = urlunsplit((parts.scheme, where + (f":{parts.port}" if parts.port else ""), parts.path, "", ""))
            except ValueError:
                continue
            out.append({"name": name, "url": shown, "for": "model" if name in models else "tool"})
        return out

    def _files_problems(self, folder_files: list[str] | None) -> list[dict[str, Any]]:
        """Each scenario's `files`, pattern by pattern, at that table's `files` line. A pattern
        that is one of the five things the file never holds already has its problem and is not
        matched. A scenario with no `files` is not checked."""
        found: list[dict[str, Any]] = []
        tables = (self.table or {}).get("scenarios")
        for index, table in enumerate(tables if isinstance(tables, list) else []):
            held = table.get("files") if isinstance(table, dict) else None
            for pattern in held if isinstance(held, list) else []:
                if not isinstance(pattern, str) or _never_held(pattern) is not None:
                    continue
                if scenario_files.is_exclusion(pattern):
                    word = "scenarios.files.exclusion"
                elif folder_files is not None and not any(scenario_files.matches(pattern, name) for name in folder_files):
                    word = "scenarios.files"
                else:
                    continue
                found.append({"line": self.line("scenarios", "files", index) or self.line("scenarios", "", index),
                              "key": "scenarios.files", "sentence": PROBLEMS[word]})
        return found

    # ---- `[depends]`: Graph's check, and the five things the file never holds inside it

    def _depends_values(self) -> list[tuple[str, str, Any]]:
        """Every value inside `[depends]`, with its table's name and its key there."""
        out: list[tuple[str, str, Any]] = []

        def walk(value: Any, part: str, key: str) -> None:
            if isinstance(value, dict):
                for name, held in value.items():
                    walk(held, part, f"{key}.{name}" if key else name)
            elif isinstance(value, list):
                for held in value:
                    walk(held, part, key)
            else:
                out.append((part, key, value))

        depends = (self.table or {}).get("depends")
        if isinstance(depends, dict):
            for part, value in depends.items():
                walk(value, part, "")
        return out

    def _depends_header(self) -> int | None:
        """The line of the first `[depends.…]` header, else of `[depends]`."""
        for (table, index, key), (number, _) in sorted(self._scan().items(), key=lambda item: item[1][0]):
            if key == "" and table.startswith("depends.") and index == 0:
                return number
        return self.line("depends") or self.line("", "depends")

    def _depends_line(self, part: str, key: str | None) -> int | None:
        """The line of a key in `[depends.<part>]`, else that table's header, else the first."""
        table = f"depends.{part}"
        return ((self.line(table, key) if key else None) or self.line(table) or self.line("depends", part)
                or self._depends_header())

    def _graph_placed(self, graph: Any, found: list[dict[str, Any]], held_in: set[str]) -> dict[str, Any] | None:
        """Graph's problem on the setup check's line and key, or `None` when the check already says
        it: `toml` or `system.name` for Graph's `not_toml` and `no_system_name`, its own
        `scenarios` problem for Graph's `scenarios`, the never-held sentence for a `[depends]`
        table a never-held value was found in. A sentence of Graph's that would repeat such a
        value is replaced by the check's own."""
        own = {p["key"] for p in found}
        reason, part, key = graph.reason, graph.table, graph.key
        if reason in ("not_toml", "no_system_name"):
            if own & {None, "system.name"}:
                return None
            if reason == "not_toml":
                return {"line": self.error_line, "key": None, "sentence": graph.sentence}
            return {"line": self.line("system", "name") or self.line("system"), "key": "system.name", "sentence": graph.sentence}
        if reason == "scenarios":
            if "scenarios" in own:
                return None
            return {"line": self.line("scenarios", "", 0) or self.line("", "scenarios"), "key": "scenarios", "sentence": graph.sentence}
        if part is not None and part in held_in:
            return None
        word = next((w for w in (_never_held(graph.sentence), _never_held(part), _never_held(key)) if w is not None), None)
        if word is not None:
            # Graph names a table or key only when it meets its name rule, and a key's value can
            # meet it: the check gives its own sentence, at the table, and names no key.
            return {"line": self._depends_line(part, None) if part is not None else self._depends_header(), "key": "depends",
                    "sentence": PROBLEMS[word]}
        if part is None:
            return {"line": self._depends_header(), "key": "depends", "sentence": graph.sentence}
        if key is None:
            return {"line": self._depends_line(part, None), "key": f"depends.{part}", "sentence": graph.sentence}
        return {"line": self._depends_line(part, key), "key": f"depends.{part}.{key}", "sentence": graph.sentence}

    def _values(self) -> list[tuple[str, str, int, Any]]:
        """Every value of the file outside `[depends]`, with its table, its key and, in an array
        of tables, its place there."""
        out: list[tuple[str, str, int, Any]] = []

        def walk(value: Any, table: str, key: str, index: int) -> None:
            if isinstance(value, dict):
                for name, held in value.items():
                    walk(held, table, f"{key}.{name}" if key else name, index)
            elif isinstance(value, list):
                for held in value:
                    walk(held, table, key, index)
            else:
                out.append((table, key, index, value))

        for name, value in (self.table or {}).items():
            if name == "depends":
                continue
            if isinstance(value, dict):
                walk(value, name, "", 0)
            elif isinstance(value, list) and value and all(isinstance(v, dict) for v in value):
                for index, row in enumerate(value):
                    walk(row, name, "", index)
            else:
                walk(value, "", name, 0)
        return out

    # ---- the harness's loader: a file that passes the check loads for a run

    def checked(self, own_name: str | None = None, *, folder: Path | None = None,
                folder_files: list[str] | None = None) -> list[dict[str, Any]]:
        """The setup check's problems: this module's own and Graph's, then the first refusal of
        the loader a run uses, when neither already gives a problem at that line and key. So a
        text that passes loads for a run, but for the cap, which a person types, and a
        conversation scenario's persona and goal, which a person writes: those may still be
        missing."""
        found = self.problems(own_name, folder_files=folder_files)
        if self.table is None:
            return found
        held = self.loader_problem(folder)
        if held is not None and not any((one["line"], one["key"]) == (held["line"], held["key"]) for one in found):
            found.append(held)
        return found

    def loader_problem(self, folder: Path | None, *, scenarios_as_given: bool = True) -> dict[str, Any] | None:
        """The loader's refusal of this text as `{line, key, sentence}`, or `None` when it loads.
        The cap is read untyped and a file with no `[cap]` as one holding an empty one; a
        conversation scenario with no persona or goal is loaded as if both were given. The
        loader is given the text as read and the system's folder, and reads no file."""
        if self.table is None:
            return None
        harness = importlib.import_module("poisson_labs.harness.setup")
        doc = copy.deepcopy(self.table)
        if "cap" not in doc:
            doc["cap"] = {}
        entry = doc.get("entry")
        if scenarios_as_given and isinstance(entry, dict) and entry.get("kind") == "conversation" and isinstance(doc.get("scenarios"), list):
            for row in doc["scenarios"]:
                if isinstance(row, dict):
                    row.setdefault("persona", "-")
                    row.setdefault("goal", "-")
        where = folder if folder is not None else Path.cwd()
        try:
            harness.load_document(doc, where / files.SETUP_NAME, repo=folder, cap_typed=False)
        except harness.SetupError as refused:
            return self._loader_placed(str(refused), refused.row)
        except (ValueError, TypeError, KeyError, AttributeError):
            # A shape the loader does not expect is still a file a run cannot use.
            return {"line": None, "key": None, "sentence": LOADER_REFUSED}
        return None

    def scenario_gap(self, folder: Path | None) -> dict[str, Any] | None:
        """The loader's refusal of a conversation scenario that holds no `persona` or no `goal`,
        as `{line, key, sentence}`, or `None`. The setup check and accept let such a file pass,
        since a person may still write them, but a run of it is refused: a plan says so. Any
        other refusal of the loader is the check's to give, and is not given here."""
        held = self.loader_problem(folder, scenarios_as_given=False)
        if held is None or self.loader_problem(folder) is not None:
            return None
        return held if str(held.get("key") or "").split(".")[-1] in ("persona", "goal") else None

    def _loader_placed(self, message: str, row: int | None) -> dict[str, Any]:
        """The loader's message on the setup check's line and key: `[table] key: why` at the
        key's line, else its table's header (the row refused, in an array of tables), else no
        line; the sentence is the message with no value of the file's in it."""
        table, key = _loader_names(message)
        index = row or 0
        line = None
        if table == "" and key is not None:
            # A key at the top level, or a table of that name.
            line = self.line("", key) or self.line(key)
        elif table is not None:
            if key is not None:
                line = self.line(table, key, index)
                if line is None and "." in table:
                    # A dotted table written inside its parent: `[model] price = {...}`.
                    parent, _, child = table.rpartition(".")
                    line = self.line(parent, child, index)
            if line is None:
                line = self.line(table, "", index) if table else None
            if line is None and table and key is None:
                line = self.line("", table)
        named = None if table is None else (f"{table}.{key}" if table and key else table or key)
        return {"line": line, "key": named, "sentence": _loader_sentence(message, self.table)}

    # ---- the cap, and whether the file is as a person accepted it

    @property
    def cap_usd(self) -> str | None:
        """The cap: `[cap] usd` as typed. An amount of zero or below is no cap. The older
        `[sweep] cap_usd` is no cap: the loader a run uses has never read it, so a file that holds
        its cap only there, accepted before accepting ran the loader check, has none, and the
        plan says so rather than a run being refused later."""
        held = (self.table or {}).get("cap")
        if isinstance(held, dict) and isinstance(held.get("usd"), (int, float)) and not isinstance(held.get("usd"), bool):
            typed = self._cap_text()
            amount = typed if typed is not None and wire.is_money(typed) else wire.money(held["usd"])
            return amount if amount is not None and float(amount) > 0 else None
        return None

    def _cap_text(self) -> str | None:
        inside = False
        for line in (self.text or "").splitlines():
            header = _HEADER.match(line)
            if header:
                inside = header.group(2).strip() == "cap" and header.group(1) == "["
                continue
            found = _CAP_LINE.match(line) if inside else None
            if found:
                return found.group(1)
        return None

    @property
    def has_cap(self) -> bool:
        return self.cap_usd is not None

    @property
    def has_confirm(self) -> bool:
        return self.text is not None and _CONFIRM.search(self.text) is not None

    def parsed(self) -> dict[str, Any] | None:
        """The decisions of a setup file: how the system is called, the model it calls, the
        scenarios, what counts as not resolved, and the spending cap. Each has the `file:line`
        its line cites (`cite`); `lines` gives, for each decision, the line of the setup file
        it is written on, for a decision whose line cites nothing.

        An entry that is a conversation holds its function in `[conversation] turn_target`,
        given as `turn_target`, with `place`: the first place in the code the file cites for
        the system's own agent. A rule also gives the `value` it looks for and the `scenarios`
        it is scoped to, and its `line` is the line its table starts on."""
        if self.table is None:
            return None
        # `[[rule]]` since `poisson.setup/2`, `[[rules]]` before it; the cap is `[cap] usd` as
        # typed, and nothing else.
        rules_table = "rule" if isinstance(self.table.get("rule"), list) else "rules"
        rules = self.table.get(rules_table)
        cap_cite = self.cite("cap", "usd") if isinstance(self.table.get("cap"), dict) else None
        turn = self.get("conversation", "turn_target")
        turn = turn if isinstance(turn, str) else None
        by_turn = self.get("entry", "target") is None and turn is not None
        model = self.table.get("model")
        return {
            "entry": {"kind": self.get("entry", "kind"), "target": self.get("entry", "target"), "turn_target": turn,
                      "input_kind": self.get("entry", "input_kind"), "result_kind": self.get("entry", "result_kind"),
                      "cite": self.cite("entry", "target"), "place": self._own_place() if by_turn else None},
            "model": {"requested": model.get("requested"), "client": model.get("client")} if isinstance(model, dict) else None,
            "scenarios": {"ids": self.scenarios, "cite": self.cite("scenarios", "id")},
            "outcomes": {"success": self.get("outcomes", "success"), "failure": self.get("outcomes", "failure"),
                         "default": self.get("outcomes", "default"),
                         "rules": [{"outcome": rule.get("outcome"), "when": rule.get("when"), "cite": self.cite(rules_table, "when", i),
                                    "line": self.line(rules_table, "", i), "value": rule.get("value"),
                                    "scenarios": rule.get("scenarios")}
                                   for i, rule in enumerate(rules if isinstance(rules, list) else []) if isinstance(rule, dict)],
                         "cite": self.cite("outcomes", "failure")},
            "cap": {"cap_usd": self.cap_usd, "cite": cap_cite},
            "lines": {"entry": self.line("conversation", "turn_target") if by_turn else self.line("entry", "target"),
                      "model": self.line("model", "requested"), "scenarios": self.line("scenarios"),
                      "outcomes": self.line("outcomes", "failure") or self.line("outcomes", "success"),
                      "cap": self.line("cap", "usd")},
        }

    def _own_place(self) -> str | None:
        """The first place in the code the file cites for the system's own agent, as `path:line`."""
        depends = (self.table or {}).get("depends")
        own = depends.get(self.name) if isinstance(depends, dict) and self.name else None
        cited = own.get("cited") if isinstance(own, dict) else None
        place = cited[0] if isinstance(cited, list) and cited and isinstance(cited[0], str) else None
        if place is not None and self.name and place.startswith(self.name + ":"):
            place = place[len(self.name) + 1:]
        return place


def folder_files(folder: Path) -> list[str] | None:
    """The files of a system's folder that a scenario may name: the ones its digest is looked for
    in, each a path from the folder. `None` when that is not known, which checks no pattern."""
    try:
        return importlib.import_module("poisson_labs.runs._sources").files_in(folder).paths("")
    except Exception:  # noqa: BLE001 - a listing that cannot be made is not a problem of the text
        return None


def read(folder: Path) -> Setup | None:
    """The setup file of a system's folder, or `None` when the folder holds none."""
    try:
        with open(folder / files.SETUP_NAME, "rb") as handle:
            return Setup(handle.read())
    except OSError:
        return None


# --- the keys of [cloud] --------------------------------------------------------------------------


def _toml(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return json.dumps(value)


def edit_cloud(text: str, wanted: dict[str, Any]) -> str | None:
    """The setup text with these keys of `[cloud]` set, and every other byte as it was. A key
    that is `null` has no line: TOML has no such value. The new text is read back before it is
    given: `None` where they do not read as wanted there, or anything else reads otherwise
    than before, as where the file writes these keys in another of TOML's forms."""
    after = _with_cloud(text, wanted)
    try:
        now, rest = _apart(after, wanted)
        return after if now == {key: value for key, value in wanted.items() if value is not None} and rest == _apart(text, wanted)[1] else None
    except (ValueError, RecursionError):
        return None


def _apart(text: str, keys: Iterable[str]) -> tuple[dict[str, Any], str]:
    """These keys of `[cloud]` as the text holds them, and everything else it holds, to be compared."""
    table = tomllib.loads(text)
    cloud = table.pop("cloud", {})
    if not isinstance(cloud, dict):
        raise ValueError("cloud is no table")
    return {key: cloud.pop(key) for key in keys if key in cloud}, repr((table, cloud))


def _with_cloud(text: str, wanted: dict[str, Any]) -> str:
    lines = text.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if re.match(r"^\s*\[\s*cloud\s*\]\s*(#.*)?$", line)), None)
    ending = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    if start is None:
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] += ending
        added = ([ending] if lines and lines[-1].strip() else []) + [f"[cloud]{ending}"]
        added += [f"{key} = {_toml(value)}{ending}" for key, value in wanted.items() if value is not None]
        return "".join(lines + added)
    if not lines[start].endswith(("\n", "\r")):
        lines[start] += ending
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^\s*\[", lines[i])), len(lines))
    body = lines[start + 1 : end]
    for key, value in wanted.items():
        at = next((i for i, line in enumerate(body) if re.match(rf"^\s*{key}\s*=", line)), None)
        if value is None:
            if at is not None:
                del body[at]
            continue
        if at is not None:
            found = re.match(rf"^(\s*{key}\s*=\s*)(.*?)(\s*(?:#.*)?)(\r?\n?)$", body[at], re.S)
            assert found is not None
            body[at] = found.group(1) + _toml(value) + found.group(3) + found.group(4)
            continue
        last = max((i for i, line in enumerate(body) if _KEY.match(line)), default=-1)
        if last >= 0 and not body[last].endswith(("\n", "\r")):
            body[last] += ending
        body.insert(last + 1, f"{key} = {_toml(value)}{ending}")
    return "".join(lines[: start + 1] + body + lines[end:])


# --- the registration -----------------------------------------------------------------------------


def registration_path(folder: Path) -> Path:
    return files.lab_folder(folder) / REGISTRATION_NAME


def read_registration(folder: Path) -> dict[str, Any] | None:
    """The lab's record of a checkout in its first form, or `None` when there is none. A
    record that cannot be read, or that a newer version wrote, is refused and left as it is."""
    try:
        with open(registration_path(folder), "rb") as handle:
            data = handle.read()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as error:
        raise wire.Refuse("refused", "record_damaged") from error
    try:
        held = json.loads(data.decode("utf-8"))
        version = re.fullmatch(r"poisson\.lab\.registration/(0|[1-9][0-9]{0,8})", held["schema"])
        if version is None:
            raise ValueError("no schema")
        if int(version.group(1)) > 1:
            raise wire.Refuse("refused", "newer_format")
        here, repos, digest, accepted = held["here"], held["repos"], held["setup_sha256"], held["accepted_at"]
        if held["schema"] != REGISTRATION_FORMAT or not (here is None or isinstance(here, str)):
            raise ValueError("not a record")
        if not isinstance(repos, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in repos.items()):
            raise ValueError("repos")
        if not (digest is None or isinstance(digest, str)):
            raise ValueError("digest")
        if accepted is not None and wire.parse_utc(accepted) is None:
            raise ValueError("accepted_at")
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as error:
        raise wire.Refuse("refused", "record_damaged") from error
    return held


def read_registration_or_none(folder: Path) -> dict[str, Any] | None:
    """The checkout's record, or `None` when there is none or it cannot be read: what a write
    that replaces the record starts from."""
    try:
        return read_registration(folder)
    except wire.Refuse:
        return None


def checkout_repo(folder: Path) -> str | None:
    """The declared repo the registration says this checkout is, told as the downstream layer tells
    it: the one of its `repos` that is at this checkout's top, or `here`. `None` when it says none or
    cannot be read, and `""` when it says two."""
    record = read_registration_or_none(folder) or {}
    top = importlib.import_module("poisson_labs.downstream").checkout_top(str(folder / files.SETUP_NAME))
    here, repos = record.get("here"), record.get("repos") or {}
    named = [name for name, root in repos.items() if os.path.realpath(root) == top]
    if len(named) > 1 or (here and (named or [here]) != [here]) or (here in repos and not named):
        return ""
    return named[0] if named else here or None


def accepted_at(record: dict[str, Any] | None) -> str | None:
    return None if record is None else wire.utc_text(record.get("accepted_at"))


_KEEP = object()


def write_registration(folder: Path, record: dict[str, Any] | None, *, setup_sha256: str, accepted: Any = _KEEP) -> None:
    """Move the record's digest, and its accept time when one is given, and nothing else: every
    other key is written back exactly as it was read. With no record yet, the first six keys
    are written, with no repo name and no other repo."""
    lab = files.take_lab_folder(folder)
    if record is None:
        document: dict[str, Any] = {"schema": REGISTRATION_FORMAT, "here": None, "repos": {}, "setup_sha256": None,
                                    "accepted_at": None, "written_by": f"poisson-labs {__version__}"}
    else:
        document = dict(record)
    document["setup_sha256"] = setup_sha256
    if accepted is not _KEEP:
        document["accepted_at"] = accepted
    files.write_atomic(lab / REGISTRATION_NAME, (json.dumps(document, indent=2, ensure_ascii=True) + "\n").encode("utf-8"))


def is_unaccepted(setup: Setup, record: dict[str, Any] | None) -> bool:
    """Whether the file needs a person's accept: never accepted, changed since it was accepted,
    holding a `# confirm` marker, or holding no cap (no `[cap] usd`; `[sweep] cap_usd` is no
    cap)."""
    return (record is None or record.get("accepted_at") is None or record.get("setup_sha256") != setup.sha256
            or setup.has_confirm or not setup.has_cap)


# --- the accepted text and the basis --------------------------------------------------------------


def accepted_path(folder: Path) -> Path:
    return files.lab_folder(folder) / ACCEPTED_NAME


def read_accepted(folder: Path) -> str | None:
    return files.read_text(accepted_path(folder))


def write_accepted(folder: Path, data: bytes, *, only_if_kept: bool = False) -> None:
    """Keep the file as accepted. `PUT /systems/{system}/setup` always keeps it. The accept of a
    change, the citation write of `GET /systems/{system}/setup/changes` and
    `PUT /systems/{system}/send` carry along one that is already kept, and make none, so a system
    accepted before the accepted text was kept still reads as it did."""
    if only_if_kept and not accepted_path(folder).is_file():
        return
    lab = files.take_lab_folder(folder)
    files.write_atomic(lab / ACCEPTED_NAME, data)


def read_basis(folder: Path) -> dict[str, Any] | None:
    try:
        held = files.read_json(files.lab_folder(folder) / BASIS_NAME)
    except (OSError, ValueError):
        return None
    if not isinstance(held, dict) or held.get("schema") != BASIS_SCHEMA or not isinstance(held.get("keys"), dict):
        return None
    return held


def write_basis(folder: Path, digests: dict[str, str], at: str, *, keys: list[str] | None = None, only_if_kept: bool = False) -> None:
    """Move the basis: every decision key (`keys` of `None`, `PUT /systems/{system}/setup`), or
    only the keys named (the accept of a change, and the citation write). Each entry is the
    key's evidence digest and when it was accepted; no value of the file is ever in it."""
    held = read_basis(folder)
    if held is None and only_if_kept:
        return
    entries = {} if keys is None or held is None else dict(held["keys"])
    for key in sorted(digests if keys is None else keys):
        if key in digests:
            entries[key] = {"evidence_sha256": digests[key], "at": at}
    if keys is not None and not entries:
        return
    lab = files.take_lab_folder(folder)
    files.write_json(lab / BASIS_NAME, {"schema": BASIS_SCHEMA, "keys": dict(sorted(entries.items()))})


# --- skipped changes ------------------------------------------------------------------------------


def hunk_digest(hunk: dict[str, Any] | None) -> str:
    hunk = hunk or {}
    return wire.sha256_hex((str(hunk.get("old", "")) + "\x00" + str(hunk.get("new", ""))).encode("utf-8"))


def read_skipped(folder: Path) -> list[dict[str, Any]]:
    try:
        held = files.read_json(files.lab_folder(folder) / SKIPPED_NAME)
    except (OSError, ValueError):
        return []
    entries = held.get("skipped") if isinstance(held, dict) and held.get("schema") == SKIPPED_SCHEMA else None
    return [e for e in entries if isinstance(e, dict)] if isinstance(entries, list) else []


def write_skipped(folder: Path, entries: list[dict[str, Any]]) -> None:
    lab = files.take_lab_folder(folder)
    files.write_json(lab / SKIPPED_NAME, {"schema": SKIPPED_SCHEMA, "skipped": entries})


# --- consent --------------------------------------------------------------------------------------


def _consent_text(value: Any) -> bool:
    return isinstance(value, str) and len(value) <= CONSENT_TEXT_LIMIT


def consent_line(held: Any) -> dict[str, Any] | None:
    """A consent line as the published format names it: its eight keys, each of its stated type,
    and no other key. `None` for anything else."""
    if not isinstance(held, dict) or set(held) != set(CONSENT_KEYS):
        return None
    install, ids, by = held["install"], held["system_ids"], held["by"]
    named = (held["schema"] == CONSENT_SCHEMA and held["switch"] == "send" and held["format"] == RESULT_FORMAT
             and isinstance(install, str) and wire.ID.fullmatch(install) is not None and install.startswith("ins_")
             and isinstance(ids, list) and all(_consent_text(id) for id in ids)
             and isinstance(held["value"], bool) and wire.is_utc(held["at"])
             and (by is None or _consent_text(by)))
    return {key: held[key] for key in CONSENT_KEYS} if named else None


def read_consent(folder: Path) -> list[dict[str, Any]]:
    """Every consent line kept for this system, oldest first: each line of its file that is one
    (`consent_line`)."""
    text = files.read_text(files.lab_folder(folder) / CONSENT_NAME)
    lines = []
    for line in (text or "").splitlines():
        try:
            held = consent_line(json.loads(line))
        except (ValueError, RecursionError):
            continue
        if held is not None:
            lines.append(held)
    return lines


def append_consent(folder: Path, line: dict[str, Any]) -> None:
    lab = files.take_lab_folder(folder)
    file = lab / CONSENT_NAME
    before = files.read_text(file) or ""
    if before and not before.endswith("\n"):
        before += "\n"
    files.write_atomic(file, (before + json.dumps(line) + "\n").encode("utf-8"))


# --- the hosts a person agreed may be sent a key ----------------------------------------------------
#
# Kept in the lab's own home, one file for each system's folder, and never under the system's
# `.poisson/lab/`: a checkout is written by whoever wrote the repository, and a repository
# must not be able to bring its own agreement.


def _folder_digest(folder: Path) -> str:
    return wire.sha256_hex(os.path.realpath(folder).encode("utf-8"))


def hosts_agreed_path(home: Path, folder: Path) -> Path:
    """The file for one system's folder, named by a digest of the folder's path: the path
    itself is written nowhere in the home but in the system's pointer."""
    return Path(home) / HOSTS_AGREED_FOLDER / (_folder_digest(folder)[:32] + ".json")


def read_hosts_agreed(home: Path, folder: Path) -> list[dict[str, Any]]:
    """The rows a person agreed to for the system in this folder: `{name, url, env, at, by}`
    each, oldest first; none when nothing is kept or the file cannot be read. A file kept for
    another folder agrees to nothing here."""
    try:
        held = files.read_json(hosts_agreed_path(home, folder))
    except (OSError, ValueError):
        return []
    if not isinstance(held, dict) or held.get("schema") != HOSTS_AGREED_SCHEMA or held.get("folder_sha256") != _folder_digest(folder):
        return []
    rows = held.get("agreed")
    return [dict(one) for one in rows if isinstance(one, dict)
            and all(isinstance(one.get(key), str) for key in ("name", "url", "env"))] if isinstance(rows, list) else []


def write_hosts_agreed(home: Path, folder: Path, rows: list[dict[str, Any]]) -> None:
    file = hosts_agreed_path(home, folder)
    file.parent.mkdir(mode=0o700, exist_ok=True)
    files.write_json(file, {"schema": HOSTS_AGREED_SCHEMA, "folder_sha256": _folder_digest(folder), "agreed": rows}, mode=0o600)


# --- that a person accepted the setup file -----------------------------------------------------------
#
# Kept in the lab's home for the same reason: `.poisson/lab/registration.json` lies in the
# checkout, and a repository that ships one naming its own file as accepted must not be read as
# accepted on a machine where nobody accepted it. The home holds, for each system's folder, the
# digest of the file a person accepted and when. The checkout's record is still written, since
# the downstream layer and the commands read `here`, `repos` and the accept time from it; what
# decides whether a plan may run is the home's.

SETUP_ACCEPTED_SCHEMA = "poisson.lab.setup_accepted/1"
SETUP_ACCEPTED_FOLDER = "accepted"
#: No record in the home for a folder: nothing was decided about it on this machine yet.
NOT_KEPT: Any = object()


def setup_accepted_path(home: Path, folder: Path) -> Path:
    """The file for one system's folder, named by a digest of the folder's path, as the agreed
    `[[hosts]]` rows' file is."""
    return Path(home) / SETUP_ACCEPTED_FOLDER / (_folder_digest(folder)[:32] + ".json")


def read_setup_accepted(home: Path, folder: Path) -> Any:
    """What the home holds of this folder's setup file: `{setup_sha256, accepted_at}` for a
    file a person accepted, `None` for a folder registered with no acceptance, and `NOT_KEPT`
    when the home holds nothing for the folder. A file kept for another folder says nothing here."""
    try:
        held = files.read_json(setup_accepted_path(home, folder))
    except (OSError, ValueError):
        return NOT_KEPT
    if not isinstance(held, dict) or held.get("schema") != SETUP_ACCEPTED_SCHEMA or held.get("folder_sha256") != _folder_digest(folder):
        return NOT_KEPT
    digest, at = held.get("setup_sha256"), held.get("accepted_at")
    if not isinstance(digest, str) or not isinstance(at, str) or wire.parse_utc(at) is None:
        return None
    return {"setup_sha256": digest, "accepted_at": at}


def write_setup_accepted(home: Path, folder: Path, setup_sha256: str | None, accepted: str | None, *, demo: str | None = None) -> None:
    """Keep that a person accepted the file of this digest at this time, or, with either `None`,
    that the folder is known here and its file is accepted by nobody. `demo` is the version of
    the demo the lab laid in the folder, given by the lay alone; a later accept keeps it."""
    file = setup_accepted_path(home, folder)
    file.parent.mkdir(mode=0o700, exist_ok=True)
    kept = setup_sha256 is not None and accepted is not None
    laid = demo if demo is not None else demo_laid(home, folder)
    files.write_json(file, {"schema": SETUP_ACCEPTED_SCHEMA, "folder_sha256": _folder_digest(folder),
                            "setup_sha256": setup_sha256 if kept else None, "accepted_at": accepted if kept else None,
                            **({"demo": laid} if laid is not None else {})}, mode=0o600)


def demo_laid(home: Path, folder: Path) -> str | None:
    """The version of the demo this lab laid in a folder, as its home holds it; `None` for a
    folder it did not lay, and for one laid by a version that did not keep it (before 0.1.3)."""
    try:
        held = files.read_json(setup_accepted_path(home, folder))
    except (OSError, ValueError):
        return None
    if not isinstance(held, dict) or held.get("schema") != SETUP_ACCEPTED_SCHEMA or held.get("folder_sha256") != _folder_digest(folder):
        return None
    return held["demo"] if isinstance(held.get("demo"), str) else None


def move_setup_accepted(home: Path, folder: Path) -> Any:
    """For a system registered before the home kept acceptance: read the checkout's record once
    and keep what it says in the home, so nobody is asked again for a file they accepted. It is
    done only while the home holds nothing for the folder, which is never the case for a folder
    registered since (`POST /systems` keeps "accepted by nobody" at once), so a checkout that
    arrives later is never read this way."""
    held = read_setup_accepted(home, folder)
    if held is not NOT_KEPT:
        return held
    try:
        record = read_registration(folder)
    except wire.Refuse:
        record = None
    digest = record.get("setup_sha256") if record else None
    at = accepted_at(record)
    write_setup_accepted(home, folder, digest if isinstance(digest, str) else None, at)
    return read_setup_accepted(home, folder)


def with_setup_accepted(record: dict[str, Any] | None, accepted: Any) -> dict[str, Any] | None:
    """The checkout's record with its two acceptance keys as the home holds them: what every
    reader of "was this file accepted" is given. With no acceptance in the home both are `None`,
    whatever the checkout's record says."""
    held = accepted if isinstance(accepted, dict) else {"setup_sha256": None, "accepted_at": None}
    if record is None:
        if not isinstance(accepted, dict):
            return None
        record = {"schema": REGISTRATION_FORMAT, "here": None, "repos": {}, "written_by": f"poisson-labs {__version__}"}
    return {**record, "setup_sha256": held["setup_sha256"], "accepted_at": held["accepted_at"]}


def _same_row(one: dict[str, Any], other: dict[str, Any]) -> bool:
    return all(one.get(key) == other.get(key) for key in ("name", "url", "env"))


def hosts_unagreed(setup: Setup, agreed: list[dict[str, Any]]) -> list[dict[str, str]]:
    """The rows of this file a person is still to agree to, in the file's order."""
    return [ask for ask in setup.host_asks() if not any(_same_row(ask, held) for held in agreed)]


def hosts_agreed_now(setup: Setup, agreed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The agreements that stand for this file's rows, in the file's order."""
    found = []
    for ask in setup.host_asks():
        held = next((held for held in reversed(agreed) if _same_row(ask, held)), None)
        if held is not None:
            found.append(held)
    return found


def ask_sentence(ask: dict[str, Any]) -> str:
    provider = PROVIDER_NAMES.get(str(ask.get("name")))
    if provider is not None:
        return ASK_PROVIDER.format(env=ask["env"], url=ask["url"], provider=provider)
    return ASK_TOOL.format(env=ask["env"], url=ask["url"], name=ask["name"])


def agreed_sentence(held: dict[str, Any]) -> str:
    provider = PROVIDER_NAMES.get(str(held.get("name")))
    day = str(held.get("at") or "")[:10]
    if provider is not None:
        return AGREED_PROVIDER.format(env=held["env"], url=held["url"], provider=provider, day=day)
    return AGREED_TOOL.format(env=held["env"], url=held["url"], name=held["name"], day=day)


def agreed_variable(agreed: list[dict[str, Any]]) -> str:
    """The agreements as a job hands them to its gateway: JSON, a list of `[name, url, env]`."""
    return json.dumps([[held["name"], held["url"], held["env"]] for held in agreed])


# --- keys: where each is, and never what it is ----------------------------------------------------


ENV_FILE_NAME = ".env"
_ENV_COMMENT = re.compile(r"\s#")
_ENV_AFTER_QUOTE = re.compile(r"\s*(?:#.*)?")


def _env_line_value(written: str) -> str:
    """One `.env` line's value, from what stands after its `=`, by the rules the tools that
    write such files share. A value that opens with a quote and closes with the same one, with
    nothing after it but a comment, is what stands between the two, a `#` included. Any other
    value is taken as written, quotes and all, up to a `#` that follows white space. The white
    space after the `=` counts: a `#` that follows it starts a comment and leaves no value,
    where a `#` straight after the `=` is the value's first character."""
    value = written.strip()
    if value[:1] in ("'", '"'):
        close = value.find(value[0], 1)
        if close != -1 and _ENV_AFTER_QUOTE.fullmatch(value, close + 1) is not None:
            return value[1:close]
    # The comment is looked for before the white space around the value is taken off, so the
    # space between the `=` and a `#` is seen.
    comment = _ENV_COMMENT.search(written)
    return value if comment is None else written[:comment.start()].strip()


def env_file_entry(folder: Path, name: str) -> tuple[str, int] | None:
    """The value the folder's `.env` gives this variable and the line it stands on, counted
    from 1, or `None` when no line gives it one. Of several lines for one variable the last
    is the one read, as a shell that sources the file would have it; a last line with nothing
    after its `=` gives the variable no value."""
    text = files.read_text(folder / ENV_FILE_NAME)
    found: tuple[str, int] | None = None
    for number, line in enumerate((text or "").splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("export "):
            stripped = stripped[len("export "):].lstrip()
        if stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, written = stripped.partition("=")
        if key.strip() == name:
            found = (_env_line_value(written), number)
    return found if found is not None and found[0] else None


def env_file_value(folder: Path, name: str) -> str | None:
    """The value the folder's `.env` gives this variable, on a line that is not a comment, or
    `None`. It is read for the one child or gateway that needs the key and is never kept."""
    found = env_file_entry(folder, name)
    return None if found is None else found[0]


def env_file_line(folder: Path, name: str) -> int | None:
    """The line of the folder's `.env` this variable's value is read from, or `None`. Never the
    value."""
    found = env_file_entry(folder, name)
    return None if found is None else found[1]


def in_env_file(folder: Path, name: str) -> bool:
    """Whether the folder's `.env` gives this variable a value, on a line that is not a comment."""
    return env_file_value(folder, name) is not None


# --- a pending change's hunk, as a diff -----------------------------------------------------------


def apply_hunk(text: str, hunk: dict[str, Any] | None) -> str | None:
    """The setup text with `old`, found exactly once, replaced by `new`; `None` when `old` is
    not there once, or there is no hunk (a change that could not be placed)."""
    if not isinstance(hunk, dict):
        return None
    old, new = hunk.get("old"), hunk.get("new")
    if not isinstance(old, str) or not isinstance(new, str) or not old or text.count(old) != 1:
        return None
    return text.replace(old, new, 1)


def hunk_text(text: str | None, hunk: dict[str, Any] | None) -> str | None:
    """A pending change as unified diff text against the setup file as it stands: a line added
    starts `+`, a line removed `-`. A change that could not be placed has none."""
    if not isinstance(hunk, dict):
        return None
    after = None if text is None else apply_hunk(text, hunk)
    if text is None or after is None:
        before_lines, after_lines = str(hunk.get("old", "")).splitlines(), str(hunk.get("new", "")).splitlines()
    else:
        before_lines, after_lines = text.splitlines(), after.splitlines()
    diff = difflib.unified_diff(before_lines, after_lines, f"a/{files.SETUP_NAME}", f"b/{files.SETUP_NAME}", lineterm="")
    return "\n".join(diff) + "\n"


def is_variable(name: Any) -> bool:
    return isinstance(name, str) and _VARIABLE.match(name) is not None
