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
from typing import TYPE_CHECKING, Any, Collection, Mapping, Protocol, Sequence

if TYPE_CHECKING:
    from .cloud import Cloud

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
    "sends",          # sign in and send from a machine of its own: the driver gives `machine()`
)

#: The script that is not run by `session`: a driver that states it gives `machine()`.
SENDS = "sends"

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


class Machine(Protocol):
    """One made-up machine for the clients of contract 1.3 (KT17 to KT30): a home folder, one registered
    system whose setup names `system` and `system_id`, a local server with that system's jobs, a keychain of its
    own, and a clock that moves only when it is told to. Nothing on it reaches a network, an account or
    a real keychain. What a person types is typed at a terminal, and each answer is what they type at
    the next question; a question with no answer given is left with the end of input."""

    project: Path             #: the system's folder, which holds its setup file
    system: str               #: the system's name
    system_id: str            #: the system's id
    address_variable: str     #: the variable a person sets to name another cloud address

    def cloud(self, **how: Any) -> "Cloud":
        """A stand-in cloud telling the time by this machine's clock."""

    def later(self, seconds: float = 5) -> None:
        """The clock moves on."""

    def sign_in(self, address: str, *answers: str, approves: bool = True) -> str:
        """The person signs in at this address in the system's folder, and approves in the browser at once
        (`approves=False`: the test does, or nobody). `answers` are typed at what it asks. Gives what was
        shown. A sign-in that fails gives what it said."""

    def sign_out(self) -> str: ...

    def setting(self, on: bool, *, typed: bool = True) -> str:
        """The repository's send setting: by the client's command, or (`typed=False`) by an edit of the file."""

    def job(self, system: str | None = None) -> tuple[str, bytes]:
        """A job of the system's that ends now. Its result's name, and the bytes of its record."""

    def passes(self, folder: Path | None = None, *, env: Mapping[str, str] | None = None) -> str:
        """What this client does that sends what is waiting, by itself, in this folder."""

    def send(self, name: str, folder: Path | None = None) -> str:
        """One result sent by its name, as a person types it."""

    def earlier(self, *answers: str) -> str:
        """The offer of earlier results, asked for."""

    def register(self, folder: Path, system: str) -> bool:
        """The folder registered with the local server under this name. False where it refuses."""

    def everything(self, *, env: Mapping[str, str] | None = None) -> str:
        """Every command this client has that changes nothing, once round; for the MCP server, every tool."""

    def kept(self) -> dict[str, bytes]:
        """Every file on the machine but where the token is kept, and the words every program was
        started with, by a name each."""

    def reached(self) -> list[tuple[str, int]]:
        """Every host and port a client on this machine connected to or tried to, so far."""

    def keychain_asked(self) -> int:
        """How many times its keychain was asked for anything, so far."""

    def close(self) -> None: ...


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

    def machine(self, scratch: Path) -> Machine:
        """A new machine in this empty folder. Only a driver that states `sends` gives it (since 1.3.5)."""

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
    if SENDS in stated and not callable(getattr(client, "machine", None)):
        return f"`scripts` names `{SENDS}`, and the driver has no `machine` (CLIENTS.md)"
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
