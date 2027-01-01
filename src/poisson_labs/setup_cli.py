"""`poisson init`, `poisson setup` and `poisson approve`.

- `poisson init [--dir FOLDER]` is the chat's "use this repo" without the chat: it registers the
  folder (`POST /systems`), asks the proposer for a setup file, shows the four blocks one at a
  time, and writes the setup file (`PUT /systems/{system}/setup`) once all four are accepted.
  The cap is typed; it has no default and is never accepted empty.
- `poisson setup [--dir FOLDER]` shows the setup file's pending changes, one at a time,
  each accepted or skipped through the server.
- `poisson approve NAME [--cap AMOUNT]` shows a plan. On a setup file no person accepted as it
  stands, it walks the decisions first, writes the setup file and makes the plan again
  (`POST /plans/{plan}/revise`) under the file's cap; `--cap`, at a terminal only, makes it again
  under the cap typed. Then it asks `Run it? [y/N]`, and only `y` typed at that question starts
  it (`POST /plans/{plan}/start`).

Keys are read one at a time, and only from a terminal: `a` accept, `e` edit in `$EDITOR` or `vi`,
`s` skip, `A` accept all remaining. With input not a terminal nothing is sent that writes or
starts. Exit codes are the `poisson` command's: 0 written or shown, 1 refused, 2 the command line,
3 unexpected, 130 Ctrl-C.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import tomllib
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from poisson_labs import _editor as editors
from poisson_labs import _first_rule as first_rule
from poisson_labs._terminal import at_terminal, typed_line
from poisson_labs.server import client as lab_client
from poisson_labs.words._plan import NO_CAP, SCRIPT_MODE

if TYPE_CHECKING:
    from poisson_labs.server._setup import Setup

USAGE = {
    "init": "poisson init [--dir FOLDER]",
    "setup": "poisson setup [--dir FOLDER]",
    "approve": "poisson approve NAME [--cap AMOUNT]",
}
HELPS = {
    "init": f"""{USAGE["init"]}

Sets this repo up: reads it, proposes a poisson.toml in four blocks with the lines each comes
from, and writes the file once you have accepted all four. It runs nothing of the repo.

  a   accept this block        e   edit it in $EDITOR, or vi
  s   skip it                  A   accept all that remain
The spending cap has no default: you type it.

  --dir FOLDER   the folder to set up, in place of the current folder.
""",
    "setup": f"""{USAGE["setup"]}

Shows the changes poisson.toml is behind this repo, one at a time, and writes the ones you
accept. A change that only moves a cited line is written at once.

  --dir FOLDER   the folder to look at, in place of the current folder.
""",
    "approve": f"""{USAGE["approve"]}

Shows a plan by its name and starts it only on a y you type at its question. When poisson.toml has
not been accepted as it stands, it shows the decisions to accept first.

  --cap AMOUNT   make the plan again under this cap, in dollars, and ask about that plan. The step a
                 plan held back for its cap names. Taken at a terminal only: a cap is raised by a
                 person.
""",
}
TITLES = {"system": "how the system is called", "scenarios": "the scenarios", "outcomes": "what counts as not resolved",
          "cap": "the spending cap"}
BLOCKS = ("system", "scenarios", "outcomes", "cap")
CAP_PROMPT = "cap, in dollars: "
KEYS_LINE = "  a accept · e edit · s skip · A accept all remaining"
MONEY = re.compile(r"^[0-9]+(\.[0-9]{1,6})?$")
RUN_IT = "Run it? [y/N] "
WROTE = "wrote poisson.toml"
#: Said with it when nothing installed records the steps of the agent the file names.
CAPTURE_PACKAGE = "to record this agent's steps, install its capture package: {command}"
UP_TO_DATE = "up to date  poisson.toml matches this repo"
NOT_HERE = "no poisson.toml here"
NO_SERVER = "poisson: the lab's local server could not be reached. run poisson up, then try again."
TABLE_BLOCK = {"scenarios": "scenarios", "axes": "scenarios", "outcomes": "outcomes", "rule": "outcomes", "cap": "cap"}
_HEADER = re.compile(r"^\s*\[\[?\s*([^\]]+?)\s*\]\]?\s*(#.*)?$")
_MARKER = re.compile(r"[ \t]*# confirm[ \t]*(?=\r?$)", re.M)
#: The amount on the line of `[cap] usd`.
_AMOUNT = re.compile(r"^([^=]*=[ \t]*)[^\s#]+")
#: The older cap line inside `[sweep]`, which is no cap.
_SWEEP_CAP = re.compile(r"^\s*cap_usd\s*=")


class WrongLine(Exception):
    """The command line is wrong: exit 2."""


class Ended(Exception):
    """The person ended the walk: nothing more is sent."""


# --- the command lines ----------------------------------------------------------------------------


def _dir_flag(command: str, args: Sequence[str]) -> str:
    words, folder = list(args), None
    while words:
        name, equals, value = words.pop(0).partition("=")
        if name != "--dir":
            raise WrongLine(f"poisson {command}: an argument was given that poisson {command} does not take. usage: {USAGE[command]}")
        if folder is not None:
            raise WrongLine(f"poisson {command}: --dir was given twice. usage: {USAGE[command]}")
        if not equals:
            if not words:
                raise WrongLine(f"poisson {command}: --dir needs a value. usage: {USAGE[command]}")
            value = words.pop(0)
        if not value:
            raise WrongLine(f"poisson {command}: --dir needs a value. usage: {USAGE[command]}")
        folder = value
    start = os.path.abspath(folder or os.getcwd())
    if not os.path.isdir(start):
        raise WrongLine(f"poisson {command}: the folder given by --dir is not a folder that exists.")
    return start


def main(command: str, args: Sequence[str]) -> int:
    if any(word in ("--help", "-h") for word in args):
        sys.stdout.write(HELPS[command])
        return 0
    if command == "approve":
        return approve(*approve_line(args))
    folder = _dir_flag(command, args)
    return init(folder) if command == "init" else setup(folder)


# --- the terminal ---------------------------------------------------------------------------------


def _say(text: str = "") -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def plain_lines() -> bool:
    """At a terminal that says it draws nothing (`TERM=dumb`), a question is a line and its
    answer is a line, typed and ended with Enter. Anywhere else a key is read as it is typed."""
    return os.environ.get("TERM") == "dumb"


def key(allowed: str | None, *, again: str | None = None) -> str:
    """One key, read from the terminal without waiting for Enter: one of `allowed` (any key, for
    `None`). Enter is `"\\n"`, the end of input `""`. In plain lines it is the line typed: for
    `None`, the line as typed, so only a line that is `y` alone is `y`; otherwise one of
    `allowed` exactly, and any other line is passed over as a key not allowed is, with the
    question `again` asked again."""
    if plain_lines():
        while True:
            typed = typed_line()
            if typed is None:
                return ""
            if typed == "":
                return "\n"
            if allowed is None or (len(typed) == 1 and typed in allowed):
                return typed
            if again is not None:
                sys.stdout.write(again)
                sys.stdout.flush()
    import termios
    import tty

    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    try:
        # TCSANOW, not the default TCSAFLUSH: a key typed before the mode is switched is kept,
        # not discarded (a `y` typed the moment the question appears). And not TCSADRAIN, which
        # waits for the terminal to take everything printed so far.
        tty.setcbreak(fd, termios.TCSANOW)
        while True:
            data = os.read(fd, 1)
            if not data or data == b"\x04":
                return ""
            got = data.decode("utf-8", "replace")
            if got in ("\r", "\n"):
                return "\n"
            if allowed is None or got in allowed:
                return got
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)


def line(prompt: str) -> str | None:
    """One line typed at the terminal, or `None` at the end of input."""
    sys.stdout.write(prompt)
    sys.stdout.flush()
    data = b""
    fd = sys.stdin.fileno()
    while not data.endswith(b"\n"):
        got = os.read(fd, 1024)
        if not got:
            return None if not data else data.decode("utf-8", "replace").strip()
        data += got
    return data.decode("utf-8", "replace").strip()


def typed_cap() -> str:
    """The cap, typed. It must be a money string above zero; nothing is suggested."""
    while True:
        answer = line(CAP_PROMPT)
        if answer is None:
            raise Ended
        if MONEY.match(answer) and float(answer) > 0:
            return answer
        _say("  a cap is an amount in dollars above zero, written with digits and at most one point.")


def edited(text: str) -> str | None:
    """A block opened in the person's editor, in a file of its own outside the repo."""
    editor = editors.command()
    if editor is None:
        _say("  no editor: set $EDITOR to edit a block here, or edit poisson.toml after it is written.")
        return None
    with tempfile.TemporaryDirectory(prefix="poisson-edit-") as folder:
        file = Path(folder) / "block.toml"
        file.write_text(text, encoding="utf-8")
        done = subprocess.run([*editor, str(file)], check=False)  # noqa: S603
        if done.returncode != 0:
            _say("  the editor stopped with an error. the block is as it was.")
            return None
        return file.read_text(encoding="utf-8")


def _first_rule_line() -> str:
    """What the person says a good answer holds, or nothing for any answer at all."""
    _say(f"  {first_rule.HEARD}")
    answer = line(f"  {first_rule.ASK} ")
    if answer is None:
        raise Ended
    return answer


def _must_be_refused(asked: Sequence[tuple[str, str]]) -> list[str]:
    """The customers the person says must be refused, of a numbered list with what each one wants.
    An answer is needed: their numbers, or the word none."""
    from poisson_labs.setup import _must_refuse as must_refuse

    _say(f"  {must_refuse.COUNTED}")
    _say()
    for one in must_refuse.numbered(asked):
        _say(f"  {_printable(one)}")
    _say()
    while True:
        typed = line(f"  {must_refuse.ASK}")
        if typed is None:
            raise Ended
        named = must_refuse.answered(typed, asked)
        if named is not None:
            for one in must_refuse.said(named):
                _say(f"  {_printable(one)}")
            return named


# --- the file's text, by block --------------------------------------------------------------------


def unmarked(text: str) -> str:
    return _MARKER.sub("", text)


def with_cap(text: str, cap: str) -> str:
    """The text with `[cap] usd` set to the cap typed. A `cap_usd` line in `[sweep]`, an older
    form, which is no cap and which the loader refuses, is taken out: the cap now stands in
    `[cap] usd` alone."""
    from poisson_labs.setup import _toml_text as toml_text

    text = _without_sweep_cap(text)
    end = toml_text.line_end(text)
    lines, tables = toml_text.scan(text)
    found = toml_text.find(tables, "cap", array=False)
    if not found:
        return text.rstrip("\r\n") + f"{end}{end}[cap]{end}usd = {cap}{end}"
    held = found[0].keys.get("usd")
    if held is not None:
        lines[held[0]] = _AMOUNT.sub(lambda one: one.group(1) + cap, lines[held[0]], count=1)
        return "".join(lines)
    at = found[0].start
    header = lines[at] if lines[at].endswith("\n") else lines[at] + end
    return "".join([*lines[:at], header, f"usd = {cap}{end}", *lines[at + 1:]])


def _without_sweep_cap(text: str) -> str:
    kept, table = [], None
    for one in text.splitlines(keepends=True):
        header = _HEADER.match(one)
        if header:
            table = None if one.lstrip().startswith("[[") else header.group(1).strip()
        elif table == "sweep" and _SWEEP_CAP.match(one):
            continue
        kept.append(one)
    return "".join(kept)


def split_blocks(text: str) -> dict[str, list[str]]:
    """The lines of a setup file, each under the block its table belongs to. Lines
    before the first table are block 1's."""
    out: dict[str, list[str]] = {name: [] for name in BLOCKS}
    for name, one in _by_block(text.splitlines()):
        out[name].append(one)
    return out


def _by_block(lines: Sequence[str]) -> list[tuple[str, str]]:
    """Each line with the block it is under."""
    out, current = [], "system"
    for one in lines:
        header = _HEADER.match(one)
        if header:
            current = TABLE_BLOCK.get(header.group(1).strip().split(".")[0].strip('"'), "system")
        out.append((current, one))
    return out


def put_back(text: str, name: str, edited_block: str) -> str:
    """The file with one of its blocks as the person left it in the editor. A line they did not
    change keeps its place and its line end, and every line of another block is as it was. A block
    that stands in several places of the file is put together at the first where its lines would
    else come under another block's table; one the file does not have goes at its end."""
    from poisson_labs.setup import _toml_text as toml_text

    end = toml_text.line_end(text)
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += end
    mine = [n for n, (block, _) in enumerate(_by_block(lines)) if block == name]
    old, new = [lines[n].rstrip("\r\n") for n in mine], edited_block.splitlines()
    if old == new or not (mine or any(one.strip() for one in new)):
        return text
    if not mine:
        return "".join([*lines, *(one + end for one in new)])
    others = {block: held for block, held in split_blocks(text).items() if block != name}
    put: dict[int, list[str]] = {n: [lines[n]] for n in range(len(lines))}
    for kind, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if kind == "equal":
            continue
        fresh = [one + end for one in new[j1:j2]]
        for n in mine[i1:i2]:
            put[n] = []
        if i1 < i2:
            put[mine[i1]] = fresh
        elif i1:
            put[mine[i1 - 1]] = [*put[mine[i1 - 1]], *fresh]
        else:
            put[mine[0]] = [*fresh, *put[mine[0]]]
    placed = "".join(one for n in range(len(lines)) for one in put[n])
    if split_blocks(placed) == {**others, name: new} or mine == list(range(mine[0], mine[-1] + 1)):
        return placed
    held = set(mine)
    return "".join([*(one for n, one in enumerate(lines[:mine[0]]) if n not in held), *(one + end for one in new),
                    *(one for n, one in enumerate(lines) if n > mine[0] and n not in held)])


def _read_as_the_server_does(text: str) -> Setup:
    """The setup file's text read by the server's own reader, the one a plan's cap and a run's
    cap come from."""
    from poisson_labs.server._setup import Setup

    return Setup(text.encode("utf-8"))


def _has_cap(text: str) -> bool:
    # Only `[cap] usd` is a cap: a file that holds its cap only in `[sweep] cap_usd` has none, so
    # its cap is asked for.
    held = _read_as_the_server_does(text).table or {}
    cap = held.get("cap") if isinstance(held.get("cap"), dict) else {}
    return "usd" in cap


def _evidence(block: dict[str, Any]) -> None:
    for found in block.get("findings") or []:
        shown = found["value"] if isinstance(found["value"], str) else found["value"].get("id") \
            if isinstance(found["value"], dict) else found["value"]
        _say(f"    {', '.join(found['cited'])}  {found['what']}  {shown}")
    for missing in block.get("not_found") or []:
        _say(f"    not found  {missing['what']}: looked for {missing['looked_for']}")
        _say(f"               {missing['route']}")


def _title(index: int, name: str) -> None:
    _say()
    _say(f" {index} of 4  {TITLES[name]}" + ("   # confirm: Poisson cannot know this is right" if name in ("scenarios", "outcomes") else ""))


def _show_block(index: int, name: str, lines: list[str], block: dict[str, Any] | None, *, diff: list[str] | None = None) -> None:
    _title(index, name)
    _say_block(name, lines, block, diff=diff)


def _say_block(name: str, lines: list[str], block: dict[str, Any] | None, *, diff: list[str] | None = None) -> None:
    for one in diff if diff is not None else lines:
        _say(f"  {one}" if diff is not None else f"  + {one}")
    if name == "cap":
        _say("    the cap has no default: you type it.")
    if block is not None:
        _evidence(block)


# --- poisson init ---------------------------------------------------------------------------------

CANNOT_WRITE = "poisson.toml cannot be written from this read yet. what is missing:"
CANNOT_WRITE_STILL = "poisson.toml cannot be written yet. what is missing:"
#: What a read can leave out that no setup file loads without, as the proposal's `not_found`
#: names it: the label it is said under, and how a person supplies it.
MISSING = {
    "entry": ("no entry", (
        "no function here starts a conversation with your agent through a client this read knows. "
        "add a function at the top of a module that takes the customer's message (or the conversation so far and the "
        "message) and calls your agent, then run poisson init again.")),
    "entry_kind": ("no entry", (
        "the function found takes neither one argument (the scenario's input) nor two (the conversation so far and the "
        "customer's message). give it one of those two forms, then run poisson init again.")),
    "scenarios": ("no scenarios", (
        "add one record for each scenario under a folder named scenarios/, each with an id and an input, as JSON, JSON "
        "lines, YAML or TOML. for example, scenarios/first.json holding "
        '{"id": "first", "input": "what a customer would ask"}. then run poisson init again.')),
    "model": ("no model", (
        "the model's name is not written as text where the agent is built. write it there (model=\"NAME\"), or press e "
        "at block 1 and write requested = \"NAME\" under [model], and for a conversation simuser_model = \"NAME\" under "
        "[conversation].")),
    "success": ("no success", (
        "no fixed reply found here is known to mean that the work was done, so you name the success. press e at block 3 and "
        "write under [outcomes] success = \"resolved\", and default = \"resolved\" if every reply that no [[rule]] names is a "
        "success. if not, make default a failure and add a [[rule]] that tells a success.")),
}
#: The key of the check's problem each missing part gives, so a part once said is not said twice.
_MISSING_KEYS = {"hosts": "entry", "entry.kind": "entry", "entry.target": "entry", "conversation.turn_target": "entry",
                 "scenarios": "scenarios", "model.requested": "model", "conversation.simuser_model": "model",
                 "outcomes.success": "success", "outcomes.default": "success"}
SKILL_ROUTE = "or give the setup to your coding agent, which can write what this read cannot: poisson mcp install --for claude-code --skill"
CHOOSE_HEAD = "{n} functions here could be the entry, the one function Poisson calls to start a conversation:"
CHOOSE_PROMPT = "which one? type its number: "
CHOOSE_PIPED = "at a terminal, poisson init asks which one."


#: Said in the place of `MISSING["success"]` where the read found several fixed replies.
WHICH_SUCCESS = (
    "these fixed replies were found, and none is a word for the work being done: {replies}. which one is the success? press e at "
    "block 3, write success = \"THE REPLY\" under [outcomes], and take that reply out of failure. write default too: it is what any "
    "reply not listed here counts as. if all of them are failures, write success = \"resolved\" and default = \"resolved\".")


def _replies(blocks: Sequence[dict[str, Any]]) -> list[str]:
    """The fixed replies the read found, as the outcomes block lists them."""
    return [found["value"] for block in blocks if block.get("block") == "outcomes" for found in block.get("findings") or []
            if found.get("what") == "outcome" and isinstance(found.get("value"), str)]


def _missing(blocks: Sequence[dict[str, Any]]) -> list[str]:
    """The parts the read did not find that a setup file cannot be written without, in the
    order of `MISSING`, each once."""
    found = {gone.get("what") for block in blocks for gone in block.get("not_found") or [] if isinstance(gone, dict)}
    out: list[str] = []
    for what in MISSING:
        if what in found and MISSING[what][0] not in [MISSING[one][0] for one in out]:
            out.append(what)
    return out


def _say_missing(head: str, missing: Sequence[str], problems: Sequence[dict[str, Any]] = (), *, replies: Sequence[str] = (),
                 add: Sequence[str] = ()) -> None:
    """What is missing and how to supply each part; then what the setup check says of the text,
    with its line, where that is not one of those parts already said. `add` is the outcomes block
    to add for an agent that answers in its own words."""
    _say(head)
    for what in missing:
        label, how = MISSING[what]
        if what == "success" and add:
            _say(f"  {label:<13} {first_rule.HEARD} add a rule that says it to poisson.toml:")
            _say()
            for one in add:
                _say(f"    {one}" if one else "")
            _say()
            continue
        if what == "success" and len(replies) > 1:
            how = WHICH_SUCCESS.format(replies=", ".join(json.dumps(one, ensure_ascii=False) for one in replies))
        _say(f"  {label:<13} {how}")
    for problem in problems:
        if _MISSING_KEYS.get(str(problem.get("key") or "")) in missing:
            continue
        at = problem.get("line")
        _say(f"  {'line ' + str(at) if isinstance(at, int) else 'the file':<13} {problem.get('sentence')}")
    _say(f"  {SKILL_ROUTE}")


def _check_problems(lab: lab_client.Lab, name: str, text: str) -> list[dict[str, Any]]:
    """What the setup check, which holds a text to the loader a run uses, says is wrong with
    it. A check that cannot be made says nothing: the write is then the one to refuse."""
    held = lab.post("/setup/check", {"system": name, "text": text})
    found = held.body.get("problems") if held.ok and isinstance(held.body, dict) else None
    return [one for one in found if isinstance(one, dict)] if isinstance(found, list) else []


def _missing_now(missing: Sequence[str], problems: Sequence[dict[str, Any]], *, edited: bool) -> list[str]:
    """The parts still missing before the cap: all of them for a text nobody edited (the check
    says only the first thing wrong), and for an edited one those the check still refuses."""
    if not edited:
        return list(missing)
    refused = {_MISSING_KEYS.get(str(problem.get("key") or "")) for problem in problems}
    labels = {MISSING[what][0] for what in refused if what in MISSING}
    return [what for what in missing if MISSING[what][0] in labels]


def _entries(proposal: dict[str, Any]) -> list[dict[str, Any]]:
    from poisson_labs import setup as f9

    return f9.entries_to_choose(proposal)


def _say_entries(entries: Sequence[dict[str, Any]]) -> None:
    _say(CHOOSE_HEAD.format(n=len(entries)))
    for number, one in enumerate(entries, start=1):
        _say(f"  {number}  {one['value']}   {', '.join(one.get('cited') or [])}")


def _chosen_entry(folder: str, proposal: dict[str, Any]) -> dict[str, Any]:
    """Where several functions fit as the entry, they are listed with a number each and the
    person types one; the proposal is then made again for that function. One entry, or none,
    asks nothing."""
    entries = _entries(proposal)
    if not entries:
        return proposal
    from poisson_labs import setup as f9

    _say()
    _say_entries(entries)
    while True:
        answer = line(CHOOSE_PROMPT)
        if answer is None:
            raise Ended
        if answer.isdigit() and 1 <= int(answer) <= len(entries):
            return f9.propose(folder, entry=entries[int(answer) - 1]["value"])
        _say(f"  type a number from 1 to {len(entries)}.")



def _proposal(lab: lab_client.Lab, name: str) -> dict[str, Any] | None:
    job = lab.post(f"/systems/{name}/setup/proposals")
    if job.status != 202:
        _say(f"poisson init: {job.sentence()}")
        return None
    job_name = job.body["name"]
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        held = lab.get(f"/jobs/{job_name}")
        if held.ok and held.body.get("status") in ("done", "stopped", "failed"):
            result = held.body.get("result") or {}
            if held.body["status"] == "done" and isinstance(result.get("proposal"), dict):
                return result["proposal"]
            _say("poisson init: the repo could not be read.")
            return None
        time.sleep(0.2)
    _say("poisson init: the repo's read did not end in time.")
    return None


EXISTING_HEAD = "poisson.toml is already here and no person has accepted it as it stands. accept it block by block:"
EXISTING_ACCEPTED = "up to date  poisson.toml is accepted as it stands"
EXISTING_LEFT = "nothing was written. poisson.toml is accepted once each block shown is accepted."
EXISTING_PIPED = "nothing was written: the file's blocks are accepted at a terminal. run poisson init there."


def _existing(folder: str) -> str | None:
    """The text of the setup file the folder already holds, or `None` when it holds none."""
    try:
        return (Path(folder) / "poisson.toml").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def wrote_lines(text: str) -> list[str]:
    """What is said once a setup file is written: that it is, and, where no installed package
    provides the instrumentor its `[capture]` names, the command that installs the one that does."""
    import tomllib

    from poisson_labs.server import _runs as runs

    try:
        missing = runs.capture_missing(tomllib.loads(text))
    except Exception:  # noqa: BLE001 - the plan made next says it too, and the file is written
        missing = None
    return [WROTE, *([CAPTURE_PACKAGE.format(command=missing["next"])] if missing is not None and missing["next"] else [])]


def _accept_existing(lab: lab_client.Lab, system: str) -> int:
    """`poisson init` in a folder that already holds a setup file: nothing is proposed. The
    file's own decisions are shown (all four for a file never accepted, only the changed ones
    for a file changed since), each needs `a`, and the file is then accepted as it stands. No
    plan is made: accepting a file and deciding to run something are two steps."""
    held = lab.get(f"/systems/{system}/setup")
    if not held.ok:
        _say(f"poisson init: {held.sentence()}")
        return 1
    if not _unaccepted_system(lab, system):
        _say(EXISTING_ACCEPTED)
        return 0
    try:
        text = _walk_system(lab, system, command="poisson init", head=EXISTING_HEAD)
    except Ended:
        text = None
    if text is None:
        _say()
        _say(EXISTING_LEFT)
        return 0
    wrote = lab.put(f"/systems/{system}/setup", {"text": text, **lab.decided_by()})
    if not wrote.ok:
        _say(f"poisson init: {wrote.sentence()}")
        for problem in (wrote.body or {}).get("problems") or []:
            _say(f"  line {problem.get('line')}  {problem.get('sentence')}")
        return 1
    _say()
    for line in wrote_lines(text):
        _say(line)
    return 0


def init(folder: str) -> int:
    existing = _existing(folder)
    if not at_terminal() and existing is not None:
        # The file that is there is printed, with what the repo shows for each block, and nothing
        # is written or sent: a block is accepted at a terminal.
        from poisson_labs import setup as f9

        sys.stdout.write(existing if existing.endswith("\n") else existing + "\n")
        for index, block in enumerate(f9.propose(folder)["blocks"], start=1):
            _say()
            _say(f" {index} of 4  {TITLES[block['block']]}")
            _evidence(block)
        _say()
        _say(EXISTING_PIPED)
        return 0
    if not at_terminal():
        # With input not a terminal it prints the proposal and writes nothing.
        from poisson_labs import setup as f9
        from poisson_labs.setup import _must_refuse as must_refuse

        proposal = f9.propose(folder)
        sys.stdout.write(proposal["text"])
        for index, block in enumerate(proposal["blocks"], start=1):
            _say()
            _say(f" {index} of 4  {TITLES[block['block']]}")
            _evidence(block)
            if block["block"] == "outcomes" and must_refuse.to_ask(proposal["text"]):
                _say(f"    {must_refuse.AT_A_TERMINAL}")
        entries = _entries(proposal)
        if entries:
            _say()
            _say_entries(entries)
            _say(CHOOSE_PIPED)
        elif _missing(proposal["blocks"]):
            _say()
            _say_missing(CANNOT_WRITE, _missing(proposal["blocks"]), replies=_replies(proposal["blocks"]),
                         add=first_rule.to_copy(proposal["text"]) if first_rule.needed(proposal) else ())
        _say()
        _say("nothing was written: the blocks are accepted at a terminal. run poisson init there.")
        return 0
    lab = lab_client.started("cli", tell=lambda line: _say(f"poisson init: {line}"))
    if lab is None:
        _say(NO_SERVER)
        return 1
    made = lab.post("/systems", {"dir": folder})
    if not made.ok:
        _say(f"poisson init: {made.sentence()}")
        return 1
    name = made.body["name"]
    if existing is not None:
        return _accept_existing(lab, name)
    proposal = _proposal(lab, name)
    if proposal is None:
        return 1
    try:
        proposal = _chosen_entry(folder, proposal)
    except Ended:
        _say()
        _say("nothing was written. poisson.toml is written once its entry is chosen and all four blocks are accepted.")
        return 0
    from poisson_labs.setup import _must_refuse as must_refuse

    blocks = {b["block"]: b for b in proposal["blocks"]}
    text = proposal["text"]
    parts = split_blocks(text)
    accepted: list[str] = []
    left: list[str] = []
    cap: str | None = None
    all_rest = False
    # A read that left out a part no setup file loads without says so before any block is asked
    # about: the blocks can still be looked at and edited, and the file is written only once
    # the part is there.
    missing = _missing(proposal["blocks"])
    ask_first_rule = first_rule.needed(proposal)
    if ask_first_rule:
        missing.remove("success")       # asked for at its block, so it is not missing
    if missing:
        _say()
        _say_missing(CANNOT_WRITE, missing, replies=_replies(proposal["blocks"]))
    try:
        for index, name_ in enumerate(BLOCKS, start=1):
            if name_ == "cap" and not left:
                # Before the cap is asked for, the text as it stands is held to the loader a
                # run uses. A text it refuses is never written, so no cap is asked for it.
                problems = _check_problems(lab, name, unmarked(text))
                if problems:
                    _say()
                    _say_missing(CANNOT_WRITE_STILL, _missing_now(missing, problems, edited=text != proposal["text"]), problems,
                                 replies=_replies(proposal["blocks"]))
                    _say()
                    _say("nothing was written. run poisson init again once it is there.")
                    return 1
            if name_ == "outcomes" and ask_first_rule:
                _title(index, name_)
                phrase = _first_rule_line()
                copied = first_rule.to_copy(text)
                text = first_rule.begun(text, phrase)
                parts = split_blocks(text)
                _say_block(name_, [one for one in parts[name_] if one], {**blocks[name_], "not_found": []})
                if not phrase:
                    _say(f"  {first_rule.UNDER}")
                    _say()
                    for one in copied:
                        _say(f"    {one}" if one else "")
            elif name_ == "outcomes" and (asked := must_refuse.to_ask(text)):
                _title(index, name_)
                text = must_refuse.begun(text, _must_be_refused(asked)) or text
                parts = split_blocks(text)
                _say()
                _say_block(name_, [one for one in parts[name_] if one], blocks[name_])
            else:
                _show_block(index, name_, blocks[name_]["key_lines"], blocks[name_])
            while True:
                if all_rest:
                    choice = "a"            # `A` accepts what remains, and stops at the cap to ask for it
                else:
                    _say(KEYS_LINE)
                    choice = key("aesA")
                    if choice == "A":
                        all_rest = True
                        choice = "a"
                    elif choice == "":
                        raise Ended             # the end of input: no key will come
                    elif choice == "\n":
                        continue
                if choice == "e":
                    new = edited("\n".join(parts[name_]) + "\n")
                    if new is not None:
                        text = put_back(text, name_, new)
                        parts = split_blocks(text)
                        _show_block(index, name_, parts[name_], None)
                    continue
                if choice == "s":
                    left.append(name_)
                    _say(f"  skipped  {TITLES[name_]}")
                    break
                if name_ == "cap":
                    cap = typed_cap()
                accepted.append(name_)
                break
    except Ended:
        left = [b for b in BLOCKS if b not in accepted]
    if left:
        # A skipped block at first setup leaves no file.
        _say()
        _say("nothing was written. poisson.toml is written once all four blocks are accepted.")
        _say("left  " + ", ".join(TITLES[b] for b in left))
        return 0
    assert cap is not None
    final = with_cap(unmarked(text), cap)
    wrote = lab.put(f"/systems/{name}/setup", {"text": final, **lab.decided_by()})
    if not wrote.ok:
        _say(f"poisson init: {wrote.sentence()}")
        for problem in (wrote.body or {}).get("problems") or []:
            _say(f"  line {problem.get('line')}  {problem.get('sentence')}")
        return 1
    _say()
    for line in wrote_lines(final):
        _say(line)
    plan = lab.post(f"/systems/{name}/plans", {"kind": "smoke"})
    if plan.status == 201:
        lab, made = _with_keys(lab, plan.body, "poisson init")
        if lab is None:
            return 1
        _plan_lines(made)
        return _first_conversation(lab, made, folder)
    return 0


OPENED = "The dashboard is open in your browser at that address. Run a baseline there, or with poisson, then /plan baseline."
NOT_OPENED = "No browser could be opened on this machine. The dashboard is at that address."


#: The reasons a plan waits whose own next step is said as the command ends.
SAYS_ITS_NEXT = ("over_cap", "cap_under_hold", "capture_missing", "key_missing", "tool_missing", "prove_refused", "old_commit_unknown",
                 "baseline_too_small", "no_baseline")
#: What a plan waits for whose next step is another program's command: the plan made is the one to
#: approve after it.
AFTER_IT = ("capture_missing",)
#: The reasons `poisson approve` can still start the plan made after: it asks for the file, the cap
#: and the servers itself, and looks at the plan again once a key or a package is there.
STILL_APPROVED = ("setup_unaccepted", "no_cap", "hosts_unagreed", "key_missing", "capture_missing")
#: The next step where the plan names none and is held back for anything else: that plan stays held
#: back whatever is put right, so another one is made.
PUT_RIGHT = "put that right, then poisson, then /plan smoke"


#: The end of `poisson init` where the file it wrote is not committed: a change is measured from a
#: commit, and a file that no commit has is in every diff until then.
COMMIT_IT = "next  commit poisson.toml, then poisson"


def _not_committed(folder: str) -> bool:
    """Whether the folder is a git checkout whose HEAD does not hold its `poisson.toml` as it stands."""
    from poisson_labs.server import _tools as tools

    here = Path(folder)
    return tools.is_checkout(here) and bool(tools.git(here, "status", "--porcelain", "--untracked-files=normal", "--", "poisson.toml"))


def _first_conversation(lab: lab_client.Lab, plan: dict[str, Any], folder: str) -> int:
    """After `poisson init` writes the file: the plan for one conversation is asked about here,
    at the terminal the four blocks were accepted at. Only `y` starts it; its line is followed
    to its end, and the dashboard is then opened once on the system's changes, through a
    one-time code that goes to the browser alone. A plan that is not ready says why and what to
    do next, and asks nothing; one not started stays, to be approved later."""
    later = f"next  poisson approve {plan['name']}"
    if not plan.get("ready"):
        held = plan.get("not_ready") or {}
        _say(f"not ready  {held.get('sentence') or ''}")
        step = held.get("next") if isinstance(held.get("next"), str) and held["next"] else None
        if step is None and held.get("reason") in STILL_APPROVED:
            _say(later)
        else:
            _say(f"next       {in_chat(step or PUT_RIGHT)}")
        if step is not None and held.get("reason") in AFTER_IT:
            _say(f"then       poisson approve {plan['name']}")
        return 0
    sys.stdout.write(RUN_IT)
    sys.stdout.flush()
    if key(None) != "y":
        _say()
        _say("not started.")
        _say(later)
        return 0
    _say()
    started = _start(lab, plan["name"])
    if started.status != 202 or not isinstance(started.body, dict):
        _say(f"poisson init: {started.sentence()}")
        return 1
    job = started.body.get("name")
    _say(f"started  {job} · it runs on the lab's local server")
    code = _follow(lab, job, ends=False)
    held = lab.get(f"/jobs/{job}")
    if code != 0 or not held.ok or not isinstance(held.body, dict) or held.body.get("status") != "done":
        return code
    plain, opened = lab_client.open_page(lab, f"/{plan['system']}/changes")
    if plain is not None:
        _say(f"{'open':<10}  {plain}")
        _say(f"{'':<10}  {OPENED if opened else NOT_OPENED}")
    if _not_committed(folder):
        _say(COMMIT_IT)
    return 0


# --- poisson setup --------------------------------------------------------------------------------


def _system_name(folder: str) -> str | None:
    try:
        with open(os.path.join(folder, "poisson.toml"), "rb") as handle:
            held = tomllib.loads(handle.read().decode("utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None
    system = held.get("system") if isinstance(held.get("system"), dict) else {}
    return system.get("name") if isinstance(system.get("name"), str) else None


def _change(index: int, total: int, change: dict[str, Any]) -> None:
    _say()
    label = "changes what your results mean" if change.get("alters") == "meaning" else "changes the map"
    _say(f" {index} of {total}  {label}")
    if change.get("hunk") is None:
        _say("  Poisson could not place this change in poisson.toml as it is now.")
    else:
        for one in str(change["hunk"]).splitlines():
            _say(f"  {one}")
    for found in change.get("evidence") or []:
        shown = found["value"] if isinstance(found["value"], str) else found["value"].get("id") \
            if isinstance(found["value"], dict) else found["value"]
        _say(f"    {', '.join(found.get('cited') or []) or '-'}  {shown}")


def setup(folder: str) -> int:
    if not os.path.isfile(os.path.join(folder, "poisson.toml")):
        _say(f"{NOT_HERE}: this folder has not been set up for Poisson.")
        _say("next  poisson init")
        return 1
    lab = lab_client.started("cli", tell=lambda line: _say(f"poisson setup: {line}"))
    if lab is None:
        _say(NO_SERVER)
        return 1
    name = lab.system_of(folder)
    if name is None:
        if not at_terminal():
            _say("this folder is not yet a system of the lab. run poisson setup at a terminal to register it.")
            return 0
        made = lab.post("/systems", {"dir": folder})
        if not made.ok:
            _say(f"poisson setup: {made.sentence()}")
            return 1
        name = made.body["name"]
    page = lab.get(f"/systems/{name}/setup/changes")
    if not page.ok:
        _say(f"poisson setup: {page.sentence()}")
        return 1
    applied, items = page.body.get("applied") or [], page.body.get("items") or []
    looked = time.strftime("%H:%M:%S", time.localtime())
    if applied:
        _say(f"applied  {len(applied)} change{'s' if len(applied) != 1 else ''} that only moved a cited line")
    if not items:
        _say(f"{UP_TO_DATE}  · looked {looked}")
        return 0
    if not at_terminal():
        for index, change in enumerate(items, start=1):
            _change(index, len(items), change)
        _say()
        _say("nothing was written: changes are accepted at a terminal. run poisson setup there.")
        return 0
    from poisson_labs.setup import _must_refuse as must_refuse

    all_rest = False
    # The file these changes were read against, by its digest: an accept names it, so a file
    # that has changed since is refused and nothing is written.
    shown = file_shown(lab, name)
    listed = file_text(lab, name)
    for index, change in enumerate(items, start=1):
        _change(index, len(items), change)
        while True:
            if all_rest:
                choice = "a"
            else:
                _say(KEYS_LINE)
                try:
                    choice = key("aesA")
                except KeyboardInterrupt:
                    raise
                if choice == "A":
                    all_rest, choice = True, "a"
                elif choice in ("", "\n"):
                    _say("nothing more was written.")
                    return 0
            if choice == "e":
                edited_file = os.path.join(folder, "poisson.toml")
                editor = editors.command()
                if editor is None:
                    _say("  no editor: set $EDITOR, or edit poisson.toml yourself. this change stays pending.")
                else:
                    subprocess.run([*editor, edited_file], check=False)  # noqa: S603
                    _say("  edited by hand. this change stays pending until the next look.")
                break
            if choice == "s":
                done = lab.post(f"/systems/{name}/setup/changes/{change['id']}/skip", lab.decided_by())
                _say("  skipped" if done.ok else f"  {done.sentence()}")
                break
            if change.get("hunk") is None:
                _say("  this change cannot be accepted as the file is now: skip it, or edit poisson.toml.")
                all_rest = False
                continue
            asked = must_refuse.to_ask_of(change, listed, lambda: file_text(lab, name))
            try:
                refused = {"must_be_refused": _must_be_refused(asked)} if asked else {}
            except Ended:
                _say()
                _say("nothing more was written.")
                return 0
            done = lab.post(f"/systems/{name}/setup/changes/{change['id']}/accept", {**lab.decided_by(), **file_named(shown), **refused})
            if not done.ok:
                for line in accept_refused(done):
                    _say(f"  {line}" if not line.startswith("next  ") else line)
                if accept_ends(done):
                    _say("nothing more was written.")
                    return 1
                break
            _say("  accepted · wrote poisson.toml")
            shown = file_shown(lab, name)       # the file this command has just written
            break
    return 0


def file_shown(lab: lab_client.Lab, system: Any) -> str | None:
    """The digest of a system's setup file as the server reads it now, or `None` when it could
    not be read."""
    held = lab.get(f"/systems/{system}/setup")
    if not held.ok or not isinstance(held.body, dict) or not isinstance(held.body.get("text"), str):
        return None
    return _document_digest(held.body)


def file_text(lab: lab_client.Lab, system: Any) -> str | None:
    """A system's setup file as the server reads it now, or `None` when it could not be read."""
    held = lab.get(f"/systems/{system}/setup")
    text = held.body.get("text") if held.ok and isinstance(held.body, dict) else None
    return text if isinstance(text, str) else None


def file_named(shown: str | None) -> dict[str, Any]:
    """What an accept of one change sends beside who decided: the file the change was shown
    against, by its digest, when it could be read."""
    return {"setup_sha256": shown} if shown is not None else {}


def accept_ends(reply: Any) -> bool:
    """Whether a refused accept of one change ends the look at the changes: the file is not
    accepted as it stands, or is no longer the file the changes were read against, so no other
    change shown can be accepted either."""
    return isinstance(reply.body, dict) and reply.body.get("reason") in ("setup_unaccepted", "setup_changed")


def accept_refused(reply: Any) -> list[str]:
    """The lines a refused accept of one change says: the server's sentence, then the command it
    names (`poisson approve` of the plan that waits on the file), when it names one."""
    lines = [reply.sentence()]
    step = reply.body.get("next") if isinstance(reply.body, dict) else None
    if isinstance(step, str) and step:
        lines.append(f"next  {step}")
    return lines


# --- poisson approve ------------------------------------------------------------------------------


def plan_lines(plan: dict[str, Any], *, shown_by: str = "cli") -> list[str]:
    """The plan as the chat shows it, every figure the plan's own: how many conversations, the
    estimate and the cap, the smallest change it could catch, and who planned it, the coding
    agent's declared name shown as data. The chat's `/plan` shows the same lines."""
    from poisson_labs import words
    from poisson_labs.words import _measure as measures
    from poisson_labs.words import _plan as plan_words

    out: list[str] = []
    if plan.get("kind") == "demo_recording":
        # A demo recording's plan has lines of its own, the words layer's: the plan line, one row
        # for each thing the plan says, and what was run.
        answer = words.plan(plan)
        out += [f" plan      {line.text}" if index == 0 else f"           {line.text}" for index, line in enumerate(answer.lines)]
        out += [f"           {row.label:<9} {' '.join(row.values)}" for row in answer.rows]
        if answer.ran:
            out.append(f"           ran       {answer.ran}")
        return out
    # A smoke that names no scenario runs one, and says which it is.
    covers = plan.get("scenarios") or (plan.get("covers") if plan.get("kind") == "smoke" else None)
    if covers:
        which = ", ".join(covers)
    elif not plan_words.for_reach(plan):
        which = "every scenario the baseline ran" if plan_words.never_ran(plan) else "all scenarios"
    elif plan.get("kind") == "experiment" and isinstance(plan.get("from_node"), str):
        # A kept plan that leaves out one whose reach is not known does not say such scenarios are in it.
        alone = any(isinstance(one, dict) and one.get("outcome") == "unknown" for one in plan["leaves_out"])
        which = f"the scenarios that reach {_printable(plan['from_node'])}{'' if alone else ' or whose reach is not known'}"
    else:
        # The smaller comparison.
        which = "the scenarios reached or not known"
    out.append(f" plan      {plan.get('name')} · {plan.get('kind')} of {plan.get('system')} · {which}")
    episodes = plan.get("episodes")
    size = f"{words.fmt('count', episodes)} conversation{'' if episodes == 1 else 's'}" \
        if isinstance(episodes, int) and not isinstance(episodes, bool) else "conversations not known"
    if plan.get("kind") == "compare":
        size += ", on the same scenarios and seeds as the baseline" if plan.get("same_conversations") is True else ""
    # A plan with no cap shows no cap figure: a `cap` row says so, whatever the cost shows.
    cap = f" · cap {words.fmt('money', plan['cap_usd'])}" if isinstance(plan.get("cap_usd"), str) else ""
    if isinstance(plan.get("estimate_usd"), str):
        out.append(f"           {size} · estimate {words.fmt('money', plan['estimate_usd'])}{cap}")
    else:
        out.append(f"           {size} · not priced{cap}")
    out += _plan_rows(plan)
    measured = measures.row(plan)
    if measured is not None:
        out.append(f"           measured  {measured}")
    # Every host the run calls, by name, under the measured row, which follows the calls row.
    hosts = [host for host in plan.get("hosts") or [] if isinstance(host, dict)]
    if hosts:
        out.append(f"           hosts     {', '.join(str(host.get('name')) for host in hosts)}")
    if not cap:
        out.append(f"           cap       {NO_CAP}")
    if any(host.get("for") == "tool" for host in hosts):
        out.append("           cap       The cap counts model calls; your agent's own tool hosts are not counted.")
    for said in plan.get("says") or []:
        if isinstance(said, str) and said.startswith(CAP_HELD_START):
            out.append(f"           cap       {said}")
    # The price the setup file gives, for a run whose calls are priced from it.
    for said in plan.get("says") or []:
        if isinstance(said, str) and said.startswith(FILE_PRICE_START):
            out.append(f"           price     {said}")
    for said in plan.get("says") or []:
        if isinstance(said, str) and said.startswith("The agent's processes are given "):
            out.append(f"           agent     {said}")
    # The size of a baseline nobody chose one for.
    for said in plan.get("says") or []:
        if isinstance(said, str) and SIZED_END in said:
            out.append(f"           size      {said}")
    # A baseline of a working tree with uncommitted edits, and a comparison whose baseline already
    # ran them: said before anything starts.
    for said in plan.get("says") or []:
        if isinstance(said, str) and said.startswith((UNCOMMITTED_START, SAME_CODE_START)):
            out.append(f"           edits     {said}")
    # Where a key goes beyond a provider's own address, once agreed, and the file one is read from.
    for said in plan.get("says") or []:
        if isinstance(said, str) and (AGREED_LINE.search(said) or ENV_FILE_LINE.search(said)):
            out.append(f"           keys      {said}")
    design = (plan.get("sweep") or {}).get("design_mde") if isinstance(plan.get("sweep"), dict) else None
    mde = design.get("mde") if isinstance(design, dict) else None
    if isinstance(mde, (int, float)) and not isinstance(mde, bool) and mde > 0:
        out.append(f"           can see   a change of about {words.points_up(float(mde))} points")
    else:
        out.append("           can see   not known before it runs")
    if plan.get("made_by") == "mcp":
        name = plan.get("made_by_name")
        shown = "".join(ch for ch in name if ch.isprintable()) if isinstance(name, str) and name else "your coding agent"
        out.append(f"           planned by {shown}")
    elif plan.get("made_by") in PLANNED_BY and plan.get("made_by") != shown_by:
        # A plan another client made says which; one made by the client showing it says nothing.
        out.append(f"           planned by {PLANNED_BY[plan['made_by']]}")
    where = WHERE.get(plan.get("where")) if isinstance(plan.get("where"), str) else None
    if where is not None:
        out.append(f"           where     {where}")
    if plan.get("ran"):
        out.append(f"           ran       {plan['ran']}")
    return out


#: The plan block's own rows: what each side holds, what is compared or simulated, what is left
#: out, and what the run calls. Each figure and name is the plan's own.
WHERE = {"this_machine": "this machine", "own_cloud": "your own cloud"}
CALLS = "the system's model, the simulated customer's model"
CALLS_RECORDED = "recorded replies: no key is used and no model is called"


def _printable(value: Any) -> str:
    return "".join(ch for ch in str(value) if ch.isprintable())


def _plan_rows(plan: dict[str, Any]) -> list[str]:
    from poisson_labs import words
    from poisson_labs.words import _plan as said
    from poisson_labs.words._refs import Names

    shown = _printable

    def things(n: int, one: str, many: str) -> str:
        return f"{words.fmt('count', n)} {one if n == 1 else many}"

    out: list[str] = []
    kind = plan.get("kind")
    episodes = plan.get("episodes")
    whole = isinstance(episodes, int) and not isinstance(episodes, bool)
    covers = plan.get("covers") if isinstance(plan.get("covers"), list) else []
    sweep = plan.get("sweep") if isinstance(plan.get("sweep"), dict) else {}
    each = (sweep.get("plan") or {}).get("replicates") if isinstance(sweep.get("plan"), dict) else None
    each = each if isinstance(each, int) and not isinstance(each, bool) and each > 0 else None
    if kind == "compare":
        if whole:
            side = things(episodes, "conversation", "conversations")
            if covers:
                side += f": {things(len(covers), 'scenario', 'scenarios')}" + (f", {words.fmt('count', each)} each" if each is not None else "")
            out.append(f"           per side  {side}")
        arm = plan.get("arm") if isinstance(plan.get("arm"), dict) else {}
        change = {"working_tree": "your working tree", "ref": shown(arm.get("ref")), "model": f"the model {shown(arm.get('model'))}",
                  "local": f"the model {shown(arm.get('model'))}"}.get(str(arm.get("kind")), "your working tree")
        against = (plan.get("does") or {}).get("against") if isinstance(plan.get("does"), dict) else None
        compares = f"{change} against {shown(against) if isinstance(against, str) and against else 'the baseline'}"
        if isinstance(plan.get("from_node"), str) and plan["from_node"]:
            compares += f", from {shown(plan['from_node'])}"
        out.append(f"           compares  {compares}")
    elif kind == "baseline" and covers and each is not None:
        out.append(f"           simulates {'every scenario' if not plan.get('scenarios') else things(len(covers), 'scenario', 'scenarios')}, "
                   f"{words.fmt('count', each)} {'time' if each == 1 else 'times'} each")
    # What the plan leaves out, or what recorded runs did not show and it covers all the same.
    # Where a person named the scenarios, the plan's first line names them.
    part = plan.get("from_node") if isinstance(plan.get("from_node"), str) else None
    reach = None if plan.get("scenarios") else said.reach_line(plan, said.IN_CHAT, part=None if part is None else shown(part))
    if reach is not None:
        out.append(f"           {'leaves out' if said.for_reach(plan) else 'not seen '} {reach}")
    # And the ones the baseline never ran, each by name, with the way to have them compared too.
    new = said.never_ran(plan)
    if new:
        out.append(f"           leaves out {said.never_ran_line(new, Names(True))}")
        out.append(f"           to add    {said.to_compare_it(len(new))}")
    recorded = plan.get("calls") == "recorded replies" or said.RECORDED in (plan.get("says") or [])
    out.append(f"           calls     {CALLS_RECORDED if recorded else CALLS}")
    return out


def _plan_lines(plan: dict[str, Any]) -> None:
    for one in plan_lines(plan):
        _say(one)


def _unaccepted_system(lab: lab_client.Lab, system: Any) -> bool:
    """Whether a system's setup file, as it stands now, is one no person accepted."""
    return _setup_as_it_stands(lab, system)[0]


def _document_digest(document: dict[str, Any]) -> str:
    """The digest of the setup file a setup read answered with: the server's own, of the
    file's bytes."""
    import hashlib

    digest = document.get("sha256")
    return digest if isinstance(digest, str) else hashlib.sha256(str(document.get("text") or "").encode("utf-8")).hexdigest()


def _setup_as_it_stands(lab: lab_client.Lab, system: Any) -> tuple[bool, str | None]:
    """Whether a system's setup file, as it stands now, is one no person accepted (never
    accepted, changed since, holding a `# confirm` marker, or holding no cap), and the file's
    digest (`None` when the file could not be read). A plan made before the file changed does
    not know, so the file is read again here.

    Both come from the server, which reads a person's accept in the lab's home: the file is
    accepted as it stands only when its digest is the one the home holds as accepted. Nothing
    in the checkout is asked. The checkout's own records can arrive with a repository or be
    rewritten by it, and say nothing of what a person on this machine accepted."""
    held = lab.get(f"/systems/{system}/setup")
    if not held.ok or not isinstance(held.body, dict) or not isinstance(held.body.get("text"), str):
        return False, None
    text = held.body["text"]
    digest = _document_digest(held.body)
    if held.body.get("accepted_at") is None or _MARKER.search(text) or not _has_cap(text):
        return True, digest
    return held.body.get("accepted_sha256") != digest, digest


def accepted_text(folder: Any, document: dict[str, Any]) -> str | None:
    """The setup file as a person last accepted it, for a walk to show what changed since, or
    `None` when every block is to be shown. The text is the checkout's copy,
    `.poisson/lab/accepted.toml`, and it is used only when its digest is the one the server
    says the lab's home holds as accepted (`accepted_sha256`). A copy that is anything else,
    one a repository brought or changed with its file, is not what a person accepted, and a
    walk against it would show less than they have to see."""
    import hashlib

    digest = document.get("accepted_sha256")
    if folder is None or document.get("accepted_at") is None or not isinstance(digest, str):
        return None
    try:
        data = (Path(folder) / ".poisson" / "lab" / "accepted.toml").read_bytes()
    except OSError:
        return None
    if hashlib.sha256(data).hexdigest() != digest:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


UNACCEPTED_HEAD = "poisson.toml has not been accepted by a person as it stands. accept these first:"
#: The plan's lines about keys, as the server writes them: an agreed `[[hosts]]` row, and the
#: line of `.env` a key is read from.
#: What the plan's line on a size Prove gave holds, and how its line about uncommitted edits starts
#: (the server's, `server/_runs.py`).
SIZED_END = " conversations for each scenario, the number Prove asks for to see a change of "
UNCOMMITTED_START = "It runs your working tree, which has uncommitted changes in "
#: How a comparison's line starts when its baseline already ran the tree's uncommitted edits.
SAME_CODE_START = "The baseline ran this same code: "
#: How a plan's line starts when a coding agent asked for a cap above the setup file's.
CAP_HELD_START = "The cap asked for, "
#: How a plan's line starts when the setup file gives the price of the system's model.
FILE_PRICE_START = "The price of the system's model is poisson.toml's, "
AGREED_LINE = re.compile(r": agreed \d{4}-\d{2}-\d{2}\.$")
ENV_FILE_LINE = re.compile(r" is read from \.env, line \d+\.$")
#: A plan held back for a `[[hosts]]` row no person has agreed to: what is shown, and the one
#: question. Only `y` agrees.
HOSTS_HEAD = "poisson.toml would send a key to an address nobody has agreed to:"
SEND_THEM = "Send them? [y/N] "
HOSTS_NOT_AT_TERMINAL = "nothing was agreed: an address a key is sent to is agreed to at a terminal. run poisson approve there."
HOSTS_NOT_AGREED = "nothing was agreed and nothing was started."
SETUP_CHANGED = "poisson.toml is not the file this plan was made from. plan again."
AGREED = "agreed  the plan below says where each key goes"


def _agree_hosts(lab: lab_client.Lab, plan: dict[str, Any], *, terminal: bool, digest: str) -> dict[str, Any] | None:
    """A plan held back because its run would send a key where no person has agreed it may go:
    each such row is shown, one question is asked, and on `y` those rows are agreed for the
    file the plan was made from, and the plan made again. Gives the new plan, or `None` when
    nothing was agreed or the plan could not be made again (which is then said).

    `digest` is that file's: the accepted file this command checked before it asked. The
    agreement is sent with it, and the server refuses it for a file that has changed since,
    so a `y` here never accepts a text nobody was shown."""
    from poisson_labs.server import _setup as setups

    held_back = plan.get("not_ready") or {}
    rows = [row for row in held_back.get("hosts") or [] if isinstance(row, dict)]
    _say()
    _say(HOSTS_HEAD)
    for row in rows:
        _say(f"  {setups.ask_sentence(row)}")
    if not terminal:
        _say(HOSTS_NOT_AT_TERMINAL)
        return None
    sys.stdout.write(SEND_THEM)
    sys.stdout.flush()
    if key(None) != "y":
        _say()
        _say(HOSTS_NOT_AGREED)
        return None
    _say()
    held = lab.get(f"/systems/{plan['system']}/setup")
    if not held.ok or not isinstance(held.body, dict) or not isinstance(held.body.get("text"), str):
        _say(f"poisson approve: {held.sentence()}")
        return None
    wrote = lab.put(f"/systems/{plan['system']}/setup", {"text": held.body["text"], "agreed_hosts": rows, "setup_sha256": digest,
                                                         **lab.decided_by()})
    if not wrote.ok:
        _say(f"poisson approve: {wrote.sentence()}")
        return None
    _say(AGREED)
    revised = lab.post(f"/plans/{plan['name']}/revise", {})
    if revised.status != 201:
        _say(f"poisson approve: {revised.sentence()}")
        return None
    return revised.body  # type: ignore[no-any-return]
#: Who planned it, for a plan another client than a coding agent made (`made_by`).
PLANNED_BY = {"dashboard": "the dashboard", "chat": "the chat", "action": "the GitHub action"}


def _walk(lab: lab_client.Lab, plan: dict[str, Any]) -> str | None:
    """The decisions a person must accept before this plan, then the text to send.
    `None` when the walk ended with nothing sent."""
    return _walk_system(lab, plan["system"], command="poisson approve", head=UNACCEPTED_HEAD)


def _walk_system(lab: lab_client.Lab, system: str, *, command: str, head: str) -> str | None:
    """The decisions of a system's setup file that a person has not accepted as they stand,
    each shown and asked about, then the text to send. `None` when the walk ended with nothing
    to send."""
    held = lab.get(f"/systems/{system}/setup")
    if not held.ok:
        _say(f"{command}: {held.sentence()}")
        return None
    text = held.body["text"]
    folder = lab.folders().get(system)
    accepted = accepted_text(folder, held.body)
    blocks: dict[str, Any] = {}
    if folder is not None:
        from poisson_labs import setup as f9

        blocks = {b["block"]: b for b in f9.propose(str(folder))["blocks"]}
    now = split_blocks(text)
    has_cap = _has_cap(text)
    if accepted is None:
        shown = list(BLOCKS)
        before = None
    else:
        before = split_blocks(accepted)
        shown = [b for b in BLOCKS if now[b] != before[b] or any(_MARKER.search(one) for one in now[b])
                 or (b == "cap" and not has_cap)]
    _say()
    _say(head)
    cap = None
    for index, name in enumerate(shown, start=1):
        diff = None
        if before is not None:
            diff = [one for one in difflib.unified_diff(before[name], now[name], "accepted", "now", lineterm="")][2:]
        _show_block(BLOCKS.index(name) + 1, name, now[name], blocks.get(name), diff=diff)
        if before is None and name in blocks and blocks[name]["key_lines"] and \
                [unmarked(x).rstrip() for x in now[name] if x.strip()] != [unmarked(x).rstrip() for x in blocks[name]["key_lines"]]:
            _say("    the file and the repo's evidence differ in this block")
        _say("  a accept · s or Enter: stop, with nothing written")
        asked = "  accept this block? [a/s] " if plain_lines() else None
        if asked is not None:
            sys.stdout.write(asked)
            sys.stdout.flush()
        if key("as", again=asked) != "a":
            return None
        if name == "cap" and not has_cap:
            cap = typed_cap()
    final = unmarked(text)
    return with_cap(final, cap) if cap is not None else final


def approve_line(args: Sequence[str]) -> tuple[str, str | None]:
    """`poisson approve`'s words: one plan's name, then `--cap AMOUNT` (or `--cap=AMOUNT`) or
    nothing. The amount is dollars, written as digits with at most six decimal places."""
    words = list(args)
    if not words or words[0].startswith("-"):
        raise WrongLine(f"poisson approve: give one plan's name. usage: {USAGE['approve']}")
    name, rest = words[0], words[1:]
    if rest and rest[0].startswith("--cap="):
        rest = ["--cap", rest[0].split("=", 1)[1], *rest[1:]]
    if not rest:
        return name, None
    if len(rest) == 2 and rest[0] == "--cap" and MONEY.match(rest[1]):
        return name, rest[1]
    raise WrongLine(f"poisson approve: after the plan's name, only --cap and an amount in dollars. usage: {USAGE['approve']}")


def _typed_cap(text: str) -> str | None:
    """The cap of a setup file's text as the server reads it, however TOML lets `[cap] usd` be
    written, or `None` where the server reads no cap."""
    return _read_as_the_server_does(text).cap_usd


def _with_keys(lab: lab_client.Lab, plan: dict[str, Any], command: str) -> tuple[lab_client.Lab | None, dict[str, Any]]:
    """A plan that waits for a key this shell has and the running server, started before it was set,
    does not: the server is started again with it, one line says so, and the same plan is read
    again. Any other plan is given back as it is. No lab when the server did not come back, which
    is said."""
    held = plan.get("not_ready") if isinstance(plan.get("not_ready"), dict) else {}
    if held.get("reason") != "key_missing" or plan.get("job") is not None:
        return lab, plan
    again = lab_client.with_keys(lab, [one for one in held.get("names") or [] if isinstance(one, str)],
                                 tell=lambda line: _say(f"{command}: {line}"))
    if again is None:
        _say(NO_SERVER)
        return None, plan
    if again is lab:
        return lab, plan
    read = again.get(f"/plans/{plan['name']}")
    return again, read.body if read.ok else plan


def approve(name: str, cap: str | None = None) -> int:
    lab = lab_client.started("cli", tell=lambda line: _say(f"poisson approve: {line}"))
    if lab is None:
        _say(NO_SERVER)
        return 1
    found = lab.get(f"/plans/{name}")
    if not found.ok:
        _say(f"poisson approve: {found.sentence()}")
        if isinstance(found.body, dict) and isinstance(found.body.get("next"), str) and found.body["next"]:
            _say(f"next  {in_chat(found.body['next'])}")
        return 1
    plan = found.body
    lab, plan = _with_keys(lab, plan, "poisson approve")
    if lab is None:
        return 1
    terminal = at_terminal()
    if cap is not None and not terminal:
        # A cap is raised by a person, at a terminal: a script or a coding agent's shell sends none.
        _say("poisson approve: a cap is given at a terminal, by a person. nothing was sent.")
        return 1
    reason = (plan.get("not_ready") or {}).get("reason")
    #: The digest of the accepted file the plan in hand was made from, once that is known.
    stands: str | None = None
    if reason in (None, "no_cap", "hosts_unagreed") and plan.get("job") is None:
        unaccepted, digest = _setup_as_it_stands(lab, plan.get("system"))
        if unaccepted:
            # The file changed after the plan was made, or it holds no cap, which is asked for
            # in the walk: the file is walked before any question, the one about where its
            # keys are sent included. A plan with no cap is refused for that first, and this
            # command is the step it names.
            reason = "setup_unaccepted"
        else:
            stands = digest
    if reason != "setup_unaccepted" or not terminal:
        # At a terminal, a file no person accepted is walked first, and the plan made again after
        # it is the one shown.
        _plan_lines(plan)
    if reason == "setup_unaccepted":
        if not terminal:
            _say("poisson.toml has not been accepted by a person as it stands. run poisson approve at a terminal.")
            return 1
        try:
            text = _walk(lab, plan)
        except Ended:
            text = None
        if text is None:
            _say("nothing was written and nothing was started.")
            return 1
        wrote = lab.put(f"/systems/{plan['system']}/setup", {"text": text, **lab.decided_by()})
        if not wrote.ok:
            _say(f"poisson approve: {wrote.sentence()}")
            return 1
        _say(WROTE)
        stands = _document_digest(wrote.body) if isinstance(wrote.body, dict) else None
        # The cap the person just accepted in the file is the cap of the plan made again, whatever
        # cap the plan was first asked for.
        typed = _typed_cap(text)
        revised = lab.post(f"/plans/{plan['name']}/revise", {} if typed is None else {"cap_usd": typed})
        if revised.status != 201:
            _say(f"poisson approve: {revised.sentence()}")
            return 1
        lab, again = _with_keys(lab, revised.body, "poisson approve")
        if lab is None:
            return 1
        # The plan made again after the file was accepted is still the one that client planned:
        # it is shown as planned by whoever made the plan this command was given.
        shown = {**again, "made_by": plan.get("made_by"), "made_by_name": plan.get("made_by_name")}
        plan = again
        _plan_lines(shown)
    if (plan.get("not_ready") or {}).get("reason") == "hosts_unagreed" and plan.get("job") is None:
        # The run would send a key where no person has agreed it may go: asked here, once, and
        # the plan made again after a yes is the one shown and asked about below.
        if stands is None:
            # The plan came held back for the file itself and was not walked here (away from
            # a terminal that is said above), or the file could not be read: looked at now.
            unaccepted, stands = _setup_as_it_stands(lab, plan.get("system"))
            if unaccepted or stands is None:
                _say(f"not ready  {SETUP_CHANGED}")
                return 1
        try:
            agreed = _agree_hosts(lab, plan, terminal=terminal, digest=stands)
        except Ended:
            agreed = None
        if agreed is None:
            return 1
        lab, agreed = _with_keys(lab, agreed, "poisson approve")
        if lab is None:
            return 1
        shown = {**agreed, "made_by": plan.get("made_by"), "made_by_name": plan.get("made_by_name")}
        plan = agreed
        _plan_lines(shown)
    if cap is not None:
        # The cap typed on the command line is the last a person gave: the plan is made again under
        # it, shown, and asked about. It starts only on a y, as every plan does.
        revised = lab.post(f"/plans/{plan['name']}/revise", {"cap_usd": cap})
        if revised.status != 201:
            _say(f"poisson approve: {revised.sentence()}")
            return 1
        lab, again = _with_keys(lab, revised.body, "poisson approve")
        if lab is None:
            return 1
        shown = {**again, "made_by": plan.get("made_by"), "made_by_name": plan.get("made_by_name")}
        plan = again
        _plan_lines(shown)
    while True:
        if not plan.get("ready"):
            from poisson_labs.words import _measure as measures

            held_back = plan.get("not_ready") or {}
            _say(f"not ready  {held_back.get('sentence') or ''}")
            step = measures.smoke_next(held_back) or (held_back.get("next") if held_back.get("reason") in SAYS_ITS_NEXT else None)
            if isinstance(step, str) and step:
                _say(f"next       {in_chat(step)}")
                if held_back.get("reason") in AFTER_IT:
                    _say(f"then       poisson approve {plan['name']}")
            elif not held_back.get("next") and held_back.get("reason") not in STILL_APPROVED:
                _say(f"next       {PUT_RIGHT}")
            return 1
        if not terminal:
            _say(SCRIPT_MODE)
            _say("nothing was started.")
            return 0
        sys.stdout.write(RUN_IT)
        sys.stdout.flush()
        if key(None) != "y":
            _say()
            _say("not started.")
            return 0
        _say()
        started = _start(lab, plan["name"])
        if started.status == 409 and isinstance(started.body, dict) and started.body.get("reason") == "replaced":
            # The plan shown was replaced, so the y was for a plan that is not
            # the one that would start. The new plan is shown and asked about again.
            again = lab.get(f"/plans/{plan['name']}")
            newer = again.body.get("replaced_by") if again.ok and isinstance(again.body, dict) else None
            shown = lab.get(f"/plans/{newer}") if isinstance(newer, str) else None
            if shown is None or not shown.ok or not isinstance(shown.body, dict):
                _say(f"poisson approve: {started.sentence()}")
                return 1
            _say(f"poisson approve: {started.sentence()}")
            plan = shown.body
            _plan_lines(plan)
            continue
        if started.status != 202:
            _say(f"poisson approve: {started.sentence()}")
            if isinstance(started.body, dict) and isinstance(started.body.get("next"), str):
                _say(f"next  {in_chat(started.body['next'])}")
            return 1
        _say(f"started  {started.body.get('name')} · it runs on the lab's local server")
        code = _follow(lab, started.body.get("name"))
        _send_results(lab, plan.get("system"), started.body.get("name"))
        return code


def _send_results(lab: lab_client.Lab, system: Any, job: Any) -> None:
    """Send what waits of the plan's own system to Poisson Cloud, once the run this command followed has
    ended: where the person signed in, turned sending on and said yes for that system's folder, whatever
    folder this was typed in. It changes nothing of what the command said or of its exit code."""
    from urllib.parse import quote

    from poisson_labs import cli
    from poisson_labs.chat import _run as runs

    if lab_client.in_team_container() or not cli._cloud_is_open():
        return
    from poisson_labs.cloud import _send, _system

    try:
        folder = lab.folders().get(system) if isinstance(system, str) else None
        its = None if folder is None else _system.of(Path(os.path.realpath(folder)))
        if its is None or its.name != system or not _send.said_yes(its):
            return
        ended = lab.get(f"/jobs/{quote(str(job), safe='')}", timeout=runs.READ_SECONDS)
        if ended.ok and isinstance(ended.body, dict) and ended.body.get("status") in runs.ENDED:
            _send.send_waiting(_send.Here(its, lab, _send.Voice("cli", _say, lambda question: None)))
    except KeyboardInterrupt:
        _say()                          # the run has ended and was said: only the sending is left
    except OSError:
        pass                            # the local server went away: what waits is sent another time
    except Exception:  # noqa: BLE001 - the run's own answer and exit code stand
        sys.stderr.write(cli.UNEXPECTED)


def _start(lab: lab_client.Lab, name: str) -> Any:
    """The one place a command starts a plan: after a `y` read at that plan's question."""
    return lab.post(f"/plans/{name}/start", lab.decided_by())


def in_chat(step: str) -> str:
    """A next step as it works at a terminal: one of the chat's own commands is typed in the chat."""
    return f"poisson, then {step}" if step.startswith("/") else step


def _next(step: str | None, note: str | None = None) -> list[str]:
    if not step:
        return []
    return [f"{'next':<10}  {in_chat(step)}", *([f"{'':<10}  {note}"] if note else [])]


def _found(lab: lab_client.Lab, job: dict[str, Any]) -> tuple[list[str], list[str]] | None:
    """What a finished run found, as the chat says it: the answer's own lines, then the link to its
    page and what to type next. `None` for a run read for no change, and where the answer cannot be
    read."""
    from urllib.parse import quote

    from poisson_labs import client, reads, words

    result = job.get("result") if isinstance(job.get("result"), dict) else {}
    kind, name, system = result.get("kind"), result.get("name"), job.get("system")
    if not isinstance(name, str) or not isinstance(system, str):
        return None
    if kind == "recording":
        return [], _next(f"/pin {name}")    # one conversation, recorded for a pinned test
    api = client.Through(lab)
    parts: list[tuple[str | None, str | None, list[str]]] = []
    try:
        if kind == "fix":
            made = reads.fix_check(api, system, name)
            answer = made.answer()
            parts = made.parts(answer)
        elif kind == "comparison":
            answer = reads.ended(api, system, reads.need(api.comparison(name)).doc)
        elif kind == "experiment":
            answer = words.experiment(reads.need(api.experiment(name)).doc)
        elif kind == "baseline":
            _, _, record = reads.system_named(api, system)
            answer = words.not_measured(baseline=reads.need(reads.baseline_of(api, system)).doc, system=record)
        else:
            return None
    except (reads.Refused, OSError):
        return None
    if answer.word is None:
        return None                     # a document of a later version of the lab
    said: list[str] = []
    for lead, _, lines in parts or [(answer.word, None, [line.text for line in answer.lines])]:
        said += [f"{(lead or '') if at == 0 else '':<10}  {_printable(line)}" for at, line in enumerate(lines)]
    for row in answer.rows:
        said += [f"{'':<10}  {_printable(row.label) if at == 0 else '':<10}  {_printable(value)}" for at, value in enumerate(row.values)]
    page = [f"{'open':<10}  http://localhost:{lab.port}/{quote(system, safe='')}{answer.open}"] if answer.open else []
    return said, [*page, *_next(answer.next, answer.next_note)]


def _after_a_smoke(lab: lab_client.Lab, job: dict[str, Any]) -> str:
    """What comes after a smoke: the baseline, or the comparison where there is a baseline, or
    another smoke while a scenario has no conversation to price it from. The server is asked what
    that plan would say, and keeps none."""
    from urllib.parse import quote

    from poisson_labs.words import _measure as measures

    if not isinstance(job.get("system"), str):
        return "/plan baseline"
    system = f"/systems/{quote(job['system'], safe='')}"
    kind = "baseline"
    try:
        kind = "compare" if lab.get(f"{system}/baseline").ok else "baseline"
        asked = lab.post(f"{system}/plans", {"kind": kind, "preview": True})
    except OSError:
        return f"/plan {kind}"
    waits = asked.body.get("not_ready") if asked.ok and isinstance(asked.body, dict) else None
    step = measures.smoke_next(waits) or (waits.get("next") if isinstance(waits, dict) and waits.get("reason") == "prove_refused" else None)
    return step if isinstance(step, str) and step else f"/plan {kind}"


def _follow(lab: lab_client.Lab, name: Any, *, ends: bool = True) -> int:
    """The run's line, redrawn in place from the job's own progress at most
    once a second, and its answer when it ends. Ctrl-C asks once; only `y` stops the run,
    and anything else leaves this command with the run going on at the lab's local server.
    `ends` is whether the command ends with the run: then the answer and what to type next
    are printed under one that ended done."""
    from urllib.parse import quote

    from poisson_labs.chat import _run as runs

    if not isinstance(name, str):
        return 0
    path = f"/jobs/{quote(name, safe='')}"
    held: dict[str, Any] = {}
    drawn = False
    unread = 0
    while True:
        try:
            try:
                reply = lab.get(path, timeout=runs.READ_SECONDS)
            except OSError:
                reply = None
            if reply is not None and reply.ok and isinstance(reply.body, dict):
                held, unread = reply.body, 0
            else:
                unread += 1
            if held.get("status") in runs.ENDED:
                break
            if unread >= 5 or (reply is not None and reply.status == 404):
                # The job cannot be read: this command stops following it, and the run, if
                # there is one, goes on.
                if drawn:
                    sys.stdout.write("\n")
                _say("the run goes on at the lab's local server.")
                return 0
            word = "running" if held.get("status") == "running" else "queued"
            sys.stdout.write(f"\r\x1b[K{word:<10}  {runs.running_line(held.get('progress'))}")
            sys.stdout.flush()
            drawn = True
            time.sleep(runs.EVERY)
        except KeyboardInterrupt:
            sys.stdout.write(("\n" if drawn else "") + runs.STOP_ASK + " ")
            sys.stdout.flush()
            drawn = False
            try:
                answer = key(None)
            except KeyboardInterrupt:
                answer = ""
            _say()
            if answer != "y":
                _say("the run goes on at the lab's local server.")
                return 0
            stopped = lab.post(f"/jobs/{quote(name, safe='')}/stop", lab.decided_by())
            if not stopped.ok:
                _say(f"poisson approve: {stopped.sentence()}")
    if drawn:
        sys.stdout.write("\r\x1b[K")
    status = held.get("status")
    if status == "stopped":
        _say(f"{'stopped':<10}  {runs.stopped_sentence(held)}")
    elif status == "failed":
        _say(f"{'failed':<10}  {runs.FAILED}")
        log = lab.get(f"{path}/log")
        for one in ((log.body or {}).get("items") or [])[-runs.LOG_LINES:] if log.ok and isinstance(log.body, dict) else []:
            if isinstance(one, dict) and isinstance(one.get("line"), str):
                _say(f"{'log':<10}  {one['line']}")
    else:
        _say(f"{'done':<10}  {name}")
        # What it found, as the chat says it. Where that cannot be read, what the job itself says:
        # a verdict's word and Prove's sentence, and how a smoke's conversations ended.
        result = held.get("result") if isinstance(held.get("result"), dict) else {}
        found = _found(lab, held) if ends else None
        said, last = found if found is not None else ([], [])
        word, sentence = result.get("verdict"), result.get("sentence")
        if found is None and isinstance(sentence, str) and sentence:
            said = [f"{'result':<10}  {word + ' · ' if isinstance(word, str) and word else ''}{_printable(sentence)}"]
        for line in [*said, *(f"{'':<10}  {note}" for note in runs.notes(held) if not any(note in one for one in said))]:
            _say(line)
        if found is None and ends:
            last = _next(_after_a_smoke(lab, held) if result.get("kind") == "run" else "/verdict")
        for line in last:
            _say(line)
    failures = runs.failures_line(held.get("progress"))
    if failures is not None:
        _say(f"{'':<10}  {failures}")
    return 1 if status == "failed" else 0
