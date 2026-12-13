"""Nothing in `poisson_labs/harness/` or `poisson_labs/tape/` puts a `by`, or a person's name, on
a request, so that no person's name reaches a team container. It stands beside
`test_f4_team_by.py`.

`test_n7_every_call_the_commands_and_the_chat_make_leaves_through_the_one_client` leaves both
folders out of its search for a connection of its own, as F1.7 and F6.6 leave them out. That is
sound only while neither folder can send a `by` or a name, so this file holds that, and holds it
where the exemption could be lost:

- no module of either folder says `by` (a key, a keyword, a parameter, a name, text such as
  `"by": …` or `by=`, however the word is built from its letters) or reaches `decided_by`;
- none reads where a person's name lives (the account name, the machine's name, the git identity,
  `USER`, `EMAIL`), and the one program they start is `git rev-parse HEAD`;
- none imports the lab's server or its API client, so nothing in them calls the server;
- every place either folder sends is one that was read (the list below, ten places in seven
  files), so a new one fails here until it is read and added;
- what leaves the two forwarding functions and the local model list is what they were given and
  nothing more: a request answered by a stand-in on this machine's loopback, its body, its path
  and every header looked at.

The searches read the source, as `test_n7_every_call_…` does. No test here reaches beyond this
machine's loopback.
"""

from __future__ import annotations

import ast
import getpass
import http.server
import json
import re
import socket
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "poisson_labs"
FOLDERS = ("harness", "tape")

#: Where each folder sends, every place read by hand: (file, function, kind, what). The simulated
#: customer's call is in `_ask_chat`: it sends the model and the transcript's messages, no `by` and
#: no name.
SENDS = [
    ("harness/adapters.py", "JudgeModel.ask", "call", "httpx.post"),
    ("harness/frameworks.py", "_route_openai_agents", "client", "AsyncOpenAI"),
    ("harness/lifecycle.py", "_post", "call", "conn.request"),
    ("harness/lifecycle.py", "_post", "client", "http.client.HTTPConnection"),
    ("harness/redirect.py", "redirect_httpx", "patch", "httpx.AsyncClient.send"),
    ("harness/redirect.py", "redirect_httpx", "patch", "httpx.Client.send"),
    ("harness/redirect.py", "redirect_requests", "patch", "requests.Session.request"),
    ("harness/simuser.py", "_ask_messages", "call", "httpx.post"),
    ("harness/simuser.py", "_ask_chat", "call", "client.chat.completions.create"),
    ("harness/simuser.py", "converse", "client", "openai.OpenAI"),
    ("tape/_gateway.py", "_send", "call", "connection.request"),
    ("tape/_gateway.py", "_send", "client", "http.client.HTTPConnection"),
    ("tape/_gateway.py", "_send", "client", "http.client.HTTPSConnection"),
    ("tape/_local.py", "local_models", "call", "connection.request"),
    ("tape/_local.py", "local_models", "client", "http.client.HTTPConnection"),
]
#: The files the exemption was read in: a folder that lost them would make every search below empty.
READ = ("harness/lifecycle.py", "harness/adapters.py", "harness/simuser.py", "tape/_gateway.py", "tape/_local.py")

CALLS = {"request", "post", "put", "patch", "delete", "send", "sendall", "sendto", "sendmsg", "putrequest",
         "putheader", "endheaders", "urlopen", "create_connection", "connect", "create"}
CLIENTS = {"HTTPConnection", "HTTPSConnection", "OpenAI", "AsyncOpenAI", "Anthropic", "AsyncAnthropic", "urlopen"}
PATCHED = {"request", "send"}

#: Where a person's name is read.
NAME_MODULES = {"getpass", "pwd"}
NAME_CALLS = {"getlogin", "getuser", "gethostname", "getfqdn", "node", "uname", "getpwuid", "getpwnam"}
NAME_WORDS = {"USER", "LOGNAME", "USERNAME", "LNAME", "EMAIL", "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL",
              "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"}
NAME_TEXT = re.compile(r"user\.(?:name|email)|%[ac][ne]\b|shortlog|\bwhoami\b|\bid -un\b")
#: The lab's own side of the wire: no module of either folder may reach it.
LAB_SIDE = ("poisson_labs.server", "poisson_labs.client", "poisson_labs.setup_cli")


def modules() -> list[Path]:
    found = [path for folder in FOLDERS for path in sorted((SRC / folder).rglob("*.py"))]
    names = {str(path.relative_to(SRC)) for path in found}
    assert set(READ) <= names, f"the folders the exemption was read in are not there: {sorted(set(READ) - names)}"
    return found


def tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def docstrings(module: ast.Module) -> set[int]:
    """The ids of the string nodes that are only documentation."""
    found: set[int] = set()
    for node in ast.walk(module):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                found.add(id(first.value))
    return found


def folded(node: ast.AST) -> str | None:
    """The text a node spells when it is made of constant pieces joined with `+` or an f-string."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = folded(node.left), folded(node.right)
        return None if left is None or right is None else left + right
    if isinstance(node, ast.JoinedStr):
        pieces = [folded(part) if isinstance(part, ast.Constant) else "\0" for part in node.values]
        return "".join(piece or "" for piece in pieces)
    return None


def says_by(text: str) -> bool:
    return (text.strip().lower() == "by"
            or bool(re.search(r"""["']by["']\s*[:=]""", text, re.IGNORECASE))
            or bool(re.search(r"(?<!\w)by\s*=", text, re.IGNORECASE)))


def by_in(module: ast.Module) -> list[str]:
    """Each place a module says `by`, `decided_by`, or spells either from constant pieces."""
    skip = docstrings(module)
    found: list[str] = []
    for node in ast.walk(module):
        line = getattr(node, "lineno", 0)
        if isinstance(node, (ast.keyword, ast.arg)) and (node.arg or "").lower() in ("by", "decided_by"):
            found.append(f"{line}: the name `{node.arg}` as a keyword or parameter")
        elif isinstance(node, ast.Name) and node.id.lower() in ("by", "decided_by"):
            found.append(f"{line}: the name `{node.id}`")
        elif isinstance(node, ast.Attribute) and node.attr.lower() in ("by", "decided_by"):
            found.append(f"{line}: the attribute `{node.attr}`")
        elif isinstance(node, ast.alias) and "decided_by" in (node.name + (node.asname or "")):
            found.append(f"{line}: an import of `decided_by`")
        elif isinstance(node, (ast.Constant, ast.BinOp, ast.JoinedStr)) and id(node) not in skip:
            text = folded(node)
            if text is not None and (says_by(text) or "decided_by" in text):
                found.append(f"{line}: the text {text!r}")
    return found


def package_of(path: Path) -> list[str]:
    return ["poisson_labs", *path.relative_to(SRC).parts[:-1]]


def imported(path: Path, module: ast.Module) -> set[str]:
    """Every module a file imports, by its absolute name, relative imports resolved."""
    found: set[str] = set()
    for node in ast.walk(module):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package_of(path)[: len(package_of(path)) - (node.level - 1)] if node.level else []
            name = ".".join([*base, *(node.module.split(".") if node.module else [])])
            found.add(name)
            found.update(f"{name}.{alias.name}" for alias in node.names)
    return found


def sends(path: Path, module: ast.Module) -> set[tuple[str, str, str, str]]:
    rel = str(path.relative_to(SRC))
    found: set[tuple[str, str, str, str]] = set()
    stack: list[str] = []

    class Walk(ast.NodeVisitor):
        def scope(self, node: Any) -> None:
            stack.append(node.name)
            self.generic_visit(node)
            stack.pop()

        visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = scope  # noqa: N815

        def at(self) -> str:
            return ".".join(stack) or "<module>"

        def visit_Call(self, node: ast.Call) -> None:
            if isinstance(node.func, ast.Attribute) and node.func.attr in CALLS:
                found.add((rel, self.at(), "call", ast.unparse(node.func)))
            self.generic_visit(node)

        def visit_Attribute(self, node: ast.Attribute) -> None:
            if node.attr in CLIENTS:
                found.add((rel, self.at(), "client", ast.unparse(node)))
            self.generic_visit(node)

        def visit_Name(self, node: ast.Name) -> None:
            if node.id in CLIENTS:
                found.add((rel, self.at(), "client", node.id))

        def visit_Assign(self, node: ast.Assign) -> None:
            for target in node.targets:
                if isinstance(target, ast.Attribute) and target.attr in PATCHED:
                    found.add((rel, self.at(), "patch", ast.unparse(target)))
            self.generic_visit(node)

    Walk().visit(module)
    return found


# --- the source: nothing says `by`, nothing reads a name, nothing reaches the lab's server --------------


def test_n7_no_module_of_the_harness_or_the_tape_says_by() -> None:
    found = {str(path.relative_to(SRC)): said for path in modules() if (said := by_in(tree(path)))}
    assert found == {}, found


def test_n7_no_module_of_the_harness_or_the_tape_reads_where_a_persons_name_lives() -> None:
    found: dict[str, list[str]] = {}
    for path in modules():
        module = tree(path)
        skip = docstrings(module)
        said: list[str] = []
        for name in sorted(imported(path, module)):
            parts = name.split(".")
            if parts[0] in NAME_MODULES or (parts[0] in ("os", "socket", "platform") and parts[-1] in NAME_CALLS):
                said.append(f"imports {name}")
        for node in ast.walk(module):
            line = getattr(node, "lineno", 0)
            if isinstance(node, ast.Attribute) and node.attr in NAME_CALLS:
                said.append(f"{line}: .{node.attr}")
            elif isinstance(node, (ast.Constant, ast.BinOp, ast.JoinedStr)) and id(node) not in skip:
                text = folded(node)
                if text is not None and (text in NAME_WORDS or NAME_TEXT.search(text)):
                    said.append(f"{line}: the text {text!r}")
        if said:
            found[str(path.relative_to(SRC))] = said
    assert found == {}, found


def test_n7_the_one_program_the_harness_starts_is_git_rev_parse_head() -> None:
    """A program started from either folder could ask for a name (`git config user.name`,
    `whoami`). The only one there is the harness's `git -C <repo> rev-parse HEAD`."""
    started: list[tuple[str, list[str]]] = []
    for path in modules():
        for node in ast.walk(tree(path)):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and ast.unparse(node.func).startswith(("subprocess.", "os.system", "os.popen", "os.exec", "os.spawn")):
                words = [folded(item) for item in node.args[0].elts] if node.args and isinstance(node.args[0], (ast.List, ast.Tuple)) else None
                started.append((str(path.relative_to(SRC)), ["?" if word is None else word for word in words or ["<not a list>"]]))
    assert started == [("harness/setup.py", ["git", "-C", "?", "rev-parse", "HEAD"])], started


def test_n7_no_module_of_the_harness_or_the_tape_reaches_the_labs_server() -> None:
    found: dict[str, list[str]] = {}
    for path in modules():
        module = tree(path)
        skip = docstrings(module)
        names = {name for name in imported(path, module) if name.startswith(LAB_SIDE)}
        for node in ast.walk(module):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip and node.value.startswith(LAB_SIDE):
                names.add(f"the text {node.value!r}")
        if names:
            found[str(path.relative_to(SRC))] = sorted(names)
    assert found == {}, found


def test_n7_the_harness_and_the_tape_send_from_the_places_that_were_read_and_no_others() -> None:
    """A new place that sends is one nobody has read for a `by` or a name: add it to `SENDS`
    only after reading what it puts on the wire."""
    found: set[tuple[str, str, str, str]] = set()
    for path in modules():
        found |= sends(path, tree(path))
    assert sorted(found) == sorted(SENDS), {"new": sorted(found - set(SENDS)), "gone": sorted(set(SENDS) - found)}


# --- what leaves: a stand-in on this machine's loopback keeps each request ------------------------------


class Stand:
    """Answers 200 with the JSON it was given, and keeps each request whole."""

    def __init__(self, answer: Any) -> None:
        self.seen: list[dict[str, Any]] = []
        outer = self
        body = json.dumps(answer).encode()

        class Handler(http.server.BaseHTTPRequestHandler):
            def _take(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                outer.seen.append({"method": self.command, "path": self.path, "raw": raw,
                                   "headers": {key.lower(): value for key, value in self.headers.items()}})
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = _take

            def log_message(self, *args: Any) -> None:
                pass

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.http.shutdown()
        self.http.server_close()


@pytest.fixture
def stand() -> Iterator[Any]:
    made: list[Stand] = []

    def make(answer: Any = None) -> Stand:
        made.append(Stand({} if answer is None else answer))
        return made[-1]

    yield make
    for one in made:
        one.close()


def names_here() -> list[str]:
    """The names a request could carry by mistake: this account's and this machine's."""
    found = {getpass.getuser(), socket.gethostname().split(".")[0]}
    return sorted(name.lower() for name in found if len(name) >= 4)


def holds_no_name(request: dict[str, Any]) -> None:
    whole = (request["path"] + json.dumps(request["headers"]) + request["raw"].decode("utf-8", "replace")).lower()
    for name in names_here():
        assert name not in whole, f"{name!r} is on the wire: {whole}"


def test_n7_the_gateways_forward_puts_on_the_wire_what_it_was_given_and_adds_nothing(stand: Any) -> None:
    from poisson_labs.tape import _gateway

    one = stand()
    given = b'{"model":"m","messages":[{"role":"user","content":"hello"}]}'
    status, _, answer = _gateway._send(f"http://127.0.0.1:{one.port}/v1/chat?x=1", "POST",
                                       {"Content-Type": "application/json", "x-api-key": "placeholder"}, given)
    assert status == 200 and json.loads(answer) == {}
    (seen,) = one.seen
    assert (seen["method"], seen["path"], seen["raw"]) == ("POST", "/v1/chat?x=1", given)
    assert set(seen["headers"]) == {"host", "accept-encoding", "content-type", "x-api-key", "content-length"}, seen["headers"]
    holds_no_name(seen)
    _gateway._send(f"http://127.0.0.1:{one.port}/tools", "GET", {}, b"")
    assert one.seen[1]["raw"] == b"" and set(one.seen[1]["headers"]) == {"host", "accept-encoding"}, one.seen[1]


def test_n7_the_rollouts_post_to_the_gateway_is_its_document_and_nothing_more(stand: Any) -> None:
    from poisson_labs.harness import lifecycle

    one = stand()
    doc = {"app": "support", "config_hash": "ab12", "seed": 7, "scenario": "refund", "call_cap": None}
    status, answer = lifecycle._post(f"http://127.0.0.1:{one.port}", "/p/0123/episode/open", doc)
    assert (status, answer) == (200, {})
    lifecycle._post(f"http://127.0.0.1:{one.port}", "/p/0123/episode/close", {})
    opened, closed = one.seen
    assert (opened["method"], opened["path"], json.loads(opened["raw"])) == ("POST", "/p/0123/episode/open", doc)
    assert (closed["method"], closed["path"], json.loads(closed["raw"])) == ("POST", "/p/0123/episode/close", {})
    for seen in one.seen:
        assert set(seen["headers"]) == {"host", "accept-encoding", "content-type", "content-length"}, seen["headers"]
        holds_no_name(seen)


def test_n7_the_local_model_list_is_one_get_with_no_body(stand: Any) -> None:
    from poisson_labs.tape import _local

    one = stand({"models": [{"name": "llama3"}, {"model": "qwen"}]})
    assert _local.local_models({"OLLAMA_HOST": f"127.0.0.1:{one.port}"}) == ("llama3", "qwen")
    (seen,) = one.seen
    assert (seen["method"], seen["path"], seen["raw"]) == ("GET", "/api/tags", b"")
    assert set(seen["headers"]) == {"host", "accept-encoding", "accept"}, seen["headers"]
    holds_no_name(seen)
