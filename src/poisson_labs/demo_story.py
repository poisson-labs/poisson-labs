"""The keyless demo told in six steps: what `poisson demo` prints.

The fixed text here says what Poisson Labs is, what each step does and why. Every value beside
it is read as the command runs: from the installed demo's manifest, the folder laid down, the
setup reader, the server's plans, the runs' rows and Prove's comparison. No sentence here says
how a demo comes out.

`Screen` is the printed page: lines wrapped at the column, one line redrawn in place while a run
goes on, and a record of what was printed with when each step began and ended. `Story` prints
the steps. The functions between them choose and cut what is quoted, and are pure.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import textwrap
import threading
import time
import tomllib
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import quote

#: The widest the screen is laid out, and the narrowest it is wrapped to on a smaller terminal.
WIDTH = 92
NARROWEST = 60
#: The record of what one whole run printed, kept beside the demo's own record in its folder.
SCREEN_RECORD = (".poisson", "lab", "demo-screen.json")
SCREEN_SCHEMA = "poisson.lab.demo-screen/1"
#: What the lab's server says of a job that goes on, and of one that is over.
GOING_ON = ("queued", "running")
JOB_ENDS = ("done", "stopped", "failed")

# --- the fixed text -------------------------------------------------------------------------------

OPENING = (
    "Poisson Labs answers one question: did my change break my agent?",
    "You change a prompt, a model or a tool. It plays the same customer conversations through your agent before and after the "
    "change, and shows you the conversations that came out differently.",
    "",
    "This demo does that to a sample agent: an airline's customer support bot, a fork of OpenAI's open source \"Customer Service "
    "Agents Demo\". Six steps, a minute or two. The files, the edit and the conversations stay here for you to check.",
    "",
)
RECORDED = ("the model's replies. They were recorded from {model} on {date} and are played back here. So: no key, no call to any "
            "model, nothing leaves this machine, $0.")
RECORDED_UNDATED = ("the model's replies. They were recorded earlier and are played back here. So: no key, no call to any model, "
                    "nothing leaves this machine, $0.")
NOT_RECORDED = ("everything else. The agent's code runs here, the conversations are scored here, and the result is worked out "
                "from this run.")
HEADINGS = {
    1: "Put the sample agent on this machine",
    2: "Read the agent's code to find out how to run it",
    3: "Run the agent as it is",
    4: "Change the agent",
    5: "Play the same conversations again, on the edited agent",
    6: "What the edit did",
}
CLOSING = "Check it, then try your own"
ALREADY_RUN = "This demo has already run in {folder}. Here is its result again."
ALREADY_DONE = "Already done."
STOPPED_AT = "The demo stopped at step {n}. Nothing after it ran."
#: The one thing to do about a folder the demo cannot go on in.
START_OVER = "Delete the folder and run this again to start from the beginning."
#: Said above the question of the first run, when the folder holds what git sees as a change.
CANNOT_EDIT = f"The demo's one edit cannot be made here: the folder holds changes of your own. The demo stops after this run. {START_OVER}"
#: Said once, when a plan is not made within `STILL_SECONDS`.
STILL_PLANNING = "Still making the plan. On a busy machine this can take a few minutes."
STILL_SECONDS = 30.0
#: What the demo's folder is called by a command run inside it.
THIS_FOLDER = "this folder"

LAID = "Its code, as a git repo with one commit. It is yours to read, edit or delete."
LAID_BEFORE = "Already done. The sample agent is in:"
READS_THE_REPO = "This is how Poisson Labs gets into any agent. It reads the repo. It runs none of it yet."
READ_FROM_THE_CODE = "Read from the code:"
READ_NOTHING = "The read found nothing in this folder's code."
A_SETUP_FILE_SAYS = "Code cannot say two things, so a setup file says them. The demo's is already written:"
READ_BEFORE = "Already done. The demo's setup file is in the folder."
A_RULE_DECIDES = "Actions, errors and turn limits decide. No model grades."
ON_YOUR_OWN_REPO = "On your own repo `poisson init` does this step, and shows you the file before a run."
MEASURE_FIRST = "To know what a change did, first measure how the agent does today."
PLAYED = ("Each of the {n} requests is played {times} times, because a model does not answer the same way twice. Every try is in the "
          "recording, with a second model's replies as the customer.")
PLAYED_UNCOUNTED = ("Each request is played several times, because a model does not answer the same way twice. A second model "
                    "plays the customer; its replies are recorded too.")
BASELINE_BEFORE = "Already done. The baseline is recorded:"
BASELINE = "This is the baseline."
ONE_EDIT = "The demo now makes one edit for you, to one agent's instructions:"
EDITED_NOW = "The file in your folder is edited now. Nothing is committed."
MORE_LINES = "and {n} more lines"
SAME_AGAIN = ("The two versions were recorded separately, so the same request can end differently by chance. That is why each is "
              "played {times} times: the result is what changed across them.")
SAME_AGAIN_UNCOUNTED = ("The two versions were recorded separately, so the same request can end differently by chance. That is why "
                        "each is played many times: the result is what changed across them.")
ALL_RUN = "All {n} requests run."
NOT_SEEN = "{names} {was} not seen to use what the edit touches, in {conversations}. {command} leaves {it} out."
ONE_PAIR = "One of those {n} conversations, before and after, at the same opening message:"
ONE_PAIR_LATER = "One of those {n} conversations, before and after, at the customer's message {turn} of each:"
ENDED = "the whole conversation ended: {outcome}"
READ_ONE_BELOW = "Open the page below to read one of them."
SMALL_ONE = "A run this size can miss a small one."
HOW_SURE = 'The numbers: "How sure" on the page below, or /stats in `poisson` from {folder}.'
#: Where there is no page below: run with nothing installed, the server ends with the command.
HOW_SURE_NO_PAGE = "The numbers: install Poisson Labs, then /stats in `poisson` from {folder}."
CALLED_TOOL = "The agent called {value}, and poisson.toml:{line} counts that call as a failure for this request."
DECIDED_BY = "Decided by the rule at poisson.toml:{line}."
READ_BOTH = "Read both conversations in full, and the other {n} pairs:"
READ_EVERY = "Read every conversation, before and after:"
OPENING_IT = "(opening in your browser)"
OPEN_IT = "Open it in a browser"
RUN_AGAIN = ("Run it again:  {again} shows this result and runs nothing. For a fresh run, delete {folder} first: its "
             "conversations go with it and the counts come out the same.")
AGAIN_INSTALLED = "`poisson demo`"
AGAIN_NOT_INSTALLED = "the same command"
YOUR_OWN = "Your own agent, from its repo:"
INSTALL_LINE = "pip install poisson-labs"
LOOK_ROW = ("poisson look", "reads it as step 2 did. Writes nothing, runs nothing, needs no key.")
INIT_ROW = ("poisson init", 'sets it up. In a coding agent, ask it: "set this repo up"')
STILL_UP = "The dashboard is running. Stop it with `poisson down`."
UP_AGAIN = "`poisson up` prints a link to it."
FOREGROUND = "Dashboard running. Ctrl-C stops it."
#: Run with nothing installed and no browser to open, the server this command started ends with it.
SEE_IT_LATER = ("To read every conversation in the dashboard: install Poisson Labs, then run `poisson up` in {folder}.")

#: The lines a quote is cut to, and the most diff lines step 4 prints.
QUOTE_MOST = 240
DIFF_MOST = 12
#: The most of each kept text the quoted pair is read with: the most the server gives.
CONTENT_MOST = 20000


# --- the screen -----------------------------------------------------------------------------------


def columns(tty: bool) -> int:
    """The column the screen is wrapped at: 92, or the terminal's own width when it is narrower."""
    if not tty:
        return WIDTH
    return max(NARROWEST, min(WIDTH, shutil.get_terminal_size((WIDTH, 24)).columns))


class Screen:
    """What is printed, kept line by line as it stands on the screen."""

    def __init__(self, tty: bool, width: int | None = None) -> None:
        self.tty = tty
        self.width = width if width is not None else columns(tty)
        self.lines: list[str] = []
        self.steps: list[dict[str, Any]] = []
        self._drawn: str | None = None

    def say(self, text: str = "") -> None:
        self._leave()
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
        self.lines.append(text)

    def data(self, text: str, indent: int = 6) -> None:
        """A path, an address or a command: printed whole, never wrapped."""
        self.say(" " * indent + text)

    def para(self, text: str, indent: int = 2, lead: str | None = None, hang: int = 0) -> None:
        """Sentences wrapped at the column. `lead` opens the first line in place of its indent (a
        label, or a diff line's sign), and the lines after it start under the text, `hang`
        columns further in (a quote's lines start under its first word, past the quote mark)."""
        first = lead if lead is not None else " " * indent
        under = " " * (len(first) + hang)
        for line in self.wrapped(text, first, under):
            self.say(line)

    def wrapped(self, text: str, first: str, under: str) -> list[str]:
        made = textwrap.wrap(text, self.width, initial_indent=first, subsequent_indent=under, break_long_words=True,
                             break_on_hyphens=False)
        return made or [first.rstrip()]

    def heading(self, number: int | None, title: str) -> None:
        now = time.time()
        if self.steps and "ended" not in self.steps[-1]:
            self.steps[-1]["ended"] = now
        if number is not None:
            self.steps.append({"step": number, "began": now})
        lead = f"── {number} of 6 ── {title} " if number is not None else f"── {title} "
        self.say()
        self.say(lead + "─" * max(3, self.width - len(lead)))
        self.say()

    # ---- one line, redrawn while a run goes on

    def progress(self, line: str) -> None:
        """The run's line as it stands now. With no terminal nothing is drawn until the run ends."""
        if not self.tty or line == self._drawn:
            return
        self._draw(line)

    def settle(self, line: str) -> None:
        """The run's line as it stays."""
        if self._drawn is None:
            self.say(line)
            return
        self._draw(line)
        self._drawn = None
        sys.stdout.write("\n")
        sys.stdout.flush()
        self.lines.append(line)

    def _draw(self, line: str) -> None:
        # Drawn over the line before it, which is blanked to its end where this one is shorter.
        pad = " " * max(0, len(self._drawn or "") - len(line))
        sys.stdout.write(("\r" if self._drawn is not None else "") + line + pad)
        sys.stdout.flush()
        self._drawn = line

    def _leave(self) -> None:
        """A redrawn line is left as it stands when something else is printed, or the run ends."""
        if self._drawn is not None:
            sys.stdout.write("\n")
            self.lines.append(self._drawn)
            self._drawn = None

    def leave(self) -> None:
        self._leave()
        sys.stdout.flush()

    # ---- the record

    def record(self) -> dict[str, Any]:
        steps = [dict(step) for step in self.steps]
        if steps and "ended" not in steps[-1]:
            steps[-1]["ended"] = time.time()
        return {"schema": SCREEN_SCHEMA, "columns": self.width, "lines": list(self.lines), "steps": steps}

    def keep(self, folder: Path) -> None:
        """Write what a whole run printed into the demo's folder, beside its record. A run that
        printed only its result again keeps nothing: the first run's record stands."""
        if [step["step"] for step in self.steps] != sorted(HEADINGS):
            return
        file = Path(folder).joinpath(*SCREEN_RECORD)
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            scratch = file.with_name(file.name + ".tmp")
            scratch.write_text(json.dumps(self.record()), encoding="utf-8")
            os.replace(scratch, file)
        except OSError:
            pass                        # the record is for a replay elsewhere; the demo does not fail for it


def screen_record(folder: Path) -> dict[str, Any] | None:
    """What the demo's whole run printed in this folder, or `None` when it holds no record."""
    try:
        held = json.loads(Path(folder).joinpath(*SCREEN_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return held if isinstance(held, dict) and held.get("schema") == SCREEN_SCHEMA else None


# --- what the folder, the plan and the rows say ---------------------------------------------------


def setup_of(folder: Path) -> tuple[dict[str, Any], str]:
    """The folder's setup file, parsed, and its text. Empty when it cannot be read."""
    try:
        text = (Path(folder) / "poisson.toml").read_text(encoding="utf-8")
        return tomllib.loads(text), text
    except (OSError, ValueError):
        return {}, ""


def table_lines(text: str, table: str) -> list[int]:
    """The line each `[[table]]` of a setup file starts on, counted from 1."""
    return [number for number, line in enumerate(text.splitlines(), 1) if line.strip() == f"[[{table}]]"]


def success_of(setup: Mapping[str, Any]) -> str | None:
    """The outcome a setup file counts as success: the first, where it names several."""
    outcomes = setup.get("outcomes")
    held = outcomes.get("success") if isinstance(outcomes, Mapping) else None
    if isinstance(held, list):
        held = held[0] if held else None
    return held if isinstance(held, str) and held else None


def rules_of(setup: Mapping[str, Any]) -> list[dict[str, Any]]:
    held = setup.get("rule")
    return [one for one in held if isinstance(one, dict)] if isinstance(held, list) else []


def answered(reply: Any) -> dict[str, Any]:
    """The document a read was answered with. `Unread`, with the server's own sentence when it gave
    one, for anything else: a read that failed says nothing of what was asked."""
    if reply.ok and isinstance(reply.body, dict):
        return dict(reply.body)
    given = isinstance(reply.body, dict) and isinstance(reply.body.get("sentence"), str)
    raise Unread(*([reply.sentence()] if given else []))


def job_now(lab: Any, name: str) -> dict[str, Any]:
    """A job as it stands: waiting, running, or at one of its ends. `Unread` for anything else, so
    that a job is never taken to have ended because it could not be asked about."""
    job = answered(lab.get(f"/jobs/{quote(name, safe='')}", timeout=60.0))
    if job.get("status") not in (*GOING_ON, *JOB_ENDS):
        raise Unread()
    return job


def all_items(lab: Any, path: str) -> list[dict[str, Any]]:
    """Every item of one of the server's lists, in its order: each page, walked by its cursor.
    `Unread` when a page was not answered: part of a list is not the list."""
    found: list[dict[str, Any]] = []
    cursor = None
    while True:
        more = "&" if "?" in path else "?"
        page = answered(lab.get(f"{path}{more}limit=200" + (f"&cursor={quote(cursor, safe='')}" if cursor else "")))
        items = [one for one in page.get("items") or [] if isinstance(one, dict)]
        found += items
        cursor = page.get("next_cursor")
        if not isinstance(cursor, str) or not items:
            return found


def free_replay(plan: Mapping[str, Any]) -> bool:
    """Whether a plan is one the demo may start without asking: a baseline or a comparison that
    is ready, says it replays recorded replies, lists no key and is estimated at $0."""
    from poisson_labs.words import _plan as said

    try:
        free = Decimal(str(plan.get("estimate_usd"))) == 0
    except (InvalidOperation, ValueError):
        free = False
    says = plan.get("says") if isinstance(plan.get("says"), list) else []
    return (plan.get("ready") is True and plan.get("kind") in ("baseline", "compare") and said.RECORDED in says
            and not plan.get("keys") and free)


def got_worse(prove: Any) -> tuple[Any, ...]:
    """The scenarios that got worse, one move for each: those that are counted. Where Prove's word
    is worse and its document counts none, those it marks, so that the word is never left alone."""
    from poisson_labs import words

    found = words.found(prove)
    word = prove.get("verdict") if isinstance(prove, Mapping) else None
    return found.of("worse") or tuple(one for one in found.unclear if word == "worse" and one.way == "worse")


def pick_pair(prove: Any, pairs: Sequence[Mapping[str, Any]]) -> tuple[str | None, dict[str, Any] | None]:
    """The conversation the result quotes. The scenario is the first that got worse, as
    the first line names them; the pair is its first, in the rows' order, that went the way the
    scenario did on the outcome it got worse on: it ended in that outcome before and not after
    where the outcome fell, and after and not before where it rose. A side that gave no result
    shows neither. No scenario worse gives none; one with no such pair gives the scenario alone."""
    from poisson_labs import words

    worse = got_worse(prove)
    if not worse:
        return None, None
    first, fell = worse[0], words.went(worse[0].cell) == "fell"
    for pair in pairs:
        ends = [one.get("outcome") if isinstance(one := pair.get(side), Mapping) else None for side in ("before", "after")]
        if pair.get("scenario") == first.scenario and None not in ends and [end == first.event for end in ends] == [fell, not fell]:
            return first.scenario, dict(pair)
    return first.scenario, None


_TOOL_CALL = re.compile(r"[A-Za-z_][\w.]*\(.*\)", re.S)
_ROLE = re.compile(r"(assistant|agent)\s*:\s*", re.I)
_FENCE = re.compile(r"```[\w+-]*(?![\w+-])(.*?)```", re.S)
_USER = re.compile(r"(?:^|\n)user:[ \t]*(.*?)(?=\n(?:assistant|system|tool|user|developer):|\Z)", re.S)
#: The name the lab's harness gives a simulated customer's turn among a conversation's spans.
CUSTOMER_TURN = "simulated_user.turn"


def _text(item: Mapping[str, Any]) -> str | None:
    held = item.get("content")
    text = held.get("text") if isinstance(held, Mapping) else held
    return text if isinstance(text, str) else None


def _cut_short(item: Mapping[str, Any]) -> bool:
    held = item.get("content")
    return isinstance(held, Mapping) and bool(held.get("truncated"))


def _words(item: Mapping[str, Any]) -> str | None:
    """An output's text when it is the agent's reply in words. A tool call and a check's own JSON
    document, in a code fence or not, are no reply in words."""
    text = _text(item)
    if text is None:
        return None
    text = text.strip()
    role = _ROLE.match(text)
    if role:
        text = text[role.end():].strip()
    fence = _FENCE.fullmatch(text)
    return None if not text or _TOOL_CALL.fullmatch(text) or _is_json(fence.group(1).strip() if fence else text) else text


def turns_of(doc: Mapping[str, Any], content: Mapping[str, Any]) -> list[int]:
    """The customer turn each step of a conversation is in, counted from 0. A turn is everything
    the agent does between two messages of the customer: the first runs from the opening message,
    and each turn of the simulated customer among the conversation's spans starts the next. A
    step is placed by its own span: the steps are the agent's spans that hold no other of its
    spans, in order. Where that is not as many as the steps, a step is placed by the span its
    text is kept under, and one that holds no text is in the turn of the step before it."""
    spans = [one for one in doc.get("spans") or [] if isinstance(one, Mapping)]
    place = {one.get("id"): n for n, one in enumerate(spans)}
    customers = [n for n, one in enumerate(spans) if one.get("name") == CUSTOMER_TURN and one.get("parent") is None]
    own = _step_spans(spans, {spans[n].get("id") for n in customers})
    if len(own) == len(doc.get("steps") or []):
        return [sum(1 for c in customers if c < n) for n in own]
    at: dict[int, int] = {}
    for item in content.get("items") or []:
        if isinstance(item, Mapping) and isinstance(item.get("step"), int) and item.get("span_id") in place:
            at.setdefault(item["step"], place[item["span_id"]])
    turns: list[int] = []
    turn = 0
    for n in range(len(doc.get("steps") or [])):
        if n in at:
            turn = max(turn, sum(1 for c in customers if c < at[n]))
        turns.append(turn)
    return turns


def _step_spans(spans: Sequence[Mapping[str, Any]], theirs: set[Any]) -> list[int]:
    """Where the spans that are steps stand among a conversation's: the ones that are not the
    customer's (`theirs`, and every span below one) and hold no other such span."""
    below: dict[Any, list[Any]] = {}
    for one in spans:
        below.setdefault(one.get("parent"), []).append(one.get("id"))
    theirs, reach = set(theirs), list(theirs)
    while reach:
        for child in below.get(reach.pop(), ()):
            if child not in theirs:
                theirs.add(child)
                reach.append(child)
    parents = {one.get("parent") for one in spans if one.get("id") not in theirs}
    return [n for n, one in enumerate(spans) if one.get("id") not in theirs and one.get("id") not in parents]


def _of_no_step(content: Mapping[str, Any], turns: Sequence[int]) -> dict[int, Mapping[str, Any]]:
    """What the agent's own code answered in each turn in which it took no step, by its turn. The
    server gives one such output for each of these turns, in order: they are the turns that no
    step is in."""
    said = [one for one in content.get("items") or [] if isinstance(one, Mapping) and one.get("role") == "output"
            and one.get("step") is None and "span_id" in one and one["span_id"] is None]
    free = (n for n in range(len(turns) + len(said)) if n not in turns)
    return dict(zip(free, said, strict=False))


def _last_turn(content: Mapping[str, Any], turns: Sequence[int]) -> int:
    """The last customer turn that was answered, by a step or with none."""
    return max([0, *turns, *_of_no_step(content, turns)])


def _result_of(content: Mapping[str, Any], step: int) -> str | None:
    """What a tool gave back for the call at `step`: the last `tool:` message the next step's
    model call was sent. `None` when that step holds no prompt, or its text was cut."""
    for item in content.get("items") or []:
        if not isinstance(item, Mapping) or item.get("step") != step + 1 or item.get("role") != "prompt":
            continue
        text = _text(item)
        if text is None or _cut_short(item):
            return None
        found = ("\n" + text).rfind("\ntool:")
        if found < 0:
            return None
        return text[found + len("tool:"):].strip() or None
    return None


def _side_of(doc: Mapping[str, Any], content: Mapping[str, Any], turns: Sequence[int], turn: int) -> dict[str, Any]:
    """One side of a pair in one customer turn: the customer's message, the agent's reply in
    words (its last of that turn) with the step it was written at, and each tool it called in
    that turn before the reply, with what the tool gave back. `own` is whether the agent's own code
    wrote the reply and no model, and `silent` whether the customer was told nothing."""
    mine = [n for n, held in enumerate(turns) if held == turn]
    customer: str | None = None
    reply: tuple[int, str] | None = None
    own = told = silent = False
    calls: set[Any] = set()
    bare = _of_no_step(content, turns)
    for item in content.get("items") or []:
        if not isinstance(item, Mapping):
            continue
        # An output of no span is what the agent's own code answered, after the turn's last step, and
        # a call's second output what the customer was told of its text. What it answered in a turn
        # of no step is at no step (`_of_no_step`).
        answered = item.get("role") == "output" and "span_id" in item and item["span_id"] is None
        if item.get("step") not in mine and item is not bare.get(turn):
            continue
        second = answered or (item.get("role") == "output" and "span_id" in item and item["span_id"] in calls)
        if item.get("role") == "prompt" and customer is None and not _cut_short(item):
            said = _USER.findall(_text(item) or "")
            if said and said[-1].strip():
                customer = said[-1].strip()
        elif item.get("role") == "output":
            calls.add(item.get("span_id"))
            words = (_text(item) or "").strip() if second else _words(item)
            if words:
                reply, own, told = (item["step"], words), answered, second
            elif second:
                reply, silent = None, True
    steps = doc.get("steps") or []
    called = {str(one) for one in doc.get("tools_called") or []}
    tools = [{"name": str(steps[n].get("name")), "step": n, "result": _result_of(content, n)}
             for n in mine if isinstance(steps[n], Mapping) and steps[n].get("kind") == "tool" and str(steps[n].get("name")) in called
             and (reply is None or told or n < reply[0])]
    return {"customer": customer, "reply": reply[1] if reply else None, "step": reply[0] if reply else None, "own": own, "silent": silent, "tools": tools,
            "turns": _last_turn(content, turns) + 1 if turns or bare else 0}


def same_turn(before: tuple[Mapping[str, Any], Mapping[str, Any]], after: tuple[Mapping[str, Any], Mapping[str, Any]]) -> dict[str, Any]:
    """What a pair of conversations is quoted by: both sides in the same customer turn. Each side
    is its row's document and its kept text. The turn is the first in which the two sides' steps
    differ by name; where they never differ, the last turn both have. The outcome is not part of
    this: it is the whole conversation's. The dashboard's change page works the same rule
    (`PL.sameTurn`), and a test holds the two to the same answer on every pair."""
    turns = {"before": turns_of(*before), "after": turns_of(*after)}
    sides = {"before": before, "after": after}

    def names(side: str, turn: int) -> list[str]:
        steps = sides[side][0].get("steps") or []
        return [str(steps[n].get("name")) for n, held in enumerate(turns[side]) if held == turn]

    both = min(_last_turn(sides[side][1], turns[side]) for side in sides)
    turn = next((k for k in range(both + 1) if names("before", k) != names("after", k)), both)
    return {"turn": turn, **{side: _side_of(*sides[side], turns[side], turn) for side in sides}}


def _is_json(text: str) -> bool:
    if not text.startswith(("{", "[")):
        return False
    try:
        json.loads(text)
    except ValueError:
        return False
    return True


def plain(text: str) -> str:
    """A reply on one line, with Markdown's bold marks taken out. Nothing else is changed."""
    return " ".join(text.replace("**", "").split())


def sentences(text: str) -> list[str]:
    return [one for one in re.split(r"(?<=[.!?])\s+", plain(text)) if one]


def cut(mine: str, theirs: str, most: int = QUOTE_MOST) -> str:
    """A reply cut to the two sentences from the first that differs from the other side's, at
    most `most` characters, with "…" where it is cut. Where the two together are longer, the first
    is given whole; only a single sentence longer than that is cut inside."""
    a, b = sentences(mine), sentences(theirs)
    if not a:
        return ""
    at = next((i for i in range(len(a)) if i >= len(b) or a[i] != b[i]), len(a) - 1)
    taken = a[at:at + 2]
    before = at > 0
    room = most - (2 if before else 0) - 2
    if len(" ".join(taken)) > room and len(taken[0]) <= room:
        taken = taken[:1]               # the second sentence does not fit: the first is given whole
    body = " ".join(taken)
    after = at + len(taken) < len(a)
    if len(body) > room:
        body = body[:room + 1].rsplit(" ", 1)[0] if " " in body[:room + 1] else body[:room]
        after = True
    return ("… " if before else "") + body + (" …" if after else "")


def deciding_rule(setup: Mapping[str, Any], text: str, scenario: str, outcome: Any, tools: Sequence[str]) -> tuple[dict[str, Any], int] | None:
    """The first rule of the setup file that gives a conversation of this scenario this outcome,
    and the line it starts on. A rule on a tool the conversation did not call is not the one."""
    lines = table_lines(text, "rule")
    for n, rule in enumerate(rules_of(setup)):
        scoped = rule.get("scenarios")
        if rule.get("outcome") != outcome or (isinstance(scoped, list) and scenario not in scoped):
            continue
        if rule.get("when") == "tool_called" and tools and rule.get("value") not in tools:
            continue
        if n < len(lines):
            return rule, lines[n]
    return None


def changed_lines(diff: str) -> list[tuple[str | None, str, str]]:
    """A `git diff`'s added and removed lines, each with the file it is of and its sign."""
    found: list[tuple[str | None, str, str]] = []
    file: str | None = None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            named = line[4:].strip()
            file = named[2:] if named.startswith("b/") else None if named == "/dev/null" else named
        elif line.startswith("--- "):
            named = line[4:].strip()
            if file is None and named != "/dev/null":
                file = named[2:] if named.startswith("a/") else named
        elif line.startswith("diff "):                 # the next file's header
            file = None
        elif line[:1] in ("+", "-"):
            found.append((file, line[0], line[1:]))
    return found


def relative(folder: Path, here: Path, name: str) -> str:
    """The demo's folder as it is printed: from the folder the command ran in, never from the
    home folder, and `THIS_FOLDER` where that is the demo's own."""
    try:
        inside = os.path.relpath(os.path.realpath(folder), os.path.realpath(here))
    except ValueError:
        inside = name
    if inside == ".":
        return THIS_FOLDER
    if inside.startswith(".."):
        inside = name
    return "./" + inside


def _count(held: Any) -> int | None:
    return held if isinstance(held, int) and not isinstance(held, bool) else None


def _things(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _and(names: Sequence[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def waited_for(screen: Screen, ask: Callable[[], Any]) -> Any:
    """What a call gives, however long it takes, with the wait said once. The first plan on a
    fresh install starts Prove for the first time, which takes minutes on a busy machine. The
    call ends when the server answers or is gone, and Ctrl-C ends the wait."""
    held: dict[str, Any] = {}
    ended = threading.Event()

    def call() -> None:
        try:
            held["given"] = ask()
        except BaseException as error:  # noqa: BLE001 - raised again below, where the command can say it
            held["raised"] = error
        finally:
            ended.set()

    threading.Thread(target=call, name="poisson-demo-plan", daemon=True).start()
    if not ended.wait(STILL_SECONDS):
        screen.para(STILL_PLANNING)
        ended.wait()
    if "raised" in held:
        raise held["raised"]
    return held["given"]


# --- the steps ------------------------------------------------------------------------------------


class Stop(Exception):
    """The demo cannot go on: the lines say why. Exit 1."""

    def __init__(self, *lines: str) -> None:
        super().__init__(*lines)
        self.lines = tuple(line for line in lines if line)


class Unread(Stop):
    """The lab's server gave no document where one was asked for."""


class Story:
    """The six steps of one run, printed on a screen.

    `host` is the command's own side of it: `git(args, cwd)` runs one git command, `read(folder)`
    is the setup reader's proposal for the folder with its setup file set aside, `running(job)`
    is told the job being waited for, and `ask()` reads the answer to `Run it? [y/N]`.

    `how_sure` is given for a throwaway demo: the line step 6 ends with in place of the one
    that names the page below, which a throwaway never has."""

    def __init__(self, screen: Screen, lab: Any, host: Any, *, system: str, folder: Path, shown: str, how_sure: str | None = None,
                 no_page: bool = False, installed: bool = True) -> None:
        self.screen, self.lab, self.host = screen, lab, host
        self.system, self.name = system, quote(system, safe="")
        self.folder, self.shown = Path(folder), shown
        self.installed = installed
        self.throwaway = how_sure is not None
        self.how_sure = how_sure or (HOW_SURE_NO_PAGE if no_page else HOW_SURE).format(folder=shown)
        self.setup, self.setup_text = setup_of(self.folder)
        self.success = success_of(self.setup)
        held = self.setup.get("scenarios")
        self.scenarios = [one for one in held if isinstance(one, dict)] if isinstance(held, list) else []

    @property
    def path(self) -> str:
        """The folder as a command names it."""
        import shlex

        if self.shown == THIS_FOLDER:
            return "."
        return shlex.quote(self.shown[2:] if self.shown.startswith("./") else self.shown)

    # ---- the opening

    @staticmethod
    def opening(screen: Screen, manifest: Mapping[str, Any] | None) -> None:
        for line in OPENING:
            if line:
                screen.para(line, indent=0)
            else:
                screen.say()
        recorded = manifest.get("recorded") if isinstance(manifest, Mapping) and isinstance(manifest.get("recorded"), Mapping) else {}
        models = recorded.get("models") if isinstance(recorded.get("models"), Mapping) else {}
        model, at = models.get("agent"), recorded.get("at")
        said = (RECORDED.format(model=model, date=at[:10]) if isinstance(model, str) and isinstance(at, str) and len(at) >= 10
                else RECORDED_UNDATED)
        screen.para(said, lead=f"  {'Recorded':<13} ")
        screen.para(NOT_RECORDED, lead=f"  {'Not recorded':<13} ")

    # ---- 1 and 2

    def step_1(self, *, done: bool) -> None:
        s = self.screen
        s.heading(1, HEADINGS[1])
        s.para(LAID_BEFORE if done else LAID)
        s.data(self.shown)
        s.say()
        s.data(f"Look:  ls {self.path}", indent=2)

    def step_2(self, *, done: bool) -> None:
        s = self.screen
        s.heading(2, HEADINGS[2])
        if done:
            s.para(READ_BEFORE)
            s.say()
            s.data(f"Look:  cat {self.path}/poisson.toml", indent=2)
            return
        s.para(READS_THE_REPO)
        s.say(f"  {READ_FROM_THE_CODE}")
        self._read_from_code()
        s.say()
        s.para(A_SETUP_FILE_SAYS)
        self._setup_file_says()
        s.say()
        s.data(f"Look:  cat {self.path}/poisson.toml", indent=2)
        s.para(ON_YOUR_OWN_REPO)

    def _read_from_code(self) -> None:
        """One line for each thing the setup reader found, with the place it cites. What it did
        not find has no line: nothing is filled in from the setup file."""
        s = self.screen
        entry: tuple[str, str] | None = None
        model: tuple[str, str] | None = None
        tools: list[str] = []
        proposal = self.host.read(self.folder)
        for block in (proposal.get("blocks") or []) if isinstance(proposal, Mapping) else []:
            for finding in (block.get("findings") or []) if isinstance(block, Mapping) else []:
                if not isinstance(finding, Mapping):
                    continue
                what, value = finding.get("what"), finding.get("value")
                cited = [one for one in finding.get("cited") or [] if isinstance(one, str)]
                if what == "tool" and isinstance(value, str):
                    tools.append(value)
                elif what == "entry" and entry is None and cited:
                    entry = (str(value), cited[0])
                elif what == "model" and model is None and cited and isinstance(value, str):
                    model = (value, cited[0])
        label = "      {:<29} "
        if entry is not None:
            s.para(entry[1], lead=label.format("where a conversation starts"))
        if model is not None:
            s.para(f"{model[1]}    {model[0]}", lead=label.format("the model it calls"))
        if tools:
            named = ", ".join(tools[:2]) + (f", and {len(tools) - 2} more" if len(tools) > 2 else "")
            s.para(f"{len(tools)}: {named}", lead=label.format("the tools it can use"))
        if entry is None and model is None and not tools:
            s.para(READ_NOTHING, indent=6)

    def _setup_file_says(self) -> None:
        s = self.screen
        label, under = "      {:<29} ", " " * 36
        at = table_lines(self.setup_text, "scenarios")
        where = f", poisson.toml:{at[0]}" if at else ""
        s.para(f"{_things(len(self.scenarios), 'request', 'requests')}{where}", lead=label.format("what customers ask for"))
        inputs = [one["input"] for one in self.scenarios if isinstance(one.get("input"), str) and one["input"].strip()]
        if inputs:
            s.para(f'e.g. "{" ".join(min(inputs, key=len).split())}"', lead=under)
        rules = rules_of(self.setup)
        at = table_lines(self.setup_text, "rule")
        where = f", poisson.toml:{at[0]}" if at else ""
        counted = f"what counts as {self.success}" if self.success else "what counts as success"
        s.para(f"{_things(len(rules), 'rule', 'rules')} on what the agent did{where}", lead=label.format(counted))
        first = next((rule for rule in rules if self.success is not None and rule.get("outcome") == self.success), None)
        if first is not None:
            scoped = first.get("scenarios")
            who = f"{scoped[0]}: " if isinstance(scoped, list) and scoped else ""
            if first.get("when") == "tool_called":
                s.para(f"e.g. {who}{first.get('value')} was called", lead=under)
            else:
                s.para(f"e.g. {who}{first.get('when')} {first.get('value')}", lead=under)
        if rules:
            s.para(A_RULE_DECIDES, lead=under)

    # ---- one run: its plan, whether it may start by itself, and its one line

    def run(self, kind: str, step: int, *, before_start: Callable[[Mapping[str, Any]], None] | None = None) -> dict[str, Any] | None:
        """One of the demo's two runs, waited for to its end: `{plan, job, result, seconds}`.
        `None` when the plan had to be asked about and nobody said yes."""
        s, lab = self.screen, self.lab
        made = waited_for(s, lambda: lab.post(f"/systems/{self.name}/plans", {"kind": kind, "where": "this_machine"}, timeout=None))
        if made.status != 201 or not isinstance(made.body, dict):
            raise Stop(made.sentence(), STOPPED_AT.format(n=step))
        plan = made.body
        if not (free_replay(plan) and self.host.is_the_demos(self.folder)):
            if not self._asked(plan, kind, step):
                return None
        if before_start is not None:
            before_start(plan)
        began = time.monotonic()
        # The job has its plan's name. It is said before the start is asked for, so that a run
        # whose start was not answered is stopped with the command.
        self.host.running(str(plan.get("name")))
        started = lab.post(f"/plans/{quote(str(plan.get('name')), safe='')}/start", lab.decided_by())
        if started.status != 202 or not isinstance(started.body, dict):
            self.host.running(None)
            raise Stop(started.sentence(), STOPPED_AT.format(n=step))
        job = str(started.body["name"])
        self.host.running(job)
        total = _count(plan.get("episodes"))
        # Until an end is read the job keeps its name with the host: that is what stops it when the
        # command ends first.
        while (body := job_now(lab, job))["status"] in GOING_ON:
            at = body.get("progress") if isinstance(body.get("progress"), dict) else {}
            done = _count(at.get("episodes_done")) or 0
            total = _count(at.get("episodes_total")) or total
            s.progress(f"      {done} of {total} conversations" if total is not None else "      running")
            time.sleep(0.2)
        self.host.running(None)
        if body.get("status") != "done":
            s.leave()
            failed = body.get("failed") if isinstance(body.get("failed"), dict) else {}
            said = failed.get("sentence") if isinstance(failed.get("sentence"), str) else self.host.DID_NOT_FINISH
            raise Stop(said, STOPPED_AT.format(n=step))
        result = body.get("result") if isinstance(body.get("result"), dict) else {}
        return {"plan": plan, "job": body, "result": result, "seconds": time.monotonic() - began}

    def _asked(self, plan: Mapping[str, Any], kind: str, step: int) -> bool:
        """A plan that is not the demo's own free replay is printed and asked about, as every
        other run is. Whether a person typed `y`."""
        s = self.screen
        s.leave()
        for line in self.host.plan_sentences(plan):
            s.para(line, indent=0)
        if not plan.get("ready"):
            not_ready = plan.get("not_ready") if isinstance(plan.get("not_ready"), dict) else {}
            over = START_OVER if not_ready.get("reason") == "setup_unaccepted" else ""
            raise Stop(str(not_ready.get("sentence") or ""), over, STOPPED_AT.format(n=step))
        if kind == "baseline" and not self.host.can_edit(self.folder):
            s.para(CANNOT_EDIT, indent=0)
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            # The question is asked where it can be read: with the output in a file it would go there.
            s.say(self.host.NEEDS_A_TERMINAL)
            return False
        typed = self.host.ask()
        s.lines.append(self.host.RUN_IT + typed.rstrip("\n"))
        return typed.strip() == "y"

    def ran(self, n: int, seconds: float) -> None:
        self.screen.settle(f"      {n} of {n} conversations   {max(1, round(seconds))} s")

    # ---- 3

    def step_3(self) -> str | None:
        """The baseline's run. Gives the run's name, or `None` when it was not started."""
        s = self.screen
        s.heading(3, HEADINGS[3])
        s.para(MEASURE_FIRST)

        def played(plan: Mapping[str, Any]) -> None:
            sweep = plan.get("sweep") if isinstance(plan.get("sweep"), dict) else {}
            times = _count((sweep.get("plan") or {}).get("replicates")) if isinstance(sweep.get("plan"), dict) else None
            covers = plan.get("covers") if isinstance(plan.get("covers"), list) else self.scenarios
            s.para(PLAYED.format(n=len(covers), times=times) if times and covers else PLAYED_UNCOUNTED)
            s.say()

        ended = self.run("baseline", 3, before_start=played)
        if ended is None:
            return None
        run = ended["result"].get("name")
        if not isinstance(run, str):
            raise Stop(self.host.DID_NOT_FINISH, STOPPED_AT.format(n=3))
        rows = all_items(self.lab, f"/runs/{quote(run, safe='')}/rows")
        self.ran(len(rows), ended["seconds"])
        s.say()
        self._baseline_rows(rows)
        return run

    def step_3_done(self) -> None:
        """The baseline was recorded by an earlier run of the command: its rows are shown again."""
        s = self.screen
        s.heading(3, HEADINGS[3])
        s.para(BASELINE_BEFORE)
        s.say()
        runs = [one for one in all_items(self.lab, f"/systems/{self.name}/runs") if one.get("role") == "baseline" and isinstance(one.get("name"), str)]
        if runs:
            self._baseline_rows(all_items(self.lab, f"/runs/{quote(runs[0]['name'], safe='')}/rows"))

    def _baseline_rows(self, rows: Sequence[Mapping[str, Any]]) -> None:
        """One row for each request: how many of its conversations ended in the success outcome,
        its id and its goal from the setup file, highest count first, then the total."""
        s = self.screen
        counts: dict[str, list[int]] = {str(one.get("id")): [0, 0] for one in self.scenarios}
        for row in rows:
            held = counts.setdefault(str(row.get("scenario")), [0, 0])
            held[1] += 1
            held[0] += 1 if self.success is not None and row.get("outcome") == self.success else 0
        goals = {str(one.get("id")): " ".join(str(one.get("goal") or "").split()) for one in self.scenarios}
        ordered = sorted(counts.items(), key=lambda item: -item[1][0])
        wide_count = max((len(f"{k} of {n}") for _, (k, n) in ordered), default=0)
        wide_name = max((len(name) for name in counts), default=0)
        for name, (k, n) in ordered:
            goal = goals.get(name, "")
            if goal.startswith("The customer"):
                goal = "a customer" + goal[len("The customer"):]
            lead = f"      {f'{k} of {n}':<{wide_count}}   {name:<{wide_name}}   "
            room = s.width - len(lead)
            if room < 24:               # a narrow terminal, or a long id: the goal goes under the row
                s.say(lead.rstrip())
                lead, room = " " * 12, s.width - 12
            lines = textwrap.wrap(goal, room, break_on_hyphens=False) or [""]
            if len(lines) > 2:
                second = lines[1]
                while len(second) + 1 > room and " " in second:
                    second = second.rsplit(" ", 1)[0]
                lines = [lines[0], second.rstrip(" ,;:.") + "…"]
            s.say((lead + lines[0]).rstrip())
            for more in lines[1:]:
                s.say(" " * len(lead) + more)
        total = sum(k for k, _ in counts.values())
        s.say(f"      {total} of {len(rows)} {self.success or 'ended in success'}. {BASELINE}")

    # ---- 4

    def step_4(self) -> None:
        """The demo's one edit, as the folder holds it now: the lines of `git diff` there."""
        s = self.screen
        s.heading(4, HEADINGS[4])
        edit = self.host.edit(self.folder)
        if edit is None:
            raise Stop(self.host.edit_not_made(self.folder), STOPPED_AT.format(n=4))
        s.para(ONE_EDIT)
        s.para(f'"{edit["label"]}"')
        s.say()
        code, out = self.host.git(["diff", "--no-color", "--no-ext-diff"], self.folder)
        changed = changed_lines(out) if code == 0 else []
        file = None
        for named, sign, text in changed[:DIFF_MOST]:
            if named != file:
                file = named
                s.data(str(file))
            s.para(" ".join(text.split()), lead=f"      {sign} ")
        if not changed:
            s.data(str(edit["file"]))
        if len(changed) > DIFF_MOST:
            s.data(MORE_LINES.format(n=len(changed) - DIFF_MOST))
        s.say()
        s.para(EDITED_NOW)
        s.data(f"Look:  git -C {self.path} diff", indent=2)

    # ---- 5

    def step_5(self) -> str | None:
        """The comparison's run. Gives the comparison's name, or `None` when it was not started."""
        from poisson_labs.words import _plan as plan_words
        from poisson_labs.words._refs import things

        s = self.screen
        s.heading(5, HEADINGS[5])

        def reach(plan: Mapping[str, Any]) -> None:
            sweep = plan.get("sweep") if isinstance(plan.get("sweep"), dict) else {}
            times = _count((sweep.get("plan") or {}).get("replicates")) if isinstance(sweep.get("plan"), dict) else None
            s.para(SAME_AGAIN.format(times=times) if times else SAME_AGAIN_UNCOUNTED)
            covers = plan.get("covers") if isinstance(plan.get("covers"), list) else []
            if covers:
                said, seen = [ALL_RUN.format(n=len(covers))], plan_words.figures(plan)
                if seen is not None:
                    names = [str(one) for one in seen["scenarios"]]
                    one = len(names) == 1
                    said.append(NOT_SEEN.format(
                        names=_and(names), was="was" if one else "were", it="it" if one else "them", command=plan_words.IN_CHAT,
                        conversations=things(seen["conversations"], "recorded conversation", "recorded conversations")))
                s.para(" ".join(said))
            s.say()

        ended = self.run("compare", 5, before_start=reach)
        if ended is None:
            return None
        n = _count((ended["job"].get("progress") or {}).get("episodes_total")) if isinstance(ended["job"].get("progress"), dict) else None
        n = n or _count(ended["plan"].get("episodes")) or 0
        self.ran(n, ended["seconds"])
        named = ended["result"].get("name")
        return named if isinstance(named, str) else None

    # ---- 6

    def step_6(self, comparison: Mapping[str, Any]) -> tuple[int, bool]:
        """What the edit did, from the comparison's own document and its rows. Gives how many
        pairs the quoted scenario has, and whether one was quoted."""
        from poisson_labs import words

        s = self.screen
        s.heading(6, HEADINGS[6])
        found = words.found(comparison.get("prove"))
        worse = got_worse(comparison.get("prove"))
        safer = [one for one in found.of("safer") if one.scenario not in {held.scenario for held in worse}]
        rest = found.others
        files = [one for one in comparison.get("files") or [] if isinstance(one, str)] if isinstance(comparison.get("files"), list) else []
        edited = f"The edit to {Path(files[0]).name}" if len(files) == 1 else "The edit"
        n = found.scenarios
        if worse and safer:
            did = f"made {len(worse)} of the {n} requests worse and {len(safer)} better"
        elif worse:
            did = f"made {len(worse)} of the {n} requests worse"
        elif safer:
            did = f"made {len(safer)} of the {n} requests better"
        else:
            did = f"changed none of the {n} requests in a way this run could see"
        word = str(comparison.get("verdict") or "").replace("_", " ").upper()
        s.para(f"{edited} {did}.", lead=f"  {word}   " if word else "  ")
        moved = [(one, held) for one in [*worse, *safer][:3] if (held := words.figures(one.cell)) is not None]
        if moved:
            s.say()
            wide = max(len(one.scenario) for one, _ in moved)
            for one, (a, n_a, b, n_b) in moved:
                s.para(f"{one.event} {a} of {n_a} before the edit, {b} of {n_b} after", lead=f"      {one.scenario:<{wide}}   ")
        pairs = all_items(self.lab, f"/comparisons/{quote(str(comparison.get('name')), safe='')}/rows")
        scenario, pair = pick_pair(comparison.get("prove"), pairs)
        count, quoted = len([one for one in pairs if one.get("scenario") == scenario]) if scenario is not None else 0, False
        if scenario is not None:
            read = self._pair_read(comparison, scenario, pair) if pair is not None else None
            if read is not None:
                s.say()
                turn = read["turn"]
                s.para(ONE_PAIR.format(n=count) if turn == 0 else ONE_PAIR_LATER.format(n=count, turn=turn + 1))
                s.say()
                self._quote(scenario, pair or {}, read)
                quoted = True
            elif not self.throwaway:
                s.say()
                s.para(READ_ONE_BELOW)
        s.say()
        if rest and (worse or safer):
            others = "The other request" if rest == 1 else f"The other {rest} requests"
            s.para(f"{others} showed no significant change. {SMALL_ONE}")
        elif rest:
            s.para(SMALL_ONE)
        s.para(self.how_sure)
        return count, quoted

    def _pair_read(self, comparison: Mapping[str, Any], scenario: str, pair: Mapping[str, Any]) -> dict[str, Any] | None:
        """The pair's two replies to the same customer turn (`same_turn`) and the tools its
        changed side called, read from the rows' kept text. `None` when either side's text
        cannot be read, or either wrote no reply in that turn: nothing is made up."""
        from concurrent.futures import ThreadPoolExecutor

        lab = self.lab
        runs = comparison.get("runs") if isinstance(comparison.get("runs"), Mapping) else {}
        places: dict[str, str] = {}
        for side in ("before", "after"):
            run = (runs.get(side) or {}).get("name") if isinstance(runs.get(side), Mapping) else None
            row = pair[side].get("row") if isinstance(pair.get(side), Mapping) else None
            if not isinstance(run, str) or not isinstance(row, str):
                return None
            places[side] = f"/runs/{quote(run, safe='')}/rows/{quote(row, safe='')}"
        # The four reads wait on the server and on nothing of each other: they are asked together.
        with ThreadPoolExecutor(max_workers=4) as together:
            docs = {side: together.submit(lab.get, at) for side, at in places.items()}
            texts = {side: together.submit(lab.get, f"{at}/content?max_bytes={CONTENT_MOST}", headers={"X-Poisson-Content": "yes"})
                     for side, at in places.items()}
        read: dict[str, tuple[Mapping[str, Any], Mapping[str, Any]]] = {}
        for side in ("before", "after"):
            doc, got = docs[side].result(), texts[side].result()
            if not doc.ok or not isinstance(doc.body, dict):
                return None
            if not got.ok or not isinstance(got.body, dict) or got.body.get("captured") is False:
                return None
            read[side] = (doc.body, got.body)
        told = same_turn(read["before"], read["after"])
        replies = {side: told[side]["reply"] for side in ("before", "after")}
        if replies["before"] is None or replies["after"] is None:
            return None
        return {"replies": replies, "tools": [str(one) for one in read["after"][0].get("tools_called") or []], "turn": told["turn"]}

    def _quote(self, scenario: str, pair: Mapping[str, Any], read: Mapping[str, Any]) -> None:
        s = self.screen
        lead, under = "      {:<10} ", " " * 18
        asked = next((one.get("input") for one in self.scenarios if one.get("id") == scenario), None)
        if read["turn"] == 0 and isinstance(asked, str) and asked.strip():     # the opening message is the request's own
            s.para(f'"{" ".join(asked.split())}"', lead=lead.format("Customer"), hang=1)
            s.say()
        replies = read["replies"]
        for label, side, other in (("Before", "before", "after"), ("After", "after", "before")):
            s.para(f'"{cut(replies[side], replies[other])}"', lead=lead.format(label), hang=1)
            outcome = pair[side].get("outcome")
            line = ENDED.format(outcome=outcome)
            if side == "after":
                rule = deciding_rule(self.setup, self.setup_text, scenario, outcome, read["tools"])
                if rule is not None and rule[0].get("when") == "tool_called":
                    line += ". " + CALLED_TOOL.format(value=rule[0].get("value"), line=rule[1])
                elif rule is not None:
                    line += ". " + DECIDED_BY.format(line=rule[1])
            s.para(line, lead=under)
            if side == "before":
                s.say()

    # ---- the closing

    def closing(self, address: str | None, *, opened: bool, count: int, quoted: bool, installed: bool, stays_up: bool, foreground: bool) -> None:
        """How the demo ends. `address` is the change's page, or `None` when the server this
        command started ends with it and there is no page to give."""
        s = self.screen
        s.heading(None, CLOSING)
        if address is not None:
            s.para(READ_BOTH.format(n=count - 1) if quoted and count > 1 else READ_EVERY)
            note = OPENING_IT if opened else OPEN_IT
            line = f"      {address}          {note}"
            if len(line) <= s.width:
                s.say(line)
            else:
                s.data(address)
                s.data(note)
        else:
            s.para(SEE_IT_LATER.format(folder=self.shown))
        s.say()
        s.para(RUN_AGAIN.format(folder=self.shown, again=AGAIN_INSTALLED if installed else AGAIN_NOT_INSTALLED))
        s.say()
        s.para(YOUR_OWN)
        if not installed:
            s.data(INSTALL_LINE)
        for command, what in (LOOK_ROW, INIT_ROW):
            s.para(what, lead=f"      {command:<16} ")
        if foreground:
            s.say()
            s.say(f"  {FOREGROUND}")
        elif stays_up:
            s.say()
            s.para(STILL_UP if opened else f"{STILL_UP} {UP_AGAIN}")
