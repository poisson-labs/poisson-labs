"""The client driver interface: how a lab client plugs in to group K.

Group K holds what a client does, which no backend test can see:
where it sends each call, what it never sends, and what it shows. A client brings
one `Client` driver. The tests start the fake backend of `fake.py`, hand the driver
a `World` (the addresses and tokens to use) and the name of a script, and read two
things: what the fake backends received, and the text the driver gives back.

CLIENTS.md is this interface in prose, with an example.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Collection, Protocol, Sequence

#: The client words a driver's `word` may be (the contract's client words, without the runner).
WORDS = ("chat", "cli", "mcp", "dashboard", "action")

#: The clients that can sign in, and so can hold a cloud address.
SIGN_IN = ("chat", "cli", "mcp", "action")

#: The scripts a driver is asked to run, by name.
SCRIPTS = (
    "everything",     # every call the client can make, once round
    "verdict",        # show the newest comparison's verdict
    "baseline",       # show the baseline
    "where",          # show where the captured run's conversations end
    "downstream",     # ask the fixture's `node` downstream question
    "cloud_feature",  # ask for the timeline (C7), once
    "jobs",           # show the jobs list
    "sign_in",        # sign in, and send what the client sends
)

#: The one script every surface has: every call it can make, once round.
ALWAYS = "everything"

#: The lab's MCP tools: 1.1's nine and, at 1.2, five more (KT1): fourteen. The agent versions tool
#: is `agent_versions`.
MCP_TOOLS = ("systems", "verdict", "where_runs_die", "evidence", "setup", "plan", "job", "downstream", "history",
             "fix_check", "pin", "pins", "production", "agent_versions")


@dataclass(frozen=True)
class World:
    """What a client is pointed at for one session."""

    home: str                 #: the home address, ending `/api/v1`
    home_token: str           #: the home address's token
    cloud: str | None         #: the cloud address, or None when signed out
    cloud_token: str | None   #: the cloud token, or None when signed out
    signed_in: bool
    folder: Path              #: the system's folder: a built fixture's `repo`
    system: str               #: the system's name
    #: Added at 1.2 (KT16): the name the connected MCP client declares when it connects (its `initialize`'s
    #: `clientInfo.name`). An MCP server's driver connects its client under this name; `None` leaves it to the driver.
    client_name: str | None = None


class Client(Protocol):
    """One lab client, driven."""

    #: A short name for reports, for example `poisson-mcp`.
    name: str

    #: The client word it sends in `X-Poisson-Client`: one of `WORDS`.
    word: str

    #: The scripts this client's surface must have: names from `SCRIPTS`, `everything` among
    #: them. A test holds the client to each one it states, and a stated script the driver
    #: cannot run (`NotImplementedError`) fails the test. A script it does not state is one its
    #: surface has no way to do (the dashboard has no `sign_in`); the test holds it to nothing
    #: for that script.
    scripts: Collection[str]

    def session(self, world: World, script: str) -> str:
        """Run one of `SCRIPTS` against the addresses in `world`, with nothing kept
        from an earlier session, and give back everything the client showed, as
        text. For the MCP server that is the text of its tool results. Only a script
        the driver states in `scripts` is ever asked for."""

    def tools(self) -> Sequence[str]:
        """The tools the MCP server lists. Any other client gives an empty list."""

    def source(self) -> Sequence[Path]:
        """The client's own source files (KT1 reads them)."""


def scripts_problem(client: Any) -> str | None:
    """Why a driver's `scripts` is not a statement of its scripts, or None when it is."""
    stated = getattr(client, "scripts", None)
    if stated is None or isinstance(stated, str):
        return "it needs `scripts`, the scripts its surface must have (CLIENTS.md)"
    unknown = sorted(set(stated) - set(SCRIPTS))
    if unknown:
        return f"`scripts` names {unknown}, which are not scripts; the scripts are {list(SCRIPTS)}"
    if ALWAYS not in stated:
        return f"`scripts` leaves out `{ALWAYS}`, which every surface has"
    return None


def has(client: Any, script: str) -> bool:
    """The client's surface must have this script: its driver states it."""
    return script in client.scripts


def shown(client: Any, world: World, script: str) -> str | None:
    """What the client showed for a script it states. None for a script it does not state: its
    surface has none, and the test holds it to nothing there. A stated script the driver cannot
    run fails the test: it is not held to nothing."""
    if not has(client, script):
        return None
    try:
        return client.session(world, script)
    except NotImplementedError:
        import pytest

        pytest.fail(f"{getattr(client, 'name', client.word)} states the `{script}` script (its driver's `scripts`) and "
                    f"cannot run it: `session` raised NotImplementedError. A stated script is never held to nothing "
                    f"(CLIENTS.md).", pytrace=False)
