"""The made-up system F7's tests answer about, and the small git checkouts it lives in.

Every name here is made up. Each test builds its own checkouts under pytest's temporary folder
with the local `git` program, which is given no global or system configuration, no signing and
fixed authors, so a checkout is the same on any machine.

Nothing here imports `poisson_labs`.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

# --- git, boxed in ----------------------------------------------------------------------------------

GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Made Up",
    "GIT_AUTHOR_EMAIL": "made.up@example.invalid",
    "GIT_COMMITTER_NAME": "Made Up",
    "GIT_COMMITTER_EMAIL": "made.up@example.invalid",
    "GIT_AUTHOR_DATE": "2026-11-01T00:00:00Z",
    "GIT_COMMITTER_DATE": "2026-11-01T00:00:00Z",
    "GIT_TERMINAL_PROMPT": "0",
}


def git(folder: Path | str, *args: str) -> str:
    """Run git in a folder for a fixture. Never used on anything but a test's own folders."""
    env = {**os.environ, **GIT_ENV}
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        env.pop(name, None)
    done = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main", *args],
        cwd=str(folder),
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, f"git {' '.join(args)} failed in a fixture: {done.stderr}"
    return done.stdout


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")
    return path


def lines(count: int, what: str = "line") -> str:
    """A stub file long enough that any cited line up to `count` exists."""
    return "".join(f"# {what} {n}\n" for n in range(1, count + 1))


def checkout(folder: Path, files: Mapping[str, str], *, commit: bool = True) -> Path:
    """A git checkout with these files and, unless told otherwise, one commit on `main`."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        write(folder / name, text)
    git(folder, "init", "-q")
    if commit:
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "--allow-empty", "-m", "made up")
    return folder


def commit_all(folder: Path, message: str = "more") -> str:
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "--allow-empty", "-m", message)
    return git(folder, "rev-parse", "HEAD").strip()


# --- the declarations -------------------------------------------------------------------------------

SCENARIOS = ("refund_request", "order_lookup", "small_talk")


def _scenarios(ids: Iterable[str]) -> str:
    return "".join(f'\n[[scenarios]]\nid = "{one}"\n' for one in ids)


def wide(
    *,
    system: str = "helpdesk",
    agent_repo: str = "helpdesk",
    billing_repo: str = "billing-service",
    orders_repo: str = "orders-service",
    platform_repo: str = "platform",
    island_repo: str = "island-service",
    library_repo: str = "authlib",
    billing_tool: str = "quote_refund",
    orders_tool: str = "get_order",
    own_tool: str = "faq_lookup",
    ledger_tool: str = "post_entry",
    recall_tool: str = "recall",
    model_alias: str = "gpt-4.1-mini",
    scenarios: Iterable[str] = SCENARIOS,
    billing_tools: Iterable[str] | None = None,
    extra: str = "",
) -> str:
    """The wide declaration: a setup file with an agent table, and one part for every status and
    every reason the walk of poisson-graph 0.1.0 can give.

    | part | where its code is | what it is here for |
    |---|---|---|
    | the agent (`helpdesk`) | the whole of its own repo (no `paths`) | core: any file there is the agent's code |
    | `agent-model` | no code | core, asked by its alias |
    | `tone-prompt`, `notes` | no code | the agent reads them: recorded runs cannot show it |
    | `billing` | the whole of `billing-service` | serves one tool |
    | `orders` | the whole of `orders-service` | serves one tool, and pins a released library |
    | `ledger` | `platform:services/ledger` | serves a tool, and publishes to a worker |
    | `archiver` | `platform:workers/archiver` | the worker: what it writes is not on the map |
    | `feeder`, `sink` | `platform:services/feeder`, `platform:workers/sink` | a part that only feeds a worker |
    | `island` | the whole of `island-service` | on the map, with nothing depending on it |
    | `authlib` | the whole of `authlib` | a library that waits on each user's own update |
    """
    served = [billing_tool] if billing_tools is None else list(billing_tools)
    tools = ", ".join(f'"{one}"' for one in served)
    return f"""# A made-up system. Every name is made up.
[system]
name = "{system}"
id = "{system}"

[depends.{system}]
kind = "agent"
repo = "{agent_repo}"
version_from = "git"
deploys = "branch"
tools = ["{own_tool}"]
calls = ["agent-model"]
reads = ["tone-prompt", "notes"]
cited = ["{agent_repo}:agent/tools.py:3"]

[depends.agent-model]
kind = "model"
names = ["{model_alias}"]
version_from = "measurement"
cited = ["{agent_repo}:agent/agents.py:2"]

[depends.tone-prompt]
kind = "prompt"
core = false
version_from = "git"
cited = ["{agent_repo}:agent/prompts.py:1"]

[depends.notes]
kind = "memory"
tools = ["{recall_tool}"]
version_from = "git"
cited = ["{agent_repo}:agent/memory.py:1"]

[depends.billing]
kind = "service"
repo = "{billing_repo}"
tools = [{tools}]
version_from = "git"
deploys = "branch"
cited = ["{billing_repo}:app/routes.py:4"]

[depends.orders]
kind = "service"
repo = "{orders_repo}"
tools = ["{orders_tool}"]
uses_release = ["authlib"]
version_from = "git"
deploys = "branch"
cited = ["{orders_repo}:app/routes.py:2"]

[depends.orders.cites.authlib]
dependent = ["{orders_repo}:uv.lock:5"]

[depends.ledger]
kind = "service"
repo = "{platform_repo}"
paths = ["services/ledger"]
tools = ["{ledger_tool}"]
publishes = ["events"]
version_from = "git"
deploys = "branch"
cited = ["{platform_repo}:services/ledger/app.py:1"]

[depends.events]
kind = "channel"
cited = ["{platform_repo}:services/ledger/events.py:1"]

[depends.archiver]
kind = "service"
repo = "{platform_repo}"
paths = ["workers/archiver"]
consumes = ["events"]
version_from = "git"
deploys = "branch"
cited = ["{platform_repo}:workers/archiver/main.py:1"]

[depends.feeder]
kind = "service"
repo = "{platform_repo}"
paths = ["services/feeder"]
publishes = ["feed"]
version_from = "git"
deploys = "branch"
cited = ["{platform_repo}:services/feeder/app.py:1"]

[depends.feed]
kind = "channel"
cited = ["{platform_repo}:services/feeder/events.py:1"]

[depends.sink]
kind = "service"
repo = "{platform_repo}"
paths = ["workers/sink"]
consumes = ["feed"]
version_from = "git"
deploys = "branch"
cited = ["{platform_repo}:workers/sink/main.py:1"]

[depends.island]
kind = "service"
repo = "{island_repo}"
version_from = "git"
deploys = "branch"
cited = ["{island_repo}:app/main.py:1"]

[depends.reef]
kind = "service"
calls = ["island"]
version_from = "git"
cited = ["{island_repo}:app/main.py:2"]

[depends.authlib]
kind = "shared"
form = "library"
repo = "{library_repo}"
version_from = "github"
cited = ["{orders_repo}:uv.lock:5"]
{extra}{_scenarios(scenarios)}"""


def today(
    *,
    system: str = "helpdesk",
    billing_repo: str = "billing-service",
    billing_tool: str = "quote_refund",
    scenarios: Iterable[str] = SCENARIOS,
) -> str:
    """A setup file in today's form: no agent table, and one table that names a repo the agent
    depends on. The agent's own repo is described by nothing in it."""
    return f"""# A made-up system in today's form. Every name is made up.
[system]
name = "{system}"
id = "{system}"

[depends.billing]
kind = "service"
repo = "{billing_repo}"
tools = ["{billing_tool}"]
version_from = "git"
deploys = "branch"
cited = ["{billing_repo}:app/routes.py:4"]
{_scenarios(scenarios)}"""


def bare(*, system: str = "helpdesk", scenarios: Iterable[str] = SCENARIOS) -> str:
    """A setup file with no `[depends]` tables at all."""
    return f'[system]\nname = "{system}"\nid = "{system}"\n\n[other]\nnote = "not read"\n{_scenarios(scenarios)}'


def many(
    *,
    services: int,
    tools_each: int = 1,
    scenarios: int = 3,
    system: str = "helpdesk",
    long_cited: bool = False,
) -> str:
    """A declaration with many services, each the whole of its own repo `svc-<i>`, for the lists'
    cap. With `long_cited`, the first service cites a path longer than 256 characters."""
    out = [
        f'[system]\nname = "{system}"\nid = "{system}"\n',
        f'[depends.{system}]\nkind = "agent"\nrepo = "{system}"\nversion_from = "git"\n'
        f'deploys = "branch"\ncalls = ["agent-model"]\ncited = ["{system}:agent/tools.py:1"]\n',
        f'[depends.agent-model]\nkind = "model"\nnames = ["gpt-4.1-mini"]\n'
        f'version_from = "measurement"\ncited = ["{system}:agent/agents.py:1"]\n',
    ]
    for i in range(services):
        tools = ", ".join(f'"tool_{i}_{t}"' for t in range(tools_each))
        path = "app/routes.py"
        if long_cited and i == 0:
            path = "/".join(["deep" * 10] * 7) + "/routes.py"
        out.append(
            f'[depends.svc-{i}]\nkind = "service"\nrepo = "svc-{i}"\ntools = [{tools}]\n'
            f'version_from = "git"\ndeploys = "branch"\ncited = ["svc-{i}:{path}:1"]\n'
        )
    return "\n".join(out) + _scenarios(f"scenario_{n}" for n in range(scenarios))


# --- the checkouts ----------------------------------------------------------------------------------

AGENT_FILES = {
    "agent/tools.py": lines(12, "tool"),
    "agent/agents.py": lines(6, "agent"),
    "agent/prompts.py": lines(4, "prompt"),
    "agent/memory.py": lines(4, "memory"),
}
SERVICE_FILES = {"app/routes.py": lines(8, "route"), "app/core.py": lines(8, "core")}
PLATFORM_FILES = {
    "services/ledger/app.py": lines(4),
    "services/ledger/events.py": lines(4),
    "workers/archiver/main.py": lines(4),
    "services/feeder/app.py": lines(4),
    "services/feeder/events.py": lines(4),
    "workers/sink/main.py": lines(4),
    "docs/notes.md": "made up\n",
}


@dataclass
class World:
    """One machine: a folder of checkouts. `home` is the checkout that holds the setup file."""

    root: Path
    home: Path = field(init=False)
    machine: Path = field(init=False)

    def __post_init__(self) -> None:
        self.machine = self.root / "machine"
        self.machine.mkdir(parents=True, exist_ok=True)
        self.home = self.machine / "helpdesk"

    @property
    def setup(self) -> Path:
        return self.home / "poisson.toml"

    def folder(self, name: str) -> Path:
        return self.machine / name

    @property
    def lab_folder(self) -> Path:
        return self.setup.parent / ".poisson" / "lab"

    @property
    def record(self) -> Path:
        return self.lab_folder / "registration.json"

    @property
    def runs_folder(self) -> Path:
        return self.setup.parent / ".poisson" / "upstream"

    @property
    def runs_file(self) -> Path:
        return self.runs_folder / "layer.json"

    # the checkouts

    def make_home(self, declaration: str, *, files: Mapping[str, str] | None = None) -> Path:
        held = dict(AGENT_FILES if files is None else files)
        held["poisson.toml"] = declaration
        return checkout(self.home, held)

    def make_service(self, name: str, files: Mapping[str, str] | None = None) -> Path:
        return checkout(self.folder(name), SERVICE_FILES if files is None else files)

    def make_platform(self, name: str = "platform") -> Path:
        return checkout(self.folder(name), PLATFORM_FILES)

    def others(self) -> dict[str, Path]:
        """The wide declaration's other five checkouts on this machine, by declared name."""
        return {
            "billing-service": self.make_service("billing-service"),
            "orders-service": self.make_service("orders-service"),
            "platform": self.make_platform(),
            "island-service": self.make_service("island-service", {"app/main.py": lines(3)}),
            "authlib": self.make_service("authlib", {"src/auth.py": lines(3)}),
        }


def wide_world(root: Path, **declaration: object) -> tuple[World, dict[str, Path]]:
    """The wide system with all six checkouts on the machine. Nothing is registered."""
    world = World(root)
    world.make_home(wide(**declaration))  # type: ignore[arg-type]
    return world, world.others()


def today_world(root: Path) -> tuple[World, dict[str, Path]]:
    """Today's form: the agent's checkout and the one service it names."""
    world = World(root)
    world.make_home(today())
    return world, {"billing-service": world.make_service("billing-service")}


# --- times ------------------------------------------------------------------------------------------

ACCEPTED = datetime(2026, 11, 20, 9, 30, tzinfo=UTC)
RUNS_FROM = datetime(2026, 11, 21, 8, 0, tzinfo=UTC)
NOW = datetime(2026, 11, 23, 12, 0, 0, 123456, tzinfo=UTC)
STAND_IN = datetime(1970, 1, 1, tzinfo=UTC)


def at(minutes: int) -> datetime:
    return RUNS_FROM + timedelta(minutes=minutes)
