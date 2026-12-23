"""The read tools and the MCP server: F6.76 to F6.83.

The four read tools are listed beside `downstream`; they are clients of the local server over
loopback, read the address and the token from the lab's home alone, start the server once when
it is down, and make only the twelve read calls.
"""

from __future__ import annotations

import ast
import importlib.util
import os
import re
import time
from pathlib import Path
from typing import Any

import pytest

import f5_documents as d
import f6_support as stage1
import f6r_support as s
from f6r_backend import Backend, worse_world
from f6r_support import Lab

# --- F6.76 ------------------------------------------------------------------------------------------


def _listed(lab: Lab) -> list[dict[str, Any]]:
    async def talk(client: Any) -> list[dict[str, Any]]:
        listed = await client.list_tools()
        return [tool.model_dump(by_alias=True, exclude_none=True) for tool in listed.tools]

    return lab.serve(talk)


def test_f6_76_exactly_five_tools_are_listed(lab: Lab) -> None:
    """F6.76: `downstream`, `systems`, `verdict`, `where_runs_die` and `evidence`, and F9's
    `setup` beside them, six in all; `plan`, `job` and `history` are not listed. The test keeps
    the name it had when five were listed. (It catches `plan` listed.)"""
    names = [tool["name"] for tool in _listed(lab)]
    assert sorted(names) == sorted(s.LISTED) and len(names) == 6
    assert not set(names) & set(s.NOT_YET)


@pytest.mark.parametrize("name", s.READ_TOOLS)
def test_f6_76_each_title_description_and_the_four_hints_to_the_character(lab: Lab, name: str) -> None:
    """F6.76: each tool's title and description are the fixed text to the character, and its hints
    are read-only, not destructive, idempotent, closed world."""
    tool = next(tool for tool in _listed(lab) if tool["name"] == name)
    assert tool["title"] == s.TITLES[name]
    assert tool["description"] == s.DESCRIPTIONS[name]
    assert tool["annotations"] == {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def test_f6_76_downstream_is_listed_as_stage_1_listed_it(lab: Lab) -> None:
    tool = next(tool for tool in _listed(lab) if tool["name"] == "downstream")
    assert tool["title"] == stage1.TOOL_TITLE and tool["description"] == stage1.DESCRIPTION
    assert tuple(tool["inputSchema"]["properties"]) == stage1.INPUT_KEYS
    assert tuple(tool["outputSchema"]["required"]) == stage1.KEYS


_TEXT = {"type": "string", "minLength": 1, "maxLength": 200}
WANTED = {
    "scenario": _TEXT, "change": _TEXT, "run": _TEXT, "system": _TEXT, "experiment": _TEXT,
    "brief": {"type": "boolean"}, "content": {"type": "boolean"},
    "max_hazard_ratio": {"type": "number", "exclusiveMinimum": 1, "maximum": 100},
    "outcome": {"enum": ["resolved", "not resolved"]},
    "step": {"type": "integer", "minimum": 1},
    "seed": {"type": "integer", "minimum": 0},
}


@pytest.mark.parametrize("name", s.READ_TOOLS)
def test_f6_76_each_input_schema_is_its_table(lab: Lab, name: str) -> None:
    """F6.76: one object, the keys of the tool's table and no other, said with
    `additionalProperties` false; no key is required by the schema (what belongs with what is the
    server's own check)."""
    from jsonschema import Draft202012Validator

    schema = next(tool for tool in _listed(lab) if tool["name"] == name)["inputSchema"]
    Draft202012Validator.check_schema(schema)
    assert schema["type"] == "object" and schema["additionalProperties"] is False
    assert sorted(schema["properties"]) == sorted(s.INPUTS[name])
    for key, held in schema["properties"].items():
        wanted = WANTED[key]
        assert {k: held.get(k) for k in wanted} == wanted, key
    valid = Draft202012Validator(schema)
    assert valid.is_valid({}) or name == "evidence"
    assert not valid.is_valid({"anything_else": 1})
    if name == "where_runs_die":
        assert valid.is_valid({"max_hazard_ratio": 1.5}) and not valid.is_valid({"max_hazard_ratio": 1}) and not valid.is_valid({"max_hazard_ratio": 101})
    if name == "systems":
        assert "system" not in schema["properties"]


@pytest.mark.parametrize("name", s.READ_TOOLS)
def test_f6_76_each_output_schema_names_its_ten_keys(lab: Lab, name: str) -> None:
    """F6.76: the ten keys, all required, the tool's document last and "object or null"."""
    from jsonschema import Draft202012Validator

    schema = next(tool for tool in _listed(lab) if tool["name"] == name)["outputSchema"]
    Draft202012Validator.check_schema(schema)
    keys = (*s.HEAD, s.DOCUMENT[name])
    assert tuple(schema["required"]) == keys and tuple(schema["properties"]) == keys
    document = schema["properties"][s.DOCUMENT[name]]
    assert sorted(document["type"]) == ["null", "object"]
    assert schema["properties"]["schema"].get("const") == s.SCHEMAS[name] or schema["properties"]["schema"].get("enum") == [s.SCHEMAS[name]]


def test_f6_76_a_tool_that_is_not_listed_cannot_be_called(lab: Lab) -> None:
    """F6.76: `plan`, `job`, `history` and anything that starts or approves do not answer, and
    nothing is asked of the local server for them. `setup` is listed, and answers, so it is not
    among the names."""

    async def talk(client: Any) -> list[str]:
        answered_to = []
        for name in (*s.NOT_YET, "start", "approve", "stop", "register"):
            try:
                result = await client.call_tool(name, {})
            except Exception:
                continue
            if not result.is_error:
                answered_to.append(name)
        return answered_to

    assert lab.serve(talk) == []
    assert lab.seen() == []


# --- F6.77 ------------------------------------------------------------------------------------------


def test_f6_77_the_instructions_string_is_stage_4s_to_the_character(lab: Lab) -> None:
    async def talk(client: Any) -> tuple[str, str, str | None]:
        return client.server_info.name, client.server_info.version, client.instructions

    name, version, instructions = lab.serve(talk)
    assert (name, version) == (stage1.SERVER_NAME, stage1.lab_version())
    assert instructions == s.INSTRUCTIONS


@pytest.mark.parametrize("client", ["claude-code", "codex", "cursor"])
def test_f6_77_installs_second_line_is_stage_4s_and_the_others_are_as_they_were(lab: Lab, client: str) -> None:
    """F6.77: install's second line reads "it can read results. it cannot start a run or
    spend."; line 1 and line 3 are as `downstream`'s install writes them."""
    lab.box.client(client)
    ran = lab.box.install("--for", client)
    assert ran.code == 0, ran.said
    assert ran.lines[0].startswith("ok  ") and stage1.CLIENTS[client]["file"] in ran.lines[0]
    assert ran.lines[1] == s.INSTALL_LINE_2
    assert ran.lines[2] == stage1.INSTALL_LINE_3
    assert stage1.INSTALL_LINE_2 not in ran.out
    assert "plan runs" not in ran.out, "the install line does not yet say the lab plans runs"


# --- F6.78 ------------------------------------------------------------------------------------------


def test_f6_78_downstream_answers_in_its_own_process_with_the_local_server_stopped(lab: Lab) -> None:
    """F6.78: with the local server stopped, `downstream` answers, no server is started, and
    across a session of `downstream` calls no connection is attempted. (It catches a `downstream`
    that reads through the local server and fails when it is down.)

    That `downstream` answers byte for byte as before is held by its own tests of F6.8 to F6.35
    in `tests/f6_mcp/`."""
    lab.down()
    calls = [("downstream", given) for given in (
        {"ask": "node", "node": "service-1"}, {"ask": "files", "files": ["a.py"]}, {"ask": "working_tree"},
        {"ask": "node", "node": "service-1", "brief": True}, {"ask": "node"})]
    made = lab.ask(*calls, env={"F6R_LOOPBACK_ONLY": "1"})
    assert [c.doc["result"] for c in made] == ["answered", "answered", "answered", "answered", "bad_request"]
    assert all(c.doc["schema"] == stage1.DOCUMENT_SCHEMA and c.doc["untrusted"] == stage1.UNTRUSTED for c in made)
    assert lab.ups() == [], "a server was started for downstream"
    assert lab.net() == [], "downstream tried a connection or a name lookup"
    assert lab.seen() == []
    assert not (lab.home / "service.address").exists()


def test_f6_78_downstream_asks_nothing_of_a_server_that_is_up(lab: Lab) -> None:
    made = lab.ask(("downstream", {"ask": "node", "node": "service-1"}), ("downstream", {"ask": "working_tree"}))
    assert [c.doc["result"] for c in made] == ["answered", "answered"]
    assert lab.seen() == [] and lab.net() == []


# --- F6.79 ------------------------------------------------------------------------------------------

EVERY_TOOL = [
    ("systems", {}),
    ("verdict", {}),
    ("where_runs_die", {}),
    ("evidence", {"scenario": "refund_request", "seed": 105, "content": True}),
]


def test_f6_79_every_request_carries_the_client_word_the_contract_and_the_token(lab: Lab) -> None:
    """F6.79: every request carries `Authorization`, `X-Poisson-Client: mcp` and
    `X-Poisson-Contract: 1.1`; none carries an `Idempotency-Key`."""
    made = lab.ask(*EVERY_TOOL)
    assert [c.doc["result"] for c in made] == ["answered"] * 4
    assert lab.backend.requests
    for seen in lab.backend.requests:
        assert seen.headers.get("x-poisson-client") == "mcp", seen.path
        assert seen.headers.get("x-poisson-contract") == "1.1", seen.path
        assert "idempotency-key" not in seen.headers, seen.path
        if seen.call is not None and seen.call.token:
            assert seen.headers.get("authorization") == f"Bearer {lab.backend.token}", seen.path
    assert {seen.status for seen in lab.backend.requests} == {200}


def test_f6_79_the_token_is_in_no_result_and_on_no_line_of_standard_error(lab: Lab) -> None:
    """F6.79: the token, planted as a marker, appears in no result and no diagnostic line, in
    an answer, a refusal or a bad request."""
    lab.backend.token = "PCT-TOKEN-MARKER-7f3a9c"
    (lab.home / "service.token").write_text(lab.backend.token + "\n", encoding="utf-8")
    calls = [*EVERY_TOOL, ("verdict", {"change": "no-such-change"}), ("verdict", {"nope": 1}), ("evidence", {"scenario": "x", "run": "nope"})]
    made = lab.ask(*calls, sent=True)
    assert [c.doc["result"] for c in made][:4] == ["answered"] * 4
    for call in made:
        assert "PCT-TOKEN-MARKER" not in call.text and "PCT-TOKEN-MARKER" not in (call.sent or "")
    assert "PCT-TOKEN-MARKER" not in lab.stderr() and lab.stderr().count("\n") == len(calls)


def test_f6_79_the_address_and_the_token_come_from_the_labs_home_and_nowhere_else(lab: Lab) -> None:
    """F6.79: never from the project folder, and never from an environment variable that
    holds a token or an address. (It catches the token read from `POISSON_TOKEN`.)"""
    decoy = Backend(worse_world())
    try:
        for folder in (lab.box.project, lab.box.project / ".poisson", lab.box.project / ".poisson" / "lab"):
            folder.mkdir(exist_ok=True)
            (folder / "service.address").write_text(decoy.address + "\n", encoding="utf-8")
            (folder / "service.token").write_text("decoy-token-in-the-project\n", encoding="utf-8")
        env = {name: value for stem in ("POISSON", "POISSON_LAB", "POISSON_SERVICE", "POISSON_API")
               for name, value in ((f"{stem}_TOKEN", "decoy-token-in-the-environment"), (f"{stem}_ADDRESS", decoy.address),
                                   (f"{stem}_URL", decoy.address))}
        made = lab.ask(*EVERY_TOOL, env=env)
        assert [c.doc["result"] for c in made] == ["answered"] * 4
        assert decoy.requests == [], "a request went to an address that was not read from the lab's home"
        assert all("decoy" not in seen.headers.get("authorization", "") for seen in lab.backend.requests)
    finally:
        decoy.close()


def test_f6_79_with_no_lab_home_named_it_is_the_home_folders(lab: Lab) -> None:
    """F6.79: `POISSON_LAB_HOME` when it is set and absolute, otherwise `~/.poisson/lab/`."""
    own = lab.box.home / ".poisson" / "lab"
    own.mkdir(parents=True)
    for name in ("service.address", "service.token"):
        (own / name).write_bytes((lab.home / name).read_bytes())
        (lab.home / name).unlink()
    for env in ({"POISSON_LAB_HOME": ""}, {"POISSON_LAB_HOME": "labhome"}, {"POISSON_LAB_HOME": "./labhome"}):
        lab.forget()
        made = lab.one("verdict", {}, env=env)
        assert made.doc["result"] == "answered", env
        assert lab.ups() == []


# --- F6.80 ------------------------------------------------------------------------------------------


def test_f6_80_with_every_address_but_loopback_made_to_raise_every_tool_works(lab: Lab) -> None:
    """F6.80: with connect and name lookup made to raise for every address but loopback, every
    tool works, and no connection is tried to any address but the home address."""
    made = lab.ask(("downstream", {"ask": "node", "node": "service-1"}), *EVERY_TOOL, env={"F6R_LOOPBACK_ONLY": "1"})
    assert [c.doc["result"] for c in made] == ["answered"] * 5
    port = int(lab.address.split(":")[2].split("/")[0])
    assert lab.net(), "the four tools reach the local server"
    assert all(event["what"] == "connect" and event["to"] in ("127.0.0.1", "::1") for event in lab.net()), lab.net()
    assert port and all(seen.status == 200 for seen in lab.backend.requests)


def test_f6_80_localhost_is_this_machine_whatever_a_lookup_would_say(lab: Lab) -> None:
    """F6.80: no request goes to any address but loopback. With the home address written as
    `localhost` and the lookup of that name answering another machine's address, the tools still
    reach this machine and nothing is sent anywhere else."""
    lab.serve_address(lab.address.replace("127.0.0.1", "localhost"))
    made = lab.ask(*EVERY_TOOL, env={"F6R_LOOPBACK_ONLY": "1", "F6R_LOCALHOST_AWAY": "1"})
    assert [c.doc["result"] for c in made] == ["answered"] * 4
    assert not any(event["what"] == "connect" and event["to"] not in ("127.0.0.1", "::1") for event in lab.net()), lab.net()


def test_f6_80_an_address_that_is_not_loopback_is_never_called(lab: Lab) -> None:
    """F6.80: loopback only. An address file that names another machine is not a server to read
    from: nothing is connected to it."""
    lab.serve_address("http://192.0.2.7:7878/api/v1")
    made = lab.one("systems", {}, env={"F6R_LOOPBACK_ONLY": "1"})
    assert made.doc["result"] == "unavailable"
    assert not any(event["to"] not in ("127.0.0.1", "::1") for event in lab.net() if event["what"] == "connect"), lab.net()
    assert lab.seen() == []


NETWORK_MODULES = {
    "socket", "socketserver", "ssl", "http", "urllib3", "requests", "httpx", "httpcore", "aiohttp", "websockets",
    "websocket", "httplib2", "pycurl", "grpc", "ftplib", "smtplib", "poplib", "imaplib", "telnetlib", "xmlrpc",
}
NETWORK_NAMES = {"urllib.request", "urllib.error"}


def _imports(source: Path) -> list[str]:
    return _names(ast.parse(source.read_text(encoding="utf-8")))


def _names(tree: ast.AST) -> list[str]:
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names += [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
        elif isinstance(node, ast.ImportFrom) and node.level > 0:
            names += [f"poisson_labs.{node.module or ''}".rstrip("."), *(f"poisson_labs.{alias.name}" for alias in node.names)]
    return names


def _network(name: str) -> bool:
    return name.split(".")[0] in NETWORK_MODULES or any(name == bad or name.startswith(bad + ".") for bad in NETWORK_NAMES)


def _lab_sources() -> tuple[Path, list[Path]]:
    found = importlib.util.find_spec("poisson_labs")
    assert found is not None and found.submodule_search_locations
    top = Path(found.submodule_search_locations[0])
    return top, sorted(top.rglob("*.py"))


def _server_imports(tree: ast.AST) -> list[str]:
    """Each module of the local server's own code (`poisson_labs.server` and what is under it) a
    tree imports, by its full name: `from poisson_labs.server import client` is
    `poisson_labs.server.client`, and `import poisson_labs.server` is `poisson_labs.server`."""
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [alias.name for alias in node.names if alias.name.split(".")[:2] == ["poisson_labs", "server"]]
        elif isinstance(node, ast.ImportFrom):
            module = (node.module or "") if node.level == 0 else f"poisson_labs.{node.module or ''}".rstrip(".")
            if module.split(".")[:2] == ["poisson_labs", "server"]:
                found += [f"{module}.{alias.name}" if module == "poisson_labs.server" else module for alias in node.names]
            elif module == "poisson_labs":
                found += [f"poisson_labs.{alias.name}" for alias in node.names if alias.name == "server"]
    return found


#: The one client: the one module of the local server's code an MCP module may import, for the
#: plan and setup tools' calls that send a body (O8, O10, O20).
ONE_CLIENT = "poisson_labs.server.client"


def test_f6_80_the_mcp_modules_import_no_http_client_but_the_labs_api_client() -> None:
    """F6.80: the MCP modules import no HTTP client and no network module themselves; they reach
    the home address through the lab's API client, `poisson_labs.client`, and import nothing of
    the local server's own code but one client.

    The plan and setup tools post O8, O10 and O20, through one client that may post, the local
    server's `poisson_labs.server.client`. So the MCP modules, read whole, import no HTTP client
    and no network module, reach the home address through `poisson_labs.client`, and of the
    local server's own code import that one client and nothing else. `setup_answer`, in
    `mcp_plan.py`, holds to the same rule."""
    top, sources = _lab_sources()
    mcp = [p for p in sources if p.parent == top and p.name.startswith("mcp")]
    assert {p.name for p in mcp} >= {"mcp_server.py", "mcp_install.py"}
    trees = {p.name: ast.parse(p.read_text(encoding="utf-8")) for p in mcp}
    assert [(name, held) for name, tree in trees.items() for held in _names(tree) if _network(held)] == []
    assert any(held == "poisson_labs.client" or held.startswith("poisson_labs.client.") for tree in trees.values() for held in _names(tree)), (
        "no MCP module imports poisson_labs.client")
    assert [(name, held) for name, tree in trees.items() for held in _server_imports(tree) if held != ONE_CLIENT] == []


def test_f6_80_the_api_client_is_the_one_module_that_imports_an_http_client() -> None:
    """F6.80: `poisson_labs.client` is the one module of the lab outside `server/` and `model/`
    that may import an HTTP client. This takes the place of `downstream`'s F6.6 source test,
    which allowed none.

    The GitHub check's one outbound connection, the pull request's status on GitHub's API, is in
    `github/_hub.py`. That one file, and no other, may
    import the standard library's `http.client`, `ssl` and `urllib`, and nothing else on this
    test's list: no third-party client. The file is the file: the rest of `github/`, a file
    beside it and another folder's `_hub.py` are still searched. The run's calls to the lab's
    own server leave through the server's client, so `github/_lab.py` stays in the rule.

    The calls to a Poisson Cloud address a person signed in at are in `cloud/_http.py`. That one
    file may import `http.client` and `ssl`, and nothing else on this test's list. The rest of
    `cloud/`, a file beside it and another folder's `_http.py` are still searched."""
    top, sources = _lab_sources()
    assert (top / "client.py").is_file()
    outside = [p for p in sources if p.relative_to(top).parts[0] not in ("server", "model") and p.relative_to(top) != Path("client.py")]
    # The open harness: `harness/` may import the standard
    # library's network modules and, of the clients this test names, `httpx` and `requests`;
    # `tape/` the standard library's network modules and no client. A folder is the folder and
    # what is under it. `runs/` stays in the rule, and so does every other file.
    standard = {"socket", "socketserver", "ssl", "http", "ftplib", "smtplib", "poplib", "imaplib", "telnetlib", "xmlrpc",
                "urllib.request", "urllib.error"}
    open_folders = {"harness": standard | {"httpx", "requests"}, "tape": standard}

    def lets(p: Path | None, name: str) -> bool:
        parts = p.relative_to(top).parts if p is not None else ()
        folder = parts[0] if len(parts) > 1 else None
        return folder in open_folders and any(name == let or name.startswith(let + ".") for let in open_folders[folder])

    hub_file, hub_lets = top / "github" / "_hub.py", ("http.client", "ssl", "urllib")

    def hub(p: Path, name: str) -> bool:
        return p == hub_file and any(name == let or name.startswith(let + ".") for let in hub_lets)

    cloud_file, cloud_lets = top / "cloud" / "_http.py", ("http.client", "ssl")

    def cloud(p: Path, name: str) -> bool:
        return p == cloud_file and any(name == let or name.startswith(let + ".") for let in cloud_lets)

    assert cloud_file.is_file(), "the package holds no client for a cloud address"
    assert [(str(p.relative_to(top)), name) for p in outside for name in _imports(p)
            if _network(name) and not lets(p, name) and not hub(p, name) and not cloud(p, name)] == []
    assert any(_network(name) for name in _imports(top / "client.py")), "the API client imports no HTTP client"
    # The open folders' lists, held here so that a change to them is seen.
    harness, tape = top / "harness" / "x.py", top / "tape" / "deep" / "x.py"
    assert [n for n in ("socket", "http.client", "urllib.request", "ssl", "httpx", "requests.adapters") if not lets(harness, n)] == []
    assert [n for n in ("socket", "http.server", "urllib.error", "xmlrpc.client") if not lets(tape, n)] == []
    assert [n for n in ("urllib3", "httpcore", "aiohttp", "websockets", "grpc", "pycurl") if lets(harness, n)] == []
    assert [n for n in ("httpx", "requests", "urllib3", "aiohttp") if lets(tape, n)] == []
    elsewhere = (top / "runs" / "x.py", top / "client.py", top / "harness.py", top / "tapes" / "x.py", top / "chat" / "harness" / "x.py")
    assert [str(p.relative_to(top)) for p in elsewhere if lets(p, "socket")] == []
    # The GitHub check's one file and its three modules, held here so that a change to them is seen.
    assert [n for n in ("http.client", "ssl", "urllib.request", "urllib.error") if not hub(hub_file, n)] == []
    assert [n for n in ("httpx", "requests", "urllib3", "aiohttp", "httpcore", "socket", "http.server", "http") if hub(hub_file, n)] == []
    beside = (top / "github" / "_lab.py", top / "github" / "x.py", top / "github" / "deep" / "_hub.py", top / "_hub.py",
              top / "github_hub.py", top / "chat" / "github" / "_hub.py", top / "github.py")
    assert [str(p.relative_to(top)) for p in beside if hub(p, "http.client") or hub(p, "ssl")] == []
    # The cloud address's one file and its two modules, the same.
    assert [n for n in ("http.client", "http.client.HTTPSConnection", "ssl") if not cloud(cloud_file, n)] == []
    assert [n for n in ("httpx", "requests", "urllib3", "aiohttp", "httpcore", "socket", "http.server", "http", "urllib.request", "urllib.error") if cloud(cloud_file, n)] == []
    beside = (top / "cloud" / "_keep.py", top / "cloud" / "deep" / "_http.py", top / "_http.py", top / "cloud.py", top / "chat" / "cloud" / "_http.py")
    assert [str(p.relative_to(top)) for p in beside if cloud(p, "http.client") or cloud(p, "ssl")] == []


# --- F6.81 (lane P) ---------------------------------------------------------------------------------


def test_f6_81_a_call_starts_the_server_once_and_says_so_first(lab: Lab) -> None:
    """F6.81: with the local server stopped, a call runs `poisson up` once, in the project
    folder, and answers with the started line first; a second call finds it up and starts
    nothing; the MCP server never runs `poisson down`."""
    lab.down()
    lab.stand_in_poisson("starts")
    first, second, third = lab.ask(("verdict", {}), ("verdict", {}), ("systems", {}))
    ups = lab.ups()
    assert [up["argv"] for up in ups] == [["up"]], ups
    assert os.path.realpath(ups[0]["cwd"]) == os.path.realpath(lab.box.project)
    assert first.doc["result"] == "answered"
    started = {"about": "server_started", "sentence": s.STARTED.format(address=lab.address), "next": None}
    assert first.doc["answer"]["lines"][0] == started
    assert first.doc["answer"]["word"] == "worse", "the answer goes on after the server starts"
    for later in (second, third):
        assert later.doc["result"] == "answered"
        assert not any(line["about"] == "server_started" for line in later.doc["answer"]["lines"])
        assert "Started the local server" not in later.text
    assert s.sentences(second.doc["answer"]) == [x for x in s.sentences(first.doc["answer"]) if x != started["sentence"]]


def test_f6_81_an_address_file_whose_server_does_not_answer_is_a_server_that_is_down(lab: Lab) -> None:
    """F6.81: the server is down when the address file is missing or `GET /health` at its address
    does not answer `ok`."""
    dead = Backend(worse_world())
    dead.close()
    lab.serve_address(dead.address)
    lab.stand_in_poisson("starts")
    made = lab.one("where_runs_die", {})
    assert made.doc["result"] == "answered"
    assert [up["argv"] for up in lab.ups()] == [["up"]]
    assert made.doc["answer"]["lines"][0]["about"] == "server_started"


def test_f6_81_a_server_that_never_answers_is_unavailable_within_ten_seconds(lab: Lab) -> None:
    """F6.81: with a `poisson up` that never answers, the result is `unavailable`,
    `server_not_started`, after at most 10 s, and nothing else is asked. `poisson up` is run
    once, and `poisson down` never."""
    lab.down()
    lab.stand_in_poisson("nothing")
    began = time.monotonic()
    made = lab.one("verdict", {})
    took = time.monotonic() - began
    assert made.doc["result"] == "unavailable" and made.is_error is False
    assert made.doc["refusal"] == {"error": "unavailable", "reason": "server_not_started", "sentence": s.NOT_STARTED,
                                   "next": s.NOT_STARTED_NEXT}
    assert made.doc["answer"] is None and made.doc["lists"] is None and made.doc[s.DOCUMENT["verdict"]] is None
    assert [up["argv"] for up in lab.ups()] == [["up"]]
    assert 8.0 <= took <= 14.0, f"it waited {took:.1f} s"
    assert lab.seen() == [], "a call was made to a server that did not start"


def test_f6_81_the_server_is_never_stopped(lab: Lab) -> None:
    """F6.81: the MCP server never runs `poisson down` and never stops a server it started: after
    the session ends the address file is still there and the server still answers."""
    lab.down()
    lab.stand_in_poisson("starts")
    lab.ask(*EVERY_TOOL)
    assert [up["argv"] for up in lab.ups()] == [["up"]]
    assert (lab.home / "service.address").read_text(encoding="utf-8").strip() == lab.address
    assert not any(seen.method != "GET" or "stop" in seen.path for seen in lab.backend.requests)
    raw, health = lab.direct("/health")
    assert health["ok"] is True


# --- F6.82 ------------------------------------------------------------------------------------------

EVERY_KIND_OF_INPUT = [
    ("systems", {}), ("systems", {"brief": True}),
    ("verdict", {}), ("verdict", {"change": "3"}), ("verdict", {"change": "#2"}), ("verdict", {"change": "cs-agents-compare-2"}),
    ("verdict", {"change": "99"}), ("verdict", {"change": "no-such"}), ("verdict", {"brief": True}), ("verdict", {"system": "cs-agents"}),
    ("verdict", {"system": "no-such-system"}), ("verdict", {"nope": 1}),
    ("where_runs_die", {}), ("where_runs_die", {"scenario": "refund_request"}), ("where_runs_die", {"scenario": "lost_bag"}),
    ("where_runs_die", {"change": "2"}), ("where_runs_die", {"run": "cs-agents-base-1"}), ("where_runs_die", {"max_hazard_ratio": 1.5}),
    ("where_runs_die", {"scenario": "no_such_scenario"}), ("where_runs_die", {"change": "3", "run": "x"}), ("where_runs_die", {"brief": True}),
    ("evidence", {"scenario": "refund_request"}), ("evidence", {"scenario": "refund_request", "outcome": "resolved"}),
    ("evidence", {"scenario": "refund_request", "step": 3}), ("evidence", {"scenario": "refund_request", "seed": 105}),
    ("evidence", {"scenario": "refund_request", "seed": 105, "content": True}), ("evidence", {"scenario": "refund_request", "run": "cs-agents-arm-3"}),
    ("evidence", {"scenario": "refund_request", "change": "2"}), ("evidence", {"scenario": "refund_request", "content": True}),
    ("evidence", {}), ("evidence", {"seed": 105}), ("evidence", {"scenario": "refund_request", "brief": True}),
]


def test_f6_82_across_a_session_of_every_tool_and_input_only_the_read_calls_are_made(lab: Lab) -> None:
    """F6.82 (KT1): across a session calling every tool with every kind of input, the local
    server sees only O1, O2, O6, O31, O32, O33, O35, O36, O37, O38, O40 and O44, all `GET`, and
    never O8, O20, O24 or O28."""
    made = lab.ask(*EVERY_KIND_OF_INPUT)
    results = {c.doc["result"] for c in made}
    assert {"answered", "refused", "bad_request"} <= results
    _only_reads(lab)
    assert {"O6", "O32", "O33", "O35", "O36", "O37", "O38", "O40", "O44"} <= set(lab.backend.asked)


def _only_reads(lab: Lab) -> None:
    assert lab.backend.requests
    for seen in lab.backend.requests:
        assert seen.call is not None, f"a path that is no call of the contract: {seen.path}"
        assert seen.call.id in s.READ_CALLS, f"{seen.call.id} {seen.method} {seen.path}"
        assert seen.method == "GET", f"{seen.method} {seen.path}"
        assert seen.raw == b"", "a read carries no body"
    assert not {"O8", "O20", "O24", "O28"} & set(lab.backend.asked)


@pytest.mark.parametrize("state", ["nothing measured", "no baseline", "not registered", "no system at all"])
def test_f6_82_nothing_is_planned_registered_or_started_when_there_is_nothing_to_read(tmp_path: Path, state: str) -> None:
    """F6.82, F6.97, F6.83: with nothing measured, no baseline, a folder that is not registered
    or no system at all, every tool still makes read calls only. (It catches a `verdict` that
    calls O20 to offer a plan when nothing is measured, and a `where_runs_die` that registers the
    folder through O8.)"""
    world = {"nothing measured": worse_world(comparisons=False), "no baseline": worse_world(comparisons=False, baseline=False),
             "not registered": worse_world(), "no system at all": __import__("f6r_backend").World()}[state]
    lab = Lab(tmp_path, world, system="some-other-system" if state == "not registered" else "cs-agents")
    try:
        made = lab.ask(("systems", {}), ("verdict", {}), ("where_runs_die", {}), ("evidence", {"scenario": "refund_request"}),
                       ("where_runs_die", {"scenario": "refund_request"}))
        assert made[0].doc["result"] == "answered"
        expected = {"nothing measured": ["none_yet", "answered"], "no baseline": ["none_yet", "none_yet"],
                    "not registered": ["not_here", "not_here"], "no system at all": ["not_here", "not_here"]}[state]
        assert [c.doc["result"] for c in made[1:3]] == expected, "with a baseline and no change, where_runs_die reads the baseline's run"
        _only_reads(lab)
        assert lab.ups() == []
    finally:
        lab.close()


OTHER_ROUTES = (
    "/plans", "/jobs", "/setup", "/downstream", "/wording", "/imports", "/session", "/results", "/send", "/map", "/keys",
    "/doctor", "/whoami", "/diff", "/start", "/stop", "/accept", "/skip", "/revise", "/log", "/preview", "/history",
    "/timeline", "/pull-requests", "/share", "/memo", "/_server",
)


#: The routes of OTHER_ROUTES that the plan, job and setup tools call: the plan
#: tool's O20 and O21 (`/plans`), the job tool's O25, O26 and O27 (`/jobs`, `/log`), the setup
#: tool's O9, O10 and O13 (`/setup`). Every other route stays out of the MCP modules.
STAGE_6_ROUTES = ("/plans", "/jobs", "/log", "/setup")


def test_f6_82_the_mcp_modules_hold_no_route_but_the_read_calls() -> None:
    """F6.82: a search of the MCP modules for every other route finds none, and for a method
    that is not `GET` finds none.

    The plan, job and setup tools call `/plans`, `/jobs`, a job's `/log` and `/setup`
    (`STAGE_6_ROUTES`), so the search, of the modules read whole, finds none of the other routes,
    and no method word: the calls that send a body name no method here, since they leave through
    the one client. What starts, stops or accepts (O11, O14, O15, O17, O23, O24,
    O28, O42, O45) is still held by none, as F6.40 holds of the source too."""
    top, sources = _lab_sources()
    mcp = [p for p in sources if p.parent == top and p.name.startswith("mcp")]
    assert mcp
    for source in mcp:
        strings = [node.value for node in ast.walk(ast.parse(source.read_text(encoding="utf-8")))
                   if isinstance(node, ast.Constant) and isinstance(node.value, str) and "\n" not in node.value and len(node.value) < 200]
        for held in strings:
            for route in (one for one in OTHER_ROUTES if one not in STAGE_6_ROUTES):
                assert not re.search(rf"{re.escape(route)}(?![\w.-])", held) or " " in held, f"{source.name}: {held!r}"
            assert held not in ("POST", "PUT", "DELETE", "PATCH"), f"{source.name}: {held!r}"


# --- F6.83 ------------------------------------------------------------------------------------------


def _two_systems() -> Any:
    world = worse_world()
    world.add_system(d.system("returns", "set_up"))
    return world


def test_f6_83_the_system_is_the_projects_own_and_system_names_another(tmp_path: Path) -> None:
    """F6.83: the system is the project's `[system].name` among O6's; the input `system`
    names another system on this machine."""
    lab = Lab(tmp_path, _two_systems())
    try:
        own, named, other = lab.ask(("verdict", {}), ("verdict", {"system": "cs-agents"}), ("verdict", {"system": "returns"}))
        assert own.doc["result"] == named.doc["result"] == "answered" and own.doc["answer"] == named.doc["answer"]
        assert other.doc["result"] == "none_yet"
        paths = [seen.path for seen in lab.backend.reads("O32", "O31")]
        assert "/systems/cs-agents/comparisons" in paths and "/systems/returns/comparisons" in paths
        assert "O6" in lab.backend.asked and "O8" not in lab.backend.asked
    finally:
        lab.close()


def test_f6_83_the_setup_file_is_read_afresh_on_each_call(lab: Lab) -> None:
    """F6.83: no state between calls. An edit to the setup file's system name shows in the next
    call of the same session."""

    async def talk(client: Any) -> list[Any]:
        first = await s.call(client, "verdict", {})
        lab.box.setup(s.SETUP.format(name="renamed-system"))
        second = await s.call(client, "verdict", {})
        return [first, second]

    first, second = lab.serve(talk)
    assert first.doc["result"] == "answered"
    assert second.doc["result"] == "not_here" and second.doc["refusal"]["reason"] == "not_registered"


def test_f6_83_no_setup_file_is_not_here_no_setup(tmp_path: Path) -> None:
    """F6.83: no `poisson.toml` and no `system` given: `not_here`, reason `no_setup`, F7's
    `no_setup` sentence, as `downstream` gives it."""
    lab = Lab(tmp_path, system=None)
    try:
        made = lab.ask(("verdict", {}), ("where_runs_die", {}), ("evidence", {"scenario": "refund_request"}), ("downstream", {"ask": "working_tree"}))
        for call in made[:3]:
            assert call.doc["result"] == "not_here" and call.is_error is False
            assert call.doc["refusal"] == {"error": "not_here", "reason": "no_setup", "sentence": s.NO_SETUP, "next": None}
            assert call.doc["answer"] is None and call.doc["lists"] is None
        assert made[3].doc["refusal"]["sentence"] == s.NO_SETUP
        assert "O8" not in lab.backend.asked and not any(seen.method != "GET" for seen in lab.backend.requests)
        named = lab.one("verdict", {"system": "cs-agents"})
        assert named.doc["result"] == "answered", "with no setup file, `system` still names a system on this machine"
    finally:
        lab.close()


def test_f6_83_a_system_the_server_does_not_list_is_not_here_not_registered(tmp_path: Path) -> None:
    """F6.83: `not_here`, reason `not_registered`, the fixed sentence, `next` `poisson up`; and the
    MCP server never registers the folder itself: no call to O8, and no `poisson up` is run for
    a server that is up."""
    lab = Lab(tmp_path, system="a-system-nobody-registered")
    try:
        made = lab.ask(("verdict", {}), ("where_runs_die", {}), ("evidence", {"scenario": "refund_request"}))
        for call in made:
            assert call.doc["result"] == "not_here" and call.is_error is False
            assert call.doc["refusal"] == {"error": "not_here", "reason": "not_registered", "sentence": s.NOT_REGISTERED,
                                           "next": s.NOT_REGISTERED_NEXT}
            assert "a-system-nobody-registered" not in call.doc["refusal"]["sentence"]
        assert set(lab.backend.asked) <= {"O1", "O2", "O6"}
        assert lab.ups() == []
    finally:
        lab.close()


def test_f6_83_a_system_given_that_the_server_does_not_list_is_refused(lab: Lab) -> None:
    """F6.83: a `system` given that O6 does not list is `refused`, the contract's `not_found`."""
    for tool, given in (("verdict", {}), ("where_runs_die", {}), ("evidence", {"scenario": "refund_request"})):
        made = lab.one(tool, {**given, "system": "PCT-no-such-system"})
        assert made.doc["result"] == "refused" and made.is_error is False
        assert made.doc["refusal"]["error"] == "not_found"
        assert made.doc["refusal"]["sentence"] == "There is no record of that name."
        assert "PCT-no-such-system" not in made.doc["refusal"]["sentence"]
    assert "O8" not in lab.backend.asked
