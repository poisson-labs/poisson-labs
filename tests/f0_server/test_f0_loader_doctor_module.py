"""F0.68 to F0.75: the data rules, the loader, `poisson doctor`, and the module itself."""

from __future__ import annotations

import ast
import http.server
import importlib.util
import json
import re
import subprocess
import sys
import threading
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from conftest import built
from f0_support import (REPO, Box, Lab, Shared, answers, digests, free_port, local_server, moved, names_of, q, run_to_end, said,
                        shared_support, stamp)

SERVER_KEYS = ["state", "address", "started_at", "contract", "version"]
LINE = re.compile(r"^local server\s+(.*)$", re.M)


# ---------------------------------------------------------------- F0.68, F0.69


def test_f0_68_holds_the_shared_tests_of_the_data_rules(shared: Shared) -> None:
    """F0.68: the shared LT8, LT10, OT51, OT52 and OT53."""
    shared.holds("LT8", "LT10", "OT51", "OT52", "OT53")


def test_f0_68_no_log_line_and_no_error_stream_holds_a_marker(labs: Any, capfd: pytest.CaptureFixture) -> None:
    """F0.68: after the scripted session, a finished job, a failed read and a refused call, no
    line of any job's log, on disk or through O27, and nothing the server wrote to its error
    stream or its output, holds the key, the prompt or the output marker.
    The session's and the `flaky` comparisons are each planned after a baseline of their
    scenarios has run (`baseline_for`), so each covers only scenarios its baseline ran."""
    lab = labs("setup_pending")
    lab.session()
    shared_support.baseline_for(lab.api, lab.fx, "flaky")
    run_to_end(lab.api, lab.fx, "flaky")
    lab.tools.remove("poisson-trace")
    lab.api.get(f"/runs/{q(lab.captured)}/where")
    lab.api.put(f"/systems/{lab.s}/send", {"send": True, "tool_names": "clear", "key_env": None, "by": "x", "api_key": lab.fx.markers["key"]})
    lab.api.get(f"/runs/{q(lab.captured)}/rows/{q(lab.rows(lab.captured)[0]['id'])}/content", headers={"X-Poisson-Content": "yes"})
    markers = [lab.fx.markers[m] for m in ("key", "prompt", "output", "names_key")]
    logs = sorted((lab.home / "jobs").glob("*/log.jsonl"))
    assert len(logs) >= 16
    for log in logs:
        text = log.read_text(encoding="utf-8")
        assert not [m for m in markers if m in text], log
    for name in names_of(lab.api, "/jobs"):
        for line in lab.api.items(f"/jobs/{q(name)}/log"):
            assert not [m for m in markers if m in json.dumps(line)], name
    lab.close()
    streams = capfd.readouterr()
    for text in (streams.out, streams.err):
        assert not [m for m in markers if m in text]
        assert lab.backend.token not in text


def test_f0_68_no_file_holds_a_key(labs: Any) -> None:
    """F0.68: after the same, no file the server wrote holds the key's value."""
    lab = labs("setup_pending")
    before = digests(lab.root)
    lab.session()
    run_to_end(lab.api, lab.fx)
    wrote = moved(before, digests(lab.root))
    assert wrote
    for rel in wrote:
        file = lab.root / rel
        if file.is_file():
            data = file.read_bytes()
            assert lab.fx.markers["key"].encode() not in data and lab.fx.markers["names_key"].encode() not in data, rel


@pytest.mark.parametrize("field", ["cloud_address", "cloud_token"])
def test_f0_69_o17_refuses_a_cloud_address_or_token(lab: Lab, field: str) -> None:
    """F0.69: O17 with a `cloud_address` or a `cloud_token` field answers `unknown_field` and
    writes nothing."""
    before = stamp(lab.root)
    body = {"send": True, "tool_names": "clear", "key_env": None, "by": "Sam Tester",
            field: "https://cloud.poisson.invalid/api/v1" if field == "cloud_address" else "pct-cloud-token-5d1e8a3c7b9f"}
    lab.api.put(f"/systems/{lab.s}/send", body).must_be_error(400, "unknown_field")
    assert moved(before, stamp(lab.root)) == []
    assert lab.api.get(f"/systems/{lab.s}/send").must_be(200).json["send"] is False


# ---------------------------------------------------------------- F0.70, F0.71: the loader


def test_f0_70_the_loader_has_every_name_of_loader_md(lab: Lab) -> None:
    """F0.70: the loader's object is `local`, named `local-server`, and its backend has every
    name of LOADER.md: the contract's five, `close`, and the seven beyond them.

    `written` lists the ten kinds of file contract 1.2 names."""
    from poisson_contract_tests.loader import check_backend, check_loader

    loader = local_server.loader
    check_loader(loader)
    assert (loader.name, loader.kind) == ("local-server", "local")
    b = lab.backend
    check_backend(b)
    assert b.address == f"http://127.0.0.1:{b.port}/api/v1"
    assert b.token == (lab.home / "service.token").read_text(encoding="utf-8").strip()
    assert b.root == lab.root and dict(b.tokens) == {}
    assert set(b.written) == {"token", "install", "plans", "jobs", "registration", "run_layer", "pins", "production", "imports", "tags"}
    assert callable(b.outbound) and callable(b.files_touched) and callable(b.tool_commands)
    assert isinstance(list(b.outbound()), list) and all(isinstance(p, Path) for p in b.files_touched())


def test_the_loaders_session_is_the_dashboards_and_its_member_is_whoamis(lab: Lab) -> None:
    """`session` gives the cookie of a dashboard session this server opened, once whatever the role, and the id
    O3 names; a role the contract does not have is refused."""
    whoami = lab.api.get("/whoami").must_be(200).json["by"]["id"]
    for role in ("admin", "member", "viewer"):
        cookie, member = lab.backend.session(role)
        assert cookie.split("=")[0] == "poisson_session" and member == whoami
        lab.api.get("/systems", client="dashboard", token=None, headers={"Cookie": cookie}).must_be(200)
    lab.api.get("/systems", client="dashboard", token=None).must_be_error(401, "no_token")
    with pytest.raises(ValueError):
        lab.backend.session("owner")


def test_unhealthy_takes_the_home_folder_and_close_puts_it_back(lab: Lab) -> None:
    """`unhealthy` leaves the server running over a home that is not there; `close` puts back what it held."""
    held = digests(lab.home)
    lab.backend.unhealthy()
    assert not lab.home.exists()
    lab.close()
    after = digests(lab.home)
    assert set(held) <= set(after)


def test_f0_70_the_loaders_limits_are_get_contracts(lab: Lab) -> None:
    """F0.70: `limits` equals `GET /contract`'s: one tenant, one token, and a checkout."""
    served = lab.api.get("/contract", token=None).must_be(200).json
    assert dict(served["limits"]) == dict(lab.backend.limits) == {"tenants": 1, "tokens": 1, "checkout": True}
    # The server speaks contract 1.3.
    assert served["contract"] == "1.3"


def test_f0_70_the_clock_restart_and_advance_are_the_loaders(lab: Lab) -> None:
    """F0.70: the clock starts at the fixture's instant and `advance` moves it; `restart`
    serves again at the same address with the same token, the clock where it stood."""
    address, token = lab.backend.address, lab.backend.token
    first = lab.api.post(f"/systems/{lab.s}/plans", lab.fx.plans["compare"]).must_be(201).json["created_at"]
    assert first.startswith("2026-11-16T12:0")
    lab.backend.advance(3 * 3600)
    lab.backend.restart()
    assert (lab.backend.address, lab.backend.token) == (address, token)
    assert lab.api.post(f"/systems/{lab.s}/plans", lab.fx.plans["compare"]).must_be(201).json["created_at"].startswith("2026-11-16T15:0")
    health = lab.api.get("/health", token=None).must_be(200).json
    assert health["ok"] is True and health["started_at"].startswith("2026-11-16T15:0")


def test_f0_70_the_loader_sees_what_the_server_opens_and_runs(lab: Lab) -> None:
    """F0.70: `files_touched()` holds the files the server read, `tool_commands()` the tools
    it ran (the change library's asks among them), and `outbound()` no host but this machine."""
    lab.session()
    touched = {str(p) for p in lab.backend.files_touched()}
    assert str(lab.folder / "poisson.toml") in touched
    tools = {c[0] for c in lab.backend.tool_commands()}
    assert {"poisson-prove", "poisson-trace", "poisson-graph"} <= tools
    asked = [c for c in lab.backend.tool_commands() if c[0] == "poisson-graph"]
    assert any(f"home={lab.fx.registration['here']}" in c for c in asked)
    setups = [a.split("=", 1)[1] for c in asked for a in c if a.startswith("setup=")]
    assert setups and all(Path(p).resolve() == (lab.folder / "poisson.toml").resolve() for p in setups), setups
    assert any("as_of=" + lab.fx.accepted_at in c for c in asked)
    assert all(h in ("127.0.0.1", "localhost", "::1") for h in lab.backend.outbound()), lab.backend.outbound()


def test_f0_70_the_plugin_runs_groups_o_and_l_and_skips_ot23_alone(shared: Shared) -> None:
    """F0.70: through the loader the plugin runs exactly groups O and L of the installed
    catalogue, and leaves one not run: OT23, for the one token.

    The counts are the catalogue's own (124 and 16 at poisson-contract-tests 1.2.0). OT46 is run:
    neither `poisson-trace.where/1` nor `poisson-trace.compare/1` is in `tools_waiting`."""
    from poisson_contract_tests import catalogue

    got = shared.outcomes
    assert sorted(got) == sorted([f"OT{n}" for n in range(1, catalogue.COUNTS["O"] + 1)] + [f"LT{n}" for n in range(1, catalogue.COUNTS["L"] + 1)])
    assert sorted(i for i, outcome in got.items() if outcome == "skipped") == ["OT23"]


def test_f0_71_pages_are_twelve_one_per_page_id(lab: Lab) -> None:
    """F0.71: `backend.pages` holds twelve addresses, one per page id, each answering 200 with
    a session; none holds a code."""
    pages = list(lab.backend.pages)
    assert len(pages) == len(set(pages)) == len(local_server.PAGE_IDS) == 12
    cookie = lab.cookie()
    for page in pages:
        assert page.startswith(lab.origin + "/") and "code=" not in page
        reply = lab.open_page(page, cookie=cookie)
        assert reply.status == 200 and reply.content_type == "text/html", (page, reply.status)
    routes = [p.removeprefix(lab.origin) for p in pages]
    s = lab.fx.system
    assert routes[0] == f"/{s}/changes" and routes[1].startswith(f"/{s}/changes/") and routes[2] == f"/{s}/runs"
    assert routes[4].startswith(f"/{s}/baselines/") and routes[7].count("/conversations/") == 1
    assert routes[8:] == [f"/{s}/map", f"/{s}/setup", "/systems", "/cloud"]


# ---------------------------------------------------------------- F0.72, F0.73: doctor


@pytest.fixture
def box(tmp_path: Path) -> Iterator[Box]:
    if not built():
        yield None
        return
    b = Box(tmp_path / "box")
    yield b
    b.close()


class Other(http.server.BaseHTTPRequestHandler):
    """Another program on the address: it answers every path, and not as the lab's server."""

    def do_GET(self) -> None:  # noqa: N802
        body = b"<html>some other program</html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a: Any) -> None:
        pass


def doctor(box: Box, *args: str) -> subprocess.CompletedProcess:
    return box.run("doctor", *args)


def doctor_json(box: Box) -> dict:
    done = doctor(box, "--json")
    return json.loads(done.stdout)


def the_line(box: Box) -> str:
    out = doctor(box).stdout
    found = LINE.findall(out)
    assert len(found) == 1, f"`doctor` prints no one `local server` line:\n{out}"
    lines = out.splitlines()
    at = next(i for i, l in enumerate(lines) if l.startswith("local server"))
    assert lines[at - 1].startswith("git"), "the server's line does not come straight after git's"
    return found[0].strip()


def test_f0_72_doctor_says_the_server_is_stopped(box: Box) -> None:
    """F0.72: with no address file, the line is `stopped · poisson up` and `server` is
    `stopped` with every other key `null`."""
    assert the_line(box) == "stopped · poisson up"
    server = doctor_json(box)["server"]
    assert list(server) == SERVER_KEYS
    assert server == {"state": "stopped", "address": None, "started_at": None, "contract": None, "version": None}


def test_f0_72_doctor_says_the_server_is_running(box: Box) -> None:
    """F0.72: with the server up, the line is `running at localhost:<port> since HH:MM UTC ·
    contract 1.3`, and `server` holds its state, address, start, contract and version."""
    assert box.up().returncode == 0
    health = answers(box.port).json
    hhmm = health["started_at"][11:16]
    assert the_line(box) == f"running at localhost:{box.port} since {hhmm} UTC · contract 1.3"
    server = doctor_json(box)["server"]
    assert list(server) == SERVER_KEYS
    assert server["state"] == "running" and server["address"] == f"http://127.0.0.1:{box.port}/api/v1"
    assert server["started_at"] == health["started_at"] and server["contract"] == "1.3"
    import poisson_labs

    assert server["version"] == poisson_labs.__version__


def test_f0_72_doctor_says_the_server_is_not_answering(box: Box) -> None:
    """F0.72: with an address file and nothing answering, the line is `not answering at
    localhost:<port> · poisson up`."""
    box.home.mkdir(mode=0o700)
    port = free_port()
    box.address_file.write_text(f"http://127.0.0.1:{port}/api/v1\n", encoding="utf-8")
    assert the_line(box) == f"not answering at localhost:{port} · poisson up"
    server = doctor_json(box)["server"]
    assert server == {"state": "not_answering", "address": f"http://127.0.0.1:{port}/api/v1", "started_at": None,
                      "contract": None, "version": None}


def test_f0_72_doctor_says_another_program_answers(box: Box) -> None:
    """F0.72: with something else answering on that address, the line is `another program
    answers at localhost:<port> · poisson up --port N`."""
    other = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Other)
    threading.Thread(target=other.serve_forever, daemon=True).start()
    try:
        port = other.server_address[1]
        box.home.mkdir(mode=0o700)
        box.address_file.write_text(f"http://127.0.0.1:{port}/api/v1\n", encoding="utf-8")
        assert the_line(box) == f"another program answers at localhost:{port} · poisson up --port N"
        server = doctor_json(box)["server"]
        assert server == {"state": "other_program", "address": f"http://127.0.0.1:{port}/api/v1", "started_at": None,
                          "contract": None, "version": None}
    finally:
        other.shutdown()
        other.server_close()


def test_f0_72_the_document_has_22_fields_schema_first(box: Box) -> None:
    """F0.72: `doctor --json` has 22 fields, `schema` first: the first 18, `server` after `git`, then
    `tools`, `demo` and `installer`."""
    doc = doctor_json(box)
    keys = list(doc)
    assert keys[0] == "schema" and doc["schema"] == "poisson.cli.doctor/1"
    assert len(keys) == 22 and keys[keys.index("git") + 1] == "server", keys
    assert keys[-3:] == ["tools", "demo", "installer"], keys


def test_f0_73_a_stopped_server_changes_nothing_of_doctors_answer(box: Box) -> None:
    """F0.73: with the server stopped, `doctor` exits as it does with it running, with the
    same last line; every other field of the document is the same."""
    stopped, stopped_doc = doctor(box), doctor_json(box)
    assert box.up().returncode == 0
    running, running_doc = doctor(box), doctor_json(box)
    assert stopped.returncode == running.returncode
    assert stopped.stdout.strip().splitlines()[-1] == running.stdout.strip().splitlines()[-1]
    assert {k: v for k, v in stopped_doc.items() if k != "server"} == {k: v for k, v in running_doc.items() if k != "server"}


def test_f0_73_doctor_starts_nothing_and_writes_nothing(box: Box) -> None:
    """F0.73: `doctor`, with the server stopped and with a stale address file, starts no
    server and makes or changes no file, the home folder included."""
    doctor(box)
    doctor(box, "--json")
    assert not box.home.exists(), "`doctor` made the home folder"
    box.home.mkdir(mode=0o700)
    port = free_port()
    box.address_file.write_text(f"http://127.0.0.1:{port}/api/v1\n", encoding="utf-8")
    before = (stamp(box.home), stamp(box.cwd))
    doctor(box)
    doctor(box, "--json")
    assert (stamp(box.home), stamp(box.cwd)) == before
    assert answers(port) is None, "`doctor` started a server"
    assert box.address_file.exists(), "`doctor` removed the address file"


# ---------------------------------------------------------------- F0.74, F0.75: the module


WATCHED_IMPORT = r"""
import json, sys, threading
seen = {"sockets": [], "writes": [], "starts": []}
def hook(event, args):
    if event == "socket.__new__" or event.startswith(("socket.bind", "socket.connect", "socket.getaddrinfo")):
        seen["sockets"].append(event)
    elif event == "open":
        mode = args[1] if isinstance(args[1], str) else ""
        flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
        if any(c in mode for c in "wax+") or flags & 0o3:
            seen["writes"].append(str(args[0]))
    elif event in ("os.mkdir", "os.rename", "os.remove", "subprocess.Popen", "os.exec", "os.posix_spawn", "os.fork"):
        seen["starts"].append(event)
sys.addaudithook(hook)
import poisson_labs.server
import poisson_labs.server.engines as engines
seen["threads"] = [t.name for t in threading.enumerate()]
seen["engines"] = [getattr(engines, n) is None for n in ("propose", "pending", "read_result")]
seen["serve"] = callable(poisson_labs.server.serve)
seen["loaded"] = sorted(m for m in sys.modules if m.split(".")[0] in ("poisson_prove", "poisson_trace", "mcp", "pandas"))
print(json.dumps(seen))
"""


def test_f0_74_importing_the_module_starts_nothing(lab: Lab, tmp_path: Path) -> None:
    """F0.74: importing the server module starts no thread, opens no socket, writes no file
    and starts no program; its three engines are `None` and `serve` is there to call."""
    env = {**lab.backend.environment(), "POISSON_LAB_HOME": str(tmp_path / "never-made")}
    done = subprocess.run([sys.executable, "-c", WATCHED_IMPORT], env=env, capture_output=True, text=True, cwd=str(tmp_path))
    assert done.returncode == 0, done.stderr
    seen = json.loads(done.stdout.strip().splitlines()[-1])
    assert seen["threads"] == ["MainThread"], seen["threads"]
    assert seen["sockets"] == [] and seen["writes"] == [] and seen["starts"] == [], seen
    assert seen["engines"] == [True, True, True] and seen["serve"] is True
    assert not (tmp_path / "never-made").exists()


def test_f0_75_the_wheels_requirements_gain_nothing(lab: Lab) -> None:
    """F0.75: the project's requirements are the ones listed below, and no extra was added
    for the server."""
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    # The requirements are the lab's first two (`poisson-graph`, `mcp`) and the open harness's
    # five, none for the server. The demo's wheel is the eighth, at one exact version. Trace is
    # the ninth: the lab reads one scenario of a run through its `--scenario`, so it is required
    # from the release that holds it, and left out on a Python it does not support. One install
    # then brings the other tools: Prove, Tasks (left out where Trace is) and Break, each from its
    # floor. Twelve in all, and still none for the server.
    assert project["dependencies"] == [
        "poisson-graph>=0.1.0", "mcp>=2.3,<3", "opentelemetry-api>=1.45", "opentelemetry-sdk>=1.45",
        "httpx>=0.29", "requests>=2.34.2", "openai>=3.60", "poisson-prove>=0.6.0",
        'poisson-trace>=0.4.0; python_version < "3.14"',
        'poisson-tasks>=0.4.5; python_version < "3.14"',
        "poisson-break>=0.3.1", "poisson-labs-demo==0.1.0",
    ]  # fmt: skip


def server_sources() -> list[Path]:
    spec = importlib.util.find_spec("poisson_labs.server")
    assert spec is not None and spec.origin
    origin = Path(spec.origin)
    return sorted(origin.parent.rglob("*.py")) if origin.name == "__init__.py" else [origin]


def test_f0_75_the_module_imports_only_the_standard_library_the_tools_and_the_labs_own(lab: Lab) -> None:
    """F0.75: no source file of the server imports a package outside the standard library, the
    three tools and the lab's own; nor the chat, the MCP server, a web framework or an HTTP
    client package."""
    allowed = set(sys.stdlib_module_names) | {"poisson_labs", "poisson_prove", "poisson_trace", "poisson_graph"}
    # The change library's core and its downstream package are `poisson_graph` and
    # `poisson_graph.downstream`. Its git, setup and otel packages sit under the same name and
    # are not allowed.
    others = ("poisson_graph.git", "poisson_graph.setup", "poisson_graph.otel")
    banned_own = ("poisson_labs.chat", "poisson_labs.mcp")
    sources = server_sources()
    assert sources
    for file in sources:
        tree = ast.parse(file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
            for name in names:
                assert name.split(".")[0] in allowed, f"{file.name} imports {name}"
                assert not any(name == o or name.startswith(o + ".") for o in others), f"{file.name} imports {name}"
                assert not name.startswith(banned_own), f"{file.name} imports {name}"


def test_f0_75_the_server_serves_with_no_third_party_module_loaded(lab: Lab) -> None:
    """F0.75: with the server serving in this process, no web framework and no HTTP client
    package has been loaded."""
    lab.session()
    for name in ("flask", "fastapi", "starlette", "uvicorn", "aiohttp", "requests", "httpx", "urllib3", "django", "tornado", "bottle", "werkzeug"):
        assert name not in sys.modules, f"{name} was loaded"
