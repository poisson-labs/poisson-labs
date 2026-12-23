"""No person's name is sent to a team container. These tests stand beside the frozen
`tests/f14_team/` tests of TC.46 and `test_n7_…`.

The rule is held where every call leaves from, `poisson_labs.server.client.Lab`: with
`POISSON_TEAM` set, or once an answer has carried `X-Poisson-Team`, a `by` goes out with no
name. Elsewhere a call is as it was. No test here reaches beyond this machine's loopback.
"""

from __future__ import annotations

import ast
import http.server
import json
import re
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "poisson_labs"


class Server:
    """A stand-in for the address a client calls: it keeps each body, and answers 200."""

    def __init__(self, team: str | None = None) -> None:
        self.bodies: list[Any] = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def _answer(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                if self.command != "GET":
                    outer.bodies.append(json.loads(raw) if raw else None)
                self.send_response(200)
                if team is not None:
                    self.send_header("X-Poisson-Team", team)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            do_GET = do_POST = do_PUT = _answer

            def log_message(self, *args: Any) -> None:
                pass

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.http.shutdown()
        self.http.server_close()


@pytest.fixture
def servers() -> Iterator[Any]:
    made: list[Server] = []

    def make(team: str | None = None) -> Server:
        made.append(Server(team))
        return made[-1]

    yield make
    for one in made:
        one.close()


def client(server: Server, tmp: Path) -> Any:
    from poisson_labs.server import client as lab_client

    return lab_client.Lab(server.port, "a-made-up-token", "a-made-up-install", "chat", tmp)


def test_n7_on_a_laptop_a_call_is_as_it_was(servers: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("POISSON_TEAM", raising=False)
    server = servers()
    lab = client(server, tmp_path)
    assert lab.on_team() is False
    assert lab.decided_by() == {} and lab.decided_by("Ada Lovelace") == {"by": "Ada Lovelace"}
    lab.post("/plans/p/start", lab.decided_by())
    lab.put("/systems/s/send", {"send": True, "tool_names": "clear", **lab.decided_by("Ada Lovelace")})
    assert server.bodies == [{}, {"send": True, "tool_names": "clear", "by": "Ada Lovelace"}]


@pytest.mark.parametrize("empty", ["", None], ids=["empty", "unset"])
def test_n7_an_empty_poisson_team_is_not_a_team_container(servers: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, empty: str | None) -> None:
    monkeypatch.delenv("POISSON_TEAM", raising=False)
    if empty is not None:
        monkeypatch.setenv("POISSON_TEAM", empty)
    assert client(servers(), tmp_path).on_team() is False


def test_n7_under_poisson_team_by_is_sent_with_no_name(servers: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POISSON_TEAM", "example-team")
    for name in ("USER", "LOGNAME", "GIT_AUTHOR_NAME"):
        monkeypatch.setenv(name, "Ada Lovelace")
    server = servers()
    lab = client(server, tmp_path)
    assert lab.on_team() is True
    assert lab.decided_by() == {"by": None} and lab.decided_by("Ada Lovelace") == {"by": None}
    lab.post("/plans/p/start", lab.decided_by("Ada Lovelace"))
    assert server.bodies == [{"by": None}]
    assert "by" in server.bodies[0], "`by` is sent, with no name"


def test_n7_under_poisson_team_a_name_given_by_any_call_site_never_leaves(servers: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A call site that builds its own `by`, one there now or one added later: the name is
    dropped where the call leaves, and every other field goes as it was given."""
    monkeypatch.setenv("POISSON_TEAM", "example-team")
    server = servers()
    lab = client(server, tmp_path)
    given = {"send": True, "tool_names": "clear", "key_env": None, "by": "Ada Lovelace"}
    lab.put("/systems/s/send", given)
    lab.post("/plans/p/start", {"by": "Ada Lovelace"})
    lab.post("/jobs/j/stop", {"by": "Ada Lovelace"})
    assert server.bodies == [{"send": True, "tool_names": "clear", "key_env": None, "by": None}, {"by": None}, {"by": None}]
    assert given["by"] == "Ada Lovelace", "the caller's own mapping is not changed"
    assert "ada" not in json.dumps(server.bodies).lower()


def test_n7_an_address_that_answers_through_a_gate_is_a_team_container(servers: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("POISSON_TEAM", raising=False)
    server = servers(team="example-team")
    lab = client(server, tmp_path)
    assert lab.on_team() is False, "not known before the first answer"
    lab.get("/health")
    assert lab.on_team() is True
    lab.post("/plans/p/start", {"by": "Ada Lovelace"})
    lab.put("/systems/s/send", {"send": False, "tool_names": "clear", **lab.decided_by("Ada Lovelace")})
    assert server.bodies == [{"by": None}, {"send": False, "tool_names": "clear", "by": None}]


def test_n7_every_call_the_commands_and_the_chat_make_leaves_through_the_one_client() -> None:
    """The rule holds because nothing else in the package talks to the server: outside the
    server's own folder no source opens a connection of its own.

    The lab's API client, `client.py` (F1.7 and F6.6 leave it out too), opens its own loopback
    connection to read results. It is left out of the search, and held in its place to what
    keeps the rule: its one request is a `GET` with no body, so it carries no `by` and no name.

    F11's harness and tapes open connections in `harness/` and `tape/`. Both folders, and their
    subfolders, are left out, as F1.7 and F6.6 leave them out, because neither folder can send a
    `by` or a name. Neither sends to the lab's server at all, and what each does send
    is held in `test_f4_harness_tape_send_no_by.py`. A folder is the folder: a file beside it
    (`harness.py`, `harness_extra/`, `tapes/`) or another folder's `harness/` is still searched.

    F10's one outbound connection in the open lab, the pull request's status on GitHub's API, is
    in `github/_hub.py`. That one file is left out, after a
    reading of it: its three calls go to the host `GITHUB_API_URL` names, with `GITHUB_TOKEN`, and
    its one body is the status's four keys; it imports nothing of the lab's, so it knows neither
    the lab's address nor its token, never reaches the lab's server, and has no `by` and no name
    to send. It is held in its place to that. The run's calls to the lab's own server leave
    through the server's client, so the rest of `github/`, a file beside it and another folder's
    `_hub.py` are still searched.

    The calls to a Poisson Cloud address a person signed in at are in `cloud/_http.py`. That one
    file is left out too, and held in its place to sending nothing to the lab's own server: it
    imports nothing of the lab's server or its client, and names no `by`, and neither the server's
    address nor its token nor where they are kept. The rest of `cloud/` is still searched."""
    reaching = re.compile(r"\bhttp\.client\b|\burllib\.request\b|\bsocket\.(?:create_connection|socket)\b")
    client = SRC / "client.py"
    hub = SRC / "github" / "_hub.py"
    cloud = SRC / "cloud" / "_http.py"
    assert cloud.is_file(), "the package holds no client for a cloud address"
    left_out = ("server", "model", "harness", "tape")
    found = [str(p.relative_to(SRC)) for p in sorted(SRC.rglob("*.py"))
             if not (len(p.relative_to(SRC).parts) > 1 and p.relative_to(SRC).parts[0] in left_out) and p not in (client, hub, cloud)
             and reaching.search(p.read_text(encoding="utf-8"))]
    assert found == [], found
    # `github/_hub.py` in its place: the standard library alone, nothing of the lab's and no way to
    # a person's name; no `by`; no address, token or header of the lab's; GitHub's two variables.
    hub_text = hub.read_text(encoding="utf-8")
    hub_tree = ast.parse(hub_text)
    imported = [alias.name for node in ast.walk(hub_tree) if isinstance(node, ast.Import) for alias in node.names]
    imported += ["." if node.level else str(node.module) for node in ast.walk(hub_tree) if isinstance(node, ast.ImportFrom)]
    assert [name for name in imported if name.split(".")[0] not in sys.stdlib_module_names | {"__future__"}] == [], imported
    assert [name for name in imported if name.split(".")[0] in ("getpass", "pwd", "subprocess", "socket", "socketserver")] == [], imported
    words = [node.value for node in ast.walk(hub_tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    assert "by" not in words and not any(re.search(r"\bby\b\s*[\"']?\s*:", word) for word in words), "github/_hub.py sends a by"
    assert not re.search(r"127\.0\.0\.1|localhost|::1|service\.(?:address|token)|POISSON_LAB_HOME|X-Poisson", hub_text, re.IGNORECASE)
    read = {node.args[0].value for node in ast.walk(hub_tree) if isinstance(node, ast.Call) and node.args
            and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)
            and ast.unparse(node.func) in ("os.environ.get", "os.getenv", "environ.get", "getenv")}
    read |= {node.slice.value for node in ast.walk(hub_tree) if isinstance(node, ast.Subscript) and ast.unparse(node.value) in ("os.environ", "environ")
             and isinstance(node.slice, ast.Constant)}
    assert read == {"GITHUB_API_URL", "GITHUB_TOKEN"}, read
    # `cloud/_http.py` in its place: the standard library and its own package, and nothing by which
    # the lab's own server is found, answered to or told who decided something.
    cloud_text = cloud.read_text(encoding="utf-8")
    cloud_tree = ast.parse(cloud_text)
    named = [alias.name for node in ast.walk(cloud_tree) if isinstance(node, ast.Import) for alias in node.names]
    named += [str(node.module) for node in ast.walk(cloud_tree) if isinstance(node, ast.ImportFrom) and not node.level]
    own = [name for name in named if name.split(".")[0] not in sys.stdlib_module_names | {"__future__"}]
    assert [name for name in own if name not in ("poisson_labs", "poisson_labs.cloud") and not name.startswith("poisson_labs.cloud.")] == [], own
    from_the_lab = [alias.name for node in ast.walk(cloud_tree) if isinstance(node, ast.ImportFrom) for alias in node.names
                    if (node.level == 2 and not node.module) or (node.level == 0 and node.module == "poisson_labs")]
    assert [name for name in from_the_lab if name not in ("cloud", "__version__")] == [], from_the_lab
    assert [node.module for node in ast.walk(cloud_tree) if isinstance(node, ast.ImportFrom) and (node.level > 2 or (node.level == 2 and node.module))] == []
    words = [node.value for node in ast.walk(cloud_tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    assert "by" not in words and not any(re.search(r"\bby\b\s*[\"']?\s*:", word) for word in words), "cloud/_http.py sends a by"
    assert not re.search(r"service\.(?:address|token)|POISSON_LAB_|\.poisson\b|decided_by|import_module|__import__", cloud_text)
    text = client.read_text(encoding="utf-8")
    requests = [node for node in ast.walk(ast.parse(text))
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "request"]
    assert len(requests) == 1, "the API client makes its requests in one place"
    (request,) = requests
    assert isinstance(request.args[0], ast.Constant) and request.args[0].value == "GET", ast.unparse(request)
    assert len(request.args) == 2 and not any(word.arg == "body" for word in request.keywords), ast.unparse(request)
    assert not re.search(r"\b(?:putrequest|endheaders|putheader|send|sendall)\(|\burllib\.request\b|\bsocket\b", text)


def test_n7_approve_starts_a_plan_through_the_rule() -> None:
    """Today's one call site of O24 outside the server (`poisson approve`): its body is the
    rule's, so it sends `by` with no name on a team container and nothing more on a laptop."""
    text = (SRC / "setup_cli.py").read_text(encoding="utf-8")
    starts = re.findall(r"lab\.post\(f\"/plans/\{[^}]+\}/start\",\s*([^)]*\)?)\)", text)
    assert starts == ["lab.decided_by()"], starts
