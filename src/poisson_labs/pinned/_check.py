"""`check(folder)`: a pinned test.

It replays the pin's recording with the network shut, runs the conversation once by its config
and seed in a child process of its own through the lab's rollout (under Break's `conditioned` for a
pin with a fault), and decides by code, in a fixed order. It reads no key variable, spends nothing, never skips, and has no argument that
relaxes it.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ..tape._only import only_port
from . import engines

NETWORK = "A call tried to leave the replay. A pinned test opens no connection but to its recording."
DIGEST = "The recording's bytes have changed since it was pinned."
NOT_THERE = "The recording is not in {folder}."
MISS = ("The conversation asked something its recording does not hold (request {ordinal}, {a} {namespace} call), so this "
        "recording cannot say whether it still resolves. Your code changed what it asks. To find out what the change did, run "
        "/plan compare. If the change is what you want, record the conversation again after that with /plan pin {name}.")
JUDGE = "A model decided this conversation's outcome, so it cannot be a pinned test."
UNCONSUMED = "The conversation ended before its recording did ({n} exchanges left), so it did not follow its recording."
OUTCOME = "The replayed conversation did not resolve: it ended {outcome}."
OTHER_OUTCOME = "The replayed conversation did not resolve: it ended with another outcome."
NO_REPLAYER = "This machine has nothing to replay a recording with, so the pinned test cannot run."

SETUP_VARIABLE = "POISSON_LABS_SETUP"
PLAIN_WORD = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


class PinnedConversationError(AssertionError):
    """A pinned test that does not hold. Pytest reports it as a test failure."""

    #: True on a failure that says the test could not be run here at all, as against a
    #: conversation that ran and did not follow its recording. Either way the test fails; a
    #: caller that compares two sides reads it to tell "could not run" from "does not hold".
    could_not_run = False


def _could_not_run(message: str) -> PinnedConversationError:
    error = PinnedConversationError(message)
    error.could_not_run = True
    return error


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_pin(folder: Path) -> tuple[dict[str, Any], Path]:
    """`pin.json`, and the tape's and the before file's SHA-256."""
    try:
        pin = json.loads((folder / "pin.json").read_text(encoding="utf-8"))
        tape = folder / str(pin["tape"]["file"])
        wanted = str(pin["tape"]["sha256"])
    except (OSError, ValueError, KeyError, TypeError):
        raise PinnedConversationError(NOT_THERE.format(folder=folder)) from None
    if not tape.is_file():
        raise PinnedConversationError(NOT_THERE.format(folder=folder))
    if _sha256(tape) != wanted:
        raise PinnedConversationError(DIGEST)
    before = pin.get("before")
    if isinstance(before, dict) and before.get("file"):
        kept = folder / str(before["file"])
        if not kept.is_file() or _sha256(kept) != before.get("sha256"):
            raise PinnedConversationError(DIGEST)
    return pin, tape


@contextlib.contextmanager
def _environ(values: Any) -> Iterator[None]:
    """The session's variables in the process's environment for the run, and out after."""
    values = {str(k): str(v) for k, v in dict(values or {}).items()}
    was = {name: (os.environ[name] if name in os.environ else None) for name in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for name, old in was.items():
            if old is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = old


def _decide(pin: dict[str, Any], report: dict[str, Any], said: dict[str, Any]) -> None:
    """In this order: a miss, a judge's exchange, a conversation that did not end, unconsumed
    exchanges, the outcome."""
    misses = report.get("misses") or []
    if misses:
        first = misses[0]
        namespace = str(first.get("namespace"))
        namespace = namespace if PLAIN_WORD.match(namespace) else "unknown"
        raise PinnedConversationError(MISS.format(ordinal=int(first.get("ordinal", 0)), namespace=namespace,
                                                  a="an" if namespace[:1] in "aeiou" else "a", name=pin.get("name")))
    if report.get("judge_served"):
        raise PinnedConversationError(JUDGE)
    if not said.get("ended"):
        kind = str(said.get("error") or "an error")
        raise _could_not_run(COULD_NOT_RUN.format(kind=kind if PLAIN_WORD.match(kind) else "an error"))
    outcome = said.get("outcome")
    left = int(report.get("unconsumed") or 0)
    if left:
        raise PinnedConversationError(UNCONSUMED.format(n=left))
    if outcome != pin.get("expected_outcome"):
        if isinstance(outcome, str) and PLAIN_WORD.match(outcome):
            raise PinnedConversationError(OUTCOME.format(outcome=outcome))
        raise PinnedConversationError(OTHER_OUTCOME)


KEYISH = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL", re.IGNORECASE)
COULD_NOT_RUN = "The conversation could not be run to its end here ({kind})."
MARK = "POISSON-PINNED-CONVERSATION "
CHILD_TIMEOUT = 600

#: The child `check` starts for each call: the lab's rollout for the folder,
#: called once, under Break's `conditioned` for a pin with a fault. Only the replayer's port is
#: reached; what the system prints goes to standard error; one JSON line says how it ended.
CHILD = r'''
import json, os, sys
sys.dont_write_bytecode = True
args = json.loads(sys.argv[1])
said_out, sys.stdout = sys.stdout, sys.stderr
from poisson_labs.tape._only import shut_to
stopped = shut_to(int(args["port"]), lambda: ConnectionRefusedError("a pinned test opens no connection but to its recording"))
said = {}
try:
    from poisson_labs.harness import build_rollout
    rollout = build_rollout(args["setup"], repo=args["folder"])
    run = rollout
    if args.get("fault") is not None:
        from poisson_break.reapply import conditioned
        run = conditioned(rollout, args["fault"], settings=os.path.join(args["folder"], "break.toml"), hunt=args.get("hunt"),
                          case=args.get("case"), prepare=rollout.prepare)
    episode = run(args["config"], args["seed"])
    said = {"ended": True, "outcome": getattr(episode, "outcome", None)}
except BaseException as exc:
    said = {"ended": False, "error": type(exc).__name__}
said["network"] = bool(stopped)
said_out.write("\n" + "POISSON-PINNED-CONVERSATION " + json.dumps(said, default=str) + "\n")
said_out.flush()
'''


def check_environ(folder: Path, environ: Any = None, also: Any = ()) -> dict[str, str]:
    """The environment a pin's check starts a Python with, in `folder`, from `environ` (this
    process's own when none is given): without any key, and without the folder on the import
    path. This is the one environment of both ways a check runs, `poisson pin verify` and a
    developer's own test calling `check`.

    Dropped are every variable whose name is shaped like a key's or a token's, the keys
    folder's, and every variable the folder's `poisson.toml` names for a host, its model client
    or the cloud: a check replays a recording and calls no host, so it needs none of them. Of
    `PYTHONPATH` only absolute entries are kept, and of those none that is the folder or inside
    it, by its real path: the folder's code is loaded by the rollout once the network is shut,
    never before. The folders in `also` (the system's own, when the code before is checked in an
    export of it) are dropped from the import path the same way, and the variables their setups
    name are dropped too."""
    from .. import _git as gits
    from ..server import _setup as setups
    from ..server import _tools as tools

    base = os.environ if environ is None else environ
    folders = [Path(folder), *(Path(one) for one in also or ())]
    named: list[Any] = []
    for one in folders:
        setup = setups.read(one)
        if setup is not None and setup.table is not None:
            named += [row.get("env") for row in setup.host_rows()] + [setup.model_key, setup.cloud.get("key_env")]
            named += sorted(setup.provider_key_variables())
    dropped = {name for name in named if isinstance(name, str)} | {tools.KEYS_FOLDER_VARIABLE}
    # Names are chosen before any value is read: the value of a variable that is dropped is
    # never read, a key's least of all.
    # The variables that point git at another repository go too: the code under check reads
    # the folder it runs in.
    dropped |= set(gits.ELSEWHERE)
    kept = [name for name in list(base) if not (KEYISH.search(name) or tools.key_shaped(name) or name in dropped)]
    env = {name: base[name] for name in kept}
    tops = [os.path.realpath(one) for one in folders]
    path = [entry for entry in env.get("PYTHONPATH", "").split(os.pathsep) if os.path.isabs(entry)
            and not any(os.path.realpath(entry) == top or os.path.realpath(entry).startswith(top.rstrip(os.sep) + os.sep)
                        for top in tops)]
    if path:
        env["PYTHONPATH"] = os.pathsep.join(path)
    else:
        env.pop("PYTHONPATH", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _child_environ(session: Any, setup: Path) -> dict[str, str]:
    """The environment of the Python the conversation runs in: `check_environ` for the folder
    of the setup, with the replayer session's variables and the folder's setup."""
    env = check_environ(Path(setup).parent)
    env.update({str(k): str(v) for k, v in dict(session.environ).items()})
    env[SETUP_VARIABLE] = str(setup)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _hunt_of(folder: Path) -> str | None:
    """The hunt of the pin's `finding.toml`, the file a pin with a fault keeps as its "before"."""
    import tomllib

    try:
        held = tomllib.loads((folder / "finding.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return held.get("hunt") if isinstance(held.get("hunt"), str) else None


def check(folder: Any, /) -> None:
    """Replay the pin in `folder` and hold, or raise `PinnedConversationError`."""
    folder = Path(folder)
    pin, tape = _read_pin(folder)
    replayer = engines.replayer
    if replayer is None:
        raise _could_not_run(NO_REPLAYER)
    here = Path(os.getcwd())
    setup = here / "poisson.toml"
    # The setup the replayer keys requests by is the
    # `poisson.toml` of the folder `check` runs in, named for the run and put back after.
    with _environ({SETUP_VARIABLE: str(setup)}):
        session = replayer.replay(tape)
        said, stopped, report = _run(pin, folder, here, setup, session)
    if stopped or said.get("network"):
        raise PinnedConversationError(NETWORK)
    _decide(pin, report, said)


def _run(pin: dict[str, Any], folder: Path, here: Path, setup: Path, session: Any) -> tuple[dict[str, Any], list[bool], dict[str, Any]]:
    """One child for this call, the network shut in this process while
    it runs, then the replayer closed for its report. The child is started with `-P`, so the
    folder it runs in is not on its import path when it starts: nothing of the folder is
    imported before the child has shut its own network. The rollout puts the folder on the
    path after that, when it loads the system's code."""
    import subprocess
    import sys

    said: dict[str, Any] = {"ended": False, "error": "ChildError"}
    stopped: list[bool] = []
    args = {"setup": str(setup), "folder": str(here), "config": pin.get("config"), "seed": pin.get("seed"),
            "fault": pin.get("fault"), "hunt": _hunt_of(folder) if pin.get("fault") is not None else None,
            "case": pin.get("scenario"), "port": int(session.port)}
    try:
        env = _child_environ(session, setup)
        with only_port(int(session.port), lambda: PinnedConversationError(NETWORK)) as stopped:
            try:
                done = subprocess.run([sys.executable, "-P", "-c", CHILD, json.dumps(args)], cwd=str(here), env=env,  # noqa: S603
                                      stdin=subprocess.DEVNULL, capture_output=True, timeout=CHILD_TIMEOUT)
            except subprocess.TimeoutExpired:
                said = {"ended": False, "error": "TimeoutExpired"}
            else:
                for line in reversed(done.stdout.decode("utf-8", "replace").splitlines()):
                    if line.startswith(MARK):
                        try:
                            held = json.loads(line[len(MARK):])
                        except ValueError:
                            break
                        if isinstance(held, dict):
                            said = held
                        break
    finally:
        report = session.close() or {}
    return said, stopped, report
