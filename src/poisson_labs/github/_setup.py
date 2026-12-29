"""`poisson github setup`: its questions, the workflow file shown as a diff, and the one file
written on a typed `y`. It asks for the labels, the two caps and the baseline on a push, and, only
where it cannot tell or there is something to ask of, the default branch and the model's keys.

It needs a folder with a `poisson.toml` inside a git checkout, and nothing else: no server, no
key, no model, no network, no GitHub remote and no Poisson account. It makes no call of any kind
and starts no program but `git`, asked only what it reads. It writes exactly one file,
`<repo root>/.github/workflows/poisson.yml`, through a temporary file and one rename, and runs no
`git add` or `git commit`. With standard input not a terminal it prints the file and writes
nothing (exit 2); no flag and no variable stands in for the typed `y`.
"""

from __future__ import annotations

import difflib
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from decimal import Decimal
from pathlib import Path
from typing import Any

from poisson_labs import _git as gits

from . import _workflow as workflow

SETUP = "poisson.toml"
WRITE_IT = "Write it? [y/N] "
ALREADY = "already set up: {path} is what setup would write. Nothing was written."
CAP_LINES = "One check or one baseline may spend at most ${cap}. All of them together at most ${month} a calendar month."
BRANCH_RULE = "Whether a red status stops a merge is your repo's branch rule. The status to name there is `poisson / {slug}`."
#: The setting by the name GitHub gives it, under "Approval for running fork pull request workflows
#: from contributors". GitHub's default holds back a first contribution only.
FORKS = (
    "If this repo is public: in Settings, Actions, General, choose \"Require approval for all external contributors\"."
    " Without it, a pull request from a fork can run steps of its own on your runner."
)
RUNNER_NEEDS = (
    "A runner needs four things:",
    "  1. A self-hosted runner registered to this repo or its organization, with the labels in the file, whose home folder"
    " persists between jobs: the lab's home (~/.poisson/lab/) holds the baseline, the store and the month's count.",
    "  2. poisson on the runner's PATH (pip install poisson-labs, Python 3.11 or later), with Prove and Trace beside it,"
    " and git 2.24 or later (git 2.44 or later, if you make the checkout a partial clone).",
    "  3. Whatever the system itself needs to run: its dependencies, its services, and its model keys in the runner's"
    " environment or in this repo's secrets as the file maps them.",
    "  4. The network it already uses, and GitHub's API. Nothing listens beyond loopback.",
)


class Stop(Exception):
    """Setup ends here. `code` is the exit code; `said` what it prints last."""

    def __init__(self, code: int, said: str = "") -> None:
        super().__init__(said)
        self.code, self.said = code, said


def _say(line: str = "") -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def _ask(question: str) -> str:
    """One line typed, without its newline. End of input ends setup with nothing written."""
    sys.stdout.write(question)
    sys.stdout.flush()
    line = sys.stdin.readline()
    if not line:
        _say()
        raise Stop(1, "Nothing was written.")
    return line.rstrip("\r\n").strip()


def _git(folder: Path, *args: str) -> str | None:
    try:
        done = gits.run(args, cwd=folder, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


# --- what the setup file says ---------------------------------------------------------------------


def _cap_text(raw: str) -> str | None:
    """The cap as `poisson.toml` writes it, as text: `[cap] usd`. A cap only in `[sweep] cap_usd`
    is no cap."""
    table, found = None, {}
    for line in raw.splitlines():
        stripped = line.split("#", 1)[0].strip()
        header = re.fullmatch(r"\[([A-Za-z0-9_.-]+)\]", stripped)
        if header:
            table = header.group(1)
            continue
        if stripped.startswith("[["):
            table = None
            continue
        held = re.fullmatch(r"([A-Za-z0-9_]+)\s*=\s*\"?([0-9.]+)\"?", stripped)
        if held and (table, held.group(1)) == ("cap", "usd"):
            found.setdefault(table, held.group(2))
    value = found.get("cap")
    if value is None:
        return None
    if workflow.money(value) is None:
        try:
            value = f"{Decimal(value):.2f}"
        except ArithmeticError:
            return None
    return value if workflow.money(value) is not None and Decimal(value) > 0 else None


def _key_names(doc: dict[str, Any]) -> list[str]:
    """The names of the keys this system needs, as the setup file names them: each `[[hosts]]`
    row's `env`, and the older `[model] key_env`."""
    names: list[str] = []
    hosts = doc.get("hosts")
    for row in hosts if isinstance(hosts, list) else []:
        env = row.get("env") if isinstance(row, dict) else None
        for one in env if isinstance(env, list) else [env]:
            if isinstance(one, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", one) and one not in names:
                names.append(one)
    model = doc.get("model")
    key = model.get("key_env") if isinstance(model, dict) else None
    if isinstance(key, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) and key not in names:
        names.append(key)
    return names


# --- the questions ----------------------------------------------------------------------------------


def _labels() -> tuple[str, ...]:
    while True:
        typed = _ask(f"The runner's labels [{', '.join(workflow.DEFAULT_LABELS)}]: ")
        labels = tuple(one.strip() for one in typed.split(",") if one.strip()) if typed else workflow.DEFAULT_LABELS
        hosted = [one for one in labels if workflow.HOSTED.match(one)]
        if hosted:
            _say(f"{hosted[0]} is a GitHub-hosted runner's label. Poisson runs on your own runner only.")
        elif "self-hosted" not in labels:
            _say("The labels must hold self-hosted: Poisson runs on your own runner only.")
        elif not all(re.fullmatch(r"[A-Za-z0-9._-]+", one) for one in labels):
            _say("A label is letters, digits, dots, hyphens and underscores.")
        else:
            return labels


def _cap(default: str | None) -> str:
    shown = f" [{default}]" if default else ""
    while True:
        typed = _ask(f"The most one check or one baseline may spend, in dollars{shown}: ")
        if not typed:
            if default is None:
                _say()
                raise Stop(1, "There is no cap in poisson.toml to take. Nothing was written.")
            return default
        held = workflow.money(typed)
        if held is None:
            _say("That is not an amount in dollars, like 2.00.")
        elif held <= 0:
            _say("The cap is more than zero.")
        else:
            return typed


def _month(cap: str) -> str:
    while True:
        typed = _ask("The most all of them may spend in a calendar month on this runner, in dollars: ")
        if not typed:
            _say("The month's cap has no default. Type an amount in dollars, like 40.00.")
            continue
        held = workflow.money(typed)
        if held is None:
            _say("That is not an amount in dollars, like 40.00.")
        elif held <= 0:
            _say("The month's cap is more than zero.")
        elif held < Decimal(cap):
            _say(f"The month's cap is at least the cap of one check, ${cap}.")
        else:
            return typed


def _branch(current: str | None) -> str:
    """The default branch, where the checkout does not say it: Enter takes the branch it is on."""
    offered = f" [{current}]" if current else ""
    while True:
        typed = _ask(f"This checkout does not say which branch is the default one. Which is it?{offered} ")
        if typed or current:
            return typed or str(current)


def _push(branch: str) -> bool:
    while True:
        typed = _ask(f"Make a new baseline on each push to {branch}, with no person present, inside both caps? [y/N] ").lower()
        if typed in ("", "n", "no"):
            return False
        if typed in ("y", "yes"):
            return True
        _say("y or n.")


def _keys(names: list[str]) -> tuple[str, ...]:
    if not names:
        return ()
    while True:
        typed = _ask(f"The model keys this system needs: {', '.join(names)}. From this repo's GitHub secrets, or already in "
                     "the runner's environment? [environment]: ").lower()
        if typed in ("", "environment", "env", "runner"):
            return ()
        if typed in ("secrets", "secret"):
            return tuple(names)
        _say("secrets or environment.")


# --- the command ------------------------------------------------------------------------------------


def main(args: list[str]) -> int:
    try:
        return _main(args)
    except Stop as stop:
        if stop.said:
            _say(stop.said)
        return stop.code
    except KeyboardInterrupt:
        _say()
        _say("Nothing was written.")
        return 130


def _main(args: list[str]) -> int:
    if args:
        raise Stop(2, "poisson github setup takes no argument: the file is written only on a y you type. usage: poisson github setup")
    folder = Path(os.getcwd())
    setup_file = folder / SETUP
    root_text = _git(folder, "rev-parse", "--show-toplevel")
    if not setup_file.is_file():
        raise Stop(1, "There is no poisson.toml in this folder. Run poisson github setup in a system's folder. Nothing was written.")
    if root_text is None:
        raise Stop(1, "This folder is not inside a git checkout. poisson github setup writes into a git repo. Nothing was written.")
    root = Path(root_text)
    try:
        raw = setup_file.read_text(encoding="utf-8")
        doc = tomllib.loads(raw)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        raise Stop(1, "poisson.toml could not be read. Nothing was written.") from None
    system = doc.get("system") if isinstance(doc.get("system"), dict) else {}
    slug = system.get("name") if isinstance(system.get("name"), str) else folder.name
    here = os.path.relpath(os.path.realpath(folder), os.path.realpath(root))
    here = "." if here == "." else here.replace(os.sep, "/")
    target = root / workflow.PATH
    existing = target.read_text(encoding="utf-8") if target.is_file() else None
    listed = workflow.systems_of(existing) if existing is not None else None
    terminal = sys.stdin.isatty()

    if existing is not None and listed is not None and here not in listed:
        # A second system's folder of the same repo: that folder joins POISSON_SYSTEMS, and
        # nothing else in the file changes.
        line = f'      POISSON_SYSTEMS: "{":".join(listed)}"\n'
        new = existing.replace(line, f'      POISSON_SYSTEMS: "{":".join((*listed, here))}"\n', 1)
        return _show_and_write(target, root, existing, new, slug, terminal, caps=None, secrets=())

    branch_ref = _git(root, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
    branch = branch_ref.removeprefix("refs/remotes/origin/") if branch_ref else None
    labels = _labels()
    cap = _cap(_cap_text(raw))
    month = _month(cap)
    if not branch:
        branch = _branch(_git(root, "symbolic-ref", "--quiet", "--short", "HEAD"))
    push = _push(branch)
    secrets = _keys(_key_names(doc))
    systems = listed if listed is not None and here in listed else (here,)
    new = workflow.render(labels=labels, systems=systems, cap=cap, month=month, push=push, branch=branch, secrets=secrets)
    return _show_and_write(target, root, existing, new, slug, terminal, caps=(cap, month), secrets=secrets)


def _show_and_write(target: Path, root: Path, existing: str | None, new: str, slug: str, terminal: bool, *,
                    caps: tuple[str, str] | None, secrets: tuple[str, ...]) -> int:
    if existing == new:
        _say(ALREADY.format(path=workflow.PATH))
        return 0
    _say(workflow.PATH)
    _say()
    before = [] if existing is None else existing.splitlines()
    for line in difflib.unified_diff(before, new.splitlines(), fromfile=f"a/{workflow.PATH}" if existing is not None else "/dev/null",
                                     tofile=f"b/{workflow.PATH}", lineterm="", n=10_000):
        _say(line)
    _say()
    if caps is not None:
        _say(CAP_LINES.format(cap=caps[0], month=caps[1]))
    else:
        _say("Only POISSON_SYSTEMS changes: the caps and the rest of the file are as they are.")
    if not terminal:
        _say("Standard input is not a terminal, so nothing was written. Run poisson github setup at a terminal and type y.")
        return 2
    typed = _ask(WRITE_IT)
    if typed != "y":
        _say("Nothing was written.")
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".poisson.yml.", dir=str(target.parent))
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
            out.write(new)
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    _say()
    _say(f"Wrote {workflow.PATH}. It is not committed: commit it yourself.")
    for line in RUNNER_NEEDS:
        _say(line)
    _say("The first baseline: after the file is on your default branch, run "
         "gh workflow run poisson.yml -f run=baseline (or Actions, Poisson, Run workflow).")
    if secrets:
        _say(f"Add these to this repo's secrets, under these names: {', '.join(secrets)}. No value is in the file.")
    _say(BRANCH_RULE.format(slug=slug))
    _say(FORKS)
    # The last line asks nothing and names nothing a question names, so whatever reads the
    # terminal after the y cannot take it for another question.
    _say("Nothing else was written, and nothing was committed.")
    return 0
