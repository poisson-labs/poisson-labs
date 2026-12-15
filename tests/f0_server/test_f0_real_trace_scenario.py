"""The Trace command lines the local server builds for one scenario of a run, given to the real
`poisson-trace`.

The other tests of the scenario read run against a stand-in Trace. These take the lines the
server built there and run them on the real tool, over the contract fixture's rows written into
a real Prove store, so a line the stand-in takes and Trace does not is caught. They need
`poisson-trace` 0.4.0 or later and the `poisson-prove` it requires installed; where they are
not, each is skipped and says so. On CI both are installed, so there a missing tool, or a
stand-in found in the real one's place, fails each test instead: a skip there would hide these
tests on every run. No agent, no model and no key is run.
"""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import pytest

from poisson_contract_tests import fixture as fixture_module
from poisson_labs.server import _tools as tools

TOOLS = Path(__file__).resolve().parents[2] / "contract-tests" / "tools"
SWAP, BASE, ARM, ONE = "cs-agents-compare-12", "cs-agents-base-1", "cs-agents-arm-12", "refund-simple"
BASE_ID, ARM_ID = "prove-run-base-1", "prove-run-arm-12"


def without(reason: str) -> None:
    """The real tools are not there to ask: a skip on a person's machine, a failure on CI."""
    if os.environ.get("CI"):
        pytest.fail(f"{reason} (on CI the real tools are installed, so this is not skipped)", pytrace=False)
    pytest.skip(reason)


def real_store() -> Any:
    """The installed Prove's store module, with the installed Trace beside it."""
    try:
        importlib.import_module("poisson_trace")
    except ImportError:
        without("poisson-trace is not installed, so the real tool was not asked")
    try:
        store = importlib.import_module("poisson_prove.store")
    except ImportError:
        without("poisson-prove is not installed, so no real store was made")
    if not hasattr(store, "RunManifest"):
        without(f"the poisson_prove in this process is a stand-in ({getattr(store, '__file__', None)}), so no real store was made")
    return store


@pytest.fixture(scope="module")
def real(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """The fixture's captured runs in a real Prove store, and a way to run the real Trace on it."""
    store = real_store()
    sys.path.insert(0, str(TOOLS))
    try:
        import build_trace
    finally:
        sys.path.pop(0)
    folder = tmp_path_factory.mktemp("real-trace").resolve()
    build_trace.write_store(folder / "store", fixture_module.SOURCE)

    def run(words: list[str]) -> subprocess.CompletedProcess[str]:
        env = {k: v for k, v in os.environ.items() if k not in ("COLUMNS", "LINES")}
        return subprocess.run([sys.executable, "-m", "poisson_trace", *words], cwd=folder, env=env, capture_output=True,
                              text=True, encoding="utf-8", check=False)

    run.hash_of = lambda scenario: store.config_hash({"scenario": scenario})  # type: ignore[attr-defined]
    return run


def on_real_store(command: list[str]) -> list[str]:
    """A command the server built, with its store's path replaced by the real store's."""
    words = list(command)
    words[words.index("--store") + 1] = "store"
    return words


def built(lab: Any, query: dict[str, str]) -> list[list[str]]:
    lab.api.get(f"/comparisons/{SWAP}/where", query=query).must_be(200)
    commands = [list(c) for c in lab.ran("poisson-trace") if c[0] in ("where", "compare")]
    assert commands and all("--scenario" in c for c in commands)
    return commands


def base_where(lab: Any) -> list[str]:
    """The line built for the baseline's `where` of the one scenario, on the real store."""
    return on_real_store(next(c for c in built(lab, {"scenario": ONE}) if c[0] == "where" and c[1] == BASE_ID))


def test_the_where_and_compare_lines_built_for_one_scenario_are_taken_by_the_real_trace(lab: Any, real: Any) -> None:
    """Each line the server builds for one scenario of the model swap, run as built: the real
    tool exits 0, and its document names the scenario and counts its rows of the run's."""
    rows = {BASE_ID: fixture_rows(BASE), ARM_ID: fixture_rows(ARM)}
    seen = set()
    for command in built(lab, {"scenario": ONE, "max_mde_hr": "0.8"}):
        done = real(on_real_store(command))
        assert done.returncode == 0, f"poisson-trace {' '.join(command)} exited {done.returncode}: {done.stderr}"
        doc = json.loads(done.stdout)
        assert doc["scenario"]["name"] == ONE and command[command.index("--scenario") + 1] == ONE
        if command[0] == "where":
            assert list(doc)[list(doc).index("run") + 1] == "scenario"
            held = rows[command[1]]
            mine = [r for r in held if r["scenario"] == ONE]
            assert doc["scenario"] == {"name": ONE, "rows": len(mine), "run_rows": len(held)}
        else:
            assert list(doc)[list(doc).index("runs") + 1] == "scenario"
            assert doc["scenario"]["a"]["run_rows"] == len(rows[BASE_ID]) and doc["scenario"]["b"]["run_rows"] == len(rows[ARM_ID])
        seen.add((command[0], command[1]))
    assert seen == {("where", BASE_ID), ("where", ARM_ID), ("compare", BASE_ID)}


def fixture_rows(run: str) -> list[dict[str, Any]]:
    manifest = json.loads((fixture_module.SOURCE / "fixture.json").read_text(encoding="utf-8"))
    held = next(r for r in manifest["prove"]["runs"] if r["name"] == run)
    return list(json.loads((fixture_module.SOURCE / held["rows"]).read_text(encoding="utf-8"))["rows"])


def test_the_real_trace_refuses_timings_of_another_scenarios_conversation_which_the_server_leaves_out(lab: Any, real: Any) -> None:
    """Under `--scenario`, Trace takes `--timings-of` for a conversation of that scenario and
    exits 1 for one of another. That is why the server passes only the pairs the scenario holds."""
    line = base_where(lab)
    other = next(r["scenario"] for r in fixture_rows(BASE) if r["scenario"] != ONE)
    inside = real([*line, "--timings-of", f"{real.hash_of(ONE)}:0"])
    assert inside.returncode == 0 and json.loads(inside.stdout)["timings"]["listed"] == 1, inside.stderr
    outside = real([*line, "--timings-of", f"{real.hash_of(other)}:0"])
    assert outside.returncode == 1 and outside.stdout == "", (outside.returncode, outside.stderr)


def test_a_scenario_the_run_does_not_hold_is_the_real_traces_exit_1_with_nothing_printed(lab: Any, real: Any) -> None:
    """The exit the server reads as "not found" for one scenario, and never as a failed tool."""
    line = base_where(lab)
    line[line.index("--scenario") + 1] = "no-such-scenario"
    done = real(line)
    assert done.returncode == 1 and done.stdout == "", (done.returncode, done.stderr)


NAMES = ["", "s" * 80, "s" * 81, "two\nlines", "a\x07bell", "line break", "tab\there", "café — résumé", " lead", "next\x85line",
         "form\x0cfeed", "nul\x00", "zero​width", "del\x7f"]


@pytest.mark.parametrize("name", [n for n in NAMES if "\x00" not in n], ids=[repr(n)[:24] for n in NAMES if "\x00" not in n])
def test_the_servers_rule_for_a_scenario_name_is_the_real_traces(lab: Any, real: Any, name: str) -> None:
    """A name the server would refuse before running Trace is one the real tool refuses as a bad
    option (exit 2); a name the server would pass is one Trace takes, and then does not find
    (exit 1). A NUL cannot be passed on a command line at all, so it is not asked here."""
    line = base_where(lab)
    at = line.index("--scenario")
    done = real([*line[:at], f"--scenario={name}", *line[at + 2:]])
    assert done.returncode == (1 if tools.trace_takes_scenario(name) else 2), (name, done.returncode, done.stderr[-300:])


def test_a_name_with_a_nul_is_refused_by_the_servers_rule() -> None:
    assert tools.trace_takes_scenario("nul\x00") is False


def _span(span_id: str, parent: str | None, name: str, **attrs: Any) -> dict[str, Any]:
    return {"span_id": span_id, "parent_id": parent, "name": name, "kind": "tool", "start_ns": int(span_id[1:]) * 10, "attrs": attrs}


#: Each a conversation's spans and the ids that are the agent's, by the rule as written down.
CONVERSATIONS: list[tuple[str, list[dict[str, Any]], list[str]]] = [
    ("no customer", [_span("s1", None, "root"), _span("s2", "s1", "greet")], ["s1", "s2"]),
    ("a turn and what is under it", [_span("s1", None, "root"), _span("s2", "s1", "simulated_user.turn", **{"poisson.simulated_user": True}),
                                     _span("s3", "s2", "llm"), _span("s4", "s3", "inner"), _span("s5", "s1", "refund")], ["s1", "s5"]),
    ("the demo's marker", [_span("s1", None, "simulated_user.turn", **{"demo.simulated_user": True}), _span("s2", "s1", "llm"), _span("s3", None, "greet")], ["s3"]),
    ("the marker as text", [_span("s1", None, "simulated_user.turn", **{"poisson.simulated_user": "true"}), _span("s2", "s1", "llm")], ["s1", "s2"]),
    ("the marker as 1", [_span("s1", None, "simulated_user.turn", **{"poisson.simulated_user": 1}), _span("s2", "s1", "llm")], ["s1", "s2"]),
    ("the marker on another name", [_span("s1", None, "customer.turn", **{"poisson.simulated_user": True}), _span("s2", "s1", "llm")], ["s1", "s2"]),
    ("the name with no marker", [_span("s1", None, "simulated_user.turn"), _span("s2", "s1", "llm")], ["s1", "s2"]),
    ("a chain that comes back on itself", [_span("s1", "s3", "simulated_user.turn", **{"poisson.simulated_user": True}), _span("s2", "s1", "llm"),
                                           _span("s3", "s2", "loop"), _span("s4", None, "greet")], ["s4"]),
]


@pytest.mark.parametrize(("spans", "agents"), [(s, a) for _, s, a in CONVERSATIONS], ids=[what for what, _, _ in CONVERSATIONS])
def test_the_servers_rule_for_the_customers_spans_is_the_real_traces(spans: list[dict[str, Any]], agents: list[str]) -> None:
    """Which spans are the agent's: the server's answer, the real Trace's, and the rule as
    written down beside each conversation here, all three the same."""
    rows = pytest.importorskip("poisson_trace.ingest.rows", reason="poisson-trace is not installed, so the real tool was not asked")
    if not hasattr(rows, "agent_spans"):
        pytest.skip("the poisson-trace installed is older than 0.4.0 and has no rule for a simulated customer's spans")
    assert [s["span_id"] for s in tools.agent_spans(spans)] == agents
    assert [s["span_id"] for s in rows.agent_spans(spans)] == agents


def a_stand_in(monkeypatch: pytest.MonkeyPatch) -> None:
    """Put a `poisson_prove` with no `RunManifest` in the real one's place, as a stand-in left
    behind by another test file would be."""
    package, store = types.ModuleType("poisson_prove"), types.ModuleType("poisson_prove.store")
    package.store = store  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "poisson_prove", package)
    monkeypatch.setitem(sys.modules, "poisson_prove.store", store)


def test_on_ci_a_stand_in_in_the_real_proves_place_fails_and_is_not_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("poisson_trace", reason="poisson-trace is not installed")
    a_stand_in(monkeypatch)
    monkeypatch.setenv("CI", "true")
    with pytest.raises(pytest.fail.Exception, match="stand-in"):
        real_store()


def test_off_ci_a_stand_in_in_the_real_proves_place_is_a_skip_that_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("poisson_trace", reason="poisson-trace is not installed")
    a_stand_in(monkeypatch)
    monkeypatch.delenv("CI", raising=False)
    with pytest.raises(pytest.skip.Exception, match="stand-in"):
        real_store()


def test_on_ci_a_missing_tool_fails_and_is_not_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "poisson_trace", None)
    monkeypatch.setenv("CI", "true")
    with pytest.raises(pytest.fail.Exception, match="poisson-trace is not installed"):
        real_store()
