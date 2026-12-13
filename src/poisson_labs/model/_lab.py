"""The modes, the saved choice, and the lines the model access hands the chat.

Everything here reads the environment it is handed when it is called, and Ollama afresh each
time. The one file it writes is `model.json` in the state folder.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import threading
from collections.abc import Iterable, Mapping
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from threading import Event
from typing import Any

from . import _api, _ollama, _text
from ._objects import (
    DEFAULT_BYTES,
    DEFAULT_MANIFEST,
    DEFAULT_TAG,
    KEY_VARIABLES,
    PULL_MARGIN_BYTES,
    ROUTE_SECONDS,
    SCHEMA,
    WORD_SECONDS,
    Choice,
    Download,
    RouteRequest,
    RouteResult,
    Step,
    Usage,
    WordRequest,
    WordResult,
)
from ._wire import Line, bounded

FILE = "model.json"
QUESTION = "Pull it now? [y/N]"
VARIABLE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

NOT_INSTALLED = "Ollama is not installed. install Ollama: https://ollama.com/download · or word answers with an API: /model api"
NOT_RUNNING = "Ollama is installed and not running. start it: ollama serve"
AWAY = "OLLAMA_HOST points away from this machine. Poisson only uses an Ollama on this machine."
BAD_URL = "use an https address, or http to this machine."
USER_IN_URL = "an address may not hold a user or a password."
TESTED = "the files this release was tested with"

HOME_NONE = "no model · every slash command works · /model adds one"
MODEL_NONE = "model     none · every slash command works"
WORDS_LINE = "          it words answers to free text. it never decides a verdict, a number or a bound."
CHANGE_ROWS = (
    "          change   /model ollama NAME · /model api anthropic MODEL · /model api openai MODEL",
    "                   /model api URL MODEL --key-env NAME · /model none",
)
COST_ROW = "cost      each question's cost is shown under its answer"
FORMS = (
    "forms     /model · /model ollama · /model ollama NAME",
    "          /model api anthropic MODEL · /model api openai MODEL",
    "          /model api URL MODEL [--key-env NAME]",
    "          /model none",
)

_NONE = Choice(kind="none", provider=None, model=None, url=None, key_env=None)


# --- the saved choice -----------------------------------------------------------------------------


def _valid(choice: Choice) -> bool:
    """Whether a choice is one `/model` could have written. A file that says anything else is
    no choice: it could otherwise name another host for a provider's key."""
    if choice.kind == "none":
        return True
    if not isinstance(choice.model, str) or not choice.model:
        return False
    if choice.kind == "ollama":
        return True
    if choice.kind != "api":
        return False
    if choice.provider in KEY_VARIABLES:
        return choice.url is None and choice.key_env == KEY_VARIABLES[choice.provider]
    if choice.provider != "url" or not isinstance(choice.url, str) or _api.good_url(choice.url) is not None:
        return False
    if choice.key_env is None:
        return True
    return isinstance(choice.key_env, str) and bool(VARIABLE.match(choice.key_env)) and choice.key_env not in KEY_VARIABLES.values()


def read_choice(state_dir: Path) -> Choice | None:
    """The saved choice, or None. A file that cannot be read, is not this schema or says
    something `/model` does not write is no choice, and is left as it is."""
    try:
        held = json.loads((Path(state_dir) / FILE).read_bytes().decode("utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(held, dict) or held.get("schema") != SCHEMA:
        return None
    try:
        choice = Choice(kind=held["kind"], provider=held["provider"], model=held["model"], url=held["url"], key_env=held["key_env"])
    except KeyError:
        return None
    if not isinstance(choice.kind, str) or not _valid(choice):
        return None
    return choice


def write_choice(state_dir: Path, choice: Choice) -> None:
    """Write the choice: the folder 0700, the file 0600, one JSON object, never a key."""
    folder = Path(state_dir)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    text = json.dumps(
        {
            "schema": SCHEMA,
            "kind": choice.kind,
            "provider": choice.provider,
            "model": choice.model,
            "url": choice.url,
            "key_env": choice.key_env,
            "chosen_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
    )
    path = folder / FILE
    temporary = folder / f".{FILE}.{os.getpid()}.{threading.get_ident()}"
    handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text + "\n")
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _file_bytes(state_dir: Path) -> bytes | None:
    try:
        return (Path(state_dir) / FILE).read_bytes()
    except OSError:
        return None


# --- pulls under way ------------------------------------------------------------------------------

_PULLS: dict[str, _ollama.Pull] = {}
_PULLS_LOCK = threading.Lock()


def _pull_key(state_dir: Path) -> str:
    return os.path.abspath(os.fspath(state_dir))


def _pull(state_dir: Path) -> _ollama.Pull | None:
    with _PULLS_LOCK:
        return _PULLS.get(_pull_key(state_dir))


def _start_pull(tag: str, environ: Mapping[str, str], state_dir: Path) -> tuple[str, ...]:
    """A `y` was typed: ask Ollama to pull, in the background, and come back at once."""
    where = _ollama.address(environ)
    if where is None:
        return (AWAY,)
    before = _file_bytes(state_dir)

    def ended(pull: _ollama.Pull) -> None:
        # The mode becomes `ollama`, unless another choice was made while it pulled.
        if _file_bytes(state_dir) == before:
            try:
                write_choice(state_dir, Choice(kind="ollama", provider=None, model=pull.tag, url=None, key_env=None))
            except OSError:
                pass

    with _PULLS_LOCK:
        held = _PULLS.get(_pull_key(state_dir))
        if held is not None and held.running:
            if held.tag == tag:
                return (_pulling(tag),)
            return (f"{held.tag} is still being pulled · /model shows progress",)
        waiting = held.take_lines() if held is not None else ()
        pull = _ollama.Pull(tag, environ, where, ended)
        pull._lines.extend(waiting)
        _PULLS[_pull_key(state_dir)] = pull
    pull.start()
    return (_pulling(tag),)


def _pulling(tag: str) -> str:
    return f"pulling {tag} in the background · /model shows progress · carry on"


def download(*, environ: Mapping[str, str], state_dir: Path) -> Download:
    """What the chat asks before each prompt: the lines a pull has for it, each once, and how
    far a download under way has come."""
    del environ
    pull = _pull(state_dir)
    if pull is None:
        return Download(lines=(), pct=None, size=None)
    running = pull.running
    lines = pull.take_lines()
    if running and pull.running:
        return Download(lines=lines, pct=pull.pct(), size=pull.size())
    return Download(lines=lines, pct=None, size=None)


# --- the modes ------------------------------------------------------------------------------------


class _Seen:
    """What is in use this session, and why not when nothing is."""

    def __init__(self, environ: Mapping[str, str], state_dir: Path, *, ollama: _ollama.Status | None = None) -> None:
        self.environ = environ
        self.saved = read_choice(state_dir)
        self.pull = _pull(state_dir)
        self._ollama = ollama
        self.choice: Choice | None = None  # the choice in use, when one is
        self.reason: str | None = None
        saved = self.saved
        if self.pull is not None and self.pull.running:
            return
        if saved is None:
            if self.ollama.running and self.ollama.has(DEFAULT_TAG):
                self.choice = Choice(kind="ollama", provider=None, model=DEFAULT_TAG, url=None, key_env=None)
        elif saved.kind == "ollama":
            self.reason = self._ollama_reason(str(saved.model))
            if self.reason is None:
                self.choice = saved
        elif saved.kind == "api":
            provider = str(saved.provider)
            if not _api.package_installed(provider):
                package = _api.PACKAGES[provider]
                self.reason = f'the {package} package is not installed · pip install "poisson-labs[{package}]"'
            elif saved.key_env and not environ.get(saved.key_env):
                self.reason = f"{saved.key_env} is not set in this shell"
            else:
                self.choice = saved

    @property
    def ollama(self) -> _ollama.Status:
        if self._ollama is None:
            self._ollama = _ollama.status(self.environ)
        return self._ollama

    def _ollama_reason(self, tag: str) -> str | None:
        seen = self.ollama
        if seen.state == "away":
            return "OLLAMA_HOST points away from this machine"
        if seen.state == "not installed":
            return "Ollama is not installed · install it: https://ollama.com/download"
        if seen.state == "not running":
            return "Ollama is not running · start it: ollama serve"
        if not seen.has(tag):
            return f"{tag} is not pulled · pull it: /model ollama" + ("" if tag == DEFAULT_TAG else f" {tag}")
        return None


class _OllamaModel:
    where = "on this machine"

    def __init__(self, tag: str, environ: Mapping[str, str]) -> None:
        self.name = tag
        self._environ = environ

    def _ask(self, line: Line, *, kind: str, system: str, user: str, schema: Any) -> tuple[str | None, Usage | None]:
        predict = _ollama.ROUTE_PREDICT if kind == "route" else _ollama.WORD_PREDICT
        return _ollama.chat(line, self._environ, tag=self.name, system=system, user=user, schema=schema, predict=predict)

    def route(self, request: RouteRequest, *, cancel: Event | None = None) -> RouteResult:
        return _route(self._ask, request, cancel)

    def word(self, request: WordRequest, *, cancel: Event | None = None) -> WordResult:
        return _word(self._ask, request, cancel)


class _ApiModel:
    def __init__(self, choice: Choice, environ: Mapping[str, str]) -> None:
        self.name = str(choice.model)
        self.where = _api.where(choice)
        self.choice = choice        # what was chosen, never a key: a caller reads it to say what asking would call
        self._choice = choice
        self._environ = environ

    def _ask(self, line: Line, *, kind: str, system: str, user: str, schema: Any) -> tuple[str | None, Usage | None]:
        return _api.ask(line, self._choice, self._environ, kind=kind, system=system, user=user, schema=schema)

    def route(self, request: RouteRequest, *, cancel: Event | None = None) -> RouteResult:
        return _route(self._ask, request, cancel)

    def word(self, request: WordRequest, *, cancel: Event | None = None) -> WordResult:
        return _word(self._ask, request, cancel)


def _route(ask: Any, request: RouteRequest, cancel: Event | None) -> RouteResult:
    """ROUTE: one request. Anything but a reply that matches the schema and names a command it
    was given is `none`, with no arguments."""
    names = [one.name for one in request.commands]
    if len(request.question) > _text.QUESTION_CHARACTERS:
        return RouteResult(command="none", args=(), usage=None)
    system = _text.route_system_text(request.commands, _text.glossary())
    user = _text.route_user_text(request)
    schema = _text.route_schema(names)
    got = bounded(lambda line: ask(line, kind="route", system=system, user=user, schema=schema), seconds=ROUTE_SECONDS, cancel=cancel)
    if got is None:
        return RouteResult(command="none", args=(), usage=None)
    text, used = got
    command, args = _text.read_route(text, names)
    return RouteResult(command=command, args=args, usage=used)


def _word(ask: Any, request: WordRequest, cancel: Event | None) -> WordResult:
    """WORD: one request. A reply that breaks the schema is dropped, and is not asked for again."""
    user = _text.word_user_text(request)
    if user is None:
        return WordResult(sentences=None, usage=None)
    system = _text.word_system_text(_text.glossary())
    schema = _text.word_schema()
    got = bounded(lambda line: ask(line, kind="word", system=system, user=user, schema=schema), seconds=WORD_SECONDS, cancel=cancel)
    if got is None:
        return WordResult(sentences=None, usage=None)
    text, used = got
    return WordResult(sentences=_text.read_word(text), usage=used)


def choose(*, environ: Mapping[str, str], state_dir: Path) -> _OllamaModel | _ApiModel | None:
    """The model in use this session, or None. `environ` is kept, not copied: a key is
    read from it when a call is made."""
    choice = _Seen(environ, state_dir).choice
    if choice is None:
        return None
    if choice.kind == "ollama":
        return _OllamaModel(str(choice.model), environ)
    return _ApiModel(choice, environ)


def choice(*, environ: Mapping[str, str], state_dir: Path) -> Choice:
    """The choice in use this session, for `cost_line`: kind `none` when no model is."""
    return _Seen(environ, state_dir).choice or _NONE


# --- the lines ------------------------------------------------------------------------------------


def _show(seen: _Seen) -> tuple[str, ...]:
    """What `/model` shows."""
    pull = seen.pull
    if pull is not None and pull.running:
        size = pull.size()
        progress = f"{pull.pct()}% of {size}" if size else "starting"
        return (f"model     {pull.tag} through Ollama, on this machine · downloading", f"          {progress}", *CHANGE_ROWS)
    chosen = seen.choice
    if chosen is None:
        reason = (f"          {seen.reason}",) if seen.reason else ()
        return (MODEL_NONE, *reason, *CHANGE_ROWS)
    if chosen.kind == "ollama":
        return (f"model     {chosen.model} through Ollama, on this machine", WORDS_LINE, *CHANGE_ROWS)
    key = (f"key       {chosen.key_env}, set in this shell, never stored",) if chosen.key_env else ()
    return (f"model     {chosen.model} {_api.where(chosen)}", *key, COST_ROW, *CHANGE_ROWS)


def home_line(*, environ: Mapping[str, str], state_dir: Path) -> str:
    """The home prompt's model line."""
    seen = _Seen(environ, state_dir)
    pull = seen.pull
    if pull is not None and pull.running:
        size = pull.size()
        return f"words: {pull.tag} is downloading · " + (f"{pull.pct()}% of {size}" if size else "starting")
    chosen = seen.choice
    if chosen is None:
        return f"no model: {seen.reason}" if seen.reason else HOME_NONE
    if chosen.kind == "ollama":
        return f"words: {chosen.model} through Ollama, on this machine"
    return f"words: {chosen.model} {_api.where(chosen)} · each question's cost is shown"


def doctor_lines(*, environ: Mapping[str, str], state_dir: Path) -> tuple[str, ...]:
    """`/doctor`'s three lines. No key's value and no path."""
    seen = _Seen(environ, state_dir)
    ollama = seen.ollama
    if ollama.state == "away":
        first = "OLLAMA_HOST points away from this machine"
    elif ollama.state == "not installed":
        first = "not installed"
    elif ollama.state == "not running":
        first = "installed, not running"
    else:
        first = f"{ollama.version} · answering at {ollama.address.shown if ollama.address else ''}"
    if ollama.running and ollama.has(DEFAULT_TAG):
        same = ollama.digest(DEFAULT_TAG) == DEFAULT_MANIFEST
        second = f"{DEFAULT_TAG} · pulled · {TESTED}" if same else _ollama.differs_line()
    else:
        second = "not pulled"
    chosen = seen.choice
    if chosen is None:
        third = "no model"
    elif chosen.kind == "ollama":
        third = "ollama" if chosen.model == DEFAULT_TAG else f"ollama {chosen.model}"
    else:
        third = f"api {chosen.provider if chosen.provider in KEY_VARIABLES else _api.host_of(chosen.url or '')} {chosen.model}"
    return (f"ollama            {first}", f"model             {second}", f"words             {third}")


def _step_lines(free: int) -> tuple[str, ...]:
    return (
        "  Poisson words its answers with a small open model on your machine:",
        f"  {DEFAULT_TAG} through Ollama, a {_ollama.gb(DEFAULT_BYTES)} GB download ({_ollama.gb(free)} GB free here).",
        "  It never decides a verdict, a number or a bound. Every slash command works without it.",
    )


def _cannot_pull(ollama: _ollama.Status) -> str | None:
    """The state that stands in the way of asking Ollama anything, or None."""
    return {"away": AWAY, "not installed": NOT_INSTALLED, "not running": NOT_RUNNING}.get(ollama.state)


def first_run_step(*, environ: Mapping[str, str], state_dir: Path) -> Step:
    """The first-run step. Its three lines, then its question, or the line of the
    state that stands in the question's place. Only `yes` pulls."""
    free = _ollama.free_bytes(environ)
    lines = _step_lines(free)
    ollama = _ollama.status(environ)
    state = _cannot_pull(ollama)
    if state is not None:
        return Step(lines=(*lines, state))
    if ollama.has(DEFAULT_TAG):
        return Step(lines=(*lines, f"{DEFAULT_TAG} is already on this machine."))
    pull = _pull(state_dir)
    if pull is not None and pull.running:
        return Step(lines=(*lines, _pulling(pull.tag)))
    if free < DEFAULT_BYTES + PULL_MARGIN_BYTES:
        return Step(lines=(*lines, _ollama.no_space_line(free)))
    return Step(lines=lines, question=QUESTION, yes=lambda: _start_pull(DEFAULT_TAG, environ, state_dir))


def command(args: Iterable[str], *, environ: Mapping[str, str], state_dir: Path) -> Step:
    """`/model` and its forms. `args` are the words typed after it. A form that is not
    one of the table's prints the forms and changes nothing."""
    words = [str(word) for word in args]
    if not words:
        return Step(lines=_show(_Seen(environ, state_dir)))
    if words == ["none"]:
        write_choice(state_dir, _NONE)
        return Step(lines=_show(_Seen(environ, state_dir)))
    if words[0] == "ollama" and len(words) <= 2:
        tag = words[1] if len(words) == 2 else DEFAULT_TAG
        if tag and not tag.startswith("-") and not any(mark.isspace() for mark in tag):
            return _ollama_form(tag, environ, state_dir)
    if words[0] == "api":
        return _api_form(words[1:], environ, state_dir)
    return Step(lines=FORMS)


def _ollama_form(tag: str, environ: Mapping[str, str], state_dir: Path) -> Step:
    ollama = _ollama.status(environ)
    state = _cannot_pull(ollama)
    if state is not None:
        return Step(lines=(state,))
    pull = _pull(state_dir)
    if pull is not None and pull.running:
        return Step(lines=_show(_Seen(environ, state_dir, ollama=ollama)))
    if ollama.has(tag):
        write_choice(state_dir, Choice(kind="ollama", provider=None, model=tag, url=None, key_env=None))
        return Step(lines=_show(_Seen(environ, state_dir, ollama=ollama)))
    free = _ollama.free_bytes(environ)
    if tag == DEFAULT_TAG:
        if free < DEFAULT_BYTES + PULL_MARGIN_BYTES:
            return Step(lines=(_ollama.no_space_line(free),))
        about = f"a {_ollama.gb(DEFAULT_BYTES)} GB download ({_ollama.gb(free)} GB free here)."
    else:
        about = f"its size is shown once the pull starts ({_ollama.gb(free)} GB free here)."
    return Step(
        lines=(f"model     {tag} through Ollama is not on this machine yet:", f"          {about}"),
        question=QUESTION,
        yes=lambda: _start_pull(tag, environ, state_dir),
    )


def _example(provider: str) -> str:
    if provider == "anthropic":
        return "/model api anthropic claude-haiku-5-5"
    if provider == "openai":
        named = next((str(row["model"]) for row in prices() if row.get("provider") == "openai"), "MODEL")
        return f"/model api openai {named}"
    return "/model api http://127.0.0.1:8000/v1 MODEL"


def _api_form(words: list[str], environ: Mapping[str, str], state_dir: Path) -> Step:
    """The API forms: `anthropic MODEL`, `openai MODEL`, `URL MODEL [--key-env NAME]`."""
    if not words:
        return Step(lines=FORMS)
    first = words[0]
    if first in KEY_VARIABLES:
        if len(words) == 1:
            return Step(lines=(f"form      /model api {first} MODEL", f"          for one: {_example(first)}"))
        if len(words) != 2 or not _model_name(words[1]):
            return Step(lines=FORMS)
        chosen = Choice(kind="api", provider=first, model=words[1], url=None, key_env=KEY_VARIABLES[first])
    else:
        why = _api.good_url(first)
        if why is not None:
            return Step(lines=(USER_IN_URL if why == "user" else BAD_URL,))
        if len(words) == 1:
            return Step(lines=("form      /model api URL MODEL [--key-env NAME]", f"          for one: {_example('url')}"))
        if not _model_name(words[1]):
            return Step(lines=FORMS)
        key_env: str | None = None
        if len(words) == 4 and words[2] == "--key-env":
            key_env = words[3]
            if not VARIABLE.match(key_env):
                return Step(lines=("--key-env takes the name of a variable, never a key.",))
            if key_env in KEY_VARIABLES.values():
                owner = next(_api.NAMES[name] for name, variable in KEY_VARIABLES.items() if variable == key_env)
                return Step(lines=(f"{key_env} goes only to {owner}. name another variable for this address.",))
        elif len(words) != 2:
            return Step(lines=FORMS)
        chosen = Choice(kind="api", provider="url", model=words[1], url=first, key_env=key_env)
    provider = str(chosen.provider)
    if not _api.package_installed(provider):
        package = _api.PACKAGES[provider]
        return Step(lines=(f'the {package} package is not installed. install it: pip install "poisson-labs[{package}]"',))
    if chosen.key_env and not environ.get(chosen.key_env):
        return Step(lines=(f"{chosen.key_env} is not set in this shell. set it and try again; the chat's model reads its key from your shell only.",))
    before = read_choice(state_dir)
    write_choice(state_dir, chosen)
    # Said at each switch into an API mode, and when the questions start going to
    # another provider. Not when the same provider is chosen again.
    same = before is not None and before.kind == "api" and _api.provider_name(before) == _api.provider_name(chosen)
    notice = () if same else (
        f"your questions, and the names and counts in each answer, go to {_api.provider_name(chosen)}. "
        "captured conversation text and keys never do.",
    )
    return Step(lines=(*notice, *_show(_Seen(environ, state_dir))))


def _model_name(word: str) -> bool:
    return bool(word) and not word.startswith("-") and not any(mark.isspace() for mark in word)


# --- what a question costs ------------------------------------------------------------------------


#: How long OpenAI keeps the prompt cache of the lab's own calls: its default, since they ask for
#: no other. Their uncached prompt tokens are billed at this retention's cache-write rate.
OPENAI_RETENTION = "30m"


def prices() -> list[dict[str, Any]]:
    """The shipped price table's rows."""
    import tomllib
    from importlib import resources

    data = resources.files(__package__).joinpath("prices.toml").read_bytes()
    return list(tomllib.loads(data.decode("utf-8"), parse_float=Decimal).get("price", []))


def _money(cost: Decimal) -> str:
    """Prove's money form, as the words layer writes it: `$1.63`; two significant digits below
    $0.10."""
    if cost >= Decimal("0.0995") or cost == 0:
        return f"${cost.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,.2f}"
    places = -cost.adjusted() + 1
    rounded = cost.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    if rounded >= Decimal("0.1"):
        return f"${rounded.quantize(Decimal('0.01')):.2f}"
    return f"${rounded:.{places}f}"


def cost_line(usage: Usage, choice: Choice, prices: Iterable[Mapping[str, Any]] | None = None) -> str | None:
    """The line under an answer an API model worded: the tokens of the turn's calls times the
    table's prices, with the table's date. Tokens read from the provider's cache or written to
    it are priced at the row's own rate for each; a row without such a rate prices them as
    input. OpenAI's reply does not count the tokens it wrote to its cache apart from its prompt
    tokens, so on an OpenAI row every prompt token not read from the cache is priced at the
    row's 30-minute cache-write rate, as the gateway bills a job's call (the lab's own calls ask
    for no longer retention). A model named through a URL is priced from the row of its name, as
    one named through its provider is. A model with no row gets its tokens and no dollar figure.
    Ollama and no model get no line."""
    if choice.kind != "api":
        return None
    rows = list(globals()["prices"]() if prices is None else prices)
    row = price_row(choice, rows)
    # The standard rates: `usage` is a turn's calls added up, not one prompt, and no prompt the
    # lab's model is sent is long enough for a row's long-prompt rates.
    held = None if row is None else _rates(row, 0)
    if row is None or held is None:
        return f"{usage.input_tokens:,} in, {usage.output_tokens:,} out tokens · price not known for this model"
    kinds = {"cache_read": usage.cache_read_tokens, "cache_write_5m": usage.cache_write_5m_tokens,
             "cache_write_1h": usage.cache_write_1h_tokens, "output": usage.output_tokens}
    kinds["input"] = max(usage.input_tokens - usage.cache_read_tokens - usage.cache_write_5m_tokens - usage.cache_write_1h_tokens, 0)
    if row.get("provider") == "openai":
        kinds[f"cache_write_{OPENAI_RETENTION}"] = kinds.pop("input")
    cost = sum((Decimal(count) * held[kind] for kind, count in kinds.items()), Decimal(0)) / Decimal(1_000_000)
    as_of = row["as_of"]
    date = as_of.isoformat() if hasattr(as_of, "isoformat") else str(as_of)
    return f"{_money(cost)} for this question · {_api.NAMES[row['provider']]}'s prices of {date}"


def price_row(choice: Choice, rows: Iterable[Mapping[str, Any]] | None = None) -> Mapping[str, Any] | None:
    """The table's row for the chosen model, or `None`. A model named through its provider has
    that provider's row. One named through a URL has the row of its name: whoever serves it, the
    row is the published price of that model, and it is the only price the lab knows for it."""
    rows = list(globals()["prices"]() if rows is None else rows)
    named = [one for one in rows if one.get("model") == choice.model and one.get("provider") in _api.NAMES]
    if choice.provider in _api.NAMES:
        return next((one for one in named if one.get("provider") == choice.provider), None)
    return named[0] if named else None


def _rates(row: Mapping[str, Any], prompt_tokens: int) -> dict[str, Decimal] | None:
    """The row's rate for each kind of token, the same rates the gateway bills a job at."""
    import importlib

    return importlib.import_module("poisson_labs.tape._prices").rates(row, prompt_tokens)


def about_word_cost(choice: Choice, request: WordRequest) -> Decimal | None:
    """Roughly what one WORD call of this model costs, before it is made: every byte of its
    prompt counted as an input token and its whole output limit as output tokens, at the
    table's rates. On an OpenAI row the prompt is held at its 30-minute cache-write rate too,
    as the cost line bills it. `None` when the table has no row for the model."""
    import importlib

    row = price_row(choice)
    if row is None:
        return None
    user = _text.word_user_text(request)
    system = _text.word_system_text(_text.glossary())
    size = len(system.encode("utf-8")) + (len(user.encode("utf-8")) if user is not None else _text.WORD_CHARACTERS)
    retention = OPENAI_RETENTION if row.get("provider") == "openai" else None
    return importlib.import_module("poisson_labs.tape._prices").worst_case(size, _api.MAX_TOKENS, row, retention)
