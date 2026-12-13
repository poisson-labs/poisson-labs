"""Make the downstream sandbox: small git checkouts to ask "what's downstream of this change?" in.

    python make_sandbox.py FOLDER [--with-runs] [--big]

It writes four git checkouts under FOLDER, each with one commit on `main`:

    cs-agents/          a setup file with an agent table, two models and two services
    pricing-service/    stub files only
    booking-service/    stub files only
    cs-agents-today/    a setup file in today's form: no agent table, one service

`--with-runs` also writes `cs-agents/.poisson/upstream/layer.json`: 48 runs that never
happened, so that a question has run counts to show. `--big` also writes `big-system/`, a
checkout whose setup file declares 400 services and 400 tools.

It needs Python and git, and, for `--with-runs` only, an installed `poisson-labs`. It holds no
agent code and no key, runs no agent, and opens no connection. Every file it writes is a stub.

Its commits do not depend on your git configuration: they are made with a fixed author, with
no signing and no hook, so nothing asks for a key.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

USAGE = "usage: python make_sandbox.py FOLDER [--with-runs] [--big]"

TOOLS = "python-backend/airline/tools.py"
AGENTS = "python-backend/airline/agents.py"
SCENARIOS = ("refund_request", "flight_cancellation")

# --- the setup files ----------------------------------------------------------------------------

_SCENARIO_TABLES = "".join(f'\n[[scenarios]]\nid = "{one}"\n' for one in SCENARIOS)

#: The demo's declaration: an agent table, two models, and the services `pricing` and `booking`.
CS_AGENTS = (
    """# The sandbox's setup file. Nothing here runs: every path it cites is a stub file.
[system]
name = "cs-agents"
id = "cs-agents"

# The agent's own table. It has no `paths`, so the whole of this repo is the agent's code.
[depends.cs-agents]
kind = "agent"
repo = "cs-agents"
version_from = "git"
deploys = "branch"
tools = ["faq_lookup_tool", "issue_compensation"]
calls = ["agent-model"]
cited = ["cs-agents:python-backend/airline/tools.py:299"]

[depends.cs-agents.cites.agent-model]
dependent = ["cs-agents:python-backend/airline/agents.py:49"]

[depends.agent-model]
kind = "model"
names = ["gpt-4.1-mini"]
version_from = "measurement"
tools = []
cited = ["cs-agents:python-backend/airline/agents.py:49"]

[depends.customer-model]
kind = "model"
names = ["claude-sonnet-5-5"]
core = true
role = "harness"
version_from = "measurement"
tools = []
cited = ["cs-agents:poisson.toml:30"]

[depends.pricing]
kind = "service"
repo = "pricing-service"
tools = ["quote_refund"]
version_from = "git"
deploys = "branch"
cited = ["pricing-service:app/routes.py:40"]

[depends.pricing.cites.quote_refund]
dependent = ["cs-agents:python-backend/airline/tools.py:310"]
dependency = ["pricing-service:app/routes.py:40"]

[depends.booking]
kind = "service"
repo = "booking-service"
tools = ["get_trip_details"]
version_from = "git"
deploys = "branch"
cited = ["booking-service:app/routes.py:12"]

[depends.booking.cites.get_trip_details]
dependent = ["cs-agents:python-backend/airline/tools.py:44"]
dependency = ["booking-service:app/routes.py:12"]
"""
    + _SCENARIO_TABLES
)

#: A setup file in today's form: no agent table, and one table that names a repo the agent
#: depends on. Nothing in it describes the agent's own repo.
CS_AGENTS_TODAY = (
    """# The sandbox's setup file in today's form. Nothing here runs.
[system]
name = "cs-agents"
id = "cs-agents"

[depends.pricing]
kind = "service"
repo = "pricing-service"
tools = ["quote_refund"]
version_from = "git"
deploys = "branch"
cited = ["pricing-service:app/routes.py:40"]
"""
    + _SCENARIO_TABLES
)

BIG_SERVICES = 400


def big_system() -> str:
    """A setup file that declares 400 services, each serving one tool, all in this one repo."""
    parts = [
        """# The sandbox's big setup file: 400 services and 400 tools. Nothing here runs.
[system]
name = "big-system"
id = "big-system"

[depends.big-system]
kind = "agent"
repo = "big-system"
paths = ["agent"]
version_from = "git"
deploys = "branch"
calls = ["agent-model"]
cited = ["big-system:agent/tools.py:1"]

[depends.agent-model]
kind = "model"
names = ["gpt-4.1-mini"]
version_from = "measurement"
cited = ["big-system:agent/agents.py:1"]
"""
    ]
    for n in range(BIG_SERVICES):
        parts.append(
            f'\n[depends.service-{n}]\nkind = "service"\nrepo = "big-system"\n'
            f'paths = ["services/service-{n}"]\ntools = ["lookup_{n}"]\n'
            f'version_from = "git"\ndeploys = "branch"\n'
            f'cited = ["big-system:services/service-{n}/app.py:1"]\n'
        )
    return "".join(parts) + _SCENARIO_TABLES


# --- the stub files -----------------------------------------------------------------------------


def stub(what: str, lines: int) -> str:
    """A Python file that does nothing, long enough that any line cited up to `lines` exists."""
    head = [f'"""A stub: {what}. It is here so that the lines poisson.toml cites exist."""', ""]
    body = [f"# stub line {n}" for n in range(len(head) + 1, lines + 1)]
    return "\n".join(head + body) + "\n"


def checkouts(*, big: bool) -> dict[str, dict[str, str]]:
    """Each checkout's files, by its folder's name."""
    made: dict[str, dict[str, str]] = {
        "cs-agents": {
            "poisson.toml": CS_AGENTS,
            TOOLS: stub("the agent's tools", 320),
            AGENTS: stub("the agent's own definition", 60),
        },
        "pricing-service": {
            "app/routes.py": stub("the pricing service's routes", 48),
            "app/pricing.py": stub("how a refund is priced", 24),
        },
        "booking-service": {
            "app/routes.py": stub("the booking service's routes", 24),
            "README.md": "# booking-service\n\nA stub for the downstream sandbox. It serves nothing.\n",
        },
        "cs-agents-today": {
            "poisson.toml": CS_AGENTS_TODAY,
            TOOLS: stub("the agent's tools", 320),
        },
    }
    if big:
        files = {
            "poisson.toml": big_system(),
            "agent/tools.py": stub("the agent's tools", 8),
            "agent/agents.py": stub("the agent's own definition", 8),
        }
        for n in range(BIG_SERVICES):
            files[f"services/service-{n}/app.py"] = stub(f"service-{n}", 4)
        made["big-system"] = files
    return made


# --- git, with nothing of the user's configuration ----------------------------------------------

_AUTHOR = {
    "GIT_AUTHOR_NAME": "Downstream Sandbox",
    "GIT_AUTHOR_EMAIL": "sandbox@example.invalid",
    "GIT_COMMITTER_NAME": "Downstream Sandbox",
    "GIT_COMMITTER_EMAIL": "sandbox@example.invalid",
}


class GitFailed(Exception):
    pass


def git(folder: Path, *args: str) -> None:
    """Run git in one of the sandbox's own folders. It reads no global or system configuration,
    signs nothing, runs no hook and never prompts."""
    env = {
        **os.environ,
        **_AUTHOR,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
    }
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_CONFIG", "GIT_CONFIG_COUNT"):
        env.pop(name, None)
    command = [
        "git",
        "-c", "commit.gpgsign=false",
        "-c", "tag.gpgsign=false",
        "-c", f"core.hooksPath={os.devnull}",
        "-c", f"user.name={_AUTHOR['GIT_AUTHOR_NAME']}",
        "-c", f"user.email={_AUTHOR['GIT_AUTHOR_EMAIL']}",
        *args,
    ]  # fmt: skip
    try:
        done = subprocess.run(
            command,
            cwd=str(folder),
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        raise GitFailed("git was not found") from None
    if done.returncode != 0:
        raise GitFailed(f"git {args[0]} failed in {folder.name}: {done.stderr.strip()}")


def make_checkout(folder: Path, files: Mapping[str, str]) -> None:
    """One git checkout with these files and one commit on `main`."""
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")
    git(folder, "init", "-q")
    git(folder, "symbolic-ref", "HEAD", "refs/heads/main")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "--no-verify", "--no-gpg-sign", "-m", "The downstream sandbox")


# --- the runs that never happened ---------------------------------------------------------------

#: Which tools each run called, and how many runs called exactly those: 24 runs per scenario.
#: 22 of `refund_request`'s and 9 of `flight_cancellation`'s call `quote_refund`.
RUNS = {
    "refund_request": (
        (("get_trip_details",), 2),
        (("get_trip_details", "quote_refund"), 22),
    ),
    "flight_cancellation": (
        (("faq_lookup_tool",), 2),
        (("get_trip_details",), 13),
        (("get_trip_details", "quote_refund"), 9),
    ),
}
RUNS_FROM = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)


def write_made_up_runs(setup: Path) -> int:
    """Write the file of recorded runs beside a setup file, through the lab's own writer."""
    from poisson_labs.downstream import RunFact, write_runs

    facts = []
    for scenario, signatures in RUNS.items():
        for tools, count in signatures:
            for _ in range(count):
                at = RUNS_FROM + timedelta(minutes=len(facts))
                facts.append(RunFact(scenario=scenario, at=at, tools=tools))
    written = write_runs(setup, core_changed_at=None, runs=facts)
    if not isinstance(written, str):
        raise GitFailed(f"the runs were not written: {written.sentence}")
    return len(facts)


# --- the command --------------------------------------------------------------------------------


def install_commands(root: Path, *, big: bool) -> list[str]:
    """The install command for each checkout that holds a setup file."""
    here = shlex.quote
    commands = [
        f"cd {here(str(root / 'cs-agents'))} && poisson mcp install --for claude-code "
        "--here cs-agents --repo pricing-service=../pricing-service "
        "--repo booking-service=../booking-service",
        f"cd {here(str(root / 'cs-agents-today'))} && poisson mcp install --for claude-code "
        "--here cs-agents",
    ]
    if big:
        commands.append(
            f"cd {here(str(root / 'big-system'))} && poisson mcp install --for claude-code "
            "--here big-system"
        )
    return commands


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    options = {arg for arg in args if arg.startswith("--")}
    folders = [arg for arg in args if not arg.startswith("--")]
    if len(folders) != 1 or not options <= {"--with-runs", "--big"}:
        sys.stderr.write(USAGE + "\n")
        return 2
    with_runs, big = "--with-runs" in options, "--big" in options
    root = Path(folders[0]).expanduser().resolve()
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        sys.stderr.write(f"make_sandbox: {root} is not an empty folder. Nothing was written.\n")
        return 2
    if shutil.which("git") is None:
        sys.stderr.write("make_sandbox: git was not found. Nothing was written.\n")
        return 1
    if with_runs:
        try:
            import poisson_labs.downstream  # noqa: F401
        except ImportError:
            sys.stderr.write(
                "make_sandbox: --with-runs needs poisson-labs installed for this Python. "
                "Nothing was written.\n"
            )
            return 1

    made = checkouts(big=big)
    try:
        root.mkdir(parents=True, exist_ok=True)
        for name, files in made.items():
            make_checkout(root / name, files)
        runs = write_made_up_runs(root / "cs-agents" / "poisson.toml") if with_runs else 0
    except GitFailed as failed:
        sys.stderr.write(f"make_sandbox: {failed}\n")
        return 1

    say = sys.stdout.write
    say(f"The sandbox is in {root}\n")
    for name in made:
        say(f"  {name}/\n")
    if with_runs:
        say(
            f"\n{runs} recorded runs were written to cs-agents/.poisson/upstream/layer.json.\n"
            "They are made up: no agent ran. They are there so that a question has run counts "
            "to show.\n"
        )
    say("\nNext, tell Poisson which repo each checkout is:\n")
    for command in install_commands(root, big=big):
        say(f"  {command}\n")
    say(
        "\nThen, in cs-agents, commit the config the install wrote, so that it is not itself an\n"
        "uncommitted change:\n"
        '  git add .mcp.json && git commit -m "poisson"\n'
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
