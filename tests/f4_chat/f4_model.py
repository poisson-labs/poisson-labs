"""A stand-in for `poisson_labs.model` (F8), for F4's tests.

In every child process F4's tests start, this module is what `import poisson_labs.model` gives
(`f4_site/sitecustomize.py`). It holds the names of F8's public interface, and four more that
the chat cannot do without: `first_run_step`, `command`, `doctor_lines` and `home_line`, which
hand the chat F8's lines for the first-run step, for `/model`, for `/doctor` and for the home
prompt. Two more serve the chat too: `download` (here it gives no lines and no percent) and
`choice` (the choice in use, which `cost_line` takes).

The model is a stand-in too: `choose` gives an object meeting `Model` when a test has
written a script for it, and `None` otherwise. It answers `route` and `word` from the script,
and writes down each request it was given. It reaches no model, no Ollama and no provider, and
opens no connection.

What a test sets, through the environment:

- `F4_MODEL_SCRIPT`: a JSON file `{"name", "where", "route": [...], "word": [...]}`. Each call
  takes the next entry of its list, and the last one again when the list has run out. An entry
  of `route` is `{"command", "args"}`; of `word`, `{"sentences"}`. Either may also hold `"raise"`
  (the name of a built-in exception to raise), `"wait"` (seconds to wait first, or until the
  call is cancelled) and `"mark"` (a line written straight to standard output when the call
  starts, so a test can see what had been printed by then).
- `F4_MODEL_LOG`: a file that gets one JSON line for each thing asked of this module.
- `F4_STEP`: `ask` (the first-run step with its question, the default) or `state` (one of F8's
  first-run states: a line and no question).
- `F4_FAIL`: `command` makes `command` raise, as a failure nobody foresaw (F4.22).

It imports nothing but the standard library, and nothing of the lab's.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event
from typing import Any, Protocol

DEFAULT_TAG: str = "qwen3:4b-instruct-2507-q4_K_M"
DEFAULT_BYTES: int = 2_497_293_803
DEFAULT_MODEL_LAYER: str = "sha256:85e4a5b7b8ef0e48af0e8658f5aaab9c2324c76c1641493f4d1e25fce54b18b9"
DEFAULT_MANIFEST: str = "0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0"
OLLAMA_ADDRESS: str = "http://127.0.0.1:11434"
PULL_MARGIN_BYTES: int = 1_000_000_000
ROUTE_SECONDS: int = 20
WORD_SECONDS: int = 30
KEY_VARIABLES: Mapping[str, str] = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}

#: Marks a test looks for in the files the chat writes (F4.34). Nothing should ever copy them.
PROMPT_MARK = "F4MARK-the-models-prompt"
RAW_MARK = "F4MARK-a-providers-raw-reply"

# --- the first-run step, as F8 writes it ----------------------------------------------------------

STEP_LINES = (
    "  Poisson words its answers with a small open model on your machine:",
    f"  {DEFAULT_TAG} through Ollama, a 2.5 GB download (11.5 GB free here).",
    "  It never decides a verdict, a number or a bound. Every slash command works without it.",
)
STEP_QUESTION = "Pull it now? [y/N]"
STEP_STATE = (
    "Ollama is not installed. install Ollama: https://ollama.com/download · "
    "or word answers with an API: /model api"
)
PULLING = f"pulling {DEFAULT_TAG} in the background · /model shows progress · carry on"

NO_MODEL_HOME = "no model · every slash command works · /model adds one"
MODEL_LINES = (
    "model     none · every slash command works",
    "          change   /model ollama NAME · /model api anthropic MODEL · /model api openai MODEL",
    "                   /model api URL MODEL --key-env NAME · /model none",
)
DOCTOR_LINES = (
    "ollama            not installed",
    "model             not pulled",
    "words             no model",
)


def _note(what: str, **more: Any) -> None:
    log = os.environ.get("F4_MODEL_LOG")
    if not log:
        return
    with open(log, "a", encoding="utf-8") as out:
        out.write(json.dumps({"what": what, "at": time.monotonic(), **more}, default=repr) + "\n")


def _plain(value: Any) -> Any:
    """A request as plain values, whatever classes the chat built it from."""
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, Mapping):
        return {str(key): _plain(held) for key, held in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_plain(held) for held in value]
    if isinstance(value, Event):
        return {"cancel": value.is_set()}
    held = getattr(value, "__dict__", None)
    if isinstance(held, dict):
        return {key: _plain(one) for key, one in held.items() if not key.startswith("_")}
    return repr(value)


# --- F8's objects ---------------------------------------------------------------------------------


class _Record:
    """An object built with keywords, whatever they are. F8's interface names `Command` and
    `LastAnswer` and gives neither any field, so the stand-in takes what the chat gives."""

    def __init__(self, **fields: Any) -> None:
        self.__dict__.update(fields)

    def __repr__(self) -> str:
        return f"{type(self).__name__}({', '.join(f'{k}={v!r}' for k, v in self.__dict__.items())})"


class Command(_Record):
    pass


class LastAnswer(_Record):
    pass


@dataclass(frozen=True, kw_only=True)
class Choice:
    kind: str
    provider: str | None
    model: str | None
    url: str | None
    key_env: str | None


@dataclass(frozen=True, kw_only=True)
class Usage:
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True, kw_only=True)
class RouteRequest:
    question: str
    commands: tuple[Any, ...]
    last: Any


@dataclass(frozen=True, kw_only=True)
class RouteResult:
    command: str
    args: tuple[str, ...]
    usage: Usage | None


@dataclass(frozen=True, kw_only=True)
class WordRequest:
    question: str
    tool: str
    lines: tuple[str, ...]
    fields: Mapping[str, Any]


@dataclass(frozen=True, kw_only=True)
class WordResult:
    sentences: tuple[str, ...] | None
    usage: Usage | None


class Model(Protocol):
    name: str
    where: str

    def route(self, request: RouteRequest, *, cancel: Event) -> RouteResult: ...

    def word(self, request: WordRequest, *, cancel: Event) -> WordResult: ...


@dataclass(frozen=True, kw_only=True)
class Step:
    """What F8 hands the chat to print and, sometimes, to ask. `lines` are printed as they are,
    in order. `question` is a `[y/N]` question, or `None` when nothing is asked. `yes` is what a
    `y` typed at a terminal does: the chat calls it, with no argument, and prints the lines it
    returns. It is never called for any other answer."""

    lines: tuple[str, ...]
    question: str | None
    yes: Callable[[], tuple[str, ...]] | None


@dataclass(frozen=True, kw_only=True)
class Download:
    """What `download` hands the chat: the lines a pull has for it, each handed out once, and
    the percent and the size while a download is under way, `None` otherwise."""

    lines: tuple[str, ...]
    pct: int | None
    size: str | None


# --- the stand-in model ---------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class _Routed(RouteResult):
    #: Not F8's: here so that a chat that writes a whole result down is seen to (F4.34).
    raw: str = RAW_MARK


@dataclass(frozen=True, kw_only=True)
class _Worded(WordResult):
    raw: str = RAW_MARK


@dataclass
class StandIn:
    name: str
    where: str
    script: Mapping[str, Any]
    _calls: dict[str, int] = field(default_factory=dict)

    def _next(self, kind: str) -> Mapping[str, Any]:
        entries = self.script.get(kind) or [{}]
        at = self._calls.get(kind, 0)
        self._calls[kind] = at + 1
        return entries[min(at, len(entries) - 1)]

    def _call(self, kind: str, request: Any, cancel: Event) -> Mapping[str, Any]:
        entry = self._next(kind)
        _note(kind, request=_plain(request), prompt=PROMPT_MARK, entry=dict(entry))
        if entry.get("mark"):
            os.write(1, f"\n{entry['mark']}\n".encode())
        if entry.get("wait"):
            cancelled = cancel.wait(float(entry["wait"]))
            _note(kind + " waited", cancelled=cancelled)
        if entry.get("raise"):
            import builtins

            raise getattr(builtins, entry["raise"])("F4MARK-a-failure-of-the-model")
        return entry

    def route(self, request: RouteRequest, *, cancel: Event) -> RouteResult:
        entry = self._call("route", request, cancel)
        return _Routed(command=entry.get("command", "none"), args=tuple(entry.get("args", ())), usage=None)

    def word(self, request: WordRequest, *, cancel: Event) -> WordResult:
        entry = self._call("word", request, cancel)
        sentences = entry.get("sentences")
        return _Worded(sentences=None if sentences is None else tuple(sentences), usage=None)


def _script() -> Mapping[str, Any] | None:
    file = os.environ.get("F4_MODEL_SCRIPT")
    if not file:
        return None
    return json.loads(Path(file).read_text(encoding="utf-8"))


_MODEL: StandIn | None = None


def choose(*, environ: Mapping[str, str], state_dir: Path) -> Model | None:
    """F8's choice of model, stood in: the scripted model when a test wrote a script, and no
    model otherwise."""
    global _MODEL
    _note("choose", state_dir=os.fspath(state_dir), environ=isinstance(environ, Mapping))
    script = _script()
    if script is None:
        return None
    if _MODEL is None:
        _MODEL = StandIn(name=script.get("name", "stand-in-4b"), where=script.get("where", "on this machine"), script=script)
    return _MODEL


def route_system_text(commands: Any, glossary: Any) -> str:
    return PROMPT_MARK


def word_system_text(glossary: Any) -> str:
    return PROMPT_MARK


def cost_line(usage: Usage, choice: Choice, prices: Any) -> str | None:
    return None


# --- the four names beyond F8's interface ---------------------------------------------------------


def _pull() -> tuple[str, ...]:
    _note("pull")
    return (PULLING,)


def first_run_step(*, environ: Mapping[str, str], state_dir: Path) -> Step:
    """F8's first-run step: the lines under `setup · the model`, and the question if there is
    one."""
    _note("first_run_step")
    if os.environ.get("F4_STEP") == "state":
        return Step(lines=(STEP_STATE,), question=None, yes=None)
    return Step(lines=STEP_LINES, question=STEP_QUESTION, yes=_pull)


def command(args: Sequence[str], *, environ: Mapping[str, str], state_dir: Path) -> Step:
    """F8's `/model` and its forms. `args` are the words typed after `/model`."""
    _note("command", args=list(args))
    if os.environ.get("F4_FAIL") == "command":
        raise ZeroDivisionError("F4MARK-a-failure-inside-a-turn")
    return Step(lines=MODEL_LINES, question=None, yes=None)


def doctor_lines(*, environ: Mapping[str, str], state_dir: Path) -> tuple[str, ...]:
    """F8's lines that `/doctor` adds."""
    _note("doctor_lines")
    return DOCTOR_LINES


def download(*, environ: Mapping[str, str], state_dir: Path) -> Download:
    """What a pull has for the chat. Nothing is ever pulled here, so it gives no lines and no
    percent."""
    return Download(lines=(), pct=None, size=None)


def choice(*, environ: Mapping[str, str], state_dir: Path) -> Choice:
    """The choice in use this session, for `cost_line`: the scripted model as an open model on
    this machine, and kind `none` when no test wrote a script."""
    script = _script()
    if script is None:
        return Choice(kind="none", provider=None, model=None, url=None, key_env=None)
    return Choice(kind="ollama", provider=None, model=script.get("name", "stand-in-4b"), url=None, key_env=None)


def home_line(*, environ: Mapping[str, str], state_dir: Path) -> str:
    """F8's model line for the home prompt."""
    _note("home_line")
    script = _script()
    if script is None:
        return NO_MODEL_HOME
    return f"words: {script.get('name', 'stand-in-4b')} {script.get('where', 'on this machine')}"
