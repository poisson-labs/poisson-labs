"""F2.9 and F2.10: `poisson version`, and what it and `poisson` alone leave unloaded."""

from __future__ import annotations

import pytest
from f2_support import (
    FORMS,
    MCP,
    UPSTREAM,
    VERSION_KEYS,
    VERSION_SCHEMA,
    Box,
    lab_version,
    line_id,
    one_document,
    python_version,
)

# --- F2.9 -----------------------------------------------------------------------------------------


def test_f2_9_version_prints_one_line_the_packages_name_and_version(box: Box) -> None:
    ran = box.run("version")
    assert ran.code == 0, ran.said
    assert ran.out == f"poisson-labs {lab_version()}\n"
    assert ran.err == ""


def test_f2_9_the_version_flag_prints_the_same_line(box: Box) -> None:
    flag = box.run("--version")
    word = box.run("version")
    assert (flag.code, flag.out, flag.err) == (word.code, word.out, word.err) == (0, f"poisson-labs {lab_version()}\n", "")


def test_f2_9_the_line_is_the_same_whatever_else_is_installed(box: Box) -> None:
    for world in ({"upstream": None, "mcp": None}, {"downstream": False}, {"mcp": "1.27.0"}):
        box.world(**world)
        for line in (("version",), ("--version",)):
            ran = box.run(*line)
            assert (ran.code, ran.out, ran.err) == (0, f"poisson-labs {lab_version()}\n", "")


def test_f2_9_json_is_one_document_with_schema_first_and_the_five_keys(box: Box) -> None:
    ran = box.run("version", "--json")
    assert ran.code == 0, ran.said
    doc, keys = one_document(ran.out)
    assert keys[0] == "schema"
    assert sorted(keys) == sorted(VERSION_KEYS)
    assert doc == {
        "schema": VERSION_SCHEMA,
        "poisson_labs": lab_version(),
        "poisson_graph": UPSTREAM,
        "mcp": MCP,
        "python": python_version(),
    }
    assert ran.err == ""


@pytest.mark.parametrize(
    "world,upstream,mcp",
    [
        ({"upstream": None}, None, MCP),
        ({"mcp": None}, UPSTREAM, None),
        ({"upstream": None, "mcp": None}, None, None),
        ({"upstream": "0.1.0", "downstream": False, "mcp": "3.0.0"}, "0.1.0", "3.0.0"),
        ({"upstream": "12.34.56", "mcp": "2.3.0"}, "12.34.56", "2.3.0"),
    ],
    ids=["no poisson-graph", "no mcp", "neither", "no downstream package and another sdk", "other versions"],
)
def test_f2_9_a_package_that_is_not_installed_is_null(box: Box, world: dict, upstream: str | None, mcp: str | None) -> None:
    box.world(**world)
    ran = box.run("version", "--json")
    assert ran.code == 0, ran.said
    doc, keys = one_document(ran.out)
    assert keys[0] == "schema" and sorted(keys) == sorted(VERSION_KEYS)
    assert (doc["poisson_graph"], doc["mcp"]) == (upstream, mcp)
    assert (doc["poisson_labs"], doc["python"]) == (lab_version(), python_version())


def test_f2_9_version_reads_nothing_of_the_folder_it_is_run_in(box: Box) -> None:
    box.setup("this is not TOML [")
    box.register(accepted=None)
    empty = box.outside / "empty"
    empty.mkdir()
    for line in (("version",), ("version", "--json")):
        here = box.run(*line)
        there = box.run(*line, cwd=empty)
        assert (here.code, here.out, here.err) == (there.code, there.out, there.err)


# --- F2.10 ----------------------------------------------------------------------------------------

LIGHT = [(), ("version",), ("--version",), ("version", "--json")]


def heavy(modules: list[str]) -> list[str]:
    # A package and everything under it. `poisson_graph.downstream` sits inside `poisson_graph`;
    # `poisson_graph` alone is not heavy.
    return [
        name
        for name in modules
        if any(name == package or name.startswith(package + ".") for package in ("mcp", "poisson_graph.downstream"))
    ]


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("line", LIGHT, ids=line_id)
def test_f2_10_neither_the_mcp_sdk_nor_the_downstream_package_is_loaded(box: Box, line: tuple[str, ...], form: str) -> None:
    ran = box.run(*line, form=form)
    assert ran.code == 0, ran.said
    loaded = box.modules()
    assert "poisson_labs.cli" in loaded, "the harness did not see the command's own module"
    assert heavy(loaded) == []


def test_f2_10_typed_alone_on_a_terminal_too(box: Box) -> None:
    ran = box.run(terminal=True)
    assert ran.code == 0, ran.said
    assert heavy(box.modules()) == []


def test_f2_10_the_harness_sees_a_loaded_package(box: Box) -> None:
    """The check above can fail: a child that imports the made-up SDK is seen to have."""
    import subprocess

    probe = box.harness / "probe.py"
    probe.write_text("import mcp, poisson_graph.downstream\n", encoding="utf-8")
    done = subprocess.run([str(box.env.python), str(probe)], env=box.environ(), cwd=str(box.project), capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    assert heavy(box.modules()) == ["mcp", "poisson_graph.downstream"]
