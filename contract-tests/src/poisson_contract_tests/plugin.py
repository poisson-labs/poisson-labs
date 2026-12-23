"""The pytest plugin: options, groups, skips, and the fixtures every test uses.

Run the shared tests from a backend's own repo:

    pytest --pyargs poisson_contract_tests.tests --contract-loader=my_pkg.contract:loader

Run the client tests (group K) from a client's repo:

    pytest --pyargs poisson_contract_tests.tests --contract-client=my_pkg.contract:client

Check a backend's loader of the client's shape (LOADER.md, "The client's way in"); these are
not contract tests:

    pytest --pyargs poisson_contract_tests.loader_checks --contract-client-loader=my_pkg.contract:load

Groups: O the open part, L the local server only, F the full
contract, K the clients. By default the loader's `kind` picks them: `local` runs
O and L, `full` runs O and F; a client runs K. `--contract-groups=O,F` picks by
hand, and each group is also a marker: `-m group_o`.
"""

from __future__ import annotations

import http.server
import json
import os
import re
import threading
from pathlib import Path
from typing import Any

import pytest

from . import CONTRACT, calls, catalogue
from . import clients as clients_module
from . import fixture as fixture_module
from .loader import GROUPS_FOR, check_backend, check_loader, resolve, resolve_function
from .wire import Api

TESTS_PACKAGE = "poisson_contract_tests.tests"
#: The install id the tests send as their own in `X-Poisson-Install`: a sender that is
#: not the backend. A second sender, for the tests about two installs.
TEST_INSTALL = "ins_7zy6xw5vt4sr3qp2nm1kj0hgfe"
OTHER_INSTALL = "ins_0a1b2c3d4e5f6g7h8j9kmnpqrs"
_FUNCTION = re.compile(r"^test_([OLFK]T\d+[ab]?)_(\w+)$")
#: The group O tests run on a backend that holds no checkout (`limits.checkout` false, contract 1.3). It serves
#: O1, O2, O3 and O46; every other group O test is of a call it does not serve.
WITH_NO_CHECKOUT = frozenset({f"OT{n}" for n in range(1, 10)} | {"OT11", "OT12", "OT72", "OT74", "OT89", "OT129", "OT131"})
#: The one that is of such a backend alone.
ONLY_WITH_NO_CHECKOUT = frozenset({"OT131"})
_STASH_LOADER = pytest.StashKey[Any]()
_STASH_CLIENTS = pytest.StashKey[list]()


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("poisson contract tests")
    group.addoption("--contract-loader", default=os.environ.get("POISSON_CONTRACT_LOADER"),
                    help="the backend's loader, as package.module:attribute (LOADER.md)")
    group.addoption("--contract-client", action="append", default=None,
                    help="a client's driver for group K, as package.module:attribute; may be given more than once")
    group.addoption("--contract-client-loader", default=os.environ.get("POISSON_CONTRACT_CLIENT_LOADER"),
                    help="the backend's loader of the client's shape, a function of a fixture folder and a scratch "
                         "folder, as package.module:function; for poisson_contract_tests.loader_checks (LOADER.md)")
    group.addoption("--contract-groups", default=None,
                    help="the groups to run, of O, L, F, K, comma-separated; by default the loader's kind picks them")


def pytest_configure(config: pytest.Config) -> None:
    for g, about in (("o", "the open part: every backend"), ("l", "the lab's local server only"),
                     ("f", "the full contract: a full backend"), ("k", "the clients, against a fake backend")):
        config.addinivalue_line("markers", f"group_{g}: contract tests, group {g.upper()} ({about})")
    config.addinivalue_line("markers", "contract(id): the contract test's id, for example OT12")
    config.addinivalue_line("markers", "scene(name): the fixture scene this test's backend is loaded with (FIXTURE.md)")
    config.addinivalue_line("markers", "needs(*call_ids): cloud calls, and open calls 1.2 adds, this test uses; it is not run until GET /contract says each is served")
    config.addinivalue_line("markers", "waits_on_tools(*schema_ids): tool schema ids this test is frozen against; it is not run while GET /contract's `tools_waiting` names any of them (OT46)")
    config.addinivalue_line("markers", "later(what): frozen for a later minor: not run until the loader's `later` names it, and on no backend of this minor")
    config.addinivalue_line("markers", "starred(tenants=1, tokens=1): set by the plugin from the catalogue; skipped when a limit is lower")
    spec = config.getoption("--contract-loader")
    loader = None
    if spec:
        loader = resolve(spec)
        check_loader(loader)
    config.stash[_STASH_LOADER] = loader
    clients = [resolve(s) for s in (config.getoption("--contract-client") or [])]
    for c in clients:
        if not callable(getattr(c, "session", None)) or not isinstance(getattr(c, "word", None), str):
            raise pytest.UsageError("--contract-client: not a client driver (CLIENTS.md): it needs `word` and `session`")
        problem = clients_module.scripts_problem(c)
        if problem:
            raise pytest.UsageError(f"--contract-client: not a client driver (CLIENTS.md): {problem}")
    config.stash[_STASH_CLIENTS] = clients


def _ours(item: pytest.Item) -> bool:
    module = getattr(item, "module", None)
    return bool(module and module.__name__.startswith(TESTS_PACKAGE + "."))


def selected_groups(config: pytest.Config) -> set[str] | None:
    """The groups to run, or None when nothing says (then every test is kept)."""
    asked = config.getoption("--contract-groups")
    if asked:
        groups = {g.strip().upper() for g in asked.split(",") if g.strip()}
        bad = groups - set("OLFK")
        if bad:
            raise pytest.UsageError(f"--contract-groups: {sorted(bad)} are not groups; the groups are O, L, F, K")
        return groups
    groups: set[str] = set()
    loader = config.stash[_STASH_LOADER]
    if loader is not None:
        groups |= set(GROUPS_FOR[loader.kind])
    if config.stash[_STASH_CLIENTS]:
        groups.add("K")
    return groups or None


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    groups = selected_groups(config)
    keep, drop = [], []
    for item in items:
        if not _ours(item):
            keep.append(item)
            continue
        match = _FUNCTION.match(item.originalname if hasattr(item, "originalname") else item.name)
        entry = catalogue.BY_ID.get(match.group(1)) if match else None
        if entry is None or entry.function != match.group(0):
            raise pytest.UsageError(
                f"{item.nodeid}: a shared contract test is named test_<id>_<contract name>, "
                f"for a row of the catalogue; this one is not")
        item.add_marker(getattr(pytest.mark, f"group_{entry.group.lower()}"))
        item.add_marker(pytest.mark.contract(entry.id))
        if entry.starred:
            item.add_marker(pytest.mark.starred(tenants=entry.tenants, tokens=entry.tokens))
        (keep if groups is None or entry.group in groups else drop).append(item)
    if drop:
        config.hook.pytest_deselected(items=drop)
        items[:] = keep


# ---------------------------------------------------------------- the fixtures


def _entry(request: pytest.FixtureRequest) -> catalogue.Entry:
    return catalogue.BY_ID[request.node.get_closest_marker("contract").args[0]]


@pytest.fixture(scope="session")
def contract_loader(request: pytest.FixtureRequest) -> Any:
    loader = request.config.stash[_STASH_LOADER]
    if loader is None:
        raise pytest.UsageError("a backend test needs a loader: pass --contract-loader=package.module:attribute (LOADER.md)")
    return loader


@pytest.fixture(scope="session")
def client_load(request: pytest.FixtureRequest) -> Any:
    """The backend's loader of the client's shape (LOADER.md, "The client's way in"), for the loader checks."""
    spec = request.config.getoption("--contract-client-loader")
    if not spec:
        raise pytest.UsageError("a loader check needs the client's way in: pass "
                                "--contract-client-loader=package.module:function (LOADER.md)")
    return resolve_function(spec)


@pytest.fixture(scope="session")
def contract_clients(request: pytest.FixtureRequest) -> list:
    clients = request.config.stash[_STASH_CLIENTS]
    if not clients:
        raise pytest.UsageError("a client test needs a driver: pass --contract-client=package.module:attribute (CLIENTS.md)")
    return clients


class Sink:
    """A loopback receiver for alerts. The fixture's alert destination is the address
    in the variable `environ.alerts`; the backend posts each alert here."""

    def __init__(self) -> None:
        self.received: list[dict] = []
        sink = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                sink.received.append({"path": self.path, "headers": dict(self.headers.items()), "raw": raw})
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a: Any) -> None:
                pass

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}/alerts"
        self.host = f"127.0.0.1:{self._server.server_address[1]}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    @property
    def texts(self) -> list[str]:
        """Each alert as text: every string of its JSON body joined by newlines, or the raw body."""
        out = []
        for alert in self.received:
            try:
                from .wire import strings
                out.append("\n".join(strings(json.loads(alert["raw"]))))
            except ValueError:
                out.append(alert["raw"].decode("utf-8", "replace"))
        return out

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def sink() -> Any:
    s = Sink()
    yield s
    s.close()


@pytest.fixture
def scene(request: pytest.FixtureRequest) -> str:
    marker = request.node.get_closest_marker("scene")
    return marker.args[0] if marker else "base"


@pytest.fixture
def fx(scene: str, tmp_path: Path) -> fixture_module.Fixture:
    """This test's fixture folder, built for its scene, and read."""
    return fixture_module.Fixture(fixture_module.build(scene, tmp_path / "fixture"))


@pytest.fixture
def environ(fx: fixture_module.Fixture, sink: Sink) -> dict[str, str]:
    """The variables the backend's process must see (LOADER.md)."""
    names = fx.environ_names
    env = {names["alerts"]: sink.url, names["names_key"]: fx.markers["names_key"]}
    if fx.flags.get("key", True):
        env[names["key"]] = fx.markers["key"]
    return env


@pytest.fixture
def backend(request: pytest.FixtureRequest, contract_loader: Any, fx: fixture_module.Fixture,
            environ: dict[str, str], tmp_path: Path) -> Any:
    """The backend under test, loaded with this test's fixture: `address`, `token`,
    `limits`, `restart()`, `advance(seconds)`."""
    work = tmp_path / "backend"
    work.mkdir()
    b = contract_loader.start(fx.folder, work, environ)
    try:
        check_backend(b)
        served = Api(b.address, None, TEST_INSTALL).get("/contract", token=None)
        document = served.json if served.status == 200 else {}
        _skips(request, b, document)
        yield b
    finally:
        b.close()


def needs_a_checkout(document: dict) -> None:
    """For a test that loads its own backend: it is not run on one with no checkout (contract 1.3)."""
    if (document.get("limits") or {}).get("checkout", True) is False:
        pytest.skip("skipped: no checkout")


def _skips(request: pytest.FixtureRequest, b: Any, document: dict) -> None:
    entry = _entry(request)
    limits = document.get("limits")
    # `checkout` (1.3): a document that does not state it is read as `true`.
    if entry.group == "O" and entry.id not in WITH_NO_CHECKOUT:
        needs_a_checkout(document)
    if entry.id in ONLY_WITH_NO_CHECKOUT and (limits or {}).get("checkout", True) is not False:
        pytest.skip("skipped: checkout is true")
    if entry.starred:
        if limits is None:
            pytest.fail("GET /contract gives no `limits`, so a starred test cannot be judged", pytrace=False)
        if {"checkout": True, **limits} != {"checkout": True, **b.limits}:
            pytest.fail(f"the loader's limits {dict(b.limits)} are not GET /contract's {limits}", pytrace=False)
        for word, need in (("tenants", entry.tenants), ("tokens", entry.tokens)):
            have = limits.get(word)
            if have is not None and have < need:
                pytest.skip(f"skipped: {word} is {have}")
    later = request.node.get_closest_marker("later")
    if later and later.args[0] not in getattr(b, "later", ()):
        pytest.skip(f"not run: frozen for the minor in which {later.args[0]} (contract 1.3)")
    needs = request.node.get_closest_marker("needs")
    if needs and entry.id != "FT1":
        served = {c.get("id") for c in document.get("calls", []) if c.get("served") is True}
        waiting = [i for i in needs.args if i not in served]
        if waiting and all(i.startswith("O") for i in waiting) and (limits or {}).get("checkout", True) is False:
            pytest.skip("skipped: no checkout")
        if waiting:
            where = ("1.2: open calls it adds are served call by call"
                     if all(i.startswith("O") for i in waiting)
                     else "1.3: a cloud call's test runs once the call is served")
            pytest.skip(f"not run: GET /contract does not say {', '.join(waiting)} is served here yet (contract {where})")
    tools = request.node.get_closest_marker("waits_on_tools")
    if tools:
        # 1.2: a backend names in `tools_waiting` the tool ids it serves from a
        # pre-release. A document of 1.1, with no such key, names none.
        pending = document.get("tools_waiting") or []
        waiting = [i for i in tools.args if i in pending]
        if waiting:
            pytest.skip(f"not run: GET /contract's `tools_waiting` names {', '.join(waiting)} (contract 1.2)")


@pytest.fixture
def api(backend: Any) -> Api:
    """A `cli` client of the backend, with its token and the tests' own install id."""
    return Api(backend.address, backend.token, TEST_INSTALL)


@pytest.fixture
def contract_document(api: Api) -> dict:
    return api.get("/contract", token=None).must_be(200).json


def pytest_report_header(config: pytest.Config) -> list[str]:
    loader = config.stash.get(_STASH_LOADER, None)
    clients = config.stash.get(_STASH_CLIENTS, [])
    groups = selected_groups(config)
    return [
        f"poisson contract tests: contract {CONTRACT}, {len(catalogue.ENTRIES)} tests "
        f"(O {catalogue.COUNTS['O']}, L {catalogue.COUNTS['L']}, F {catalogue.COUNTS['F']}, K {catalogue.COUNTS['K']})",
        f"  backend: {loader.name + ' (' + loader.kind + ')' if loader else 'none given'}; "
        f"clients: {', '.join(getattr(c, 'name', c.word) for c in clients) or 'none given'}; "
        f"groups: {', '.join(sorted(groups)) if groups else 'all (nothing picks)'}",
    ]


__all__ = ["TEST_INSTALL", "OTHER_INSTALL", "Sink", "calls"]
