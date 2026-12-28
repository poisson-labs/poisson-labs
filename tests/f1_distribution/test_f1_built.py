"""F1.1 to F1.7 and F1.10: the built wheel and sdist, read as data (lane U)."""

from __future__ import annotations

import ast
import os
from pathlib import Path, PurePosixPath

import pytest
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import Version

import f1_support as s
from f1_support import Lab

# --- F1.1 -----------------------------------------------------------------------------------------


def test_f1_1_the_build_gives_one_wheel_and_one_sdist(lab: Lab) -> None:
    built = lab.built
    assert [path.name for path in built.wheels] == [f"{s.FILE_NAME}-{s.VERSION}-py3-none-any.whl"]
    assert [path.name for path in built.sdists] == [f"{s.FILE_NAME}-{s.VERSION}.tar.gz"]
    others = [path.name for path in built.folder.iterdir()
              if not path.name.startswith(".") and path not in (*built.wheels, *built.sdists)]  # fmt: skip
    assert others == [], f"the build's folder holds more than the two files: {others}"


def test_f1_1_the_wheel_is_py3_none_any(lab: Lab) -> None:
    assert lab.wheel.wheel_file.get_all("Tag") == ["py3-none-any"]


def test_f1_1_the_wheels_name_is_poisson_labs(lab: Lab) -> None:
    wheel = lab.wheel
    assert wheel.path.name.split("-")[0] == s.FILE_NAME
    assert wheel.metadata["Name"] == s.NAME
    assert canonicalize_name(wheel.metadata["Name"]) == s.NAME
    assert wheel.dist_info == f"{s.FILE_NAME}-{s.VERSION}.dist-info"


def test_f1_1_the_version_is_this_releases(lab: Lab) -> None:
    assert lab.wheel.version == s.VERSION


def test_f1_1_the_version_is_a_valid_pre_release(lab: Lab) -> None:
    # 0.1.0a1 was the pre-release; from 0.1.0 on a release is final, or a pre-release of the
    # next version. Either way it is three numbers, at most one pre-release part, and nothing more.
    text = lab.wheel.version
    version = Version(text)
    assert str(version) == text, "the version is not written in its normal form"
    assert len(version.release) == 3, f"{text} is not three numbers"
    if not s.is_final(text):
        assert version.is_prerelease and version.pre is not None, f"{text} is not a pre-release"
    assert not version.is_devrelease and not version.is_postrelease and version.local is None


def test_f1_1_the_sdist_carries_the_same_name_and_version(lab: Lab) -> None:
    sdist = lab.sdist
    assert sdist.root == f"{s.FILE_NAME}-{s.VERSION}"
    assert (sdist.metadata["Name"], sdist.metadata["Version"]) == (s.NAME, s.VERSION)


def test_f1_1_dunder_version_equals_the_distributions_version(lab: Lab) -> None:
    told = lab.the_import()
    assert told["version"] == lab.wheel.version == s.VERSION
    assert told["file"].startswith(os.path.realpath(lab.unpacked())), "the package was not the wheel's"


# --- F1.2 -----------------------------------------------------------------------------------------


def test_f1_2_requires_python_is_3_11_or_later(lab: Lab) -> None:
    for held in (lab.wheel.metadata, lab.sdist.metadata):
        assert held["Requires-Python"] is not None
        assert SpecifierSet(held["Requires-Python"]) == SpecifierSet(s.REQUIRES_PYTHON)


def test_f1_2_the_licence_is_mit(lab: Lab) -> None:
    # Said by the licence expression.
    for held in (lab.wheel.metadata, lab.sdist.metadata):
        assert held["License-Expression"] == "MIT"


def test_f1_2_the_licence_file_is_in_the_wheel_and_the_sdist(lab: Lab) -> None:
    wheel, sdist = lab.wheel, lab.sdist
    in_wheel = wheel.files.get(f"{wheel.dist_info}/licenses/LICENSE")
    in_sdist = sdist.inside().get("LICENSE")
    assert in_wheel is not None, "the wheel holds no licence file among its metadata"
    assert in_sdist is not None, "the sdist holds no LICENSE at its top"
    # The notice of the bundled fonts and of what the package depends on ships beside the licence.
    assert wheel.metadata.get_all("License-File") == ["LICENSE", "NOTICE"]
    notice = sdist.inside().get("NOTICE")
    assert notice is not None, "the sdist holds no NOTICE at its top"
    assert wheel.files.get(f"{wheel.dist_info}/licenses/NOTICE") == notice
    assert in_wheel == in_sdist
    text = " ".join(in_wheel.decode("utf-8").split())
    assert text.startswith("MIT License")
    assert "Permission is hereby granted, free of charge, to any person obtaining a copy" in text


def test_f1_2_the_classifiers_are_the_three_pythons_and_alpha(lab: Lab) -> None:
    # No licence classifier beside the licence expression.
    listed = lab.wheel.metadata.get_all("Classifier") or []
    assert sorted(listed) == sorted(s.CLASSIFIERS)


# --- F1.3 -----------------------------------------------------------------------------------------


def test_f1_3_the_one_console_script_is_poisson_at_cli_main(lab: Lab) -> None:
    assert lab.wheel.entry_points.get("console_scripts") == {s.SCRIPT: s.ENTRY_POINT}


def test_f1_3_there_is_no_other_entry_point(lab: Lab) -> None:
    assert list(lab.wheel.entry_points) == ["console_scripts"]
    assert not any(name.startswith(f"{s.FILE_NAME}-{s.VERSION}.data/scripts/") for name in lab.wheel.names)


def test_f1_3_the_entry_point_names_something_the_wheel_holds(lab: Lab) -> None:
    sources = lab.wheel.sources()
    module = sources.get(f"{s.PACKAGE}/cli.py") or sources.get(f"{s.PACKAGE}/cli/__init__.py")
    assert module is not None, "the wheel holds no poisson_labs.cli"
    names = set()
    for node in ast.parse(module).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names |= {target.id for target in node.targets if isinstance(target, ast.Name)}
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names |= {alias.asname or alias.name for alias in node.names}
    assert "main" in names, "poisson_labs.cli has no `main`"


# --- F1.4 -----------------------------------------------------------------------------------------


def test_f1_4_requires_dist_is_exactly_two_lines(lab: Lab) -> None:
    # The lines are the plain install's. A line that only an extra brings in is held by
    # test_f1_extras.py. Thirteen, whatever the test's name says: `poisson-graph` and `mcp`,
    # the open harness's six and the demo's wheel at one exact version (test_f1_dependencies.py
    # holds their lines), and the four other tools (test_f1_one_install_built.py holds theirs).
    lines = [one for one in lab.wheel.requires if not s.for_an_extra(one)]
    assert len(lines) == 13, [str(one) for one in lines]
    assert sorted(canonicalize_name(one.name) for one in lines) == sorted(
        [s.SDK, s.UPSTREAM, "httpx", "openai", "openinference-instrumentation-openai", "opentelemetry-api", "opentelemetry-sdk",
         "poisson-labs-demo", "requests",
         "poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break"]
    )


def _requirement(lab: Lab, name: str) -> Requirement:
    return s.wheel_requirement(lab.wheel, name)


def test_f1_4_poisson_graph_has_the_floor_0_1_0(lab: Lab) -> None:
    assert s.same_bound(_requirement(lab, s.UPSTREAM), s.UPSTREAM_BOUND), str(_requirement(lab, s.UPSTREAM))


def test_f1_4_poisson_graph_has_no_upper_bound(lab: Lab) -> None:
    required = _requirement(lab, s.UPSTREAM)
    assert not s.has_upper_bound(required), str(required)
    assert [one.operator for one in required.specifier] == [">="]


def test_f1_4_mcp_is_at_least_2_3_and_below_3(lab: Lab) -> None:
    required = _requirement(lab, s.SDK)
    assert s.same_bound(required, s.SDK_BOUND), str(required)
    for version, taken in (("2.2.9", False), ("2.3.0", True), ("2.99.0", True), ("3.0.0", False)):
        assert required.specifier.contains(version) is taken, version


def test_f1_4_no_requirement_has_a_condition_an_extra_or_an_address(lab: Lab) -> None:
    # Of the plain install's requirements.
    for required in lab.wheel.requires:
        if s.for_an_extra(required):
            continue
        if canonicalize_name(required.name) in s.MARKED:
            # The one condition, on Tasks.
            assert str(required.marker) == s.MARKER and not required.extras and required.url is None, str(required)
            continue
        assert required.marker is None and not required.extras and required.url is None, str(required)


def test_f1_4_no_extra_is_defined(lab: Lab) -> None:
    # None but these four, whatever the test's name says: the model access's `anthropic` and
    # `openai`, and the open harness's `deepeval` and `ragas`.
    for held in (lab.wheel.metadata, lab.sdist.metadata):
        assert sorted(held.get_all("Provides-Extra") or []) == ["anthropic", "deepeval", "openai", "ragas"]


# --- F1.5 -----------------------------------------------------------------------------------------


def test_f1_5_the_wheel_holds_only_the_package_and_its_metadata(lab: Lab) -> None:
    wheel = lab.wheel
    outside = [name for name in wheel.names if not name.startswith((f"{s.PACKAGE}/", f"{wheel.dist_info}/"))]
    assert outside == []
    assert f"{s.PACKAGE}/__init__.py" in wheel.files


def test_f1_5_the_wheel_holds_no_test_example_or_fixture(lab: Lab) -> None:
    # The open harness ships: `poisson_labs/harness/` is the local runs' own code, not the
    # shared contract tests' harness. A test, an example or a fixture
    # is still refused anywhere, below that folder too, and so is any other `harness/` folder.
    marked = {name: why for name in lab.wheel.names if (why := s.not_packaged_but_the_open_harness(name))}
    assert marked == {}
    # The reading this test leans on, held here so that a change to it is seen.
    ships = ("poisson_labs/harness/lifecycle.py", "poisson_labs/harness/adapters/deepeval.py", "poisson_labs/cli.py")
    refused = ("poisson_labs/harness/tests/x.py", "poisson_labs/harness/fixtures/x.json", "poisson_labs/harness/examples/x.py",
               "poisson_labs/harness/adapters/test/x.py", "poisson_labs/harness/test_x.py", "poisson_labs/harness/conftest.py",
               "poisson_labs/harness/harness/x.py", "poisson_labs/other/harness/x.py", "poisson_labs/server/harness/x.py",
               "poisson_labs/Harness/x.py", "harness/x.py", "poisson_labs/tests/x.py", "poisson_labs/records/x.json")
    assert [name for name in ships if s.not_packaged_but_the_open_harness(name)] == []
    assert [name for name in refused if not s.not_packaged_but_the_open_harness(name)] == []


def test_f1_5_the_sdist_holds_only_the_project_file_the_readme_the_licence_and_the_package(lab: Lab) -> None:
    # The sdist is held to what the wheel is. `PKG-INFO` and an ignore file
    # are the build tool's own. The licence's `NOTICE` goes with `LICENSE`, as in the wheel.
    def allowed(name: str) -> bool:
        if name in {"pyproject.toml", "PKG-INFO", "LICENSE", "NOTICE", ".gitignore"}:
            return True
        if "/" not in name and PurePosixPath(name).stem == "README":
            return True
        return name.startswith((f"src/{s.PACKAGE}/", f"{s.PACKAGE}/"))

    names = sorted(lab.sdist.inside())
    assert [name for name in names if not allowed(name)] == []
    # The open harness ships: `src/poisson_labs/harness/` is the local runs' own code. A test,
    # an example or a fixture is still refused anywhere, below that folder too, and so is any
    # other `harness/` folder.
    assert {name: why for name in names if (why := s.not_packaged_but_the_open_harness(name))} == {}
    assert "pyproject.toml" in names and "PKG-INFO" in names
    # The reading this test leans on, held here so that a change to it is seen.
    ships = ("src/poisson_labs/harness/lifecycle.py", "src/poisson_labs/harness/adapters/ragas.py", "poisson_labs/harness/keys.py")
    refused = ("src/poisson_labs/harness/tests/x.py", "src/poisson_labs/harness/fixture/x.toml", "src/poisson_labs/harness/example/x.py",
               "src/poisson_labs/harness/x_test.py", "src/poisson_labs/harness/harness/x.py", "src/poisson_labs/model/harness/x.py",
               "src/harness/x.py", "harness/x.py", "src/poisson_labs/docs/x.md", "contract-tests/harness/x.py")
    assert [name for name in ships if s.not_packaged_but_the_open_harness(name)] == []
    assert [name for name in refused if not s.not_packaged_but_the_open_harness(name)] == []


def test_f1_5_the_package_ships_its_type_marker_file(lab: Lab) -> None:
    # The `py.typed` marker, so type checkers read the package's hints.
    assert f"{s.PACKAGE}/py.typed" in lab.wheel.files


@pytest.mark.parametrize("which", ["wheel", "sdist"])
def test_f1_5_neither_file_holds_a_key_a_token_or_a_home_folder_path(lab: Lab, which: str) -> None:
    files = lab.wheel.files if which == "wheel" else lab.sdist.files
    assert s.private_finds(files) == []


def test_f1_5_the_reading_sees_a_key_a_token_and_a_home_folder_path() -> None:
    # The check can fail.
    held = {"a": s.PLANTED_KEY.encode(), "b": s.PLANTED_TOKEN.encode(), "c": s.PLANTED_HOME.encode(),
            "d": str(Path.home() / "x").encode(), "e": b"nothing private"}  # fmt: skip
    found = s.private_finds(held)
    assert {line.split(":")[0] for line in found} == {"a", "b", "c", "d"}
    assert s.not_packaged("poisson_labs/tests/x.py") and s.not_packaged("poisson_labs/test_x.py")
    assert s.not_packaged("poisson_labs/cli.py") is None


@pytest.mark.parametrize("which", ["wheel", "sdist"])
def test_f1_5_markers_planted_beside_the_package_reach_neither_file(lab: Lab, which: str) -> None:
    wheel, sdist = lab.planted_build()
    files = wheel.files if which == "wheel" else sdist.files
    assert s.planted_finds(files) == []
    assert s.private_finds(files) == []


@pytest.mark.parametrize("which", ["wheel", "sdist"])
def test_f1_5_with_markers_planted_the_build_holds_the_same_files(lab: Lab, which: str) -> None:
    wheel, sdist = lab.planted_build()
    if which == "wheel":
        assert wheel.names == lab.wheel.names
    else:
        assert sdist.names == lab.sdist.names


# --- F1.6 -----------------------------------------------------------------------------------------


def test_f1_6_the_wheel_holds_no_compiled_file(lab: Lab) -> None:
    compiled = [name for name in lab.wheel.names if PurePosixPath(name).suffix.lower() in s.COMPILED]
    assert compiled == []
    assert not any("__pycache__" in name for name in lab.wheel.names)


def test_f1_6_the_wheel_says_it_is_pure_python(lab: Lab) -> None:
    assert lab.wheel.wheel_file["Root-Is-Purelib"] == "true"
    assert not any(name.split("/")[0].endswith(".data") for name in lab.wheel.names)


def test_f1_6_the_sdist_holds_no_compiled_file(lab: Lab) -> None:
    assert [name for name in lab.sdist.names if PurePosixPath(name).suffix.lower() in s.COMPILED] == []


def test_f1_6_the_sdist_holds_every_file_of_the_package_the_wheel_holds(lab: Lab) -> None:
    in_wheel = {name: raw for name, raw in lab.wheel.files.items() if name.startswith(f"{s.PACKAGE}/")}
    inside = lab.sdist.inside()
    in_sdist = {}
    for prefix in (f"src/{s.PACKAGE}/", f"{s.PACKAGE}/"):
        in_sdist.update({name[len(prefix) - len(s.PACKAGE) - 1 :]: raw for name, raw in inside.items()
                         if name.startswith(prefix)})  # fmt: skip
    assert sorted(in_sdist) == sorted(in_wheel)
    assert [name for name in in_wheel if in_sdist[name] != in_wheel[name]] == []


def test_f1_6_the_sdist_builds_the_same_wheel_with_no_network(lab: Lab) -> None:
    rebuilt, built = lab.wheel_from_the_sdist(), lab.wheel
    assert rebuilt.path.name == built.path.name
    assert rebuilt.names == built.names
    ours, theirs = s.comparable(rebuilt), s.comparable(built)
    assert [name for name in ours if ours[name] != theirs[name]] == []


# --- F1.7 -----------------------------------------------------------------------------------------


def _imports(lab: Lab) -> list[tuple[str, int, str]]:
    sources = lab.wheel.sources()
    assert sources, "the wheel holds no Python file of the package"
    return [(name, line, module) for name, source in sorted(sources.items()) for line, module in s.imported(source)]


def test_f1_7_no_file_imports_a_third_party_module_but_mcp_and_poisson_graphs_two(lab: Lab) -> None:
    """The change library's two packages that F7 names are `poisson_graph.downstream` and
    `poisson_graph.map`, and `import poisson_graph` alone loads the core that holds the map; its
    `git`, `setup` and `otel` packages are third parties."""
    assert [f"{name}:{line} {module}" for name, line, module in _imports(lab) if s.third_party(module, name)] == []


def test_f1_7_no_file_imports_an_http_client_or_a_network_module(lab: Lab) -> None:
    """Two files of the open lab connect to another machine. The pull request's status on
    GitHub's API is in `github/_hub.py`, which may import the standard library's `http.client`,
    `ssl` and `urllib`; the calls to a Poisson Cloud address a person signed in at are in
    `cloud/_http.py`, which may import `http.client` and `ssl`. Neither may import another network
    module, and no other file may import any; the third-party rule (the test above) holds for both
    as for any file. The rest of `github/` and of `cloud/`, a file beside them and another folder's
    `_hub.py` or `_http.py` stay in the rule."""
    assert [f"{name}:{line} {module}" for name, line, module in _imports(lab)
            if s.network(module, name) and not s.hub_lets(module, name) and not s.cloud_lets(module, name)] == []  # fmt: skip
    s.the_cloud_clients_place((name, module) for name, _, module in _imports(lab))
    # That one file and its three modules, held here so that a change to them is seen.
    assert [m for m in ("http.client", "http.client.HTTPSConnection", "ssl", "urllib.request", "urllib.error") if not s.hub_lets(m, s.HUB)] == []
    assert [m for m in ("http", "http.server", "socket", "socketserver", "xmlrpc.client", "httpx", "requests") if s.hub_lets(m, s.HUB)] == []
    beside = ("github/_lab.py", "github/x.py", "github/deep/_hub.py", "_hub.py", "github_hub.py", "chat/github/_hub.py", "github.py")
    assert [f for f in beside if s.hub_lets("http.client", f"{s.PACKAGE}/{f}") or s.hub_lets("ssl", f"{s.PACKAGE}/{f}")] == []


def test_f1_7_the_reading_sees_each_kind_of_import() -> None:
    # The check can fail.
    source = (
        "import os, httpx\nfrom urllib import request\nimport urllib.parse\nfrom . import cli\n"
        "from poisson_graph import map, record\nimport poisson_graph.downstream as d\n"
        "import importlib\nimportlib.import_module('requests.sessions')\n__import__('socket')\n"
        "from mcp.server import MCPServer\nfrom http.client import HTTPConnection\nimport mcp_types\n"
    )
    modules = [module for _, module in s.imported(source)]
    assert sorted(module for module in modules if s.third_party(module)) == [
        "httpx", "mcp_types", "poisson_graph.record", "requests.sessions",
    ]  # fmt: skip
    assert sorted(module for module in modules if s.network(module)) == [
        "http.client", "http.client.HTTPConnection", "socket", "urllib.request",
    ]  # fmt: skip


# --- F1.10 ----------------------------------------------------------------------------------------


def test_f1_10_importing_the_package_loads_no_module_outside_the_standard_library(lab: Lab) -> None:
    assert lab.the_import()["outside"] == []


def test_f1_10_importing_the_package_reads_no_environment_variable(lab: Lab) -> None:
    assert lab.the_import()["environment"] == []


def test_f1_10_importing_the_package_opens_no_file(lab: Lab) -> None:
    # Its own source files, as Python reads them to import it, are not counted.
    assert lab.the_import()["opened"] == []


def test_f1_10_importing_the_package_opens_no_connection(lab: Lab) -> None:
    assert lab.the_import()["connections"] == []


def test_f1_10_the_import_is_the_same_whatever_the_environment_holds(lab: Lab) -> None:
    plain = lab.the_import()
    loud = lab.probe(more={"POISSON_HOME": "/nowhere", "CLAUDE_PROJECT_DIR": "/nowhere", "NO_COLOR": "1",
                           "POISSON_API_KEY": "made-up", "PYTHONASYNCIODEBUG": "1", "TERM": "xterm"})  # fmt: skip
    assert loud == plain


def test_f1_10_the_watch_sees_a_module_a_variable_a_file_and_a_connection(lab: Lab, tmp_path: Path) -> None:
    # The check can fail: a package that does all four is seen doing each.
    package = tmp_path / "bad" / s.PACKAGE
    package.mkdir(parents=True)
    (package / "notes.txt").write_text("x", encoding="utf-8")
    (package / "__init__.py").write_text(
        "import os, socket\n"
        "try:\n    import mcp\nexcept ImportError:\n    pass\n"
        "os.environ.get('POISSON_F1_MARK')\n"
        "open(os.path.join(os.path.dirname(__file__), 'notes.txt')).close()\n"
        "try:\n    socket.getaddrinfo('localhost', 80)\nexcept OSError:\n    pass\n"
        "__version__ = 'x'\n",
        encoding="utf-8",
    )
    told = lab.probe(tmp_path / "bad")
    assert told["outside"] == ["mcp"]
    assert "POISSON_F1_MARK" in told["environment"]
    assert [Path(path).name for path in told["opened"]] == ["notes.txt"]
    assert told["connections"] == ["socket.getaddrinfo"]
