"""What the reader finds in the repo's Python files, read with `ast` and never run.

The shapes it recognises are one table of data, `SHAPES`: the OpenAI Python client's chat calls,
the OpenAI Agents SDK's runner and `function_tool`, and the Anthropic Python client's message
calls. Each row names the import it matches and the argument that carries the model, the tools
and the address. A shape outside the table is never guessed.

Seven things are told from the code and never from a name:

- A client is made at a module's top, or by the function that calls it, whose own imports are read
  with the module's. One made any other way is not followed.
- A function carrying the Agents SDK's guardrail decorator is called by the SDK, not by the
  person's code. Its runner call belongs to the agents that list it.
- An absolute import no module at the folder's top answers is looked for under each folder of
  the repo. A folder that holds it, as a module or as a package, is a package root: its files
  are named from it, so the import and the relative imports beside it are followed.
- A runner call may run a conversation's agent: a name or an attribute its module binds only to
  `Agent` objects and to a runner result's `last_agent`. Each agent so bound starts a
  conversation, and the agents its handoffs reach are part of it.
- A model's name is text, a name bound to text, or a read of an environment variable with a text
  for its default.
- A tool is a function given by its name, or JSON that holds its name. Either is read in the call
  or the `Agent` itself and through the lists of the repo that hold it.
- An agent's model may instead be an object that makes the model calls itself (LiteLLM's
  `LitellmModel`, or a class of the repo's own). Only the SDK's OpenAI models built on an OpenAI
  client the reader knows call through that client; any other object never reads the provider's
  base-address variable, so its calls cannot be recorded.
"""

from __future__ import annotations

import ast
import re
import sys
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import Any

#: The table of client shapes. `client` is the class a module builds a client from, under every
#: name its package exports it by (`openai.Client` is `openai.OpenAI`); `calls` the
#: method paths on it that start one conversation; `runner` and `agent` the Agents SDK's;
#: `tool_decorator` the decorator that makes a tool; `model`, `tools`, `address` the arguments
#: that carry each; `address_env` and `key_env` the variables the client reads when it is given no
#: address and no key; `provider` the host it calls.
SHAPES: tuple[dict[str, Any], ...] = (
    {"shape": "openai", "module": "openai", "client": ("OpenAI", "AsyncOpenAI", "Client", "AsyncClient"),
     "calls": ("chat.completions.create", "chat.completions.parse", "responses.create"),
     "model": "model", "tools": "tools", "address": "base_url",
     "address_env": "OPENAI_BASE_URL", "key_env": "OPENAI_API_KEY", "provider": "openai"},
    {"shape": "anthropic", "module": "anthropic", "client": ("Anthropic", "AsyncAnthropic", "Client", "AsyncClient"),
     "calls": ("messages.create", "messages.stream"),
     "model": "model", "tools": "tools", "address": "base_url",
     "address_env": "ANTHROPIC_BASE_URL", "key_env": "ANTHROPIC_API_KEY", "provider": "anthropic"},
    {"shape": "openai_agents", "module": "agents", "runner": "Runner", "runs": ("run", "run_sync", "run_streamed"),
     "agent": "Agent", "tool_decorator": "function_tool",
     "model": "model", "tools": "tools", "address": None,
     "address_env": "OPENAI_BASE_URL", "key_env": "OPENAI_API_KEY", "provider": "openai",
     # What makes a function a guardrail, what hands a conversation on, what a tripped guardrail
     # raises, the attribute of a run's result that names the agent it ended with, and the
     # variables the open harness sets to the requested model for this client.
     "guardrail_decorators": ("input_guardrail", "output_guardrail"),
     "guardrails": ("input_guardrails", "output_guardrails"), "handoffs": "handoffs", "handoff": "handoff",
     "tripwires": ("InputGuardrailTripwireTriggered", "OutputGuardrailTripwireTriggered"),
     "last_agent": "last_agent", "model_env": ("OPENAI_DEFAULT_MODEL",),
     # The SDK's models that make their calls through the OpenAI client they are given, the
     # modules they are imported from, and the argument (second by position) that gives the client.
     "openai_models": ("OpenAIChatCompletionsModel", "OpenAIResponsesModel"),
     "openai_model_modules": ("agents", "agents.models.openai_chatcompletions", "agents.models.openai_responses"),
     "openai_client": "openai_client"},
)
BY_SHAPE = {row["shape"]: row for row in SHAPES}
#: The words that name a conversation's status in a returned dict.
STATUS_KEYS = ("status", "outcome", "result", "state")
HTTP_MODULES = ("requests", "httpx")
HTTP_CALLS = ("get", "post", "put", "patch", "delete", "request")
ENV_READERS = (("os", "getenv"), ("os.environ", "get"))
#: The names the clients' packages give an argument that is not given.
NOT_GIVEN = ("NOT_GIVEN", "omit")
#: What a model's provider takes for a tool's name.
TOOL_NAME = re.compile(r"[A-Za-z0-9_.:/-]+")
#: The methods that put more into a list.
GROWS = ("append", "extend", "insert")
#: How many names and lists a tool may be given through.
DEPTH = 20
#: The modules the table of client shapes matches. An import of one is the package's own and is
#: never looked for in the repo, whatever file of the repo carries the same name.
SHAPE_MODULES = frozenset(row["module"] for row in SHAPES)
SDK = BY_SHAPE["openai_agents"]


@dataclass
class Client:
    """A model client a module builds at its top, or a function for its own calls. `why` is `None` when the client takes
    its address from the variable a run sets to the gateway, else the word that says why not
    (`address_word`); `address_line` is the line its address is read at, and `variable` the
    variable it should read."""

    var: str
    shape: str
    line: int
    why: str | None
    rel: str = ""
    address_line: int = 0
    variable: str = ""

    @property
    def fixed(self) -> bool:
        """Whether the client's calls would not pass the gateway, by its address."""
        return self.why is not None


@dataclass
class ModelRead:
    """How a call or an agent is given its model: `text` the model's name, `cited` the lines it was
    read from, and `env` the environment variable it is read from when `text` is only the default."""

    text: str
    cited: list[tuple[str, int]]
    env: str | None = None


@dataclass
class Tools:
    """What a model call or an agent is given as its tools: `named`, each function by its name with
    the module the name is written in; `written`, each JSON tool's name with its line; `line`, where
    they are given; and `unread`, whether there are more, put together as the code runs."""

    line: tuple[str, int] | None = None
    named: list[tuple[Module, str]] = field(default_factory=list)
    written: list[tuple[str, tuple[str, int]]] = field(default_factory=list)
    unread: bool = False


@dataclass
class AgentObject:
    var: str
    line: int
    #: What `tools=` is given, as written, and what it was read as once every module was read.
    tools_node: ast.expr | None
    tools: Tools = field(default_factory=Tools)
    #: The names of the agents it hands a conversation to, and of the guardrail functions it lists.
    handoffs: list[str] = field(default_factory=list)
    guardrails: list[str] = field(default_factory=list)
    read: ModelRead | None = None
    #: What `model=` is given, as written, when it is given.
    model_node: ast.expr | None = None


@dataclass
class Call:
    """One call that starts a conversation, inside a function."""

    shape: str
    line: int
    client: Client | None
    model: ModelRead | None
    tools: Tools
    #: For the Agents SDK's runner: the module and the `Agent` object it runs.
    agent: tuple[Module, AgentObject] | None = None
    #: For a runner on a conversation's agent: every agent the conversation can start with.
    starts: list[tuple[Module, AgentObject]] = field(default_factory=list)


@dataclass
class Function:
    module: "Module"
    name: str
    line: int
    calls: list[Call] = field(default_factory=list)
    returns: list[tuple[str, str | None, int]] = field(default_factory=list)  # (literal, dict key or None, line)
    raises: list[tuple[str, int]] = field(default_factory=list)
    shapes_returned: set[str] = field(default_factory=set)
    http: list[tuple[str, int]] = field(default_factory=list)
    is_tool: bool = False
    is_guardrail: bool = False
    #: How many positional parameters have no default: what a caller must pass.
    required: int = 0
    #: Each guardrail tripwire the function catches and answers with text:
    #: `(the handler's line, the return's line, the text, where the text is written)`.
    tripwires: list[tuple[int, int, str, tuple[str, int]]] = field(default_factory=list)

    @property
    def symbol(self) -> str:
        return f"{self.module.name}:{self.name}"


@dataclass
class Module:
    rel: str
    name: str
    tree: ast.Module
    imports: dict[str, tuple[str, str | None]] = field(default_factory=dict)  # local -> (module, attr)
    constants: dict[str, tuple[str, int]] = field(default_factory=dict)
    #: Every value each name is bound to at the top.
    values: dict[str, list[ast.expr]] = field(default_factory=dict)
    clients: dict[str, Client] = field(default_factory=dict)
    agents: dict[str, AgentObject] = field(default_factory=dict)
    functions: dict[str, Function] = field(default_factory=dict)
    env_names: list[str] = field(default_factory=list)
    #: Names bound to a read of an environment variable with a text for its default.
    env_values: dict[str, ModelRead] = field(default_factory=dict)
    #: Names bound at the top to a call that builds neither a client nor an agent:
    #: `name -> (the call, line)`.
    objects: dict[str, tuple[ast.Call, int]] = field(default_factory=dict)
    #: The package root the file is named from, or `None` for the folder's top.
    root: str | None = None


class Local:
    """What a function binds itself, read when it is first asked for: `values`, each value a name is
    given, `None` for one that is not a plain value (a parameter, a loop's, a part of another); and
    `imports`, as a module holds them, for the names it imports. A `with` line's name is bound to
    what the line opens."""

    def __init__(self, node: ast.FunctionDef | ast.AsyncFunctionDef, target: Callable[[ast.ImportFrom], str]) -> None:
        self.node = node
        self._target = target

    @property
    def values(self) -> dict[str, list[ast.expr | None]]:
        return self._bound[0]

    @property
    def imports(self) -> dict[str, tuple[str, str | None]]:
        return self._bound[1]

    @cached_property
    def _bound(self) -> tuple[dict[str, list[ast.expr | None]], dict[str, tuple[str, str | None]]]:
        values: dict[str, list[ast.expr | None]] = {}
        imports: dict[str, tuple[str, str | None]] = {}
        outer: set[str] = set()
        known: set[int] = set()                    # the names whose value was met with them

        def bind(target: ast.AST | None, value: ast.expr | None) -> None:
            if isinstance(target, ast.Name):
                values.setdefault(target.id, []).append(value)
                known.add(id(target))

        args = self.node.args
        for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs, *[a for a in (args.vararg, args.kwarg) if a is not None]]:
            values[arg.arg] = [None]
        stack: list[ast.AST] = self.node.body[::-1]
        while stack:                               # in the order written
            sub = stack.pop()
            if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                values.setdefault(sub.name, []).append(None)
                continue
            if isinstance(sub, ast.Lambda):
                continue
            if isinstance(sub, ast.Assign):
                for target in sub.targets:
                    bind(target, sub.value)
            elif isinstance(sub, ast.AugAssign) or isinstance(sub, ast.AnnAssign) and sub.value is None:
                known.add(id(sub.target))          # what the name was given before still stands
            elif isinstance(sub, (ast.AnnAssign, ast.NamedExpr)):
                bind(sub.target, sub.value)
            elif isinstance(sub, ast.withitem):
                bind(sub.optional_vars, sub.context_expr)
            elif isinstance(sub, (ast.Global, ast.Nonlocal)):
                outer |= set(sub.names)
            elif isinstance(sub, ast.Import):
                imports.update(_import_names(sub))
            elif isinstance(sub, ast.ImportFrom):
                imports.update({alias.asname or alias.name: (self._target(sub), alias.name) for alias in sub.names})
            elif isinstance(sub, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and sub.name:
                values.setdefault(sub.name, []).append(None)
            elif isinstance(sub, ast.MatchMapping) and sub.rest:
                values.setdefault(sub.rest, []).append(None)
            elif isinstance(sub, ast.Name) and not isinstance(sub.ctx, ast.Load) and id(sub) not in known:
                values.setdefault(sub.id, []).append(None)
            stack.extend(reversed(list(ast.iter_child_nodes(sub))))
        for name in outer:                         # the file's own name, given a value here
            values.pop(name, None)
        return values, imports


def _import_names(node: ast.Import) -> dict[str, tuple[str, str | None]]:
    """The names an `import` line binds, each with the module it is."""
    return {alias.asname or alias.name.split(".")[0]: (alias.name if alias.asname else alias.name.split(".")[0], None) for alias in node.names}


def _chain(node: ast.AST) -> tuple[ast.AST, str]:
    """What stands before a dotted path, and the path: `client` and `chat.completions.create`."""
    path: list[str] = []
    while isinstance(node, ast.Attribute):
        path.insert(0, node.attr)
        node = node.value
    return node, ".".join(path)


#: Every call on a client that starts one conversation, with the client's row.
CLIENT_CALLS = {path: row for row in SHAPES if "client" in row for path in row["calls"]}
#: Why a model call's client is not followed, in the order one is named before another: where the
#: client is made, a call that makes or wraps it, or where the call itself is.
UNFOLLOWED = ("place", "wrapped", "elsewhere")


#: The folder a `src` layout keeps its packages under: its files are imported from it.
SRC = "src"


def module_name(rel: str) -> str:
    """A file's module name as it is imported: from `src/` for a file under it, else from the
    folder's top."""
    parts = path_name(rel).split(".")
    if parts[0] == SRC and len(parts) > 1:
        parts = parts[1:]
    return ".".join(parts)


def path_name(rel: str) -> str:
    """A file's module name from the folder's top, whatever folder it is under."""
    stem = rel[:-3] if rel.endswith(".py") else rel
    parts = stem.split("/")
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _dotted(node: ast.AST) -> list[str] | None:
    """`a.b.c` as `["a", "b", "c"]`, for names and attributes only."""
    out: list[str] = []
    while isinstance(node, ast.Attribute):
        out.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        out.append(node.id)
        return out[::-1]
    return None


def _keyword(call: ast.Call, name: str | None) -> ast.keyword | None:
    if name is None:
        return None
    return next((k for k in call.keywords if k.arg == name), None)


def _string(node: ast.AST | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _names(node: ast.AST | None) -> list[str]:
    if isinstance(node, (ast.List, ast.Tuple)):
        return [e.id for e in node.elts if isinstance(e, ast.Name)]
    return []


#: The calls that read one environment variable, by their full dotted names.
ENV_GETS = ("os.getenv", "os.environ.get")
#: Why a client's address keeps it from being recorded, in the order one is named before another.
ADDRESS_WORDS = ("fixed_address", "unset_address")


def address_word(value: ast.AST | None, variable: str, dotted: Callable[[ast.AST], str | None],
                 bound: Callable[[str], ast.AST | None]) -> str | None:
    """Whether a client given `value` as its address argument calls the address a run gives it.

    A run sets one variable to the gateway's address (`variable`: `OPENAI_BASE_URL` for the
    OpenAI client, `ANTHROPIC_BASE_URL` for the Anthropic client). The answer is `None` when the
    client reads it: no argument, `None`, or a bare read of that variable (`os.environ[...]`,
    `os.environ.get(...)`, `os.getenv(...)`), with or without a fallback after it, since a
    fallback is never what runs once the variable is set. Otherwise it is `"fixed_address"`
    for an address written in the code (a text, or a name bound to one), and `"unset_address"`
    for anything else: another variable, a fallback that comes first, an attribute, a call, a
    formatted text. The run does not set those, so the client would call wherever they say.
    `dotted` gives a name's full dotted name through the file's imports; `bound` the value a
    name is bound to at the file's top, or `None`."""
    if isinstance(value, ast.Name):
        held = bound(value.id)
        if held is None or isinstance(held, ast.Name):
            return "unset_address"
        value = held
    if value is None or (isinstance(value, ast.Constant) and value.value is None):
        return None
    if _string(value) is not None:
        return "fixed_address"
    first = value.values[0] if isinstance(value, ast.BoolOp) and isinstance(value.op, ast.Or) else value
    return None if _reads_variable(first, variable, dotted) else "unset_address"


def _reads_variable(node: ast.AST, variable: str, dotted: Callable[[ast.AST], str | None]) -> bool:
    if isinstance(node, ast.Subscript):
        return dotted(node.value) == "os.environ" and _string(node.slice) == variable
    if isinstance(node, ast.Call) and node.args and dotted(node.func) in ENV_GETS:
        return _string(node.args[0]) == variable
    return False


def _unpacks(call: ast.Call) -> ast.keyword | None:
    """The first `**` argument of a call, whose keys are not read."""
    return next((k for k in call.keywords if k.arg is None), None)


def client_address(call: ast.Call, variable: str, dotted: Callable[[ast.AST], str | None],
                   bound: Callable[[str], ast.AST | None], address: str = "base_url") -> tuple[str | None, int | None]:
    """Whether a client built by `call` calls the address a run gives it, and the line that
    says so: `address_word` of its `address` argument, at that argument's line. A client built
    with `**` arguments and no `address` argument of its own may be given any address by them,
    so it is `"unset_address"`, at the line of what is unpacked. `(None, None)` for a client
    given neither."""
    given = _keyword(call, address)
    if given is not None:
        return address_word(given.value, variable, dotted, bound), given.value.lineno
    unpacked = _unpacks(call)
    if unpacked is not None:
        return "unset_address", unpacked.value.lineno
    return None, None


def file_names(tree: ast.Module, nested: bool = False) -> tuple[Callable[[ast.AST], str | None], Callable[[str], ast.AST | None]]:
    """For a parsed file: a node's full dotted name through the file's own imports, and the
    value a name is last bound to at the file's top. With `nested`, an import made inside a
    function or a class names what it imports too, where the file's top imports no such name."""
    imports: dict[str, str] = {}
    values: dict[str, ast.AST] = {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports[alias.asname or alias.name.split(".")[0]] = alias.name if alias.asname else alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            for alias in node.names:
                imports[alias.asname or alias.name] = f"{node.module}.{alias.name}"
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if len(targets) == 1 and isinstance(targets[0], ast.Name):
                values[targets[0].id] = node.value
    if nested:
        top = set(map(id, tree.body))
        for node in ast.walk(tree):
            if id(node) in top:
                continue
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.setdefault(alias.asname or alias.name.split(".")[0], alias.name if alias.asname else alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                for alias in node.names:
                    imports.setdefault(alias.asname or alias.name, f"{node.module}.{alias.name}")

    def dotted(node: ast.AST) -> str | None:
        parts = _dotted(node)
        if not parts:
            return None
        return ".".join([imports.get(parts[0], parts[0]), *parts[1:]])

    return dotted, values.get


class _File:
    """One file as it is parsed, with what is read of it alone, whatever its name: every import in
    it, the environment variables it reads and the lines that bind a name or an attribute. Its tree
    is walked once for all of them."""

    def __init__(self, rel: str, text: str) -> None:
        self.lines = len(text.splitlines())
        self.tree = ast.parse(text, filename=rel)
        #: `(module, name or None, line, whether it is relative)`; a relative import's module is
        #: named from the folder's top.
        self.imports: list[tuple[str, str | None, int, bool]] = []
        self.env_names: list[str] = []
        self.binds: list[ast.Assign | ast.AnnAssign | ast.AugAssign | ast.NamedExpr] = []
        self._owned: dict[int, list[ast.AST]] = {}
        for node in ast.walk(self.tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
                self.binds.append(node)
            elif isinstance(node, ast.Import):
                self.imports += [(alias.name, None, node.lineno, False) for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                above = rel.split("/")[:-node.level] if node.level else []
                source = ".".join([*above, *([node.module] if node.module else [])])
                self.imports += [(source, alias.name, node.lineno, node.level > 0) for alias in node.names]
            elif isinstance(node, ast.Call):
                name = _env_read(node)
                self.env_names += [name] if name is not None else []
            elif isinstance(node, ast.Subscript) and _dotted(node.value) == ["os", "environ"]:
                name = _string(node.slice)
                self.env_names += [name] if name is not None else []

    def own(self, node: ast.AST) -> list[ast.AST]:
        """The nodes of a function's body, without those of the functions and classes inside it."""
        held = self._owned.get(id(node))
        if held is None:
            held = self._owned[id(node)] = _own(node)
        return held


def _own(node: ast.AST) -> list[ast.AST]:
    out: list[ast.AST] = []
    stack = deque(ast.iter_child_nodes(node))
    while stack:
        sub = stack.popleft()
        if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        out.append(sub)
        stack.extend(ast.iter_child_nodes(sub))
    return sorted(out, key=lambda n: (getattr(n, "lineno", 0), getattr(n, "col_offset", 0)))


def _env_read(call: ast.Call) -> str | None:
    dotted = _dotted(call.func)
    if dotted is None or not call.args or (".".join(dotted[:-1]), dotted[-1]) not in ENV_READERS:
        return None
    return _string(call.args[0])


def a_test(rel: str) -> bool:
    """Whether a file is a test, or stands with the tests, by its name."""
    *folders, base = rel.split("/")
    return base == "conftest.py" or base.startswith("test_") or base.endswith("_test.py") or bool({"test", "tests"} & set(folders))


@dataclass(frozen=True)
class RootImport:
    """One import a package root answers: the file and line it is written at, the name it
    imports, and each folder that holds that name with the file it resolves to there."""

    rel: str
    line: int
    name: str
    held: tuple[tuple[str, str], ...]          # (folder, the module's file)

    @property
    def folder(self) -> str | None:
        """The one folder that holds the import; none of two is taken."""
        folders = {folder for folder, _ in self.held}
        return self.held[0][0] if len(folders) == 1 else None


def _roots(files: dict[str, _File]) -> list[RootImport]:
    """The absolute imports that name no module from the folder's top and are held under a
    folder of the repo, as a module or as a package with its `__init__.py`. A file never answers
    its own import, nor a test the import of a file that is none: each names a library's."""
    # Every name the folder's top answers, a package's own name among them, and every file by
    # each tail of its path, so one import is one lookup however large the repo is.
    top: set[str] = set()
    # A file under `src/` is named from the top as it lies, `src.` first: an import of it by its
    # package's name is answered by `src`, a package root like any other folder.
    for rel in files:
        parts = path_name(rel).split(".")
        top |= {".".join(parts[:end]) for end in range(1, len(parts) + 1)}
    tails: dict[str, list[tuple[str, str]]] = {}
    for rel in sorted(files):
        parts = rel.split("/")
        for cut in range(1, len(parts)):
            tails.setdefault("/".join(parts[cut:]), []).append(("/".join(parts[:cut]), rel))
    out: list[RootImport] = []
    for rel in sorted(files):
        for name, line in dict.fromkeys((name, line) for name, _, line, relative in files[rel].imports if name and not relative):
            first = name.split(".")[0]
            if first in SHAPE_MODULES or first in sys.stdlib_module_names or name in top:
                continue
            path = name.replace(".", "/")
            held = sorted((one for one in tails.get(f"{path}.py", []) + tails.get(f"{path}/__init__.py", [])
                           if one[1] != rel and (a_test(rel) or not a_test(one[1]))), key=lambda one: one[1])
            if held:
                out.append(RootImport(rel, line, name, tuple(held)))
    return out


class _Reader:
    """Reads every module once, then resolves names across them. A module's name depends on the
    folders imports start from, `roots`: every folder some import of the repo's is held under, or
    those given (`needed`), when the files are read again under them (`again`)."""

    def __init__(self, files: dict[str, _File], root_imports: list[RootImport], roots: set[str]) -> None:
        self.files = files
        self.lines = {rel: file.lines for rel, file in files.items()}
        self.modules: dict[str, Module] = {}
        #: The names a module binds to what a runner call gives back, once asked for.
        self._results: dict[str, set[str]] = {}
        #: Runner calls on something that is no agent's own name, looked at once every module is read.
        self._waiting: list[tuple[Module, Function, ast.Call]] = []
        #: A file's other names: the one from the folder's top, when it is named from a root.
        self.aliases: dict[str, str] = {}
        #: The imports package roots answer; a root is taken when exactly one folder holds the import.
        self.root_imports = root_imports
        self.roots = self._with_src(roots)
        for name, (rel, root) in self._named(self.roots).items():
            self.modules[name] = Module(rel, name, files[rel].tree, root=root)
            top = path_name(rel)
            if top and top != name:
                self.aliases.setdefault(top, name)
        self.by_rel = {module.rel: module for module in self.modules.values()}
        for module in self.modules.values():
            self._top(module)
        for module in self.modules.values():
            self._handoffs(module)
            for agent in module.agents.values():
                agent.tools = self._tools(module, agent.tools_node)
        for module in self.modules.values():
            self._functions(module)
        for module in self.modules.values():
            self._conversations(module)

    # ---- the folders imports start from

    def _with_src(self, roots: set[str]) -> list[str]:
        """These roots, with `src`: a file under it is imported from it also where no import of the
        repo's says so (one module, or relative imports only), and its name already leaves `src` out.
        A `src` that is itself a package (`src/__init__.py`) is imported by its own name."""
        src = f"{SRC}/__init__.py" not in self.files and any(rel.startswith(SRC + "/") for rel in self.files)
        return sorted({*roots, *([SRC] if src else [])})

    def _named(self, roots: list[str]) -> dict[str, tuple[str, str | None]]:
        """Each module's name under these roots, with its file and the root it is named from."""
        out: dict[str, tuple[str, str | None]] = {}
        for rel in sorted(self.files):
            root = next((r for r in roots if rel.startswith(r + "/")), None)
            name = module_name(rel[len(root) + 1:]) if root is not None else path_name(rel)
            if name:
                out.setdefault(name, (rel, root))
        return out

    def needed(self, starts: Iterable[str], kept: Iterable[str] = ()) -> list[str]:
        """The roots the imports of these files need, and those of every file of the repo they
        reach, with the roots `kept`. A root found can bring a file that needs another."""
        roots, met = self._with_src(set(kept)), set(starts)
        while True:
            names = {path_name(rel): rel for rel in self.files} | {name: rel for name, (rel, _) in self._named(roots).items()}
            left = sorted(met)
            while left:
                for source, name, _, _ in self.files[left.pop()].imports:
                    parts = source.split(".")
                    for one in [*[".".join(parts[:end]) for end in range(1, len(parts) + 1)], *([f"{source}.{name}"] if name else [])]:
                        held = names.get(one)
                        if held is not None and held not in met:
                            met.add(held)
                            left.append(held)
            more = self._with_src({*roots, *[one.folder for one in self.root_imports if one.rel in met and one.folder is not None]})
            if more == roots:
                return roots
            roots = more

    def again(self, roots: list[str]) -> _Reader:
        """The same files read under these roots."""
        return _Reader(self.files, self.root_imports, set(roots))

    # ---- what a name refers to

    def module(self, name: str) -> Module | None:
        """The repo's module of this name: as it is named, or by the name it has from the top."""
        held = self.modules.get(name)
        return held if held is not None else self.modules.get(self.aliases.get(name, ""))

    def closure(self, start: Module) -> list[Module]:
        """A module and every module of the repo its imports reach, in the order met."""
        seen, out, stack = {start.name}, [start], [start]
        while stack:
            for source, attr in stack.pop(0).imports.values():
                for name in (source, f"{source}.{attr}" if attr else source):
                    held = self.module(name)
                    if held is not None and held.name not in seen:
                        seen.add(held.name)
                        out.append(held)
                        stack.append(held)
        return out

    def import_target(self, base: Module, node: ast.ImportFrom) -> str:
        if node.level == 0:
            return node.module or ""
        package = base.name.split(".")
        if not base.rel.endswith("__init__.py"):
            package = package[:-1]
        package = package[: len(package) - (node.level - 1)] if node.level > 1 else package
        return ".".join([*package, *([node.module] if node.module else [])])

    def _is(self, module: Module, node: ast.AST, wanted_module: str, names: tuple[str, ...]) -> bool:
        """Whether `node` names one of `names` from `wanted_module`, as imported in `module`."""
        dotted = _dotted(node)
        if not dotted:
            return False
        held = module.imports.get(dotted[0])
        if held is None:
            return False
        source, attr = held
        if len(dotted) == 1:
            return attr is not None and source == wanted_module and attr in names
        return attr is None and source == wanted_module and len(dotted) == 2 and dotted[1] in names

    def client_shape(self, module: Module, call: ast.Call) -> str | None:
        for row in SHAPES:
            if "client" in row and self._is(module, call.func, row["module"], row["client"]):
                return row["shape"]
        return None

    def _top(self, module: Module) -> None:
        for node in module.tree.body:
            if isinstance(node, ast.Import):
                module.imports.update(_import_names(node))
            elif isinstance(node, ast.ImportFrom):
                source = self.import_target(module, node)
                for alias in node.names:
                    module.imports[alias.asname or alias.name] = (source, alias.name)
        for node in module.tree.body:
            if not (isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None):
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if len(targets) != 1 or not isinstance(targets[0], ast.Name):
                continue
            var, value = targets[0].id, node.value
            module.values.setdefault(var, []).append(value)
            text = _string(value)
            if text is not None:
                module.constants[var] = (text, node.lineno)
            fallback = self._default(module, value)
            if fallback is not None:
                module.env_values[var] = ModelRead(fallback.text, list(dict.fromkeys([(module.rel, node.lineno), *fallback.cited[1:]])), fallback.env)
        for node in module.tree.body:
            if not (isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None):
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if len(targets) != 1 or not isinstance(targets[0], ast.Name):
                continue
            var, value = targets[0].id, node.value
            if isinstance(value, ast.Call):
                shape = self.client_shape(module, value)
                if shape is not None:
                    module.clients[var] = self._client(module, var, value, shape, node.lineno)
                elif self._builds_agent(module, value):
                    tools_kw = _keyword(value, "tools")
                    handoffs_kw = _keyword(value, SDK["handoffs"])
                    guards = [name for word in SDK["guardrails"] for name in _names(getattr(_keyword(value, word), "value", None))]
                    module.agents[var] = AgentObject(var, node.lineno, tools_kw.value if tools_kw else None,
                                                     handoffs=self._handed(module, handoffs_kw.value if handoffs_kw else None), guardrails=guards,
                                                     read=self._model_read(module, _keyword(value, "model")),
                                                     model_node=getattr(_keyword(value, "model"), "value", None))
                else:
                    module.objects[var] = (value, node.lineno)
        module.env_names = self.files[module.rel].env_names

    def _builds_agent(self, module: Module, call: ast.Call) -> bool:
        """`Agent(...)`, or `Agent[<type>](...)`: the SDK's class, plain or given its context's type."""
        func = call.func.value if isinstance(call.func, ast.Subscript) else call.func
        return self._is(module, func, SDK["module"], (SDK["agent"],))

    def _handed(self, module: Module, node: ast.AST | None) -> list[str]:
        """The agents a list of handoffs names: each a name, or `handoff(agent=<name>)`."""
        out: list[str] = []
        for one in node.elts if isinstance(node, (ast.List, ast.Tuple)) else [node] if isinstance(node, (ast.Name, ast.Call)) else []:
            if isinstance(one, ast.Name):
                out.append(one.id)
            elif isinstance(one, ast.Call) and self._is(module, one.func, SDK["module"], (SDK["handoff"],)):
                given = _keyword(one, "agent")
                named = given.value if given is not None else one.args[0] if one.args else None
                if isinstance(named, ast.Name):
                    out.append(named.id)
        return out

    def _handoffs(self, module: Module) -> None:
        """Handoffs given at a module's top after the agents are built: `<agent>.handoffs =
        [...]`, `<agent>.handoffs.append(...)` and `<agent>.handoffs.extend([...])`."""
        word = SDK["handoffs"]
        for node in module.tree.body:
            owner: ast.AST | None = None
            given: ast.AST | None = None
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Attribute) \
                    and node.targets[0].attr == word:
                owner, given = node.targets[0].value, node.value
            elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute) \
                    and node.value.func.attr in ("append", "extend") and isinstance(node.value.func.value, ast.Attribute) \
                    and node.value.func.value.attr == word and len(node.value.args) == 1:
                owner, given = node.value.func.value.value, node.value.args[0]
            if not isinstance(owner, ast.Name):
                continue
            found = self.agent_named(module, owner.id)
            if found is not None:
                for name in self._handed(module, given):
                    # A name is looked up where it is written: keep it only if it is this
                    # agent's own module's, or names the same agent there.
                    if found[0] is module or self.agent_named(found[0], name) == self.agent_named(module, name):
                        if name not in found[1].handoffs:
                            found[1].handoffs.append(name)

    def _model_read(self, module: Module, keyword: ast.keyword | None) -> ModelRead | None:
        """The model a call or an agent is given: text, a name bound to text, or a read of an
        environment variable with a text for its default, written in place or bound to a name."""
        if keyword is None:
            return None
        held = self._value(module, keyword.value)
        if held is not None:
            return ModelRead(*held)
        named = module.env_values.get(keyword.value.id) if isinstance(keyword.value, ast.Name) else None
        if named is not None:
            return ModelRead(named.text, [(module.rel, keyword.value.lineno), *named.cited], named.env)
        return self._default(module, keyword.value)

    def _default(self, module: Module, node: ast.AST | None) -> ModelRead | None:
        """A read of an environment variable with a text, or a name bound to one, for its default:
        `os.environ.get("X", "f")`, `os.getenv("X", "f")` or `os.getenv("X") or "f"`. The first line
        cited is the read's own."""
        read, default = node, None
        if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or) and len(node.values) == 2:
            read, default = node.values
            if isinstance(read, ast.Call) and (len(read.args) != 1 or read.keywords):
                return None
        elif isinstance(node, ast.Call) and len(node.args) == 2 and not node.keywords:
            default = node.args[1]
        elif isinstance(node, ast.Call) and len(node.args) == 1 and [one.arg for one in node.keywords] == ["default"]:
            default = node.keywords[0].value
        if not isinstance(read, ast.Call) or default is None or self._full(module, read.func) not in ENV_GETS:
            return None
        variable, text = _string(read.args[0]), self._value(module, default)
        if variable is None or text is None:
            return None
        return ModelRead(text[0], list(dict.fromkeys([(module.rel, read.lineno), *text[1]])), variable)

    @staticmethod
    def _full(module: Module, node: ast.AST) -> str | None:
        """A node's full dotted name through the imports at its module's top."""
        parts = _dotted(node)
        if not parts:
            return None
        source, attr = module.imports.get(parts[0], (parts[0], None))
        return ".".join([source, *([attr] if attr is not None else []), *parts[1:]])

    def _client(self, module: Module, var: str, call: ast.Call, shape: str, line: int, local: Local | None = None) -> Client:
        """A client built by `call`, with whether its address is the one a run gives it
        (`address_word`, on the variable of its row of the table of shapes)."""
        variable = BY_SHAPE[shape]["address_env"]
        why, at = client_address(call, variable, *self._names(module, local), address=BY_SHAPE[shape]["address"])
        return Client(var, shape, line, why, module.rel, at if at is not None else line, variable)

    def _names(self, module: Module, local: Local | None = None) -> tuple[Callable[[ast.AST], str | None], Callable[[str], ast.AST | None]]:
        """A module's dotted names through its imports, and the value a name is bound to at its
        top, or at the top of the repo's module it is imported from. In a function, what the
        function imports is imported, and a name it binds itself is bound to nothing."""
        dotted, own = file_names(module.tree)
        if local is not None and local.imports:
            def dotted(node: ast.AST) -> str | None:
                return self._full(module, node)

        def bound(name: str) -> ast.AST | None:
            if local is not None and name in local.values:
                return None
            value = own(name)
            held = module.imports.get(name)
            if value is None and held is not None and held[1] is not None:
                other = self.module(held[0])
                value = file_names(other.tree)[1](held[1]) if other is not None else None
            return value

        return dotted, bound

    @staticmethod
    def _value(module: Module, node: ast.expr) -> tuple[str, list[tuple[str, int]]] | None:
        """A text, or a name bound to one, with the lines it was read from."""
        text = _string(node)
        if text is not None:
            return text, [(module.rel, node.lineno)]
        if isinstance(node, ast.Name) and node.id in module.constants:
            held, line = module.constants[node.id]
            return held, [(module.rel, node.lineno), (module.rel, line)]
        return None

    # ---- the tools an agent is given

    def _tools(self, module: Module, node: ast.expr | None, local: Local | None = None) -> Tools:
        """What `tools=` is given: `node`, as `module` writes it, in the function `local` is of."""
        out = Tools()
        if node is not None:
            out.line = (module.rel, node.lineno)
            self._listed(out, module, node, local)
        return out

    def _listed(self, out: Tools, module: Module, node: ast.expr, local: Local | None, depth: int = 0) -> None:
        """The tools of a list: written out, bound to a name, copied, or put together of others."""
        if isinstance(node, ast.Constant) and node.value is None or self._not_given(module, node):
            return
        if depth > DEPTH:
            out.unread = True
        elif isinstance(node, (ast.List, ast.Tuple)):
            for one in node.elts:
                self._tool(out, module, one, local, depth)
        elif isinstance(node, (ast.IfExp, ast.BoolOp, ast.BinOp)):
            both = [node.body, node.orelse] if isinstance(node, ast.IfExp) else node.values if isinstance(node, ast.BoolOp) else [node.left, node.right]
            for one in both if not isinstance(node, ast.BinOp) or isinstance(node.op, ast.Add) else []:
                self._listed(out, module, one, local, depth + 1)
            out.unread = out.unread or isinstance(node, ast.BinOp) and not isinstance(node.op, ast.Add)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("list", "tuple") and len(node.args) == 1:
            self._listed(out, module, node.args[0], local, depth + 1)
        else:
            where, held, own, grown = self._held(module, node, local)
            out.unread = out.unread or held is None or grown
            if held is not None:
                self._listed(out, where, held, own, depth + 1)

    def _tool(self, out: Tools, module: Module, node: ast.expr, local: Local | None, depth: int) -> None:
        """One tool of a list: JSON, a function by its name, or every tool of another list."""
        if isinstance(node, ast.Starred):
            self._listed(out, module, node.value, local, depth + 1)
            return
        where, held, own, _ = (module, node, local, False) if isinstance(node, ast.Dict) else self._held(module, node, local)
        if isinstance(held, ast.Dict):
            name = self._json_name(where, held, own)
            out.unread = out.unread or name is None
            out.written += [name] if name is not None else []
        elif isinstance(node, ast.Name):
            out.named.append((module, node.id))
        elif isinstance(node, ast.Attribute) and where is not module:
            out.named.append((where, node.attr))
        else:
            out.unread = True

    def _json_name(self, module: Module, node: ast.Dict, local: Local | None) -> tuple[str, tuple[str, int]] | None:
        """A JSON tool's name and its line: its own `name`, or that of the `function` it holds."""
        def keyed(held: ast.Dict, name: str) -> ast.expr | None:
            return next((value for key, value in zip(held.keys, held.values) if key is not None and _string(key) == name), None)

        inner = keyed(node, "function")
        if inner is not None:
            module, held, local, _ = (module, inner, local, False) if isinstance(inner, ast.Dict) else self._held(module, inner, local)
            if not isinstance(held, ast.Dict):
                return None
            node = held
        name = keyed(node, "name")
        text = self._value(module, name) if name is not None else None
        return (text[0], text[1][0]) if text is not None and TOOL_NAME.fullmatch(text[0]) else None

    def _not_given(self, module: Module, node: ast.expr) -> bool:
        """Whether an argument is the word a client's package has for one that is not given."""
        parts = (self._full(module, node) or "").split(".")
        return len(parts) > 1 and parts[0] in SHAPE_MODULES and parts[-1] in NOT_GIVEN

    def _held(self, module: Module, node: ast.expr, local: Local | None) -> tuple[Module, ast.expr | None, Local | None, bool]:
        """What a name, or a name of an imported module, is bound to: the module it is bound in, the
        one value it is given (`None` when that is not one plain value of the repo's), the function
        it is bound in, and whether the code puts more into it."""
        for _ in range(DEPTH):
            parts = _dotted(node) or []
            if len(parts) == 1 and local is not None and parts[0] in local.values:
                values = local.values[parts[0]]
                return module, values[0] if len(values) == 1 else None, local, _grows(ast.walk(local.node), parts[0])
            if len(parts) == 1 and parts[0] in module.values and (local is None or parts[0] not in local.imports):
                values = module.values[parts[0]]
                return module, values[0] if len(values) == 1 else None, None, _grows(ast.walk(module.tree), parts[0])
            source, attr = module.imports.get(parts[0], ("", None)) if parts else ("", None)
            if len(parts) == 2:
                source, attr = f"{source}.{attr}" if attr is not None else source, parts[1]
            other = self.module(source) if source and attr is not None and len(parts) <= 2 else None
            if other is None or attr is None:
                break
            if attr not in other.values and attr not in other.imports:
                return other, None, None, False
            module, node, local = other, ast.Name(id=attr), None
        return module, None, None, False

    # ---- functions

    def client_named(self, module: Module, name: str) -> Client | None:
        if name in module.clients:
            return module.clients[name]
        held = module.imports.get(name)
        other = self.module(held[0]) if held is not None and held[1] is not None else None
        if held is not None and other is not None:
            return other.clients.get(held[1])
        return None

    def _client_of(self, module: Module, root: ast.AST, local: Local) -> Client | None:
        """The client a function's call is made on, by what stands before the call's own path: one
        the function makes, there or bound to a name, else the one that name is at a module's top.
        Of two it makes for one name, the one that calls another address than a run gives it."""
        name = root.id if isinstance(root, ast.Name) else ""
        made = [root] if isinstance(root, ast.Call) else local.values.get(name, [])
        shapes = [self.client_shape(module, one) if isinstance(one, ast.Call) else None for one in made]
        if shapes and shapes[0] is not None and len(set(shapes)) == 1:
            clients = [self._client(module, name, one, shapes[0], one.lineno, local) for one in made if isinstance(one, ast.Call)]
            return min(clients, key=lambda one: ADDRESS_WORDS.index(one.why) if one.why is not None else len(ADDRESS_WORDS))
        return self.client_named(module, name) if name else None

    def agent_named(self, module: Module, name: str) -> tuple[Module, AgentObject] | None:
        if name in module.agents:
            return module, module.agents[name]
        held = module.imports.get(name)
        other = self.module(held[0]) if held is not None and held[1] is not None else None
        if held is not None and other is not None and held[1] in other.agents:
            return other, other.agents[held[1]]
        return None

    def function_named(self, module: Module, name: str) -> Function | None:
        """A module-level function by the name a module knows it under: its own, or imported."""
        if name in module.functions:
            return module.functions[name]
        held = module.imports.get(name)
        other = self.module(held[0]) if held is not None and held[1] is not None else None
        return other.functions.get(held[1]) if held is not None and other is not None else None

    def _functions(self, module: Module) -> None:
        for node in module.tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            function = Function(module, node.name, node.lineno)
            decorators = [d.func if isinstance(d, ast.Call) else d for d in node.decorator_list]
            function.is_tool = any(self._is(module, d, "agents", ("function_tool",)) for d in decorators)
            function.is_guardrail = any(self._is(module, d, SDK["module"], SDK["guardrail_decorators"]) for d in decorators)
            function.required = len(node.args.posonlyargs) + len(node.args.args) - len(node.args.defaults)
            local = Local(node, lambda one: self.import_target(module, one))
            for sub in self.files[module.rel].own(node):
                if isinstance(sub, ast.Try) or (hasattr(ast, "TryStar") and isinstance(sub, ast.TryStar)):
                    self._tripwires(module, function, sub)
                if isinstance(sub, ast.Call):
                    self._call(module, function, sub, local)
                elif isinstance(sub, ast.Return) and sub.value is not None:
                    self._return(function, sub)
                elif isinstance(sub, ast.Raise) and sub.exc is not None:
                    target = sub.exc.func if isinstance(sub.exc, ast.Call) else sub.exc
                    dotted = _dotted(target)
                    if dotted:
                        function.raises.append((dotted[-1], sub.lineno))
            module.functions[node.name] = function

    def _tripwires(self, module: Module, function: Function, node: Any) -> None:
        """A handler that catches the SDK's guardrail tripwire and returns text: a literal, or a
        name the module binds to one."""
        for handler in node.handlers:
            caught = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type] if handler.type is not None else []
            if not any(self._is(module, one, SDK["module"], SDK["tripwires"]) for one in caught):
                continue
            for sub in self.files[module.rel].own(handler):
                if not isinstance(sub, ast.Return) or sub.value is None:
                    continue
                text = _string(sub.value)
                if text is not None:
                    function.tripwires.append((handler.lineno, sub.lineno, text, (module.rel, sub.lineno)))
                elif isinstance(sub.value, ast.Name) and sub.value.id in module.constants:
                    held, line = module.constants[sub.value.id]
                    function.tripwires.append((handler.lineno, sub.lineno, held, (module.rel, line)))
                break

    @staticmethod
    def _inside(module: Module, local: Local) -> Module:
        """A module as one of its functions sees it: what the function imports is imported."""
        return replace(module, imports={**module.imports, **local.imports}) if local.imports else module

    def _call(self, module: Module, function: Function, call: ast.Call, local: Local) -> None:
        root, path = _chain(call.func)
        row = CLIENT_CALLS.get(path)
        if row is not None:
            here = self._inside(module, local)
            client = self._client_of(here, root, local)
            if client is not None and client.shape == row["shape"]:
                tools_kw = _keyword(call, row["tools"])
                function.calls.append(Call(client.shape, call.lineno, client, self._model_read(here, _keyword(call, row["model"])),
                                           self._tools(here, tools_kw.value if tools_kw else None, local)))
                return
        dotted = _dotted(call.func)
        if not dotted:
            return
        if len(dotted) >= 2:
            row = BY_SHAPE["openai_agents"]
            if len(dotted) == 2 and self._is(module, ast.Name(id=dotted[0]), "agents", (row["runner"],)) and dotted[1] in row["runs"]:
                found = self.agent_named(module, call.args[0].id) if call.args and isinstance(call.args[0], ast.Name) else None
                if found is not None:
                    _, agent = found
                    function.calls.append(Call("openai_agents", call.lineno, None, agent.read, agent.tools, found))
                elif call.args:
                    self._waiting.append((module, function, call))
                return
            if dotted[-1] in HTTP_CALLS and len(dotted) == 2:
                held = module.imports.get(dotted[0])
                if held is not None and held[1] is None and held[0] in HTTP_MODULES and call.args:
                    url = _string(call.args[0])
                    host = _host(url)
                    if host is not None:
                        function.http.append((host, call.lineno))

    # ---- a model call that is not followed

    def unfollowed(self) -> list[tuple[str, str, int, str]]:
        """The model calls whose client, or whose place, this read does not follow, where the client
        is plainly one of the table's: `(one of UNFOLLOWED, file, line, the client's class)`."""
        out: list[tuple[str, str, int, str]] = []
        for module in self.modules.values():
            seen: dict[int, tuple[Function, Local]] = {}
            for node in module.tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    held = module.functions[node.name], Local(node, lambda one, base=module: self.import_target(base, one))
                    seen.update({id(sub): held for sub in self.files[module.rel].own(node) if isinstance(sub, ast.Call)})
            for call in ast.walk(module.tree):
                if not isinstance(call, ast.Call):
                    continue
                root, path = _chain(call.func)
                row = next((row for one, row in CLIENT_CALLS.items() if path == one or path.endswith("." + one)), None)
                if row is None or _keyword(call, row["model"]) is None and _unpacks(call) is None:
                    continue
                function, local = seen.get(id(call), (None, None))
                here = self._inside(module, local) if local is not None else module
                why = self._why_not(here, root, path in CLIENT_CALLS, local, row)
                if function is None and why is not None:
                    why = "elsewhere"
                if why is not None and (function is None or not function.is_tool and not function.is_guardrail):
                    out.append((why, module.rel, call.lineno, row["client"][0]))
        return out

    def _why_not(self, module: Module, root: ast.AST, whole: bool, local: Local | None, row: dict[str, Any]) -> str | None:
        """Why the client of a call is not followed, `root` what stands before the call's path, or
        before an attribute that holds the client when it is not the `whole` of it. `None` for a call
        that is followed, and for one whose client may be another library's."""
        if whole and local is not None and self._client_of(module, root, local) is not None:
            return None
        made: ast.AST | None = root
        at_top = False
        where = module
        for _ in range(DEPTH):
            if not whole or not isinstance(made, ast.Name) or self._full(where, made) == row["module"]:
                break
            if self.client_named(where, made.id) is not None:
                return "place"
            source, _ = where.imports.get(made.id, (None, None))
            where, made, local, _ = self._held(where, made, local)
            if made is None and source is not None and self.module(source) is None:
                return None                            # what another library holds
            at_top = local is None
        if isinstance(made, ast.Call):
            if self.client_shape(where, made) is not None:
                return "place"
            if any(isinstance(sub, ast.Call) and self.client_shape(where, sub) is not None or
                   isinstance(sub, ast.Name) and self.client_named(where, sub.id) is not None for sub in ast.walk(made)):
                return "wrapped"
            full = self._full(where, made.func)
            source = where.imports.get((_dotted(made.func) or [""])[0], (None, None))[0]
            if full is None or source is not None and self.module(source) is None and self.module(full.rpartition(".")[0]) is None:
                return None                            # what another library makes
        known = self._knows(module, row) or where is not module and self._knows(where, row)
        return ("wrapped" if at_top and isinstance(made, ast.Call) else "place") if known else None

    def _knows(self, module: Module, row: dict[str, Any]) -> bool:
        """Whether a file, or one of the repo it imports, imports this client from its package."""
        def named(one: Module) -> bool:
            return any(isinstance(node, ast.Import) and any(alias.name == row["module"] for alias in node.names) or
                       isinstance(node, ast.ImportFrom) and not node.level and node.module == row["module"]
                       and any(alias.name in row["client"] for alias in node.names) for node in ast.walk(one.tree))

        near = [self.module(source) for source, _ in module.imports.values()]
        return named(module) or any(named(one) for one in near if one is not None)

    # ---- a conversation's agent

    def _conversations(self, module: Module) -> None:
        """The runner calls of this module whose first argument is a conversation's agent."""
        for home, function, call in [held for held in self._waiting if held[0] is module]:
            starts = self._bound(home, call.args[0])
            if starts:
                function.calls.append(Call("openai_agents", call.lineno, None, None, Tools(), starts[0], starts))
                function.calls.sort(key=lambda one: one.line)

    def _runner_results(self, module: Module) -> set[str]:
        """The names a module binds to what a runner call gives back."""
        held = self._results.get(module.rel)
        if held is not None:
            return held
        out = self._results[module.rel] = set()
        for node in self.files[module.rel].binds:
            if not isinstance(node, (ast.Assign, ast.AnnAssign)) or node.value is None:
                continue
            value = node.value.value if isinstance(node.value, ast.Await) else node.value
            dotted = _dotted(value.func) if isinstance(value, ast.Call) else None
            if dotted and len(dotted) == 2 and dotted[1] in SDK["runs"] \
                    and self._is(module, ast.Name(id=dotted[0]), SDK["module"], (SDK["runner"],)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                out |= {t.id for t in targets if isinstance(t, ast.Name)}
        return out

    def _bound(self, module: Module, node: ast.AST) -> list[tuple[Module, AgentObject]]:
        """The agents a conversation can start with, for a runner's first argument that is a
        name or an attribute: every `Agent` the module binds it to. Nothing when the module also
        binds it to anything but an agent or a runner result's `last_agent`, or never binds it."""
        if isinstance(node, ast.Attribute):
            def same(target: ast.AST) -> bool:
                return isinstance(target, ast.Attribute) and target.attr == node.attr
        elif isinstance(node, ast.Name):
            def same(target: ast.AST) -> bool:
                return isinstance(target, ast.Name) and target.id == node.id
        else:
            return []
        results = self._runner_results(module)
        starts: list[tuple[Module, AgentObject]] = []
        for held in self.files[module.rel].binds:
            if isinstance(held, ast.Assign):
                targets, value = held.targets, held.value
            elif isinstance(held, ast.AnnAssign) and held.value is not None:
                targets, value = [held.target], held.value
            elif isinstance(held, (ast.AugAssign, ast.NamedExpr)) and same(held.target):
                return []
            else:
                continue
            if not any(same(target) for target in targets):
                if any(same(part) for target in targets if isinstance(target, (ast.Tuple, ast.List)) for part in target.elts):
                    return []
                continue
            if isinstance(value, ast.Name):
                found = self.agent_named(module, value.id)
                if found is None:
                    return []
                if found not in starts:
                    starts.append(found)
            elif isinstance(value, ast.Attribute) and value.attr == SDK["last_agent"] and isinstance(value.value, ast.Name) \
                    and value.value.id in results:
                continue
            else:
                return []
        return starts

    def reached(self, call: Call) -> list[tuple[Module, AgentObject]]:
        """Every agent a conversation's runner call can run: the agents it starts with, then
        each agent their handoffs reach, in the order met."""
        return self._reach(list(call.starts))

    def runs(self, call: Call) -> list[tuple[Module, AgentObject]]:
        """Every agent a runner call can run: the one it is given or the conversation's it can
        start with, each agent their handoffs reach, and the agents their guardrails run."""
        agents = self._reach(list(call.starts) or ([call.agent] if call.agent is not None else []))
        return agents + [one for one in self.guards(agents) if all(one[1] is not seen for _, seen in agents)]

    def _reach(self, stack: list[tuple[Module, AgentObject]]) -> list[tuple[Module, AgentObject]]:
        out: list[tuple[Module, AgentObject]] = []
        while stack:
            home, agent = stack.pop(0)
            if any(agent is seen for _, seen in out):
                continue
            out.append((home, agent))
            for name in agent.handoffs:
                found = self.agent_named(home, name)
                if found is not None:
                    stack.append(found)
        return out

    def guards(self, agents: list[tuple[Module, AgentObject]]) -> list[tuple[Module, AgentObject]]:
        """The agents the guardrail functions these agents list run."""
        out: list[tuple[Module, AgentObject]] = []
        for home, agent in agents:
            for name in agent.guardrails:
                function = self.function_named(home, name)
                for call in function.calls if function is not None else []:
                    if call.agent is not None and not any(call.agent[1] is seen for _, seen in out):
                        out.append(call.agent)
        return out

    def unrecorded_model(self, home: Module, agent: AgentObject) -> list[tuple[str, int, str, str]]:
        """The lines that give an agent a model object whose calls do not read the provider's
        base-address variable, each with the word that says why and the variable it should
        read: the `model=` line, and the line that builds the object when a name holds it; for
        the SDK's OpenAI model on a client whose address a run does not give it, the line its
        address is read at, with the client's own word. Empty when the model is text, a read of
        a variable, a call to one of the repo's functions that returns text, the SDK's OpenAI
        model on a client that reads the variable, or a name or expression the reader cannot
        follow."""
        node = agent.model_node
        if node is None or agent.read is not None:
            return []
        where, cited = home, [(home.rel, node.lineno)]
        if isinstance(node, ast.Name):
            bound = self._object_named(home, node.id)
            if bound is None:
                return []
            where, node, line = bound
            cited.append((where.rel, line))
        if not isinstance(node, ast.Call) or _env_read(node) is not None or self._default(where, node) is not None:
            return []
        if isinstance(node.func, ast.Name):
            own = self.function_named(where, node.func.id)
            if own is not None and own.shapes_returned == {"str"}:
                return []
        if any(self._is(where, node.func, source, SDK["openai_models"]) for source in SDK["openai_model_modules"]):
            given = _keyword(node, SDK["openai_client"])
            value = given.value if given is not None else node.args[1] if len(node.args) > 1 else None
            client: Client | None = None
            if isinstance(value, ast.Name):
                client = self.client_named(where, value.id)
            elif isinstance(value, ast.Call) and self.client_shape(where, value) == "openai":
                client = self._client(where, "", value, "openai", value.lineno)
            if client is not None and client.shape == "openai":
                return [(client.rel, client.address_line, client.why, client.variable)] if client.why is not None else []
        return [(rel, line, "fixed_address", SDK["address_env"]) for rel, line in cited]

    def _object_named(self, module: Module, name: str) -> tuple[Module, ast.Call, int] | None:
        """The call a module binds a name to at its top, or the module it imports the name from."""
        if name in module.objects:
            return (module, *module.objects[name])
        held = module.imports.get(name)
        other = self.module(held[0]) if held is not None and held[1] is not None else None
        if held is not None and other is not None and held[1] in other.objects:
            return (other, *other.objects[held[1]])
        return None

    @staticmethod
    def _return(function: Function, node: ast.Return) -> None:
        value = node.value
        if isinstance(value, ast.Dict):
            function.shapes_returned.add("dict")
            for key, item in zip(value.keys, value.values):
                word = _string(key) if key is not None else None
                if word in STATUS_KEYS and _string(item) is not None:
                    function.returns.append((_string(item) or "", word, node.lineno))
                    break
        elif _string(value) is not None:
            function.shapes_returned.add("str")
            function.returns.append((_string(value) or "", None, node.lineno))
        else:
            function.shapes_returned.add("other")

    # ---- what the read asks

    def function(self, symbol: str) -> Function | None:
        module, _, name = symbol.partition(":")
        held = self.module(module)
        return None if held is None else held.functions.get(name)

    def tool_line(self, module: Module, name: str) -> tuple[str, int] | None:
        """Where a tool the entry names is defined: in its own module, or in the repo's module
        it is imported from."""
        if name in module.functions:
            return module.rel, module.functions[name].line
        held = module.imports.get(name)
        other = self.module(held[0]) if held is not None and held[1] is not None else None
        if held is not None and other is not None and held[1] in other.functions:
            return other.rel, other.functions[held[1]].line
        return None


def _grows(nodes: Iterable[ast.AST], name: str) -> bool:
    """Whether some line of the code puts more into the list a name is bound to."""
    def is_it(node: ast.AST) -> bool:
        return isinstance(node, ast.Name) and node.id == name

    return any(is_it(node.target) if isinstance(node, ast.AugAssign) else
               isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in GROWS and is_it(node.func.value)
               for node in nodes)


def _host(url: str | None) -> str | None:
    if not url or "://" not in url:
        return None
    rest = url.split("://", 1)[1]
    host = rest.split("/", 1)[0].split("@")[-1].split(":")[0].lower()
    return host or None


def read(texts: dict[str, str]) -> _Reader:
    files: dict[str, _File] = {}
    for rel in sorted(texts):
        try:
            files[rel] = _File(rel, texts[rel])
        except (SyntaxError, ValueError, RecursionError):
            continue
    root_imports = _roots(files)
    return _Reader(files, root_imports, {one.folder for one in root_imports if one.folder is not None})
