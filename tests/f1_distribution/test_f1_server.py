"""F1 for the lab's local server, beside the other files of F1's tests: the wheel holds it.

The server serves HTTP on the loopback address with the standard library, and reads Prove's rows
through Prove's own reader. So F1.7's two rules, "no network module" and "no third-party module
but mcp and poisson-graph's two", hold for every file of the wheel outside
`poisson_labs/server/`, and inside it the rules are these:

- the network modules of the standard library are allowed;
- `poisson_prove` and `poisson_trace` are allowed, and no other third-party module;
- no web framework, no HTTP client package, not the MCP SDK and not the lab's MCP server.

The server adds no requirement to the wheel (F1.4, F0.75).

The harness's and the tape's folders may also import the network modules, and the harness's,
the tape's and the runs' folders read lists of their own (`test_f1_open_harness.py`).
`poisson_labs/server/` is as above.
"""

from __future__ import annotations

import ast

import f1_support as s
from f1_support import Lab

SERVER = f"{s.PACKAGE}/server/"
#: What the server may import beyond the rest of the package.
TOOLS = ("poisson_prove", "poisson_trace")
BARRED_IN_THE_SERVER = ("mcp", "mcp_types", "flask", "fastapi", "starlette", "uvicorn", "aiohttp", "requests", "httpx",
                        "httpx2", "urllib3", "django", "tornado", "bottle", "werkzeug", "pandas")


def imports(lab: Lab) -> list[tuple[str, int, str]]:
    return [(name, line, module) for name, source in sorted(lab.wheel.sources().items()) for line, module in s.imported(source)]


def test_f1_s3_the_wheel_holds_the_server(lab: Lab) -> None:
    files = lab.wheel.files
    assert f"{SERVER}__init__.py" in files and f"{SERVER}engines.py" in files
    held = [name for name in files if name.startswith(SERVER)]
    assert all(name.endswith(".py") for name in held), [n for n in held if not n.endswith(".py")]
    assert {name: why for name in held if (why := s.not_packaged(name))} == {}


def test_f1_s3_the_sdist_holds_the_same_server_files(lab: Lab) -> None:
    in_wheel = sorted(name for name in lab.wheel.files if name.startswith(SERVER))
    in_sdist = sorted(name[name.index(SERVER):] for name in lab.sdist.inside() if SERVER in name)
    assert in_sdist == in_wheel


def test_f1_s3_outside_the_server_no_file_imports_a_network_module(lab: Lab) -> None:
    """Two files of the open lab connect to another machine. The pull request's status on
    GitHub's API is in `github/_hub.py`, which may import the standard library's `http.client`,
    `ssl` and `urllib` (`s.HUB`, `s.HUB_NETWORK`); the calls to a Poisson Cloud address are in
    `cloud/_http.py`, which may import `http.client` and `ssl` (`s.CLOUD_CLIENT`,
    `s.CLOUD_NETWORK`). Neither may import another network module. The rest of both folders, a file
    beside them and another folder's `_hub.py` or `_http.py` stay in the rule."""
    # The model access is the other folder that may; what it may import is held by
    # test_f1_extras.py. The harness, the tape and the lab's API client may too, `runs/` may not;
    # what each may import is held by test_f1_open_harness.py.
    found = [f"{name}:{line} {module}" for name, line, module in imports(lab)
             if not name.startswith((SERVER, s.MODEL, *s.OPEN_NETWORK)) and name != s.CLIENT and s.network(module)
             and not s.hub_lets(module, name) and not s.cloud_lets(module, name)]
    assert found == []
    s.the_cloud_clients_place((name, module) for name, _, module in imports(lab))
    assert s.HUB == f"{s.PACKAGE}/github/_hub.py" and s.HUB_NETWORK == ("http.client", "ssl", "urllib")
    assert [m for m in ("http.server", "socket", "httpx", "requests") if s.hub_lets(m, s.HUB)] == []
    assert not s.hub_lets("http.client", f"{s.PACKAGE}/github/_lab.py") and not s.hub_lets("ssl", f"{s.PACKAGE}/github_hub.py")


def test_f1_s3_outside_the_server_no_file_imports_a_third_party_module_but_the_two(lab: Lab) -> None:
    # The harness's, the tape's and the runs' folders read their own lists, which
    # `s.third_party` takes from the file's name.
    found = [f"{name}:{line} {module}" for name, line, module in imports(lab)
             if not name.startswith((SERVER, s.MODEL)) and s.third_party(module, name)]
    assert found == []


def test_f1_s3_the_server_imports_only_the_standard_library_the_tools_and_the_labs_own(lab: Lab) -> None:
    inside = [(name, line, module) for name, line, module in imports(lab) if name.startswith(SERVER)]
    assert inside, "the wheel holds no import of the server's to read"
    found = [f"{name}:{line} {module}" for name, line, module in inside
             if s.third_party(module) and module.split(".")[0] not in TOOLS]
    assert found == []
    barred = [f"{name}:{line} {module}" for name, line, module in inside if module.split(".")[0] in BARRED_IN_THE_SERVER]
    assert barred == []


def test_f1_s3_the_server_does_not_import_the_mcp_server_or_its_installer(lab: Lab) -> None:
    found = [f"{name}:{line} {module}" for name, line, module in imports(lab)
             if name.startswith(SERVER) and module.startswith((f"{s.PACKAGE}.mcp", f"{s.PACKAGE}.chat"))]
    assert found == []


def _named(file: str, source: str) -> list[str]:
    """Every module a file of the package imports, one named from where the file stands included."""
    named = [module for _, module in s.imported(source)]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and node.level:
            top = file.split("/")[: -node.level]
            base = ".".join([*top, *([node.module] if node.module else [])])
            named += [base, *(f"{base}.{alias.name}" for alias in node.names)]
    return named


def test_f1_s3_the_server_and_the_cloud_package_import_nothing_of_each_other(lab: Lab) -> None:
    """The server holds no cloud address and no token of a person's, and signing in needs no server."""
    sources = lab.wheel.sources()
    cloud = {name: source for name, source in sources.items() if name.startswith(s.CLOUD)}
    assert s.CLOUD_CLIENT in cloud, "the wheel holds no cloud package"
    assert [f"{name} {m}" for name, source in cloud.items() for m in _named(name, source) if s.under(m, f"{s.PACKAGE}.server")] == []
    server = {name: source for name, source in sources.items() if name.startswith(SERVER)}
    assert [f"{name} {m}" for name, source in server.items() for m in _named(name, source) if s.under(m, f"{s.PACKAGE}.cloud")] == []
    # The reading sees each way of naming the other.
    for text in ("import poisson_labs.cloud", "from poisson_labs import cloud", "from ..cloud import _keep", "from .. import cloud",
                 "import importlib\nimportlib.import_module('poisson_labs.cloud._keep')"):
        assert any(s.under(m, f"{s.PACKAGE}.cloud") for m in _named(f"{SERVER}x.py", text)), text


def test_f1_s3_the_two_rules_can_still_fail(lab: Lab) -> None:
    """The rules still see what they must: a network module and a third-party module in
    a file outside the server, and a module that is no tool inside it."""
    assert s.network("socket", f"{s.PACKAGE}/cli.py") and s.network("http.server", f"{s.PACKAGE}/downstream/_runs.py")
    assert not s.network("socket", f"{SERVER}_http.py") and not s.network("urllib.request", f"{SERVER}_probe.py")
    assert s.third_party("poisson_prove.store", f"{s.PACKAGE}/cli.py")
    assert not s.third_party("poisson_prove.store", f"{SERVER}_tools.py")
    assert not s.third_party("poisson_trace", f"{SERVER}_tools.py")
    assert s.third_party("requests", f"{SERVER}_tools.py") and s.third_party("pandas", f"{SERVER}_tools.py")
    assert s.network("socket") and s.third_party("poisson_prove"), "with no file named, the rule is the rest of the package's"


def test_f1_s3_the_package_and_the_command_line_reach_the_server_only_when_asked(lab: Lab) -> None:
    """Importing the package, or the command line, imports nothing of the server: `cli.py` names
    the server's modules only inside the functions of `up`, `down` and `doctor`."""
    sources = lab.wheel.sources()
    for file in (f"{s.PACKAGE}/__init__.py", f"{s.PACKAGE}/__main__.py", f"{s.PACKAGE}/cli.py"):
        tree = ast.parse(sources[file])
        at_the_top = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
        named = [module for node in at_the_top for _, module in s.imported(ast.unparse(node))]
        assert [m for m in named if m.startswith(f"{s.PACKAGE}.server")] == [], file
    inside = [module for _, module in s.imported(sources[f"{s.PACKAGE}/cli.py"]) if module.startswith(f"{s.PACKAGE}.server")]
    assert inside, "cli.py never reaches the server, so `poisson up` cannot start it"


def test_f1_s3_importing_the_server_from_the_wheel_starts_nothing(lab: Lab) -> None:
    told = lab.the_import()
    assert told["outside"] == [] and told["connections"] == []
