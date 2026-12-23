"""The loader interface: how a backend plugs in.

A backend brings one `Loader`. For each test the plugin builds the fixture folder
that test needs, calls `Loader.start`, and gets a `Backend`. The tests then talk to
`backend.address` over HTTP with `backend.token`, and to nothing else of the backend's.

The contract's loader section names five things on the `backend` object:
`address`, `token`, `limits`, `restart()` and `advance(seconds)`. Those five are
required. Everything else here is marked **beyond the five**: something a named
test needs to see that no HTTP answer can show it (a file on disk, a connection the
server tried to open, an alert it sent). Each says which tests read it. A backend
that lacks one fails those tests with a message that names what is missing; nothing
is skipped for it.

LOADER.md is this interface in prose, with an example.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence, runtime_checkable

#: The words a loader's `kind` may be.
#:   local  the lab's local server: groups O and L run against it
#:   full   a full backend (Local Product, later the hosted one): groups O and F
KINDS = ("local", "full")
GROUPS_FOR = {"local": ("O", "L"), "full": ("O", "F")}


@runtime_checkable
class Backend(Protocol):
    """One running backend, loaded with one fixture folder."""

    #: The base address every call's path is under, ending `/api/v1`.
    #: For example `http://127.0.0.1:53124/api/v1`.
    address: str

    #: A token that holds every scope, as a backend with one fixed token gives.
    token: str

    #: What `GET /contract` says under `limits`: `{"tenants": n or None, "tokens": n or None,
    #: "checkout": true or false}`. The plugin checks it equals the served document, and skips a
    #: starred test whose need is more than a limit. `None` is read as no stated limit: the test runs.
    #: `checkout` (1.3) says whether the backend runs where the repository and the tools are; one that
    #: is not stated is read as `True`. Where it is `False` the open calls such a backend does not
    #: serve have no test run on them ("skipped: no checkout").
    limits: Mapping[str, Any]

    def restart(self) -> None:
        """Stop serving and serve again over the same files, at the same address,
        with the same token and the clock where it stood (OT13, FT33, FT55)."""

    def advance(self, seconds: int) -> None:
        """Move the backend's clock forward by `seconds`, by the loader's own means
        (OT24, FT32, FT51, FT52, and the 60-second codes of OT88, LT12, FT72).
        No shipped build has a call that sets the time."""

    def close(self) -> None:
        """Stop the backend and free what it held. Called once, after the test."""


class Observed(Protocol):
    """**Beyond the five.** What some tests need that HTTP cannot show.

    Each is an attribute or method of the same `backend` object. `need(backend, name)`
    fetches one and fails the test, by name, when the loader does not give it.
    """

    #: The folder this backend reads and writes: its own copy of the fixture's files
    #: (the system's repo at `root/repo`, keeping the fixture's relative paths) and every
    #: file of its own. Tests read it and never write it. A test that holds "nothing was written"
    #: reads every file under it that is one of the fixture's or lies in one of the fixture's
    #: folders, so a file newly made there is seen; it fails where `root/repo/poisson.toml` is absent.
    #: OT54, OT55, OT56, OT65, FT67, FT70, FT92, LT9, LT11, LT14.
    root: Path

    def unhealthy(self) -> None:
        """Make a part this backend needs stop answering, by the loader's own means, from now until
        `close`: `GET /health` then says so. Every loader gives it (1.3). OT129."""

    def session(self, role: str) -> tuple[str, str]:
        """A signed-in member's session, by the loader's own means, since no call of the contract makes
        one: `(cookie, member)`, the value a `Cookie` header carries and that member's id, which a
        change's `by` names. `role` is `admin`, `member` or `viewer`. A backend with one person and no
        roles, as the lab's local server, gives its dashboard's session whatever the role. Every loader
        gives it (1.3). LT17, and every test of a session-only call: FT13 to FT14a, FT47a, FT78a,
        FT100a, FT103a, FT115, FT116a, FT124, FT132 and FT134."""

    def project(self, system_id: str, name: str, send: bool, tenant: str = "own") -> Mapping[str, Any]:
        """For a backend that serves C1 (1.3): the project of the customer's system `system_id`, made
        under this name where there is none, with its `send_records` switch set as `send` says, as an
        admin's session would. Answers `{"id", "name"}`. `tenant` is `own` or, on a backend with a second
        tenant, `other_tenant`. Every test of C1 and C2."""

    def approve(self, user_code: str, member: str = "member") -> None:
        """For a backend that serves C25 (1.3): stands in for the person at the sign-in page, who types
        this code and says yes. `member` says who they are: `member`; `viewer`, the read-only seat;
        `password`, a member who signed in there with a password; `two_teams`, a person in two teams.
        FT118 to FT122 and FT135."""

    def delete_record(self, record_id: str) -> None:
        """For a backend that serves C1 (1.3): deletes a held record, as an admin's session would. FT136."""

    #: More tokens, for the starred tests, on a backend whose limits allow them:
    #: `without_approve` (every scope but `approve`; OT23), `other_tenant` (a token of a
    #: second tenant; FT6, OT10), `person` (a token that names a person; OT73's second
    #: half). A key is left out where the backend has no such token.
    #: On a backend that serves C1 (1.3) also `machine`: a machine's token for the project of the
    #: fixture's system, read after `project` has made that project (FT127, FT131); and `send_only`, any
    #: token whose one scope is `send`, which may be the same one (FT123, FT124).
    tokens: Mapping[str, str]

    def outbound(self) -> Sequence[str]:
        """Every host the server process has tried to open a connection to since
        `start`, loopback included. Each is given by the name the server asked for,
        before it is resolved: an address that is not loopback fails LT8, since nothing
        shows whose it is. LT8."""

    def reach(self, host: str, port: int) -> None:
        """Have the server process itself try one connection to this
        loopback host and port, by the means its own code opens connections, so that the
        attempt is in `outbound()`. LT8 asks for a port it listens on, to see that the
        recording records: an `outbound()` that is always empty has shown nothing."""

    def files_touched(self) -> Sequence[Path]:
        """Every file the server process has opened to read or write since `start`,
        under `root` or not. LT9, and LT11 (a file outside `root` that changed).
        A loader that puts stand-ins in place of the tools leaves out the files of its
        own stand-ins' folder (their commands, their log, a stand-in store): those are the
        loader's, not the server's."""

    #: The kinds of file the local server writes, each with the
    #: glob patterns, relative to `root`, that its files match: `token`, `install`, `plans`, `jobs`,
    #: `registration`, `run_layer`, and since 1.2 `pins`, `production`, `imports`, `tags`. LT11.
    #: A pattern says what the server writes, so it is narrow: one that also takes a file that
    #: is not the server's (the agent's own source, a stray file at the root) fails LT11. One of
    #: the registration's patterns ends `.poisson/lab/registration.json`; the kind may hold more,
    #: for the other files a server keeps as its record of a system (the local server's
    #: `skipped.json`, `consent.jsonl` and ignore file beside the registration, its pointer
    #: to a system's folder, and the setup step's `basis.json` and `accepted.toml`). Every one of
    #: the run layer's patterns holds `.poisson/upstream/`.
    written: Mapping[str, Sequence[str]]

    #: The address of every dashboard page, for a backend that serves the dashboard.
    #: LT10, LT12.
    pages: Sequence[str]

    def tool_commands(self) -> Sequence[Sequence[str]]:
        """Every command line the backend has run a tool with since `start`, as
        argument lists. FT75 (Prove's page is opened without `--json`).

        This holds the change library's downstream command too: the loader's stand-in for it
        records the argument list it was asked with, for every O19, in order. A stand-in that is
        a function in the server's own process records the command line the backend built for
        it. One argument holds the
        word `downstream`. OT61, OT62 and LT14 read the last one for what the backend passed:
        which declared repo the checkout is, each declared repo with its folder, the accept
        time, the instant a core part last changed, the request's `since`, and each relative
        file as its full path under the system's folder."""


class Loader(Protocol):
    """How one backend loads the fixture and starts."""

    #: A short name for reports, for example `local-server` or `local-product`.
    name: str

    #: `local` or `full` (see `KINDS`): which groups run against this backend.
    kind: str

    def start(self, fixture: Path, work: Path, environ: Mapping[str, str]) -> Backend:
        """Load the fixture folder and start serving it.

        fixture  a complete fixture folder (FIXTURE.md), built for this one test.
                 Read it; do not write into it. Its `fixture.json` states the instant
                 the backend's clock starts at (`clock.now`).
        work     an empty folder for this backend alone: its scratch home, its data
                 root, its copy of the fixture. `backend.root` is inside it.
        environ  variables the backend's process must see, beside its own: the key
                 marker's variable and the alert destination's variable. Their names
                 are the fixture's; the values are this test's.

        The loader files the fixture by its own means and by no route under test.
        A run that spends goes to the loader's own $0 stand-in
        for the model, which follows `script/upstream.json`. No key, no model call.
        """


def need(backend: Any, name: str) -> Any:
    """Fetch something beyond the five from the backend, or fail the test saying
    the loader does not give it."""
    import pytest

    if not hasattr(backend, name):
        pytest.fail(
            f"this test reads `backend.{name}`, which this backend's loader does not give "
            f"(LOADER.md, beyond the five). It is not skipped: a backend that cannot show it "
            f"has not passed.", pytrace=False)
    return getattr(backend, name)


def resolve(spec: str) -> Any:
    """`package.module:attribute` to the object. A class or a function is called
    with no arguments to make the loader."""
    module, _, attr = spec.partition(":")
    if not module or not attr:
        raise ValueError(f"{spec!r} is not `package.module:attribute`")
    obj = importlib.import_module(module)
    for part in attr.split("."):
        obj = getattr(obj, part)
    if isinstance(obj, type) or (callable(obj) and not hasattr(obj, "start") and not hasattr(obj, "session")):
        obj = obj()
    return obj


def check_loader(loader: Any) -> None:
    """Refuse a loader that is not one, before any test runs."""
    problems = []
    if not isinstance(getattr(loader, "name", None), str) or not loader.name:
        problems.append("`name` is not a non-empty string")
    if getattr(loader, "kind", None) not in KINDS:
        problems.append(f"`kind` is not one of {KINDS}")
    if not callable(getattr(loader, "start", None)):
        problems.append("`start(fixture, work, environ)` is missing")
    if problems:
        raise TypeError("not a contract-test loader: " + "; ".join(problems))


def check_backend(backend: Any) -> None:
    """Refuse a backend object that lacks one of the contract's five."""
    problems = []
    for name in ("address", "token"):
        if not isinstance(getattr(backend, name, None), str) or not getattr(backend, name):
            problems.append(f"`{name}` is not a non-empty string")
    if isinstance(getattr(backend, "address", None), str) and not backend.address.rstrip("/").endswith("/api/v1"):
        problems.append("`address` does not end `/api/v1`")
    limits = getattr(backend, "limits", None)
    if not isinstance(limits, Mapping) or set(limits) - {"checkout"} != {"tenants", "tokens"}:
        problems.append("`limits` is not a mapping of exactly `tenants`, `tokens` and `checkout`")
    elif not isinstance(limits.get("checkout", True), bool):
        problems.append("`limits`' `checkout` is not `True` or `False`")
    for name in ("restart", "advance", "close"):
        if not callable(getattr(backend, name, None)):
            problems.append(f"`{name}()` is missing")
    if problems:
        raise TypeError("not a contract-test backend: " + "; ".join(problems))


# ---- the client's way in (additions only) ---------------------------------------------------
#
# The change attribution client's any-backend tests (ORC1's HTTP client, demo-stack `door-a`) reach
# a backend through a loader of another shape: a function of a fixture folder and a scratch folder.
# A backend that brings one beside `Loader.start` runs those tests unchanged. This adds to
# `start(fixture, work, environ)` and its `Backend` and changes neither. LOADER.md, "The client's
# way in".

#: The files of the folder the client's way in is handed, each relative to it. The layout is the
#: client's kit's, not this package's `fixture/` (FIXTURE.md, "The client's folder").
CLIENT_FILES = ("install", "caps.toml", "alerts.toml", "prices.toml", "ledger.jsonl", "repo/poisson.toml",
                "change/settings.json", "change/clones.json")

#: The instant a backend's clock starts at when it is loaded through the client's way in. The folder
#: states none; it is the instant the client's kit starts its own stand-in at (GAPS.md, A17).
CLIENT_CLOCK = "2026-11-20T15:04:05Z"


class ClientBackend(Protocol):
    """One running backend, loaded through the client's way in: the contract's five, `plant` and `close`."""

    #: As `Backend.address`: the base address, ending `/api/v1`.
    address: str

    #: A token the `runner` client is accepted with.
    token: str

    #: What `GET /contract` says under `limits`; it holds `tenants` and `tokens`.
    limits: Mapping[str, int | None]

    def restart(self) -> None:
        """Stop serving and serve again over the same data, at the same address, with the same token."""

    def advance(self, seconds: float) -> None:
        """Move the backend's clock forward by `seconds`."""

    def plant(self, *, gateway_run: str, cost_usd: str, seconds_ago: float = 0) -> None:
        """Write one ledger line for this gateway run, in the gateway's own format, as a gateway
        would have written it: `cost_usd` a money string, timed `seconds_ago` before the backend's
        clock. The line goes to the backend's own data under the scratch folder, never into the
        fixture folder. It counts for a run once C21.3 has registered that gateway run."""

    def close(self) -> None:
        """Stop the service and free its port. The scratch folder is left in place."""


class ClientLoad(Protocol):
    """The client's way in: a function of a fixture folder and a scratch folder.

    fixture  a folder holding `CLIENT_FILES`. Read it; never write into it. Other caps, another
             alert setting, further ledger lines or another project name are another folder.
    scratch  a folder for this load alone. It is not empty: the client's tests make the fixture
             folder inside it, at `scratch/fixture`. The backend's data root goes under it, fresh:
             nothing is kept from one load to the next.

    The loader files the folder by its own means and by no route under test: the project under the
    name `repo/poisson.toml` gives (`[system] name`), C22.7's settings from `change/settings.json`,
    C22.8's clones from `change/clones.json`, the caps, the alert setting, the prices and the ledger.
    """

    def __call__(self, fixture: Path, scratch: Path) -> ClientBackend: ...


def resolve_function(spec: str) -> Any:
    """`package.module:function` to the function itself, not called: how the client's way in is
    named (`--contract-client-loader`, and the client's own `DOOR_KIT_BACKEND`)."""
    module, _, attr = spec.partition(":")
    if not module or not attr:
        raise ValueError(f"{spec!r} is not `package.module:function`")
    obj: Any = importlib.import_module(module)
    for part in attr.split("."):
        obj = getattr(obj, part)
    if not callable(obj):
        raise TypeError(f"{spec!r} is not a function of a fixture folder and a scratch folder")
    return obj


def check_client_backend(backend: Any) -> None:
    """Refuse an object the client's tests could not use: the contract's five, `plant` and `close`."""
    problems = []
    for name in ("address", "token"):
        if not isinstance(getattr(backend, name, None), str) or not getattr(backend, name):
            problems.append(f"`{name}` is not a non-empty string")
    if isinstance(getattr(backend, "address", None), str) and not backend.address.rstrip("/").endswith("/api/v1"):
        problems.append("`address` does not end `/api/v1`")
    limits = getattr(backend, "limits", None)
    if not isinstance(limits, Mapping) or not {"tenants", "tokens"} <= set(limits):
        problems.append("`limits` is not a mapping that holds `tenants` and `tokens`")
    for name in ("restart", "advance", "plant", "close"):
        if not callable(getattr(backend, name, None)):
            problems.append(f"`{name}()` is missing")
    if problems:
        raise TypeError("not a backend of the client's way in: " + "; ".join(problems))
