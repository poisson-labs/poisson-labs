"""F6.1 to F6.7: the server, its `downstream` tool, its launch and what it never does.

Every test speaks to `poisson mcp` over stdio in a child process, as a coding agent does, with
the downstream layer stood in (`f6_fake_downstream.py`).
"""

from __future__ import annotations

import ast
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from f6_support import (
    ASKS,
    DESCRIPTION,
    DOCUMENT_SCHEMA,
    INPUT_KEYS,
    INSTRUCTIONS,
    KEYS,
    NODE,
    RESULTS,
    SERVER_NAME,
    TOOL_NAME,
    TOOL_TITLE,
    UNTRUSTED,
    Box,
    answered,
    call,
    declaration,
    lab_version,
    lists,
    refused,
)
from jsonschema import Draft202012Validator

# --- F6.1 -----------------------------------------------------------------------------------------


def _tools(box: Box) -> list[dict[str, Any]]:
    box.setup()

    async def talk(client: Any) -> list[dict[str, Any]]:
        listed = await client.list_tools()
        return [tool.model_dump(by_alias=True, exclude_none=True) for tool in listed.tools]

    return box.serve(talk)


def test_f6_1_one_tool_named_downstream_and_no_other(box: Box) -> None:
    tools = _tools(box)
    # The setup tool, `setup`, follows.
    assert [tool["name"] for tool in tools] == [TOOL_NAME, "setup"]


def test_f6_1_title_and_the_four_hints(box: Box) -> None:
    tool, _ = _tools(box)  # the second is the setup tool
    assert tool["title"] == TOOL_TITLE
    assert tool["annotations"] == {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }


def test_f6_1_description_to_the_character(box: Box) -> None:
    tool, _ = _tools(box)  # the second is the setup tool
    assert tool["description"] == DESCRIPTION


def test_f6_1_input_schema_is_the_table_of_4_3(box: Box) -> None:
    tool, _ = _tools(box)  # the second is the setup tool
    schema = tool["inputSchema"]
    Draft202012Validator.check_schema(schema)
    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert set(schema["properties"]) == set(INPUT_KEYS)
    assert schema["required"] == ["ask"]
    check = Draft202012Validator(schema)

    good = [
        {"ask": "node", "node": "pricing"},
        {"ask": "node", "node": "p", "change_kind": "prompt", "brief": True},
        {"ask": "node", "node": "n" * 200},
        {"ask": "files", "files": ["a.py"]},
        {"ask": "files", "files": ["a.py", {"repo": "pricing-service", "path": "app/x.py"}]},
        {"ask": "working_tree"},
        {"ask": "working_tree", "since": "abc123", "brief": False},
        {"ask": "pull_request"},
        {"ask": "pull_request", "base": "main", "head": "topic", "repo": "pricing-service"},
    ]
    for given in good:
        assert check.is_valid(given), given

    bad = [
        {},
        {"node": "pricing"},
        {"ask": "plan"},
        {"ask": "node", "node": ""},
        {"ask": "node", "node": "n" * 201},
        {"ask": "node", "node": 5},
        {"ask": "node", "node": "pricing", "change_kind": 5},
        {"ask": "node", "node": "pricing", "verdict": True},
        {"ask": "files", "files": []},
        {"ask": "files", "files": "a.py"},
        {"ask": "files", "files": [5]},
        {"ask": "files", "files": [{"repo": "pricing-service"}]},
        {"ask": "files", "files": [{"repo": "r", "path": "p", "line": 3}]},
        {"ask": "working_tree", "since": 5},
        {"ask": "pull_request", "base": 5},
        {"ask": "pull_request", "head": ["topic"]},
        {"ask": "pull_request", "repo": None},
        {"ask": "working_tree", "brief": "yes"},
    ]
    for given in bad:
        assert not check.is_valid(given), given
    # The four words are O19's, in the contract's order.
    ask_words = schema["properties"]["ask"]["enum"]
    assert ask_words == list(ASKS)


def test_f6_1_output_schema_names_the_ten_keys_and_leaves_downstream_to_dwn1(box: Box) -> None:
    tool, _ = _tools(box)  # the second is the setup tool
    schema = tool["outputSchema"]
    Draft202012Validator.check_schema(schema)
    assert schema["type"] == "object"
    assert set(schema["required"]) == set(KEYS) and len(schema["required"]) == len(KEYS)
    assert set(schema["properties"]) == set(KEYS)
    for key in KEYS:
        assert "type" in schema["properties"][key] or "enum" in schema["properties"][key], key
    # `downstream` is "object or null" with no further shape: its shape is DWN1's.
    held = schema["properties"]["downstream"]
    assert set(held["type"]) == {"object", "null"}
    assert not ({"properties", "required", "additionalProperties", "patternProperties"} & set(held))

    check = Draft202012Validator(schema)
    doc: dict[str, Any] = {
        "schema": DOCUMENT_SCHEMA,
        "untrusted": UNTRUSTED,
        "worded_by": "poisson-labs 0.1.0a1, its own sentences, no model",
        "result": "answered",
        "answer": {"whole": True, "headline": "h", "lines": []},
        "lists": lists(),
        "refusal": None,
        "ran": "poisson-graph downstream x",
        "trimmed": None,
        "downstream": {"anything": {"dwn1": "decides"}},
    }
    assert check.is_valid(doc)
    for result in RESULTS:
        assert check.is_valid({**doc, "result": result})
    nothing = {**doc, "answer": None, "lists": None, "ran": None, "downstream": None,
               "refusal": {"error": "not_here", "reason": "no_setup", "sentence": "s",
                           "next": None, "library": None}, "result": "not_here"}
    assert check.is_valid(nothing)
    for key in KEYS:
        assert not check.is_valid({k: v for k, v in doc.items() if k != key}), key
    for key, wrong in (
        ("schema", 1),
        ("untrusted", None),
        ("worded_by", 5),
        ("result", "maybe"),
        ("answer", "a sentence"),
        ("lists", []),
        ("refusal", "refused"),
        ("ran", 5),
        ("trimmed", "brief"),
        ("downstream", "the text"),
    ):
        assert not check.is_valid({**doc, key: wrong}), key


def test_f6_1_no_resource_and_no_prompt(box: Box) -> None:
    box.setup()

    async def talk(client: Any) -> dict[str, Any]:
        offered: dict[str, Any] = {"capabilities": client.server_capabilities}
        for name in ("list_resources", "list_resource_templates", "list_prompts"):
            try:
                listed = await getattr(client, name)()
            except Exception:  # a server that offers none answers "method not found"
                offered[name] = []
            else:
                dumped = listed.model_dump(exclude_none=True)
                offered[name] = next(v for v in dumped.values() if isinstance(v, list))
        return offered

    offered = box.serve(talk)
    assert offered["capabilities"].tools is not None
    assert offered["capabilities"].resources is None
    assert offered["capabilities"].prompts is None
    assert offered["list_resources"] == []
    assert offered["list_resource_templates"] == []
    assert offered["list_prompts"] == []


def test_f6_1_a_tool_that_is_not_listed_cannot_be_called(box: Box) -> None:
    """No tool starts or stops anything: `plan`, `job` and the rest do not answer."""
    box.setup()

    async def talk(client: Any) -> list[str]:
        answered_to = []
        # `setup` is listed, and answers.
        for name in ("plan", "job", "verdict", "systems", "evidence", "where_runs_die",
                     "history", "start", "approve"):
            try:
                result = await client.call_tool(name, {})
            except Exception:
                continue
            if not result.is_error:
                answered_to.append(name)
        return answered_to

    assert box.serve(talk) == []
    assert box.calls("answer") == []


# --- F6.2 -----------------------------------------------------------------------------------------


def test_f6_2_name_version_and_instructions(box: Box) -> None:
    box.setup()

    async def talk(client: Any) -> tuple[str, str, str | None]:
        return client.server_info.name, client.server_info.version, client.instructions

    name, version, instructions = box.serve(talk)
    assert name == SERVER_NAME
    assert version == lab_version()
    assert instructions == INSTRUCTIONS


# --- F6.3 -----------------------------------------------------------------------------------------

MARK = "mk7q"


def _session_with_every_result(box: Box) -> list[Any]:
    """One session: list the tools, then an answer, a refusal, "nothing here" and a bad request,
    with a marker planted in every name, path and question text."""
    project = box.root / f"{MARK}-project folder"
    project.mkdir()
    box.setup(at=project)
    marked_lists = lists(
        changed=[{"node": f"{MARK}-node", "status": "connected"}],
        unmatched_paths=[{"path": f"repo:{MARK} path.py", "repo_described": False}],
    )
    box.script(
        answered(box.envelope(), lists=marked_lists, ran=f"poisson-graph downstream {MARK}-ran"),
        by_ask={
            "working_tree": refused(library=f"{MARK} library line", ran=f"cmd {MARK}-ran"),
            "pull_request": refused(error="not_here", reason="no_setup",
                                    sentence="There is no poisson.toml in this project, so there "
                                             "is no map to answer from.", library=None, ran=None),
        },
    )
    inputs = [
        {"ask": "node", "node": f"{MARK}-node name"},
        {"ask": "files", "files": [f"src/{MARK} file.py", {"repo": f"{MARK}-repo", "path": f"{MARK}.py"}]},
        {"ask": "working_tree", "since": f"{MARK}-since"},
        {"ask": "pull_request", "base": f"{MARK}-base", "head": f"{MARK}-head"},
        {"ask": "node", "node": f"{MARK}-node", f"{MARK}_key": f"{MARK}-value"},
    ]

    async def talk(client: Any) -> list[Any]:
        await client.list_tools()
        return [await call(client, given) for given in inputs]

    return box.serve(talk, args=("mcp", "--dir", str(project)), cwd=project, keep_bytes=True)


def test_f6_3_every_byte_on_standard_output_is_a_protocol_frame(box: Box) -> None:
    calls = _session_with_every_result(box)
    assert [c.doc["result"] for c in calls] == [
        "answered", "answered", "refused", "not_here", "bad_request"]
    written = (box.harness / "stdout.bin").read_bytes()
    assert written, "the server wrote nothing to standard output"
    assert written.endswith(b"\n")
    frames = written.split(b"\n")[:-1]
    for frame in frames:
        message = json.loads(frame)  # a line that is not JSON is not a frame
        assert isinstance(message, dict) and message.get("jsonrpc") == "2.0", frame[:80]
        assert {"id", "method"} & set(message), frame[:80]


def test_f6_3_standard_error_holds_one_line_per_call_and_no_name_path_or_question(box: Box) -> None:
    calls = _session_with_every_result(box)
    said = (box.harness / "stderr.txt").read_text(encoding="utf-8")
    assert MARK not in said
    lines = said.splitlines()
    asks = ["node", "files", "working_tree", "pull_request", "node"]
    for ask, made in zip(asks, calls, strict=True):
        words = (ask, made.doc["result"], str(made.size))
        assert any(all(word in line for word in words) for line in lines), words
    assert len(lines) == len(calls)


# --- F6.4 -----------------------------------------------------------------------------------------


def _project_seen(box: Box, **how: Any) -> Path:
    box.ask(NODE, **how)
    (made,) = box.calls("answer")
    assert os.path.isabs(made["project"])
    return Path(made["project"]).resolve()


def test_f6_4_dir_comes_before_the_environment_and_the_current_folder(box: Box) -> None:
    box.setup()
    seen = _project_seen(
        box,
        args=("mcp", "--dir", str(box.project)),
        env={"CLAUDE_PROJECT_DIR": str(box.outside)},
        cwd=box.tmp,
    )
    assert seen == box.project


def test_f6_4_claude_project_dir_comes_before_the_current_folder(box: Box) -> None:
    box.setup()
    seen = _project_seen(
        box, args=("mcp",), env={"CLAUDE_PROJECT_DIR": str(box.project)}, cwd=box.outside
    )
    assert seen == box.project


def test_f6_4_the_current_folder_when_nothing_else_is_given(box: Box) -> None:
    box.setup()
    assert _project_seen(box, args=("mcp",), cwd=box.project) == box.project


def test_f6_4_a_relative_dir_is_read_against_the_folder_at_start(box: Box) -> None:
    box.setup()
    seen = _project_seen(box, args=("mcp", "--dir", "project"), cwd=box.root)
    assert seen == box.project


def test_f6_4_a_relative_file_is_read_against_dir_not_the_servers_folder(box: Box) -> None:
    box.setup()
    (box.outside / "src").mkdir()
    box.ask(
        {"ask": "files", "files": ["src/tools.py"]},
        args=("mcp", "--dir", str(box.project)),
        cwd=box.outside,
    )
    (made,) = box.calls("answer")
    assert Path(made["project"]).resolve() == box.project
    (given,) = made["question"]["files"]
    # The downstream layer reads a relative path against the project folder it is handed, so the
    # path reaches it as asked, or already made absolute against --dir. Never against the
    # server's own.
    assert given == "src/tools.py" or Path(given) == box.project / "src" / "tools.py"


@pytest.mark.parametrize("what", ["missing", "a_file"])
def test_f6_4_a_project_folder_that_is_not_a_folder_ends_with_exit_2_and_one_line(
    box: Box, what: str
) -> None:
    target = box.root / "no-such-folder"
    if what == "a_file":
        target.write_text("not a folder", encoding="utf-8")
    ran = box.run("mcp", "--dir", str(target))
    assert ran.code == 2
    assert ran.out == ""
    assert len(ran.err.splitlines()) == 1


def test_f6_4_claude_project_dir_naming_no_folder_ends_with_exit_2(box: Box) -> None:
    ran = box.run("mcp", env={"CLAUDE_PROJECT_DIR": str(box.root / "gone")})
    assert ran.code == 2
    assert ran.out == ""
    assert len(ran.err.splitlines()) == 1


# --- F6.5 -----------------------------------------------------------------------------------------


def test_f6_5_a_relative_setup_is_read_against_the_project_folder(box: Box) -> None:
    setup = box.setup(at=box.project / "svc" / "agent")
    box.ask(NODE, args=("mcp", "--dir", str(box.project), "--setup", "svc/agent/poisson.toml"),
            cwd=box.outside)
    (made,) = box.calls("answer")
    assert os.path.isabs(made["setup"])
    assert Path(made["setup"]).resolve() == setup


def test_f6_5_an_absolute_setup_is_passed_as_it_is(box: Box) -> None:
    setup = box.setup(at=box.outside / "elsewhere")
    box.ask(NODE, args=("mcp", "--dir", str(box.project), "--setup", str(setup)))
    (made,) = box.calls("answer")
    assert Path(made["setup"]) == setup


def test_f6_5_with_no_setup_given_f7_is_left_to_find_it(box: Box) -> None:
    setup = box.setup()
    box.ask(NODE)
    (made,) = box.calls("answer")
    assert made["setup"] is None or Path(made["setup"]) == setup


# --- F6.6 -----------------------------------------------------------------------------------------

EVERY_KIND_OF_CALL = [
    {"ask": "node", "node": "service-1"},
    {"ask": "files", "files": ["a.py"]},
    {"ask": "working_tree"},
    {"ask": "pull_request", "base": "main"},
    {"ask": "node", "node": "service-1", "brief": True},
    {"ask": "node"},
]


def test_f6_6_with_the_network_made_to_raise_the_server_starts_and_every_call_works(box: Box) -> None:
    box.setup()
    box.script(answered(box.envelope()), by_ask={"working_tree": refused()})
    calls = box.ask(*EVERY_KIND_OF_CALL, env={"F6_NO_NETWORK": "1"})
    assert [c.doc["result"] for c in calls] == [
        "answered", "answered", "refused", "answered", "answered", "bad_request"]
    assert box.audit("network") == []


NETWORK_MODULES = {
    "socket", "socketserver", "ssl", "http", "urllib3", "requests", "httpx", "httpcore", "aiohttp",
    "websockets", "websocket", "httplib2", "pycurl", "grpc", "ftplib", "smtplib", "poplib",
    "imaplib", "telnetlib", "xmlrpc",
}
NETWORK_NAMES = {"urllib.request", "urllib.error"}
#: The open harness: two folders of the lab leave this
#: test's rule for their own lists. `harness/` may import the standard library's network modules
#: and, of the clients this test names, `httpx` and `requests` (its list is poisson_prove,
#: opentelemetry, httpx, requests, openai, agents, deepeval, ragas); `tape/` the standard library's
#: network modules and no client. A folder is the folder and what is under it. `runs/` stays in
#: the rule, and so does every other file.
STANDARD_NETWORK = {"socket", "socketserver", "ssl", "http", "ftplib", "smtplib", "poplib", "imaplib", "telnetlib", "xmlrpc"}
OPEN_FOLDERS = {"harness": STANDARD_NETWORK | {"httpx", "requests"}, "tape": STANDARD_NETWORK}


def _folder_of(parts: tuple[str, ...]) -> str | None:
    """The lab's folder a file is in, from its path inside the package: none for a file at the top."""
    return parts[0] if len(parts) > 1 else None


def _open_folder_lets(folder: str | None, name: str) -> bool:
    """Whether the open harness's lists let a file of `folder` import `name`."""
    if folder not in OPEN_FOLDERS:
        return False
    return name.split(".")[0] in OPEN_FOLDERS[folder] or any(name == let or name.startswith(let + ".") for let in NETWORK_NAMES)


#: The one file that calls a Poisson Cloud address, and what it may import of this test's list.
CLOUD_CLIENT = ("cloud", "_http.py")


def _cloud_client_lets(parts: tuple[str, ...], name: str) -> bool:
    return parts == CLOUD_CLIENT and any(name == let or name.startswith(let + ".") for let in ("http.client", "ssl"))


def test_f6_6_the_labs_source_imports_no_http_client_and_no_network_module() -> None:
    found = importlib.util.find_spec("poisson_labs")
    assert found is not None and found.submodule_search_locations
    sources = [p for top in found.submodule_search_locations for p in Path(top).rglob("*.py")]
    # The lab's local server is the one folder that serves and calls the loopback address.
    # What it may import is held by tests/f1_distribution/test_f1_server.py.
    sources = [p for p in sources if "server" not in p.relative_to(Path(found.submodule_search_locations[0])).parts[:1]]
    # The lab's model access is the other: it speaks to an Ollama on this machine and, when
    # asked, to a provider. tests/f1_distribution/test_f1_extras.py holds it.
    sources = [p for p in sources if "model" not in p.relative_to(Path(found.submodule_search_locations[0])).parts[:1]]
    assert sources
    # Calls to a Poisson Cloud address a person signed in at are in one file, `cloud/_http.py`, which
    # may import the standard library's `http.client` and `ssl` and nothing else on this list.
    assert [p for p in sources if p.relative_to(Path(found.submodule_search_locations[0])).parts == CLOUD_CLIENT], "no client for a cloud address"
    offending = []
    for source in sources:
        parts = source.relative_to(Path(found.submodule_search_locations[0])).parts
        folder = _folder_of(parts)
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
            for name in names:
                if (name.split(".")[0] in NETWORK_MODULES or any(
                    name == bad or name.startswith(bad + ".") for bad in NETWORK_NAMES
                )) and not _open_folder_lets(folder, name) and not _cloud_client_lets(parts, name):
                    offending.append((source.name, name))
    assert offending == []
    # The cloud client's two modules and its one place, held here so that a change to them is seen.
    assert [n for n in ("http.client", "http.client.HTTPSConnection", "ssl") if not _cloud_client_lets(CLOUD_CLIENT, n)] == []
    assert [n for n in ("http", "http.server", "socket", "urllib.request", "httpx", "requests") if _cloud_client_lets(CLOUD_CLIENT, n)] == []
    places = (("cloud", "_keep.py"), ("cloud", "deep", "_http.py"), ("_http.py",), ("cloud.py",), ("chat", "cloud", "_http.py"))
    assert [p for p in places if _cloud_client_lets(p, "http.client")] == []
    # The open folders' lists, held here so that a change to them is seen.
    assert [n for n in ("socket", "http.client", "urllib.request", "ssl", "httpx", "requests.adapters") if not _open_folder_lets("harness", n)] == []
    assert [n for n in ("socket", "http.server", "urllib.error", "xmlrpc.client") if not _open_folder_lets("tape", n)] == []
    assert [n for n in ("urllib3", "httpcore", "aiohttp", "websockets", "grpc", "pycurl") if _open_folder_lets("harness", n)] == []
    assert [n for n in ("httpx", "requests", "urllib3", "aiohttp") if _open_folder_lets("tape", n)] == []
    assert [f for f in ("runs", "client", None, "harness.py", "tapes", "chat") if _open_folder_lets(f, "socket")] == []
    beside = ("harness.py", "tape.py", "tapes/x.py", "harness_extra/x.py", "chat/harness/x.py", "words/tape/x.py", "runs/x.py", "x.py")
    assert [p for p in beside if _open_folder_lets(_folder_of(tuple(p.split("/"))), "socket")] == []
    assert [_folder_of(tuple(p.split("/"))) for p in ("harness/x.py", "harness/deep/x.py", "tape/x.py")] == ["harness", "harness", "tape"]


LOADED = """
import sys, poisson_labs.mcp_server, poisson_labs.mcp_read, poisson_labs.mcp_plan, poisson_labs.mcp_fix, poisson_labs.mcp_pin
print(sorted(name for name in sys.modules if name == "poisson_labs.cloud" or name.startswith("poisson_labs.cloud.")))
"""


def test_f6_6_the_coding_agents_server_imports_nothing_of_the_cloud_package() -> None:
    """It holds no sign-in of a person's and makes no call to a cloud address, so no file of it names
    the package that does, and starting it loads none."""
    found = importlib.util.find_spec("poisson_labs")
    assert found is not None and found.submodule_search_locations
    top = Path(found.submodule_search_locations[0])
    assert top.joinpath(*CLOUD_CLIENT).is_file(), "the package holds no client for a cloud address"
    files = sorted(top.glob("mcp*.py"))
    assert {"mcp_server.py", "mcp_read.py", "mcp_plan.py"} <= {file.name for file in files}
    naming = re.compile(r"poisson_labs\.cloud\b|from \.+cloud\b|from (?:\.+|poisson_labs) import [^\n]*\bcloud\b")
    assert [file.name for file in files if naming.search(file.read_text(encoding="utf-8"))] == []
    for text in ("import poisson_labs.cloud", "from .cloud import _keep", "from . import cli, cloud", "import_module('poisson_labs.cloud._keep')"):
        assert naming.search(text), text
    loaded = subprocess.run([sys.executable, "-c", LOADED], capture_output=True, text=True, timeout=60)
    assert (loaded.returncode, loaded.stdout.strip()) == (0, "[]"), loaded.stderr


# --- F6.7 -----------------------------------------------------------------------------------------


def test_f6_7_an_edit_to_the_setup_file_shows_in_the_next_answer(box: Box) -> None:
    setup = box.setup(declaration(system="alpha"))
    box.script(answered(box.envelope()), name_from_setup=True)

    async def talk(client: Any) -> list[Any]:
        first = await call(client, NODE)
        setup.write_text(declaration(system="beta"), encoding="utf-8")
        second = await call(client, NODE)
        return [first, second]

    first, second = box.serve(talk)
    assert first.doc["lists"]["changed"]["items"] == [{"node": "alpha", "status": "connected"}]
    assert second.doc["lists"]["changed"]["items"] == [{"node": "beta", "status": "connected"}]
    assert len(box.calls("answer")) == 2


def test_f6_7_the_server_writes_no_file_and_makes_no_folder(box: Box) -> None:
    box.setup()
    box.script(answered(box.envelope()), by_ask={"working_tree": refused()})
    before = box.picture()
    box.ask(*EVERY_KIND_OF_CALL)
    assert box.picture() == before
    assert box.audit("write") == []
    assert box.audit("file") == []
    assert box.audit("program") == []
    assert list(box.tmp.iterdir()) == []
