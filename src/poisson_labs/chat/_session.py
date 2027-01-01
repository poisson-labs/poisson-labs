"""One session of the chat: the turns, the commands, and the two model calls.

The chat is a client. It decides no verdict, number or bound and words no result itself: every
sentence about a result is the downstream layer's or the words layer's, and a model's sentence
is printed only when the words layer's guard passes it, whole, after the fixed lines.

- A line that starts with `/` is a command, parsed whole. Nothing is matched by prefix.
- A slash command never calls a model. Free text makes at most one ROUTE call and at most one
  WORD call, in that order.
- A model's choice runs through the same parser as a typed line, and only when it is one of
  the commands a model may name.
- The words layer and the model access are reached by their public names only, and looked up
  when the session starts. The downstream layer is imported when `/downstream` is first asked.
"""

from __future__ import annotations

import dataclasses
import importlib
import os
import sys
import threading
import traceback
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from poisson_labs import __version__

from . import _text as text
from ._files import Files, state_dir
from ._results import (Results, Wrong, max_mde_of, parse_change, parse_experiment, parse_fix, parse_fixcheck, parse_plan, parse_where, without_made_up_numbers,
                       without_made_up_ratio)
from ._review import Review
from ._run import Runs
from ._screen import BLANK, Item, Leave, as_given, rows, under, word
from ._text import clean

#: ROUTE is given no question longer than this.
QUESTION_CAP = 2000
#: How many of a decision's sources the first run's review shows before it counts the rest.
REVIEW_ROWS = 4
#: How long past a call's own limit the chat still waits for it to come back.
GRACE = 5.0
_EDGES = "?.,;:!\"'()[]{}<>`"


def _lines(said: str) -> list[Item]:
    """A text of one line or more, as the chat prints it."""
    return [Item(text=line) if line else BLANK for line in said.split("\n")]


class Refused(ValueError):
    """`/downstream` was typed, or chosen, in a form it does not have."""


def _shown(folder: str) -> str:
    """A folder with the home folder as a tilde."""
    home = os.path.expanduser("~").rstrip(os.sep)
    if folder == home:
        return "~"
    if os.path.isabs(home) and folder.startswith(home + os.sep):
        return "~" + folder[len(home) :]
    return folder


def _tools() -> str | None:
    """The tools line: each tool the install brings that is installed here, with its own
    installed version. The tools are the ones `poisson doctor` reads, in its order, from the one
    list of them. With none installed there is no line."""
    from importlib import metadata

    from poisson_labs import _tools as brought

    found = []
    for distribution in brought.TOOLS:
        try:
            found.append(f"{distribution.removeprefix('poisson-')} {clean(metadata.version(distribution))}")
        except metadata.PackageNotFoundError:
            continue
    return " · ".join(found) or None


def _system(folder: str) -> tuple[bool, str | None]:
    """Whether a question asked in this folder has a `poisson.toml` to answer from (here, or
    the nearest one above up to the top of the checkout, as the downstream layer looks), and
    the system it names."""
    import tomllib

    from poisson_labs import cli

    setup = cli._find_setup(folder)
    if setup is None:
        return False, None
    try:
        with open(setup, "rb") as handle:
            table = tomllib.loads(handle.read().decode("utf-8")).get("system")
    except (OSError, ValueError, RecursionError):
        return True, None
    if not isinstance(table, dict):
        return True, None
    for key in ("name", "id"):
        name = table.get(key)
        if isinstance(name, str) and name.strip() and name.isprintable():
            return True, name
    return True, None


def parse_downstream(args: Sequence[str], folder: str) -> tuple[dict[str, Any], str, tuple[str, ...]]:
    """Which question a form of `/downstream` asks. Gives the downstream question as its fields,
    what the label line reads, and the paths to print as a row when there are more than one.
    Nothing is guessed: a form outside the table raises `Refused`."""
    blank: dict[str, Any] = {"ask": "", "node": None, "change_kind": None, "files": (), "since": None, "base": None, "head": None, "repo": None}

    def absolute(path: str) -> str:
        return os.path.normpath(os.path.join(folder, path))

    args = list(args)
    if not args:
        return {**blank, "ask": "working_tree"}, text.LABEL_WORKING_TREE, ()
    head, rest = args[0], args[1:]
    if head == "--file":
        if not rest or any(one.startswith("--") for one in rest):
            raise Refused
        asked = {**blank, "ask": "files", "files": tuple(absolute(one) for one in rest)}
        if len(rest) == 1:
            return asked, text.label_file(rest[0]), ()
        return asked, text.label_files(len(rest)), tuple(rest)
    if head == "--part":
        if len(rest) == 1 and not rest[0].startswith("--"):
            return {**blank, "ask": "node", "node": rest[0]}, text.label_part(rest[0]), ()
        if len(rest) == 3 and rest[1] == "--kind" and not rest[0].startswith("--") and not rest[2].startswith("--"):
            return {**blank, "ask": "node", "node": rest[0], "change_kind": rest[2]}, text.label_part(rest[0]), ()
        raise Refused
    if head == "--pr":
        if not rest:
            return {**blank, "ask": "pull_request"}, text.LABEL_PULL_REQUEST, ()
        if len(rest) == 1 and not rest[0].startswith("-"):
            return {**blank, "ask": "pull_request", "base": rest[0]}, text.label_against(rest[0]), ()
        raise Refused
    if head.startswith("-") or rest:
        raise Refused
    # one word: an existing file in the project folder is the file; anything else is a part
    there = absolute(head)
    inside = there == folder or there.startswith(folder.rstrip(os.sep) + os.sep)
    if inside and os.path.lexists(there):
        return {**blank, "ask": "files", "files": (there,)}, text.label_file(head), ()
    return {**blank, "ask": "node", "node": head}, text.label_part(head), ()


class Session:
    def __init__(self, folder: str, out: Any, environ: Mapping[str, str]) -> None:
        self.folder = folder
        self.out = out
        self.environ = environ
        self.state = state_dir(environ)
        self.files = Files(self.state, folder, environ)
        self.words: Any = importlib.import_module("poisson_labs.words")
        self.f8: Any = importlib.import_module("poisson_labs.model")
        self.model: Any = None
        #: The last answer's `next`, and the last answer as ROUTE is given it.
        self.next: str | None = None
        self._unasked = False  # script mode: no line has yet asked for the list of result commands
        self.last: Any = None
        self._question = ""
        self._printed: list[str] = []
        self._emitted = False
        #: Lines held back while an answer printed between turns is put together.
        self._held: list[Item] | None = None
        self._usage: list[Any] = []
        #: The system this folder's `poisson.toml` names, and the three commands that read its
        #: results from the local server.
        self.system: str | None = _system(folder)[1]
        #: Whether the first run's repo choice is on the screen and not yet answered.
        self._repo_choice = False
        #: Whether the first run's one conversation has been offered and not yet started.
        self._first_owed = False
        #: The smoke the last plan named, held back until its scenarios are measured: what
        #: `/plan smoke` runs until one is started.
        self._unmeasured: dict[str, Any] | None = None
        #: The kind of the plan that waits for that smoke; and whether the answer being printed is
        #: that of a smoke a baseline waited for, so that the baseline is its next step.
        self._waited: str | None = None
        self._baseline_first = False
        #: The line of the last baseline that was held back: at the size Prove asked for, else as it
        #: was typed. It is offered where `/plan baseline` would be, until a baseline is ready.
        self._baseline: str | None = None
        #: The keys the first run's keys step found missing, asked for after its lines.
        self._missing: list[str] = []
        self.results = Results(self)
        text.list_results(False)
        text.list_cloud(False)
        #: The run the chat follows: its line above the prompt, and Ctrl-C's question.
        self.runs = Runs(self)
        out.above = self.runs.rows
        out.on_interrupt = self.runs.interrupt

    # --- the model access's seams -----------------------------------------------------------------

    def _f8(self, name: str, *args: Any) -> Any:
        return getattr(self.f8, name)(*args, environ=self.environ, state_dir=self.state)

    def _choose(self) -> Any:
        self.model = self._f8("choose")
        return self.model

    # --- printing -----------------------------------------------------------------------------------

    def emit(self, items: Sequence[Item]) -> list[str]:
        """Print lines, and keep them, plain, for the turn's transcript."""
        if not items:
            return []
        self._emitted = True
        self._printed += [item.plain for item in items]
        if self._held is not None:
            self._held += items
            return []
        return list(self.out.emit(items))

    def _lab(self, about: str, **fields: Any) -> str:
        return str(self.words.lab_line(about, **fields))

    # --- opening ------------------------------------------------------------------------------------

    def open(self) -> None:
        """The banner, the first run's lines and setup steps, and the home prompt's two lines."""
        first = not self.out.script and not self.files.opened_before()
        found, system = _system(self.folder)
        # asked before the banner is drawn, so that nothing waits between the fish and its next line
        step = self._f8("first_run_step") if first and not found else None
        self.out.banner(first=first, version=__version__, tools=_tools())
        if first and not found:
            # A folder that holds a poisson.toml skips all of this for the home prompt.
            self.out.emit([as_given(self._lab("first_run"))])
            self._first_server()
            self.out.emit([BLANK])
            if step is not None:
                self.out.emit([Item(text=text.setup_header("the model")), *(as_given(line) for line in step.lines)])
                self._step(step)
                self.out.emit([BLANK])
            self.out.emit([Item(text=text.setup_header("keys")), *self._keys()])
            self._ask_keys()
            self.out.emit([BLANK])
            # The last step: the demo repo, or the folder the chat was started in.
            self._ask_repo(text.setup_header("the repo"))
        else:
            self._server_of_this_version()
        if first:
            self.files.write_first_run(__version__)
        folder = self._lab("folder", folder=_shown(self.folder), system=system) if system else self._lab("folder", folder=_shown(self.folder))
        self.out.emit([as_given(folder), as_given(self._f8("home_line")), BLANK])
        if not first and not found and not self.out.script:
            # A later opening in a folder with no setup file asks the repo question again: it is
            # the one way to the demo repo, and a first run that skipped it is not the last chance.
            self._ask_repo(text.setup_header("the repo", ("the repo",)))
        if found:
            self._setup_look()
        self.send_results(opening=True)
        self._choose()
        if self.out.script:
            # In script mode the first line asks, so a line that reads one thing by name asks
            # for that thing and nothing else. Input that ends with no line asks as it ends.
            self._unasked = True
        else:
            self.results.probe()
            # A job of this folder's system already going is followed from the first prompt on.
            self.runs.look()

    # --- sending results to Poisson Cloud -------------------------------------------------------------

    @staticmethod
    def _sending_is_open() -> bool:
        """Whether this version sends results from here at all. Nothing is sent from a team container."""
        from poisson_labs import cli
        from poisson_labs.server import client as lab_client

        return cli._cloud_is_open() and not lab_client.in_team_container()

    def _person_here(self) -> bool:
        from poisson_labs._terminal import at_terminal

        return not self.out.script and at_terminal()

    def _sender(self, lab: Any, emit: Callable[[Sequence[Item]], Any]) -> Any:
        """This folder's system as sending takes it, speaking through the chat; `None` where the folder
        holds no system that sends."""
        from poisson_labs.cloud import _send, _system

        system = _system.here(self.folder)
        if system is None:
            return None
        return _send.Here(system, lab, _send.Voice("chat", lambda said: emit(_lines(said)), self.out.read_line, self.out.struck))

    def send_results(self, *, opening: bool = False) -> None:
        """Send what waits, after a run the chat showed ending and where the chat opens; there the one
        question comes first. It is done for a person at a terminal, and never for a script. Nothing it
        meets stops the chat or changes what was shown of a run."""
        if not self._person_here() or not self._sending_is_open():
            return
        from poisson_labs.cloud import _ask, _send
        from poisson_labs.server import client as lab_client

        spoke: list[bool] = []

        def emit(items: Sequence[Item]) -> None:
            spoke.append(True)
            self.out.emit(items)

        try:
            lab = lab_client.find("chat")
            here = None if lab is None else self._sender(lab, emit)
            if here is None:
                return
            if not opening or _ask.ask_once(here):
                _send.send_waiting(here)
        except Leave:
            raise
        except KeyboardInterrupt:
            pass                        # Ctrl-C leaves the sending, and not the chat
        except Exception as failure:  # noqa: BLE001 - one line, and the chat goes on
            emit([self._failure(failure)])
        if spoke:
            self.out.emit([BLANK])

    def _ask_repo(self, header: str) -> None:
        """The repo step: its two choices and its question. The next line typed answers it."""
        self.out.emit([Item(text=header), *(Item(prefix="  ", text=choice) for choice in text.REPO_CHOICES),
                       Item(text=text.REPO_QUESTION, style="dim"), BLANK])
        self._repo_choice = True

    def _first_server(self) -> None:
        """The first run starts the lab's local server when it is down, and says so in one dim
        line. A server found running is not announced. One that could not be started is said,
        with what `poisson up` said of it, and the first run goes on."""
        from poisson_labs.server import client as lab_client

        said: list[str] = []
        try:
            lab = lab_client.started("chat", port=lambda port: self.out.emit([Item(text=text.SERVER_STARTED.format(port=port), style="dim")]),
                                     tell=lambda line: self.out.emit([Item(text=line, style="dim")]), failed=said.append)
        except Exception:  # noqa: BLE001 - the first run goes on without a server
            lab = None
        if lab is None:
            self.out.emit([Item(prefix="note: ", text=text.SERVER_NOT_STARTED, lead="yellow"),
                           *(under(clean(line)) for line in said if line)])

    def _server_of_this_version(self) -> None:
        """After an upgrade, a server the release before started is still the one running: it is started
        again as this version, or left while a run is going on, and one dim line says which. Nothing
        is started where none is running."""
        from poisson_labs.server import client as lab_client

        try:
            lab = lab_client.find("chat")
            if lab is not None:
                lab_client.current(lab, tell=lambda line: self.out.emit([Item(text=line, style="dim")]))
        except Exception:  # noqa: BLE001, S110 - the chat opens whatever the server is
            pass

    def _with_keys(self, lab: Any, plan: dict) -> tuple[Any, dict]:
        """A plan that waits for a key this chat's shell has and the running server, started before it
        was set, does not: the server is started again with it, one dim line says so, and the same
        plan is read again. With a run going on it is left, and the line says what to do."""
        from urllib.parse import quote

        from poisson_labs.server import client as lab_client

        held = plan.get("not_ready") if isinstance(plan.get("not_ready"), dict) else {}
        if held.get("reason") != "key_missing":
            return lab, plan
        again = lab_client.with_keys(lab, [one for one in held.get("names") or [] if isinstance(one, str)],
                                     tell=lambda line: self.out.emit([Item(text=line, style="dim")]))
        if again is None or again is lab:
            return lab, plan
        read = again.get(f"/plans/{quote(str(plan.get('name')), safe='')}")
        return again, read.body if read.ok and isinstance(read.body, dict) else plan

    def _keys(self) -> list[Item]:
        """The keys step: each key variable by name, found or missing, and what it is for. It
        prints no value. The keys found missing are asked for after it (`_ask_keys`)."""
        from . import _keys as keys

        try:
            found = keys.lines(self.folder, self.environ)
        except Exception:  # noqa: BLE001 - a look that failed names every key as not looked at
            found = []
        self._missing = keys.missing(found)
        wide = max((len(name) for name, _, _ in found), default=0)
        state = max((len(where) for _, where, _ in found), default=0)
        return [*(Item(prefix="  ", text=f"{name.ljust(wide)}  {where.ljust(state)}  {purpose}") for name, where, purpose in found),
                Item(prefix="  ", text=text.KEYS_LOOKED), Item(prefix="  ", text=text.KEYS_DEMO)]

    def _ask_keys(self) -> None:
        """Each key the keys step found missing, at a hidden question: nothing typed is drawn, and
        what is typed goes to the keychain alone, under the key's own name, and is said stored or
        skipped without its value. Enter skips a key. A command or a sentence typed there is no
        key: nothing of it is kept, and the same question is asked again. With no keychain here,
        where to set a key, and nothing asked."""
        from . import _keys as keys

        names, self._missing = self._missing, []
        secret = getattr(self.out, "secret", None)
        if not names or self.out.script or secret is None:
            return
        if not keys.keychain_here():
            self.out.emit([Item(prefix="  ", text=text.KEYS_NO_KEYCHAIN)])
            return
        self.out.emit([Item(prefix="  ", text=text.KEYS_ASK)])
        for name in names:
            typed = "/"
            while typed and not keys.may_be_a_key(typed):
                typed = (secret(text.KEY_QUESTION.format(name=name)) or "").strip()
            said = text.KEY_SKIPPED if not typed else text.KEY_STORED if keys.store(name, typed) else text.KEY_NOT_STORED
            typed = ""
            self.out.emit([Item(prefix="  ", text=said.format(name=name))])

    def _setup_look(self) -> None:
        """The setup notice: when the chat opens on a system's folder and the lab's local server
        is up, it asks for the setup's changes, which writes a citation that only moved, and says
        in one line how far poisson.toml is behind. It starts nothing to ask."""
        try:
            from poisson_labs.server import client as lab_client

            lab = lab_client.find("chat")
            name = None if lab is None else lab.system_of(self.folder)
            if lab is None or name is None:
                return
            page = lab.get(f"/systems/{name}/setup/changes", timeout=10.0)
        except Exception:  # noqa: BLE001 - the look never stops the chat
            return
        items = (page.body or {}).get("items") if page.ok and isinstance(page.body, dict) else None
        if isinstance(items, list) and items:
            count = len(items)
            self.out.emit([Item(prefix="note: ", text=f"poisson.toml is {count} change{'s' if count != 1 else ''} behind · /setup to review",
                                lead="yellow"), BLANK])

    def _step(self, step: Any) -> None:
        """A step's question. Only a `y` typed at a terminal calls its `yes`."""
        if not step.question:
            return
        if self.out.script:
            self.emit([Item(prefix="note: ", text=text.PULL_NEEDS_A_TERMINAL, lead="yellow")])
            return
        self._printed.append(clean(step.question))
        if self.out.ask(step.question) and step.yes is not None:
            self._emitted = True
            self.emit([as_given(line) for line in (step.yes() or ())])

    # --- the loop -----------------------------------------------------------------------------------

    def run(self) -> int:
        try:
            self.open()
            while True:
                self._download()
                line = self.out.prompt(self._hint, self._status, self.files.recall(), self._idle)
                try:
                    code = self.turn(line)
                except KeyboardInterrupt:
                    if self.out.drawn:
                        raise
                    self.out.interrupted()  # plain lines: Ctrl-C is a signal, wherever it lands
                    continue
                if code is not None:
                    return code
        except Leave as leave:
            if self._unasked:
                self._unasked = False
                self.results.probe()
            return leave.code
        finally:
            self.out.close()

    def _hint(self) -> str:
        if self._runs(self.next):
            return text.hint_next(str(self.next))
        return text.HINT_MODEL if self.model is not None else text.HINT_NO_MODEL

    def _status(self) -> str:
        name = clean(getattr(self.model, "name", "")) if self.model is not None else ""
        return f"{clean(_shown(self.folder))} · {name or text.NO_MODEL_NAME}"

    def _idle(self) -> bool:
        """Between keys at the prompt: a download's news, and the run's line read again. Gives
        back whether the run's line changed."""
        try:
            self._download()
        except Exception:  # noqa: BLE001, S110 - a download's news can wait for the next prompt
            pass
        if self.out.script:
            return False
        try:
            return self.runs.tick()
        except Exception:  # noqa: BLE001 - the run's line never stops the chat
            return False

    def aside(self, items: Sequence[Item], *, after: Callable[[], None] | None = None) -> None:
        """Lines printed between turns, as a run's answer is: kept out of the next turn's
        transcript. What `after` adds (the verdict under a run's `done`) is read before anything
        is shown, and the whole answer is printed at once, so a slow read never leaves its first
        line on screen alone."""
        printed, emitted, next_ = self._printed, self._emitted, self.next
        self._printed, self._emitted, self._held = [], False, []
        try:
            self.emit(items)
            if after is not None:
                after()
        finally:
            held, self._held = self._held, None
            self.out.emit([*held, BLANK])
            self._printed, self._emitted = printed, emitted
            if after is None:
                self.next = next_

    def _download(self) -> Any:
        """What a pull has for the chat: its lines are printed, each once, and the model in use
        is asked for again, since a pull that ended may have changed it."""
        news = self._f8("download")
        if news.lines:
            self.out.emit([*(as_given(line, style="dim") for line in news.lines), BLANK])
            self._choose()
        return news

    @staticmethod
    def _runs(command: str | None) -> bool:
        """Whether Enter may run a `next`: only a listed slash command."""
        return bool(command) and str(command).split()[:1] != [] and str(command).split()[0] in text.NAMES

    def turn(self, typed: str) -> int | None:
        """One line. Gives the exit code when the line leaves the chat."""
        line = typed.strip()
        self._printed, self._emitted, self._usage = [], False, []
        if line and not text.results_listed():
            self._unasked = False
            self.results.probe(line)
        if line.split()[:1] in (["/help"], ["/cloud"]) or (line and not line.startswith("/")):
            self.results.probe_cloud()
        if not line:
            if not self._runs(self.next):
                return None
            line, self.next = str(self.next), None
            self.emit([self.out.echo("›", line)])
        else:
            self.files.add_recall(typed)
        chosen, self._repo_choice = self._repo_choice and line in ("1", "2"), False
        code: int | None = None
        try:
            if chosen:
                self._repo(line)
            else:
                code = self._slash(line, None) if line.startswith("/") else self._free(line)
        except (KeyboardInterrupt, Leave):
            raise
        except Exception as failure:  # noqa: BLE001 - one line, and the chat goes on
            self._failed(failure)
        printed = list(self._printed)
        if self._emitted:
            self.out.emit([BLANK])
        self.files.add_turn(typed, printed)
        return code

    def _failed(self, failure: Exception) -> None:
        self.next = None
        self.emit([self._failure(failure)])

    def _failure(self, failure: Exception) -> Item:
        try:
            self.files.log_error("".join(traceback.format_exception(type(failure), failure, failure.__traceback__)))
        except OSError:
            pass
        said = text.failure(type(failure).__name__, clean(_shown(str(self.files.log))))
        # one line, with the log's path whole on it
        return Item(prefix="error: ", text=said, value=True, whole=True, lead="red")

    # --- the first run's repo choice ------------------------------------------------------------------

    def _repo(self, choice: str) -> None:
        """`1` lays the demo repo down inside the folder the chat runs in (registered as `demo`)
        and says where in one line; a folder of that name that is not the demo is left as it is, and
        the server's sentence says so. The chat then acts on the demo's folder: it shows the
        setup file's four decisions and the plan for one conversation. `2` says how this folder
        is set up. Nothing else is written."""
        from poisson_labs.server import client as lab_client

        self.next = None
        lab = lab_client.started("chat", port=lambda port: self.emit([Item(text=text.SERVER_STARTED.format(port=port), style="dim")]),
                                 tell=lambda line: self.emit([Item(text=line, style="dim")]))
        if lab is None:
            self.emit([Item(prefix=text.REFUSED.ljust(10) + "  ", text=text.REPO_NOT_READ if choice == "2" else text.REPO_NO_SERVER)])
            return
        if choice == "2":
            self._repo_here(lab)
            return
        made = lab.post("/systems", {"demo": True, "dir": os.path.abspath(self.folder)})
        name = made.body.get("name") if isinstance(made.body, dict) else None
        where = lab.folders().get(name) if made.status in (200, 201) and isinstance(name, str) else None
        if where is None:
            self.emit([Item(prefix=text.REFUSED.ljust(10) + "  ", text=clean(made.sentence()))])
            return
        self.emit([Item(prefix="demo".ljust(10) + "  ", text=clean(text.REPO_DEMO_AT.format(folder=where)), value=True, whole=True)])
        # From here the chat acts on the demo: its folder, and the system its setup file names.
        self.folder, self.system = str(where), str(name)
        self.results.probe()
        self.emit([BLANK, *self._review()])
        notes, done = self.files.learn()
        if notes and "conversation" in self.words.LEARN and "conversation" not in done:
            self.emit([BLANK, word("learn", self.words.LEARN["conversation"], style="dim", lead="dim")])
            self.files.write_learn(notes, [*done, "conversation"])
        self.emit([BLANK, Item(text=text.FIRST_PLAN), BLANK])
        self._first_owed = True
        self._plan(["smoke"])

    def _repo_here(self, lab: Any) -> None:
        """`2`: this folder's repo is registered, read, and a setup file proposed block by
        block; once all four are accepted and the file is written, the plan for one conversation
        follows, as after `1`. Nothing of the repo is run and no model is called."""
        made = lab.post("/systems", {"dir": os.path.abspath(self.folder)})
        name = made.body.get("name") if made.ok and isinstance(made.body, dict) else None
        if not isinstance(name, str):
            self.emit([Item(prefix=text.REFUSED.ljust(10) + "  ", text=clean(made.sentence()))])
            return
        if not Review(self).propose(lab, name):
            return
        self.system = name
        self.results.probe()
        notes, done = self.files.learn()
        if notes and "conversation" in self.words.LEARN and "conversation" not in done:
            self.emit([BLANK, word("learn", self.words.LEARN["conversation"], style="dim", lead="dim")])
            self.files.write_learn(notes, [*done, "conversation"])
        self.emit([BLANK, Item(text=text.FIRST_PLAN_HERE), BLANK])
        self._first_owed = True
        self._plan(["smoke"])

    def _review(self) -> list[Item]:
        """The four decisions of a setup file that ships accepted, each with where in the repo
        it is read from, as `file:line`. Nothing is asked: the file is already accepted."""
        from poisson_labs import setup as reader
        from poisson_labs import setup_cli

        items = [word("review", text.REVIEW_ACCEPTED)]
        try:
            blocks = {block.get("block"): block for block in reader.propose(self.folder)["blocks"]}
        except Exception:  # noqa: BLE001 - a repo that could not be read shows the decisions' names alone
            blocks = {}
        for name in setup_cli.BLOCKS:
            items.append(under(setup_cli.TITLES[name]))
            found = [one for one in (blocks.get(name) or {}).get("findings") or [] if one.get("cited")]
            shown = [(str(one["cited"][0]), str(one.get("what")), one.get("value")) for one in found[:REVIEW_ROWS]]
            if name == "cap":
                shown = [row for row in [self._cap_row()] if row is not None]
            for cited, what, value in shown:
                said = value if isinstance(value, str) else value.get("id") if isinstance(value, dict) else value
                items.append(under(f"  {cited}  {what}  {said}"))
            if len(found) > len(shown) and name != "cap":
                items.append(under("  " + text.REVIEW_MORE.format(n=len(found) - len(shown))))
        return items

    def _cap_row(self) -> tuple[str, str, Any] | None:
        """The cap, as the setup file states it, with the file's own line."""
        import re

        try:
            with open(os.path.join(self.folder, "poisson.toml"), encoding="utf-8") as held:
                lines = held.read().splitlines()
        except (OSError, ValueError):
            return None
        table = None
        for at, line in enumerate(lines, start=1):
            head = re.fullmatch(r"\s*\[+\s*([^\]]+?)\s*\]+\s*(#.*)?", line)
            if head is not None:
                table = head.group(1)
                continue
            stated = re.fullmatch(r"\s*usd\s*=\s*([0-9][0-9_.]*)\s*(#.*)?", line)
            if table == "cap" and stated is not None:
                return f"poisson.toml:{at}", "cap", self.words.fmt("money", float(stated.group(1).replace("_", "")))
        return None

    def _demo_of(self, lab: Any) -> Any:
        """What the server's record of this folder's system says of the demo, or `None` when the
        system is no demo."""
        from urllib.parse import quote

        try:
            held = lab.get(f"/systems/{quote(str(self.system), safe='')}", timeout=30.0)
        except OSError:
            return None
        demo = held.body.get("demo") if held.ok and isinstance(held.body, dict) else None
        return demo if isinstance(demo, dict) else None

    def ended(self, lab: Any, before: Any, kind: Any = None, found: Any = None) -> None:
        """A followed job that ended done: the verdict's answer, or the fix check's or the
        experiment's where the job was one (`found` is the name of what it made), or for a recording
        made for a pinned test the step that makes the test, what there is to say of a full run where that answer is an older change's, and on a demo system, after the
        baseline, the one line that says the demo made its edit, with the edit's label and file
        from the demo's record. When the edit was not made, the patch's path and the one command
        that applies it are printed in its place."""
        if kind == "pin" and isinstance(found, str):
            step = clean(f"/pin {found}")
            self.emit(rows("next", [step]))
            self.next = step
            return
        if kind == "experiment" and isinstance(found, str):
            self.results.run("/verdict", [found], None)
        else:
            self.results.run("/fixcheck" if kind == "fix" else "/verdict", [], None)
        if kind == "baseline" and self.results.last_verdict is not None:
            self.results.of_the_run()
        if not isinstance(before, dict):
            return
        after = self._demo_of(lab) or {}
        edited, apply = after.get("edited"), after.get("apply")
        if isinstance(edited, dict) and not isinstance(before.get("edited"), dict):
            self.emit([BLANK, Item(text=clean(text.DEMO_MADE_EDIT.format(label=edited.get("label"), file=edited.get("file"))))])
        elif isinstance(apply, dict) and not isinstance(before.get("apply"), dict):
            self.emit([BLANK, Item(text=text.DEMO_NOT_MADE),
                       Item(prefix="  ", text=clean(str(apply.get("command"))), value=True, whole=True)])

    def _measured(self, lab: Any, before: Any) -> None:
        """A smoke that a baseline waited for ended done: answered as every run is, and the next
        step is that baseline, also where an older baseline would have a comparison come next."""
        self._baseline_first = True
        try:
            self.ended(lab, before, "smoke")
        finally:
            self._baseline_first = False

    # --- commands -----------------------------------------------------------------------------------

    def _slash(self, line: str, question: str | None) -> int | None:
        parts = line.split()
        name, args = parts[0], parts[1:]
        if name not in text.NAMES:
            self.next = None
            down = name in text.SERVED and self.system is not None and self.results.server_is_down()
            self.emit([Item(text=text.NOT_RUNNING.format(word=name) if down else text.no_command(name))])
            return None
        return self._command(name, args, question)

    def _command(self, name: str, args: list[str], question: str | None) -> int | None:
        """A listed command, typed or chosen. `question` is the free text a model chose it for,
        and `None` for a typed one: only then may a model word the answer."""
        if name == "/downstream":
            self._downstream(args, question)
            return None
        if name in ("/verdict", "/where", "/stats", "/fixcheck"):
            self.results.run(name, args, question)
            return None
        if name == "/plan":
            self._plan(args, question)
            return None
        if name == "/cloud":
            self._cloud(args, question)
            return None
        if name in ("/pin", "/pins") or (name == "/production" and name in text.NAMES):
            self._pinned(name, args, question)
            return None
        if name == "/setup":
            Review(self).run(args)
            return None
        if name == "/keys":
            from . import _keys as keys

            self.next = None
            keys.command(self, args)
            return None
        self.next = None
        if name == "/model":
            step = self._f8("command", args)
            self.emit([as_given(line) for line in step.lines])
            self._step(step)
            self._choose()
        elif name == "/learn":
            self._learn(args)
        elif args:
            self.emit([Item(text=text.takes_nothing(name))])
        elif name == "/exit":
            return 0
        elif name == "/doctor":
            self._doctor()
        else:
            self._help()
        self.last = self.f8.LastAnswer(kind="lab", label=name, names=())
        return None

    def _pinned(self, name: str, args: list[str], question: str | None) -> None:
        """`/pin`, `/pins` and `/production`. A model's choice never reads traces and never
        keeps customer text: those are typed."""
        from poisson_labs import pin_cli
        from poisson_labs.server import client as lab_client

        self.next = None
        if question is not None and name == "/production" and (args[:1] == ["read"] or "--keep-customer-text" in args):
            self.emit([Item(text="A read of production traces, and keeping a customer's words, are typed by a person.")])
            return
        lab = lab_client.find("chat") if self.system else None
        if lab is None:
            self.emit([Item(prefix=text.REFUSED.ljust(10) + "  ", text=pin_cli.NOT_REACHED)])
            return
        system = str(self.system)
        try:
            if name == "/pin":
                lines = pin_cli.chat_pin(lab, system, args)
            elif name == "/pins":
                lines = pin_cli.chat_pins(lab, system, args)
            else:
                _, lines = pin_cli.production(lab, system, "chat", args)
        except pin_cli.WrongLine:
            forms = {"/pin": text.PIN_FORMS, "/pins": text.PINS_FORMS}.get(name, text.PRODUCTION_FORMS)
            self.emit([Item(text=text.takes(forms))])
            return
        self.emit([Item(prefix=clean(prefix), text=clean(said), value=bool(prefix), whole=bool(prefix)) for prefix, said in lines])

    def next_line(self, step: str | None) -> str | None:
        """An answer's next step as this chat offers it: a baseline that was held back is offered
        again as it would start, never as the line that was refused. After a conversation a
        baseline waited for, that baseline is the step, whatever the answer names."""
        if self._baseline_first:
            step = "/plan baseline"
        return self._baseline if step == "/plan baseline" and self._baseline is not None else step

    def _held_back(self, lab: Any) -> tuple[dict[str, Any], str] | None:
        """The smoke that the system's newest plan waits for, and that plan's kind, where that plan
        was made in an earlier chat, on the page or by a command: `poisson approve` of a plan held
        back for scenarios not measured ends on `poisson, then /plan smoke`. A plan that waits for
        something else names none; a smoke that was never started is passed over. Where the newest
        is a smoke that was started, or the setup has a scenario that plan did not know, no plan
        may have asked for what is left: the server is asked what a baseline would wait for."""
        from urllib.parse import quote

        try:
            kept = lab.get(f"/systems/{quote(str(self.system), safe='')}/plans?limit=20")
        except OSError:
            return None                 # the plan's own call says what is wrong with the server
        plans = kept.body.get("items") if kept.ok and isinstance(kept.body, dict) else None
        for one in plans if isinstance(plans, list) else ():
            if not isinstance(one, dict) or (one.get("kind") == "smoke" and one.get("job") is None):
                continue
            waits = one.get("not_ready") if one.get("job") is None and one.get("replaced_by") is None else None
            step = waits.get("next") if isinstance(waits, dict) and waits.get("reason") == "not_measured" else None
            if isinstance(step, dict):
                return step, str(one.get("kind"))
            if one.get("job") is not None and (one.get("kind") == "smoke" or self._scenario_added(lab, one)):
                return self._left_to_measure(lab)
            return None
        return None

    def _scenario_added(self, lab: Any, plan: dict[str, Any]) -> bool:
        """Whether the setup has a scenario that was not there when this plan was made."""
        from urllib.parse import quote

        try:
            held = lab.get(f"/systems/{quote(str(self.system), safe='')}/setup")
        except OSError:
            return False
        parsed = held.body.get("parsed") if held.ok and isinstance(held.body, dict) else None
        listed = parsed.get("scenarios") if isinstance(parsed, dict) else None
        now = set((listed.get("ids") if isinstance(listed, dict) else None) or ())
        left = [one.get("scenario") for one in plan.get("leaves_out") or () if isinstance(one, dict)]
        return bool(now - {*(plan.get("covers") or ()), *left})

    def _left_to_measure(self, lab: Any) -> tuple[dict[str, Any], str] | None:
        """The smoke of the scenarios no conversation has measured, as a baseline would ask for it:
        the server answers what that plan would say, and keeps none. `None` while nothing at all is
        measured: the first conversation is then still the one to hold."""
        from urllib.parse import quote

        try:
            asked = lab.post(f"/systems/{quote(str(self.system), safe='')}/plans", {"kind": "baseline", "preview": True})
        except OSError:
            return None
        plan = asked.body if asked.ok and isinstance(asked.body, dict) else {}
        waits = plan.get("not_ready")
        step = waits.get("next") if isinstance(waits, dict) and waits.get("reason") == "not_measured" else None
        if not isinstance(step, dict) or len(step.get("scenarios") or ()) >= len(plan.get("covers") or ()):
            return None
        return step, "baseline"

    def _plan(self, args: list[str], question: str | None = None, *, first: bool = False) -> None:
        """`/plan smoke`, `/plan baseline`, `/plan compare` (every scenario the baseline ran; with
        `--reached`, those of them the change reaches or whose reach is not known; with `--all`, every one) makes one plan and shows it, every figure the plan's own. Only `y` typed at a terminal at that
        plan's question starts it; in script mode nothing does.
        `first` is the first run's plan for one conversation: its lines say that recorded replies
        are replayed when they are, and after the run the chat says what the conversation's own
        rows show, with no verdict, and opens the dashboard once."""
        from urllib.parse import quote

        from poisson_labs import setup_cli
        from poisson_labs.server import client as lab_client
        from poisson_labs.words import _experiment as experiment_words
        from poisson_labs.words._plan import RECORDED, SCRIPT_MODE

        self.next = None
        kind, rest = (args[0] if args else None), args[1:]
        # The first run's one conversation is owed until it is started: a `/plan smoke` typed
        # in the same chat after its plan was not ready, or was answered no, is that conversation.
        # After a plan held back for scenarios not measured, it is the smoke that plan named.
        measures, waited = (self._unmeasured, self._waited) if kind == "smoke" and not rest and not first else (None, None)
        first = first or (measures is None and self._first_owed and kind == "smoke" and not rest)
        fix = None
        if kind == "pin":
            self._plan_pin(rest)
            return
        experiment = None
        if kind == "experiment":
            # An experiment's plan. `--detect` left out asks for the plan with no size: the server
            # refuses it, and the line that says what to give is shown. No size is put in its place.
            try:
                experiment = parse_experiment(rest)
            except Wrong:
                self.emit([Item(text=text.takes(text.PLAN_FORMS))])
                return
        elif kind == "fix":
            # A fix check's plan. `--detect` left out makes the plan all the same, and the
            # plan says it is not ready: no size is put in the person's place.
            try:
                fix = parse_fix(rest)
            except Wrong:
                self.emit([Item(text=text.takes(text.PLAN_FORMS))])
                return
        else:
            try:
                plain = parse_plan(args)
            except Wrong:
                self.emit([Item(text=text.takes(text.PLAN_FORMS))])
                return
        lab = lab_client.find("chat") if self.system else None
        if lab is None:
            self.emit([Item(prefix=text.REFUSED.ljust(10) + "  ", text="The lab's local server could not be reached, so no plan was made.")])
            return
        if experiment is not None:
            body: dict[str, Any] = {"kind": "experiment", "arms": {side: dict(arm) for side, arm in (("a", experiment.a), ("b", experiment.b))
                                                                   if arm is not None}}
            if experiment.detect is not None:
                body["max_mde"] = max_mde_of(experiment.detect)
            if experiment.scenarios:
                body["scenarios"] = list(experiment.scenarios)
            if experiment.part is not None:
                body["from_node"] = experiment.part
            if experiment.cap is not None:
                body["cap_usd"] = experiment.cap
            if question is not None:
                # What the person typed, kept as it was typed: data, and nothing is read out of it.
                body["question"] = question[:500]
        elif fix is not None:
            body = {"kind": "fix"}
            if fix.failing_from is not None:
                body["failing_from"] = fix.failing_from
            if fix.scenarios:
                body["scenarios"] = list(fix.scenarios)
            if fix.detect is not None:
                body["max_mde"] = max_mde_of(fix.detect)
            if fix.base is not None:
                body["base"] = fix.base
            if fix.cap is not None:
                body["cap_usd"] = fix.cap
            if fix.old_size is not None:
                body["old_replicates"] = int(fix.old_size)
        else:
            if measures is None and kind == "smoke" and not rest and not first:
                measures, waited = self._held_back(lab) or (None, None)
            body = plain if measures is None else measures
        made = lab.post(f"/systems/{quote(str(self.system), safe='')}/plans", body)
        if experiment is not None and experiment.detect is None and made.status == 400:
            self.emit([Item(prefix="not ready".ljust(10) + "  ", text=experiment_words.REASONS["no_detectable_change"])])
            return
        if made.status != 201 or not isinstance(made.body, dict):
            items = [Item(prefix=text.REFUSAL_WORDS.get(str((made.body or {}).get("error")), text.REFUSED).ljust(10) + "  ",
                          text=clean(made.sentence()))] if isinstance(made.body, dict) or made.body is None else []
            self.emit(items or [Item(text=clean(made.sentence()))])
            return
        lab, plan = self._with_keys(lab, made.body)
        ready = plan.get("ready") is True
        waits = plan.get("not_ready") if isinstance(plan.get("not_ready"), dict) else {}
        if kind == "baseline":
            step = waits.get("next")
            sized = isinstance(step, str) and step.startswith("/plan baseline ")
            self._baseline = None if ready else step if sized else " ".join(["/plan", *args])
        if measures is None:
            self._unmeasured = waits["next"] if waits.get("reason") == "not_measured" and isinstance(waits.get("next"), dict) else None
            self._waited = kind if self._unmeasured is not None else None
        worded = fix is not None or experiment is not None
        if worded:
            # The plan's lines, as the words layer writes them: the plan line, then its rows.
            answer = self.words.plan(plan)
            items = [Item(prefix=clean(answer.word or "").ljust(10) + "  ", text=clean(line.text), lead="bold") if at == 0 else under(line.text)
                     for at, line in enumerate(answer.lines)]
            for row in answer.rows:
                items += rows(row.label, row.values)
            for label_, value in (("next", answer.next), ("ran", answer.ran)):
                if value:
                    items += rows(label_, [value])
            self.emit(items)
        else:
            self.emit([as_given(line) for line in setup_cli.plan_lines(plan, shown_by="chat")])
            if first and (plan.get("calls") == "recorded replies" or RECORDED in (plan.get("says") or [])):
                self.emit([as_given(" " * 11 + RECORDED)])
        if not ready and not worded:
            items = [Item(prefix="not ready".ljust(10) + "  ", text=clean(str(waits.get("sentence") or "")))]
            if isinstance(waits.get("next"), str):
                items += rows("next", [waits["next"]])
                if waits.get("reason") in setup_cli.AFTER_IT:
                    items += rows("then", [f"poisson approve {plan.get('name')}"])
            elif self._unmeasured is not None:
                items += rows("next", ["/plan smoke"])
            self.emit(items)
        if self.out.script:
            self.emit([Item(prefix="note: ", text=SCRIPT_MODE, lead="yellow")])
            return
        if not ready:
            return
        began = self._start_on_y(lab, plan, with_demo=not worded)
        if began is None:
            return
        job, demo = began
        self._unmeasured = self._waited = None
        # Its line is drawn under what was printed until it ends; the run is the server's. The
        # first run's one conversation is followed as every run is, and answered with its count.
        if first:
            self._first_owed = False
        after = (lambda held: self._first_result(held, job)) if first else \
            (lambda held: self._measured(held, demo)) if waited == "baseline" else None
        self.runs.follow(job, demo=None if first else demo, after=after)

    def _start_on_y(self, lab: Any, plan: dict, *, with_demo: bool = False) -> tuple[Any, Any] | None:
        """Asks that plan's question and, on `y` alone, starts it: the started job's name and,
        when asked for, the demo's record. None when nothing was started."""
        from urllib.parse import quote

        from poisson_labs import setup_cli
        from poisson_labs.server import client as lab_client

        question = setup_cli.RUN_IT.strip()
        self._printed.append(question)
        if not self.out.ask(question):
            if getattr(self.out, "answered", "") != "o":
                self.emit([Item(text="not started.")])
                return None
            # `o` opens the plan's own page, through a one-time code that goes to the browser
            # alone, and starts nothing: the page has its own Start.
            plain, opened = lab_client.open_page(lab, f"/{quote(str(self.system), safe='')}/runs/{quote(str(plan['name']), safe='')}")
            if plain is None:
                self.emit([Item(text=text.DASHBOARD_NO_LINK)])
            else:
                self.emit([word("open", plain, value=True, whole=True), under(text.PLAN_OPENED if opened else text.PLAN_NOT_OPENED)])
            return None
        demo = self._demo_of(lab) if with_demo else None
        # The one place the chat starts a plan: the `y` read at that plan's question.
        started = lab.post(f"/plans/{quote(str(plan['name']), safe='')}/start", lab.decided_by())
        if started.status != 202 or not isinstance(started.body, dict):
            self.emit([Item(prefix=text.REFUSED.ljust(10) + "  ", text=clean(started.sentence()))])
            return None
        self.emit([Item(text=clean(f"started  {started.body.get('name')} · it runs on the lab's local server"))])
        return started.body.get("name"), demo

    def _first_result(self, lab: Any, job: Any) -> None:
        """After the first run's one conversation: how many of the run's own rows ended in the
        outcome the setup file counts as resolved, and the dashboard, opened once on the system's
        changes. The page's plain address is printed whether or not a browser took it; the
        one-time code is asked for here and goes to the browser alone."""
        import time
        from urllib.parse import quote

        from poisson_labs.server import client as lab_client

        if not isinstance(job, str):
            return
        while True:
            held = lab.get(f"/jobs/{quote(job, safe='')}", timeout=30.0)
            body = held.body if held.ok and isinstance(held.body, dict) else {}
            if body.get("status") not in ("queued", "running"):
                break
            time.sleep(0.25)
        if body.get("status") != "done":
            self.emit([Item(text=clean(f"{body.get('status')}  {job}"))])
            return
        run = body["result"].get("name") if isinstance(body.get("result"), dict) else None
        counted = self._resolved(lab, run) if isinstance(run, str) else None
        if counted is None:
            self.emit([Item(text=text.FIRST_NOT_COUNTED)])
        else:
            self.emit([Item(text=clean(text.FIRST_RESOLVED.format(system=self.system, k=self.words.fmt("count", counted[0]),
                                                                    n=self.words.fmt("count", counted[1]),
                                                                    things="conversation" if counted[1] == 1 else "conversations")))])
        plain, opened = lab_client.open_page(lab, f"/{quote(str(self.system), safe='')}/changes")
        if plain is None:
            self.emit([BLANK, Item(text=text.DASHBOARD_NO_LINK)])
            return
        self.emit([BLANK, word("open", plain, value=True, whole=True), under(text.DASHBOARD_OPENED if opened else text.DASHBOARD_NOT_OPENED)])

    def _resolved(self, lab: Any, run: str) -> tuple[int, int] | None:
        """How many of a run's conversations ended in the outcome this folder's setup file counts
        as resolved, and how many there were: a count of the run's own rows."""
        import tomllib
        from urllib.parse import quote

        try:
            with open(os.path.join(self.folder, "poisson.toml"), "rb") as held:
                success = (tomllib.loads(held.read().decode("utf-8")).get("outcomes") or {}).get("success")
        except (OSError, ValueError):
            return None
        wanted = set(success) if isinstance(success, list) else {success}
        k = n = 0
        cursor = None
        while True:
            page = lab.get(f"/runs/{quote(run, safe='')}/rows?limit=200" + (f"&cursor={quote(cursor, safe='')}" if cursor else ""), timeout=30.0)
            if not page.ok or not isinstance(page.body, dict):
                return None
            items = page.body.get("items") or []
            n += len(items)
            k += sum(1 for row in items if isinstance(row, dict) and row.get("outcome") in wanted)
            cursor = page.body.get("next_cursor")
            if not isinstance(cursor, str) or not items:
                return k, n

    def _cloud(self, args: list[str], question: str | None) -> None:
        """`/cloud` reads this repo's send setting. `/cloud send on` and `/cloud send off`,
        typed, write it with the person's `by`, which on a team container carries no name.
        A form chosen by a model never writes: a model may name the bare form only."""
        from urllib.parse import quote

        from poisson_labs.server import client as lab_client

        self.next = None
        writes = args in (["send", "on"], ["send", "off"])
        if args and (not writes or question is not None):
            self.emit([Item(text=text.takes(text.CLOUD_FORMS))])
            return
        opened = self._sending_is_open()
        if opened and writes and not self._person_here():
            from poisson_labs.cloud import _ask

            self.emit([Item(text=_ask.by_a_person(f"/cloud send {args[1]}"))])
            return
        lab = lab_client.find("chat") if self.system else None
        if lab is None:
            self.emit([Item(prefix=text.REFUSED.ljust(10) + "  ",
                            text="The lab's local server could not be reached, so the send setting was not "
                                 + ("written." if writes else "read."))])
            return
        if opened and writes:
            self._cloud_turn(lab, args[1] == "on")
            return
        path = f"/systems/{quote(str(self.system), safe='')}/send"
        held = lab.get(path, timeout=30.0)
        if not held.ok or not isinstance(held.body, dict) or not isinstance(held.body.get("send"), bool):
            self._lab_refused(held)
            return
        if writes:
            # The one place the chat writes the send setting: a typed `send on` or `send off`.
            wrote = lab.put(f"/systems/{quote(str(self.system), safe='')}/send",
                            {"send": args[1] == "on", "tool_names": held.body.get("tool_names") or "clear",
                             "key_env": held.body.get("key_env"), **lab.decided_by()}, timeout=30.0)
            if not wrote.ok or not isinstance(wrote.body, dict) or not isinstance(wrote.body.get("send"), bool):
                self._lab_refused(wrote)
                return
            first = word("ok", text.CLOUD_NOW.format(state="on" if wrote.body["send"] else "off"))
        elif self._cloud_set():
            first = word("send", text.CLOUD_IS.format(state="on" if held.body["send"] else "off"))
        else:
            first = word("send", text.CLOUD_NOT_SET)
        self.emit([first, under(text.CLOUD_WHOSE), under(self._cloud_sends(held.body["send"]) if opened else text.CLOUD_NOTHING_SENT)])
        self.last = self.f8.LastAnswer(kind="lab", label="/cloud", names=())

    def _cloud_turn(self, lab: Any, on: bool) -> None:
        """A typed `send on` or `send off`, where results can be sent: the person's own yes or no for this
        machine is written with the repo's setting."""
        from poisson_labs.cloud import _ask, _send

        here = self._sender(lab, self.emit)
        if here is None:
            self.emit([Item(text=_send.NO_SYSTEM)])
            return
        try:
            if on:
                _ask.turn_on(here)
            else:
                _ask.turn(here, False)
        except KeyboardInterrupt:
            pass                        # Ctrl-C leaves the sending, and not the chat
        self.last = self.f8.LastAnswer(kind="lab", label="/cloud", names=())

    def _cloud_sends(self, on: bool) -> str:
        """Whether this machine sends this repo's results, by the first thing that is missing."""
        from poisson_labs.cloud import _send, _system
        from poisson_labs.cloud._clean import slug

        who = _send.signed_in()
        if who is None:
            return text.CLOUD_NOT_SIGNED_IN
        if not on:
            return text.CLOUD_OFF
        system = _system.here(self.folder)
        if system is None or not _send.said_yes(system):
            return text.CLOUD_NO_YES
        return text.CLOUD_SENDS.format(team=slug(who[0]["team"]))

    def _cloud_set(self) -> bool:
        """Whether this folder's `poisson.toml` holds `[cloud] send` at all; the server reads a
        missing key as off."""
        import tomllib

        try:
            with open(os.path.join(self.folder, "poisson.toml"), "rb") as held:
                table = tomllib.load(held)
        except (OSError, ValueError):
            return True
        cloud = table.get("cloud")
        return isinstance(cloud, dict) and isinstance(cloud.get("send"), bool)

    def _lab_refused(self, reply: Any) -> None:
        """A refusal from the local server: its own sentence, and its `next`."""
        body = reply.body if isinstance(reply.body, dict) else {}
        items = [Item(prefix=text.REFUSAL_WORDS.get(str(body.get("error")), text.REFUSED).ljust(10) + "  ", text=clean(reply.sentence()))]
        if isinstance(body.get("next"), str):
            items += rows("next", [body["next"]])
        self.emit(items)

    def _plan_pin(self, rest: list[str]) -> None:
        """`/plan pin …` makes one plan and shows its lines. In
        script mode nothing starts; at a terminal only `y` typed at its question starts it."""
        from poisson_labs import pin_cli
        from poisson_labs.server import client as lab_client
        from poisson_labs.words._plan import SCRIPT_MODE

        lab = lab_client.find("chat") if self.system else None
        if lab is None:
            self.emit([Item(prefix=text.REFUSED.ljust(10) + "  ", text="The lab's local server could not be reached, so no plan was made.")])
            return
        try:
            plan, lines = pin_cli.chat_plan_pin(lab, str(self.system), rest)
        except pin_cli.WrongLine:
            self.emit([Item(text=text.takes(text.PLAN_PIN_FORMS))])
            return
        self.emit([Item(prefix=clean(prefix), text=clean(said), value=bool(prefix), whole=bool(prefix)) for prefix, said in lines])
        if plan is None:
            return
        if self.out.script:
            self.emit([Item(prefix="note: ", text=SCRIPT_MODE, lead="yellow")])
            return
        if plan.get("ready") is not True:
            return
        began = self._start_on_y(lab, plan)
        if began is not None:
            self.runs.follow(began[0])

    def _help(self) -> None:
        """The listed commands with their one lines, then the keys in one block."""
        widest = max(len(name) for name in text.NAMES) + 2
        items = [
            Item(prefix=("commands" if at == 0 else "").ljust(12) + name.ljust(widest), text=one_line, value=True)
            for at, (name, one_line) in enumerate(text.LISTED)
        ]
        items.append(BLANK)
        items += [Item(prefix=("keys" if at == 0 else "").ljust(12) + key.ljust(widest), text=does) for at, (key, does) in enumerate(text.KEYS)]
        self.emit(items)

    def _doctor(self) -> None:
        """What `poisson doctor` prints for the folder acted in, then the model access's lines."""
        from poisson_labs import cli

        document, more = cli._facts(self.folder)
        screen = cli._screen(document, more).splitlines()
        self.emit([as_given(line) if line.strip() else BLANK for line in screen] + [as_given(line) for line in self._f8("doctor_lines")])

    def _listed_items(self) -> list[str]:
        """The teaching items listed now: those whose command is listed."""
        return [item for item in self.words.LEARN if "/" + item in text.NAMES]

    def _learn(self, args: list[str]) -> None:
        notes, done = self.files.learn()
        if args in (["off"], ["on"]):
            notes = args == ["on"]
            self.files.write_learn(notes, done)
            self.emit([word("learn", text.NOTES_ON if notes else text.NOTES_OFF)])
            return
        if args:
            self.emit([Item(text=text.takes(text.LEARN_FORMS))])
            return
        items = [f"{item} · {'done' if item in done else 'not yet'} · /{item}" for item in self._listed_items()]
        lines = [word("learn", items[0])] if items else []
        lines += [under(item) for item in items[1:]]
        if not notes:
            lines.append(under(text.NOTES_OFF, style="dim"))
        self.emit(lines)

    def _downstream(self, args: Sequence[str], question: str | None) -> None:
        try:
            fields, label, paths = parse_downstream(args, self.folder)
        except Refused:
            self.next = None
            self.emit([Item(text=text.takes(text.DOWNSTREAM_FORMS))])
            return
        f7 = importlib.import_module("poisson_labs.downstream")
        result = f7.answer(project=self.folder, setup=None, question=f7.Question(**fields), now=datetime.now(UTC))
        answer = self.words.downstream(result, label=label)
        notes, done = self.files.learn()
        teaches = answer.kind == "downstream" and notes and "downstream" in self.words.LEARN and "downstream" not in done

        # the label line, the learn note, and the tool's fixed lines, with the names as data rows
        items = [Item(prefix=clean(answer.word or "").ljust(10) + "  ", text=clean(answer.label if answer.label is not None else label), value=True)]
        if paths:
            items += rows("files", paths)
        if teaches:
            items.append(word("learn", self.words.LEARN["downstream"], style="dim", lead="dim"))
        items += [under(line.text, tool=line.tool if at == 0 else None) for at, line in enumerate(answer.lines)]
        for row in answer.rows:
            items += rows(row.label, row.values)
        unplaced = self.emit(items)

        # a model's sentences, only for free text, only after the fixed lines are on the screen
        if question is not None and answer.kind == "downstream" and self.model is not None:
            self._worded(question, answer)

        tail: list[Item] = []
        for label_, value in (("open", answer.open), ("more", answer.more), ("ran", answer.ran), ("next", answer.next)):
            if value:
                tail += rows(label_, [value])
        tail += [under(tool, style="dim") for tool in unplaced]
        if teaches:
            done = [*done, "downstream"]
            self.files.write_learn(notes, done)
            listed = self._listed_items()
            tail.append(under(text.learned(len([item for item in listed if item in done]), len(listed)), style="dim"))
        self.emit(tail)
        self.next = answer.next
        names = [clean(value).split(" · ")[0][:80] for row in answer.rows for value in row.values]
        self.last = self.f8.LastAnswer(kind=str(answer.kind), label=clean(answer.label or label)[:80], names=tuple(names[:40]))

    # --- free text ----------------------------------------------------------------------------------

    def _free(self, line: str) -> int | None:
        closest = text.closest(line)
        model = self._choose()
        news = self._download() if model is None else None
        model = self.model
        if model is None:
            assert news is not None
            if news.pct is not None and news.size:
                said = self._lab("downloading", pct=news.pct, size=news.size, command=closest)
            else:
                said = self._lab("no_model", command=closest)
            self.emit([Item(text=clean(said))])
            self.next = closest
            return None
        status, result = "failed", None
        if len(line) <= QUESTION_CAP and not self.files.holds_key(line):
            commands = tuple(self.f8.Command(name=name, forms=forms, line=text.ONE_LINE[name]) for name, forms in text.MAY_NAME.items())
            request = self.f8.RouteRequest(question=line, commands=commands, last=self.last)
            status, result = self._call(lambda cancel: model.route(request, cancel=cancel), self.f8.ROUTE_SECONDS)
        if status == "cancelled":
            self.next = None
            return None
        self._question = line
        chosen = self._chosen(result) if status == "ok" else None
        if chosen is None:
            self.emit([Item(text=clean(self._lab("no_route", command=closest)))])
            self.next = closest
        else:
            name, args = chosen
            self.emit([self.out.echo("→", " ".join([name, *args]))])
            self._command(name, args, line)
        cost = self._cost()
        if cost is not None:
            self.emit([cost])
        return None

    def _chosen(self, result: Any) -> tuple[str, list[str]] | None:
        """A model's choice, when it is one the chat will run: a command a model may name, in a
        form the parser takes. Anything else is no choice."""
        name, args = getattr(result, "command", None), getattr(result, "args", ())
        if not isinstance(name, str) or name not in text.MAY_NAME or name not in text.NAMES:
            return None
        if not isinstance(args, (list, tuple)) or not all(isinstance(one, str) and one for one in args):
            return None
        args = list(args)
        if name == "/downstream":
            try:
                parse_downstream(args, self.folder)
            except Refused:
                return None
        elif name == "/plan":
            # A model may name `/plan` in its fix and experiment forms alone, and a number it gives
            # is the question's own or it is not given.
            if args[:1] not in (["fix"], ["experiment"]):
                return None
            args = [args[0], *without_made_up_numbers(args[1:], self._question)]
            try:
                parse_experiment(args[1:]) if args[0] == "experiment" else parse_fix(args[1:])
            except Wrong:
                return None
        elif name == "/fixcheck":
            try:
                parse_fixcheck(args)
            except Wrong:
                return None
        elif name in ("/verdict", "/stats", "/where"):
            try:
                if name == "/where":
                    # A hazard ratio is copied from the question, or it is not given.
                    args = without_made_up_ratio(args, self._question)
                    parse_where(args)
                else:
                    parse_change(args)
            except Wrong:
                return None
        elif args:
            return None
        return name, args

    def _call(self, ask: Callable[[threading.Event], Any], seconds: float) -> tuple[str, Any]:
        """One model call, in a thread of its own so that Esc and Ctrl-C can cancel it. Gives
        `ok` and its result, or `failed`, or `cancelled`: then nothing of the model's is kept."""
        cancel = threading.Event()
        held: dict[str, Any] = {}

        def work() -> None:
            try:
                held["result"] = ask(cancel)
            except BaseException as failure:  # noqa: BLE001 - a model's failure is never the chat's
                held["failure"] = failure

        worker = threading.Thread(target=work, daemon=True)
        sys.stdout.flush()
        worker.start()
        if self.out.wait(worker, cancel, seconds + GRACE):
            return "cancelled", None
        if worker.is_alive() or "result" not in held:
            return "failed", None
        usage = getattr(held["result"], "usage", None)
        if usage is not None:
            self._usage.append(usage)
        return "ok", held["result"]

    def _worded(self, question: str, answer: Any, *, kind: str = "downstream") -> None:
        """The WORD call, and the words layer's guard on what it gives. The sentences are printed
        whole, with the worded-by line, or not at all, with the guard's note."""
        tool = next((line.tool for line in answer.lines if line.tool), "") or ""
        request = self.f8.WordRequest(
            question=question,
            tool=tool,
            lines=tuple(clean(line.text) for line in answer.lines),
            fields={clean(row.label): [clean(value) for value in row.values] for row in answer.rows},
        )
        model = self.model
        status, result = self._call(lambda cancel: model.word(request, cancel=cancel), self.f8.WORD_SECONDS)
        sentences = getattr(result, "sentences", None) if status == "ok" else None
        items: list[Item] = []
        if sentences:
            # The question's words reach the guard as names, added by the caller
            asked = [one for token in question.split() for one in {token, token.strip(_EDGES)} if one]
            allowed = dataclasses.replace(answer.allowed, names=(*answer.allowed.names, *asked))
            # A model's worded sentence holds no number, so the chat calls the ban and not `guard`
            guarded = self.words.guard_no_numbers(tuple(sentences), dataclasses.replace(answer, allowed=allowed))
            if guarded.shown:
                items += [under(sentence) for sentence in guarded.shown]
                items.append(under(self._lab("worded_by", model=model.name, where=model.where, kind=kind), style="dim"))
            else:
                items.append(under(self._lab("guard_note", reason=guarded.reason), style="dim"))
        if status != "cancelled":
            cost = self._cost(indent=True)
            if cost is not None:
                items.append(cost)
        self.emit(items)

    def _cost(self, *, indent: bool = False) -> Item | None:
        """The model access's cost line for this turn's calls together, once, when an API model
        made them."""
        used, self._usage = self._usage, []
        if not used:
            return None
        total = total_usage(self.f8, used)
        line = self.f8.cost_line(total, self._f8("choice"), None)
        if not line:
            return None
        return under(line, style="dim") if indent else Item(text=clean(line), style="dim")


CACHE_COUNTS = ("cache_read_tokens", "cache_write_5m_tokens", "cache_write_1h_tokens")


def total_usage(f8: Any, used: Any) -> Any:
    """A turn's calls added up, the cache tokens of each kind with the rest, so the cost line
    prices every kind at its own rate."""
    cache = {name: sum(int(getattr(one, name, 0) or 0) for one in used) for name in CACHE_COUNTS}
    return f8.Usage(input_tokens=sum(int(one.input_tokens) for one in used), output_tokens=sum(int(one.output_tokens) for one in used),
                    **{name: count for name, count in cache.items() if count})
