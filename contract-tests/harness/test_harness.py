"""The harness's own tests.

No backend serves all of contract 1.3 yet, so the 324 cannot all pass (218 at 1.1, 222 at 1.1 final, 272 at
1.2.0, 276 at 1.2.13; the two tests named for 218 keep their names). These prove the harness instead:
all 324 collect under their contract names, each group selects, the skips follow
`limits`, a cloud call's test is not run until the call is served, and the loader,
the fixture loading, `restart` and `advance` work against the stub backend.

Run from `contract-tests/`:  python -m pytest harness
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

import stub_backend
from poisson_contract_tests import CONTRACT, calls, catalogue, task_summary
from poisson_contract_tests import fixture as fixture_module
from poisson_contract_tests.cloud import route
from poisson_contract_tests.loader import check_backend, check_loader, need, resolve
from poisson_contract_tests.plugin import TEST_INSTALL
from poisson_contract_tests.tests.test_group_o_1 import outside_the_table
from poisson_contract_tests.wire import ID, PROJECT_NAME, Api, loads_exact, same_document

HERE = Path(__file__).resolve().parent
TESTS = Path(catalogue.__file__).resolve().parent / "tests"
SHARED = "poisson_contract_tests.tests"


def run_pytest(*args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(HERE), os.environ.get("PYTHONPATH", "")])}
    env.pop("POISSON_CONTRACT_LOADER", None)
    return subprocess.run([sys.executable, "-m", "pytest", "--pyargs", SHARED, "-p", "no:cacheprovider",
                           "-o", "addopts=", "--rootdir", str(HERE.parent / "src"), "-c", os.devnull, *args],
                          capture_output=True, text=True, env=env, cwd=HERE)


def collected_ids(*args: str) -> list[str]:
    done = run_pytest("--collect-only", "-q", *args)
    assert done.returncode in (0, 5), done.stdout + done.stderr
    return [line.split("::")[-1] for line in done.stdout.splitlines() if "::test_" in line]


#: The rows whose test holds cases as parameters, and each one's cases. In three they are a newer Prove
#: diff and an id of no family.
CASES = {
    **dict.fromkeys(("OT37", "OT109", "KT9"), ("newer", "no_family")),
    "KT19": ("a_name", "private", "with_a_port"),
    "KT24": ("held_differs", "project_unknown", "sending_off"),
    "KT25": ("no", "unanswered"),
    "KT27": ("by_an_edit", "by_the_command"),
    "KT28": ("a_copy", "a_git_worktree", "a_head_and_a_commondir", "a_second_clone", "another_folder_at_its_path", "a_git_file", "the_same_name_and_id"),
}


def collected(*args: str) -> list[str]:
    """The test functions collected, each once: a row whose test holds cases as parameters is
    one function, and only the rows of CASES do, each with exactly its own."""
    ids = collected_ids(*args)
    functions = list(dict.fromkeys(one.split("[")[0] for one in ids))
    cases = {f: sorted(one[len(f) + 1:-1] for one in ids if one.startswith(f + "[")) for f in functions}
    for function, held in cases.items():
        assert held == sorted(CASES.get(catalogue.BY_FUNCTION[function].id, ())), (function, held)
    return functions


def group_counts(functions: list[str]) -> dict[str, int]:
    return dict(Counter(catalogue.BY_FUNCTION[f].group for f in functions))


# ---------------------------------------------------------------- the catalogue

#: The group F tests 1.3 splits: `a` runs now, on the calls 1.3 gives a shape; `b` waits for a call or a minor.
SPLIT = (6, 14, 47, 76, 78, 100, 103, 116)


def test_the_catalogue_is_contract_1_1s_218():
    """Named for 1.1's 218; the catalogue is 1.2.13's 276 (1.1 final's 222, the 50 1.2 adds and the four of the
    money paths, OT125 to OT128) and the 48 more of contract 1.3: 324."""
    assert CONTRACT == "1.3"
    # 1.3 adds OT129 to OT135, LT17, FT117 to FT136 and twelve of KT17 to KT30, and splits eight tests in two (`SPLIT`).
    assert len(catalogue.ENTRIES) == 276 + 7 + 1 + 20 + 12 + len(SPLIT) == 324
    assert catalogue.COUNTS == {"O": 135, "L": 17, "F": 144, "K": 28}
    assert [e.id for e in catalogue.ENTRIES if e.group == "O"] == [f"OT{n}" for n in range(1, 136)]
    assert [e.id for e in catalogue.ENTRIES if e.group == "L"] == [f"LT{n}" for n in range(1, 18)]
    assert [e.id for e in catalogue.ENTRIES if e.group == "F"] == \
        [f"FT{n}{half}" for n in range(1, 137) for half in (("a", "b") if n in SPLIT else ("",))]
    assert [e.id for e in catalogue.ENTRIES if e.group == "K"] == [f"KT{n}" for n in (*range(1, 22), 23, 24, 25, 27, 28, 29, 30)]
    assert len({e.name for e in catalogue.ENTRIES}) == 324
    assert all(re.fullmatch(r"[a-z0-9_]+", e.name) and any(e.checks.startswith(part) for part in catalogue.PARTS) and e.holds
               for e in catalogue.ENTRIES)


def test_only_ot23_and_ft6_are_starred():
    starred = {e.id: (e.tenants, e.tokens) for e in catalogue.ENTRIES if e.starred}
    assert starred == {"OT23": (1, 2), "FT6a": (2, 2), "FT6b": (2, 2), "FT124": (1, 2)}


def test_the_runners_and_local_products_tests_are_listed_where_the_contract_lists_them():
    listed = Counter(e.listed for e in catalogue.ENTRIES if e.group == "F")
    assert listed == {"the change runner's tests": 45, "the full backend's own calls": 35, "the full contract's tests": 20,
                      "1.2's additions": 16,  # FT101 to FT116: 1.2's, each split one's `b` among them
                      "1.3's additions": len(SPLIT) + 20}  # each split one's `a`, and FT117 to FT136


def test_the_call_table_holds_every_call_of_section_5():
    assert len(calls.IDS) == 67 + 21 + 7 + 41 + 17  # 1.2: O47 to O67 and C24; 1.3: C25 to C41
    with_a_path = {c.id for c in calls.ALL}
    assert set(calls.IDS) - with_a_path == {"C9", "C22.31", "C22.37", "C22.38"}
    assert {c.id for c in calls.LIVE} == {"C7", "C11", "C13", "C14", "C15", "C16", "C18"}
    assert [c.method for c in calls.CLOUD if c.id == "C16" and c.state == "reserved"] == ["POST"]
    # 1.3 gives C1, C2 and C20's two calls their shape and leaves C20's `POST /content` reserved, with C9, which has no path.
    assert {c.id for c in calls.RESERVED} == {"C3", "C4", "C5", "C6", "C8", "C10", "C12", "C16", "C17", "C19", "C20", "C24"}
    assert [c.method for c in calls.CLOUD if c.id == "C20" and c.state == "reserved"] == ["POST"]
    assert {c.id for c in calls.AT_A_CLOUD_ADDRESS} == {"C1", "C2", "C20", "C22.1", "C22.3", *(f"C{n}" for n in range(25, 42))}
    assert [c.id for c in calls.NEW_OPEN] == [f"O{n}" for n in range(47, 68)] and all(c.since == "1.2" for c in calls.NEW_OPEN)
    assert set(calls.MCP_REFUSED) - set(calls.MCP_REFUSED_1_1) == {"O54", "O55", "O64", "O65"}  # 1.2's
    assert len(calls.RUNNER) == 7 and len({c.id for c in calls.PRODUCT}) == 38


def test_the_call_table_says_what_each_call_needs():
    """C39 and C40 are a session's alone, C41 needs neither a token nor the client headers, as O46, and
    `task_runs` is among the feature words of no backend that does not serve them."""
    rows = {id: [(c.method, c.path, c.lists, c.type) for c in calls.by_id(id)] for id in ("C38", "C39", "C40", "C41")}
    assert rows == {
        "C38": [("GET", "/notices", True, "application/json")],
        "C39": [("GET", "/systems/{system}/task-sets", True, "application/json"),
                ("POST", "/systems/{system}/task-sets", False, "application/json"),
                ("GET", "/systems/{system}/task-sets/{set}", False, "application/json"),
                ("DELETE", "/systems/{system}/task-sets/{set}", False, "application/json")],
        "C40": [("POST", "/systems/{system}/task-runs", False, "application/json"),
                ("GET", "/systems/{system}/task-sets/{set}/runs", True, "application/json"),
                ("GET", "/systems/{system}/task-runs/{run}", False, "application/json"),
                ("DELETE", "/systems/{system}/task-runs/{run}", False, "application/json"),
                ("GET", "/systems/{system}/task-runs/{run}/beside/{other}", False, "application/json")],
        "C41": [("GET", "/task-runs/format", False, "text/markdown"), ("GET", "/task-runs/format.html", False, "text/html")],
    }
    assert {c.id for c in calls.SESSION_ONLY} == {"C20", "C22.1", "C22.3", "C38", "C39", "C40"}
    assert all(c.session and c.token and c.headers for c in calls.SESSION_ONLY)
    assert {c.id for c in calls.ALL if not c.headers} == {"O46", "C41"} and not any(c.token or c.session for c in calls.by_id("C41"))
    assert {c.id for c in calls.ALL if c.feature == "task_runs"} == {"C39", "C40"} and "task_runs" not in calls.FEATURES


def test_ot5_asks_for_no_call_the_contract_lists():
    """A cloud backend answers a token 403 `not_allowed` on a listed session's call, so OT5 would fail the backend that
    serves one it asks for. The look is by the whole list: a call added later that is one of OT5's paths fails here."""
    asked = outside_the_table("cs-agents")
    assert {what: call.key for what in asked if (call := route(*what)) is not None} == {}
    assert len(set(asked)) == len(asked) == 12 and {method for method, _ in asked} == {"GET", "POST", "PUT", "DELETE"}
    found = {what: route(*what) for what in (("DELETE", "/systems/cs-agents"), ("DELETE", "/systems/cs-agents/task-runs/no-such-run"),
                                             ("DELETE", "/systems/cs-agents/task-sets/no-such-set"))}
    assert [call and call.id for call in found.values()] == ["C36", "C40", "C39"]  # the look finds a listed call


def test_the_example_of_a_runs_summary_is_the_bytes_its_digest_names():
    raw = task_summary.example().read_bytes()
    assert len(raw) == task_summary.SIZE == 780
    assert hashlib.sha256(raw).hexdigest() == task_summary.SHA256 == "68f207c54ccb7e53f0296d539b0e127e854fd39e3ee7368148442175598b059c"
    summary = json.loads(raw)
    assert next(iter(summary)) == "schema" and summary["schema"] == task_summary.SCHEMA
    assert json.dumps(summary, ensure_ascii=False, separators=(",", ":")).encode() == raw  # no space, no line end, letters as themselves


# ---------------------------------------------------------------- collection

def test_all_218_collect_one_for_each_row_under_its_contract_name():
    assert len(collected_ids()) == 324 + sum(len(held) - 1 for held in CASES.values())
    functions = collected()
    assert len(functions) == 324
    assert sorted(functions) == sorted(e.function for e in catalogue.ENTRIES)
    assert group_counts(functions) == {"O": 135, "L": 17, "F": 144, "K": 28}


def test_every_test_says_what_it_asserts():
    for path in sorted(TESTS.glob("test_*.py")):
        for node in ast.parse(path.read_text()).body:
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                assert ast.get_docstring(node), f"{path.name}::{node.name} has no docstring"


def test_no_test_is_skipped_or_expected_to_fail_by_hand():
    for path in sorted(TESTS.glob("test_*.py")):
        text = path.read_text()
        for word in ("pytest.skip", "xfail", "skipif", "importorskip"):
            assert word not in text, f"{path.name} holds {word}"


def test_the_shared_package_holds_no_stub_backend():
    package = Path(catalogue.__file__).resolve().parent
    assert not [p for p in package.rglob("*.py") if "stub" in p.name]
    assert "StubBackend" not in "".join(p.read_text() for p in package.rglob("*.py"))


# ---------------------------------------------------------------- each group selects

@pytest.mark.parametrize("group, count", [("O", 135), ("L", 17), ("F", 144), ("K", 28)])
def test_a_group_is_selected_by_option_and_by_marker(group, count):
    by_option = collected(f"--contract-groups={group}")
    by_marker = collected("-m", f"group_{group.lower()}")
    assert len(by_option) == count and sorted(by_option) == sorted(by_marker)
    assert set(group_counts(by_option)) == {group}


def test_two_groups_are_selected_together():
    assert group_counts(collected("--contract-groups=O,F")) == {"O": 135, "F": 144}


def test_a_local_loader_runs_o_and_l():
    assert group_counts(collected("--contract-loader=stub_backend:local")) == {"O": 135, "L": 17}


def test_a_full_loader_runs_o_and_f():
    assert group_counts(collected("--contract-loader=stub_backend:full")) == {"O": 135, "F": 144}


def test_the_option_overrides_the_loaders_kind():
    assert group_counts(collected("--contract-loader=stub_backend:full", "--contract-groups=L")) == {"L": 17}


def test_an_unknown_group_is_refused():
    done = run_pytest("--collect-only", "-q", "--contract-groups=X")
    assert done.returncode != 0 and "are not groups" in done.stdout + done.stderr


def test_a_loader_that_is_not_one_is_refused_before_any_test():
    done = run_pytest("--collect-only", "-q", "--contract-loader=stub_backend:NotALoader")
    assert done.returncode != 0 and "not a contract-test loader" in done.stdout + done.stderr


# ---------------------------------------------------------------- skips follow the limits

def outcome(*args: str) -> tuple[str, str]:
    """Run one test and give (its outcome word, the whole report)."""
    done = run_pytest("-rs", "-q", "-p", "no:randomly", *args)
    text = done.stdout + done.stderr
    summary = text.strip().splitlines()[-1]
    for word in ("skipped", "passed", "failed", "error"):
        if re.search(rf"\b1 {word}", summary):
            return word, text
    raise AssertionError(text)


def test_ot23_is_skipped_when_tokens_is_1_and_says_so():
    word, text = outcome("--contract-loader=stub_backend:local", "-k", "test_OT23_")
    assert word == "skipped" and "skipped: tokens is 1" in text


def test_ft6_is_skipped_when_tenants_is_1_and_says_so():
    word, text = outcome("--contract-loader=stub_backend:full", "-k", "test_FT6a_")
    assert word == "skipped" and "skipped: tenants is 1" in text


def test_ot23_runs_when_tokens_is_2():
    word, text = outcome("--contract-loader=stub_backend:two_tokens", "-k", "test_OT23_")
    assert word != "skipped", text


def test_a_null_limit_is_no_limit():
    word, text = outcome("--contract-loader=stub_backend:unlimited", "-k", "test_OT23_")
    assert word != "skipped", text


def test_an_unstarred_test_is_never_skipped_for_a_limit():
    word, text = outcome("--contract-loader=stub_backend:local", "-k", "test_OT24_")
    assert word != "skipped", text


def test_a_cloud_calls_test_is_not_run_until_the_call_is_served():
    word, text = outcome("--contract-loader=stub_backend:full", "-k", "test_FT16_")
    assert word == "skipped" and "not run: GET /contract does not say" in text and "C21.1" in text


def test_a_backend_test_with_no_loader_is_an_error_not_a_pass():
    word, text = outcome("--contract-groups=O", "-k", "test_OT24_")
    assert word == "error" and "--contract-loader" in text


# ---------------------------------------------------------------- the loader, the fixture, advance, restart

@pytest.fixture
def loaded(tmp_path):
    fx = fixture_module.Fixture(fixture_module.build("base", tmp_path / "fixture"))
    work = tmp_path / "work"
    work.mkdir()
    backend = stub_backend.StubLoader("local").start(fx.folder, work, {fx.environ_names["key"]: fx.markers["key"]})
    yield fx, backend, Api(backend.address, backend.token, TEST_INSTALL)
    backend.close()


def test_the_loader_hands_over_the_contracts_five(loaded):
    fx, backend, api = loaded
    check_loader(stub_backend.local)
    check_backend(backend)
    assert backend.address.endswith("/api/v1") and backend.token
    assert backend.limits == {"tenants": 1, "tokens": 1, "checkout": True}
    assert api.get("/contract", token=None).must_be(200).json["limits"] == backend.limits
    assert api.get("/health", token=None).must_be(200).first_key == "schema"
    assert api.get("/whoami", token=None).must_be_error(401, "no_token")
    assert api.get("/whoami", token="not-a-token").must_be_error(401, "bad_token")


def test_every_loader_of_the_harness_gives_a_session_and_can_be_made_unhealthy(tmp_path):
    """What 1.3 asks of every loader, beyond the five: a member's session, and a part that stops answering."""
    import proof_backend
    import proof_cloud
    import proof_full

    for n, one in enumerate((stub_backend.local, proof_backend.local, proof_full.full, proof_cloud.records)):
        fx = fixture_module.Fixture(fixture_module.build("base", tmp_path / f"fixture-{n}"))
        work = tmp_path / f"work-{n}"
        work.mkdir()
        backend = one.start(fx.folder, work, {fx.environ_names["key"]: fx.markers["key"]})
        try:
            check_backend(backend)
            for role in ("admin", "member", "viewer"):
                cookie, member = need(backend, "session")(role)
                assert re.fullmatch(r"\w+=\S+", cookie) and member, (one.name, role)
            api = Api(backend.address, None, TEST_INSTALL)
            assert api.get("/health").must_be(200).json["ok"] is True
            need(backend, "unhealthy")()
            api.get("/health").must_be_error(503, "unavailable")
        finally:
            backend.close()


def test_a_backend_missing_one_of_the_five_is_refused():
    class Half:
        address, token, limits = "http://127.0.0.1:1/api/v1", "t", {"tenants": 1, "tokens": 1}

        def restart(self): ...
        def close(self): ...

    with pytest.raises(TypeError, match="advance"):
        check_backend(Half())


def test_something_beyond_the_five_that_a_loader_lacks_fails_by_name(loaded):
    _, backend, _ = loaded
    assert need(backend, "root") == backend.root
    with pytest.raises(pytest.fail.Exception, match="backend.outbound"):
        need(backend, "outbound")


def test_the_loader_is_resolved_from_its_name():
    sys.path.insert(0, str(HERE))
    try:
        assert resolve("stub_backend:local") is stub_backend.local
        assert isinstance(resolve("stub_backend:StubLoader"), stub_backend.StubLoader)
    finally:
        sys.path.remove(str(HERE))


def test_the_fixture_is_loaded_and_served(loaded):
    fx, backend, api = loaded
    systems = api.get("/systems").must_be(200).json
    assert [s["name"] for s in systems["items"]] == [fx.system]
    listed = api.get(f"/systems/{fx.system}/comparisons").must_be(200).json["items"]
    assert [c["name"] for c in listed] == [c["name"] for c in fx.comparisons_newest_first]
    by_name = {c["name"]: c["verdict"] for c in listed}
    assert by_name[fx.comparison("worse")["name"]] == "worse"
    assert by_name[fx.comparison("schema_2")["name"]] is None and by_name[fx.comparison("bad_word")["name"]] is None
    assert all(ID.match(c["id"]) for c in listed)
    copied = backend.root / "prove" / "comparisons" / fx.comparison("worse")["name"] / "diff.json"
    assert copied.read_bytes() == fx.bytes(fx.comparison("worse")["diff"])


def test_advance_moves_the_backends_clock(loaded):
    fx, backend, api = loaded
    plan = api.post(f"/systems/{fx.system}/plans", fx.plans["compare"]).must_be(201).json
    assert fixture_module.parse_utc(plan["expires_at"]) - fx.now >= fixture_module.timedelta(hours=24)
    assert fixture_module.parse_utc(plan["created_at"]) - fx.now < fixture_module.timedelta(minutes=1)
    backend.advance(24 * 3600 - 60)
    api.post(f"/plans/{plan['name']}/start").must_be(202)
    late = api.post(f"/systems/{fx.system}/plans", fx.plans["compare"]).must_be(201).json
    backend.advance(24 * 3600 + 1)
    api.post(f"/plans/{late['name']}/start").must_be_error(409, "refused", "expired")


def test_restart_serves_the_same_files_at_the_same_address(loaded):
    fx, backend, api = loaded
    plan = api.post(f"/systems/{fx.system}/plans", fx.plans["compare"]).must_be(201).json
    backend.advance(3600)
    address = backend.address
    backend.restart()
    assert backend.address == address
    assert api.get(f"/plans/{plan['name']}").must_be(200).json == plan
    later = api.post(f"/systems/{fx.system}/plans", fx.plans["compare"]).must_be(201).json
    assert fixture_module.parse_utc(later["created_at"]) - fx.now >= fixture_module.timedelta(hours=1)


def test_the_reference_backend_takes_a_plans_cap_from_the_body_else_the_setup_file_else_none(tmp_path):
    """A plan's cap is the one sent, else the setup file's. A body with no `cap_usd` is not refused: on the
    fixture's file the plan carries the file's cap; on a file with no cap it is made with `cap_usd` null, is not
    ready, `setup_unaccepted`, starts nothing, and made again once the file holds a cap it takes that cap. A cap
    sent that is no money string is still a bad request."""
    import proof_backend

    fx = fixture_module.Fixture(fixture_module.build("base", tmp_path / "fixture"))
    work = tmp_path / "work"
    work.mkdir()
    backend = proof_backend.local.start(fx.folder, work, {fx.environ_names["key"]: fx.markers["key"]})
    try:
        api = Api(backend.address, backend.token, TEST_INSTALL)
        plans = f"/systems/{fx.system}/plans"
        body = {key: value for key, value in fx.plans["compare"].items() if key != "cap_usd"}
        assert "cap_usd" in fx.plans["compare"] and "cap_usd" not in body
        file = backend.setup_file()
        text = file.read_text()
        typed = re.search(r"^\[cap\]\nusd = ([0-9.]+)$", text, re.M)
        assert typed, "the fixture's setup file holds no [cap] usd"
        from_file = api.post(plans, body).must_be(201).json
        assert from_file["cap_usd"] == typed.group(1), from_file["cap_usd"]
        assert api.post(plans, {**body, "cap_usd": "3.25"}).must_be(201).json["cap_usd"] == "3.25"
        for bad in (5, "five", "", "-1.00", None):
            api.post(plans, {**body, "cap_usd": bad}).must_be_error(400, "bad_request")
        file.write_text(text.replace(typed.group(0), "[cap]"))
        none = api.post(plans, body).must_be(201).json
        assert none["cap_usd"] is None and none["ready"] is False, none
        assert none["not_ready"]["reason"] == "setup_unaccepted" and none["not_ready"]["next"] == f"poisson approve {none['name']}"
        assert none["sweep"] is not None and none["episodes"] and none["estimate_usd"] is not None, "a plan with no cap holds no figures"
        api.post(f"/plans/{none['name']}/start").must_be_error(409, "refused", "not_ready")
        file.write_text(text)
        again = api.post(f"/plans/{none['name']}/revise", {}).must_be(201).json
        assert again["cap_usd"] == typed.group(1)
    finally:
        backend.close()


def test_the_shared_expired_plan_test_passes_against_the_stub():
    word, text = outcome("--contract-loader=stub_backend:local", "-k", "test_OT24_")
    assert word == "passed", text


# ---------------------------------------------------------------- the fixture folder

def test_the_fixture_holds_what_the_contract_names(tmp_path):
    fx = fixture_module.Fixture(fixture_module.build("base", tmp_path / "fixture"))
    assert len(fx.comparisons) == 12 and fx.baseline["name"] == f"{fx.system}-base-1"
    roles = {c["role"]: c for c in fx.comparisons if c["role"]}
    assert set(roles) == {"worse", "schema_2", "bad_word", "model_swap"}
    assert roles["worse"]["verdict"] == "worse"
    assert fx.doc(roles["schema_2"]["diff"])["schema"] == "poisson-prove.diff/2"
    # A Prove `diff` of the family a backend reads, at a higher major, is not read for `tool_too_new`.
    assert roles["schema_2"]["not_read"] == {"reason": "tool_too_new", "found": "poisson-prove.diff/2"}
    assert fx.doc(roles["bad_word"]["diff"])["verdict"] not in ("safer", "worse", "trade", "no significant change",
                                                                  "too small to tell", "higher", "lower", "mixed")
    assert roles["model_swap"]["arm"]["kind"] == "model"
    assert fx.where(fx.captured_run["name"])["schema"] == "poisson-trace.where/1"
    assert fx.trace_compare(roles["model_swap"]["name"])["schema"] == "poisson-trace.compare/1"
    assert (fx.folder / "repo" / "poisson.toml").is_file() and f"[depends.{fx.system}]" in fx.setup_text
    assert fx.system_map["schema"] == "poisson.system_map/1"
    assert (fx.folder / "repo" / ".git").is_dir()
    assert fx.registration["schema"] == "poisson.lab.registration/1"
    row = fx.rows(fx.captured_run["name"])[0]
    assert row["steps"] and row["spans"] and row["content"]["prompts"]
    assert fx.ledger and fx.cap("tenant") and (fx.folder / "prices.toml").is_file()
    text = json.dumps(fx.rows(fx.captured_run["name"]))
    assert all(fx.markers[m] in text for m in ("prompt", "output", "path"))
    assert fx.markers["key"] in fx.text("repo/.env")


def test_every_scene_builds(tmp_path):
    for scene in fixture_module.scenes():
        fx = fixture_module.Fixture(fixture_module.build(scene, tmp_path / scene))
        assert fx.scene == scene
    assert not (tmp_path / "not_git" / "repo" / ".git").exists()
    changed = subprocess.run(["git", "-C", str(tmp_path / "setup_pending" / "repo"), "status", "--short"],
                             capture_output=True, text=True).stdout
    assert " M agent/tools.py" in changed


def test_the_fixtures_git_history_gives_the_manifests_commit_counts(tmp_path):
    fx = fixture_module.Fixture(fixture_module.build("base", tmp_path / "fixture"))
    since = fixture_module.utc(fx.now - fixture_module.timedelta(days=30))
    for part, spec in fx.parts.items():
        if not spec["files"]:
            assert spec["commits"] is None
            continue
        log = subprocess.run(["git", "-C", str(fx.folder / "repo"), "log", f"--since={since}", "--format=%cI", "--", *spec["files"]],
                             capture_output=True, text=True).stdout.split()
        assert len(log) == spec["commits"]["count"], part


def test_the_money_scenes_bind_as_they_say(tmp_path):
    from decimal import Decimal

    def bound(scene, ceiling):
        fx = fixture_module.Fixture(fixture_module.build(scene, tmp_path / (scene + ceiling)))
        options = {"cap": fx.cap("sweep_cap"), "trigger_cap": fx.ledger_total() + fx.trigger_left(),
                   "arm_ceiling": fx.ledger_total() + Decimal(ceiling)}
        return min(options, key=options.get), fx

    assert bound("bound_cap", "2.00")[0] == "cap"
    assert bound("bound_trigger_cap", "2.00")[0] == "trigger_cap"
    assert bound("base", "0.25")[0] == "arm_ceiling"
    base = bound("base", "2.00")[1]
    assert base.trigger_left() < base.tenant_left()
    smaller = fixture_module.Fixture(fixture_module.build("tenant_smaller", tmp_path / "ts"))
    assert smaller.tenant_left() < smaller.trigger_left()
    assert fixture_module.Fixture(fixture_module.build("no_change_cap", tmp_path / "nc")).trigger_left() is None


def test_a_document_is_the_same_only_when_nothing_in_it_moved():
    a = loads_exact(b'{"schema": "x/1", "n": 1.50, "list": [1, {"k": null}]}')
    assert same_document(a, loads_exact(b'{"schema":"x/1","n":1.50,"list":[1,{"k":null}]}'))
    assert not same_document(a, loads_exact(b'{"schema": "x/1", "n": 1.5, "list": [1, {"k": null}]}'))
    assert not same_document(a, loads_exact(b'{"n": 1.50, "schema": "x/1", "list": [1, {"k": null}]}'))


# ---------------------------------------------------------------- 1.1.1: fixture and helpers

def test_the_ledgers_total_is_the_calendar_months(tmp_path):
    from decimal import Decimal

    fx = fixture_module.Fixture(fixture_module.build("base", tmp_path / "fixture"))
    before = [l for l in fx.ledger if not fx.in_month(l)]
    assert [l["run"] for l in before] == ["gw-cron-old"]
    assert fx.ledger_all_time() - fx.ledger_total() == Decimal(before[0]["cost_usd"])
    # a backend that counts every line is left less under the tenant than under the trigger, and so answers FT18 otherwise
    assert fx.trigger_left() < fx.tenant_left() and fx.cap("sweep_cap") - fx.ledger_all_time() < fx.trigger_left()
    assert fixture_module.parse_utc(fx.manifest["money"]["month"]["from"]) == fx.month_start


def test_a_money_scenes_setup_file_says_what_its_caps_say(tmp_path):
    import hashlib

    for scene, spec in fixture_module.scenes().items():
        if "caps" not in spec:
            continue
        fx = fixture_module.Fixture(fixture_module.build(scene, tmp_path / scene))
        # 1.1.7: the setup's cap is `[cap] usd`, as typed, the table the open harness's loader requires (was `[sweep] cap_usd`).
        assert f'\n[cap]\nusd = {fx.cap("sweep_cap")}\n' in fx.setup_text, scene
        assert f'sweep_cap_usd = "{fx.cap("sweep_cap")}"' in fx.text("caps.toml"), scene
        assert fx.registration["setup_sha256"] == hashlib.sha256(fx.bytes("repo/poisson.toml")).hexdigest(), scene
        changed = subprocess.run(["git", "-C", str(fx.folder / "repo"), "status", "--short", "--", "poisson.toml"],
                                 capture_output=True, text=True).stdout
        assert changed == "", f"{scene}: the setup file is not committed as it stands"


def test_no_step_is_named_as_a_tool_and_every_arm_has_rows(tmp_path):
    fx = fixture_module.Fixture(fixture_module.build("base", tmp_path / "fixture"))
    assert not set(fx.steps) & set(fx.tools)
    # Restated at 1.2.2: Trace's `where/1` names a step in its `steps`' `labels` and
    # `died_by`; until 1.2.2 the fixture's own layout named one step under `at`.
    for document in (fx.where(fx.captured_run["name"]), fx.where(fx.baseline["name"])):
        labels = {e["label"] for s in document["steps"] for e in s["labels"] + s["died_by"]}
        assert labels and labels <= set(fx.steps) and not labels & set(fx.tools), labels
    for c in fx.comparisons:
        assert fx.rows(c["before"]) and fx.rows(c["after"]), c["name"]
    assert fx.uncaptured_run["name"] == f"{fx.system}-arm-1"


def test_the_key_is_planted_where_no_key_is_set_and_a_refused_check_where_the_cap_refused(tmp_path):
    no_key = fixture_module.Fixture(fixture_module.build("no_key", tmp_path / "no_key"))
    lines = no_key.text("repo/.env").splitlines()
    assert any(no_key.markers["key"] in l for l in lines) and all(l.startswith("#") for l in lines)
    refused = fixture_module.Fixture(fixture_module.build("ci_refused", tmp_path / "ci_refused"))
    (row,) = refused.planted_audit["ci"]
    assert json.loads(refused.text("audits/ci.jsonl")) == row and row["refused"] == "trigger_cap"
    assert not (tmp_path / "no_key" / "audits").exists()


def test_the_snapshot_sees_a_new_file_and_refuses_a_root_without_the_fixture(tmp_path):
    import shutil

    from poisson_contract_tests.tests import support

    fx = fixture_module.Fixture(fixture_module.build("base", tmp_path / "fixture"))

    class Backend:
        root = tmp_path / "root"

    shutil.copytree(fx.folder, Backend.root, symlinks=True)
    before = support.fixture_files(Backend, fx)
    assert "repo/poisson.toml" in before and not [f for f in before if "/.git/" in "/" + f]
    (Backend.root / "repo" / ".poisson" / "lab" / "confirmed.toml").write_text("new\n")
    (Backend.root / "state").mkdir()
    (Backend.root / "state" / "own.json").write_text("{}")
    assert support.changes(before, support.fixture_files(Backend, fx)) == ["repo/.poisson/lab/confirmed.toml"]

    class Elsewhere:
        root = tmp_path / "empty"

    Elsewhere.root.mkdir()
    with pytest.raises(AssertionError, match="does not hold the fixture's files"):
        support.fixture_files(Elsewhere, fx)


def test_a_field_is_named_only_as_a_word_of_its_own():
    from poisson_contract_tests.tests.support import ident, names_field

    assert names_field("- `t`: where the row ended", "t") and names_field("<code>t</code>", "t") and names_field("rows[].t", "t")
    assert not names_field("it doesn't matter what the text says", "t") and not names_field("the next step", "x")
    assert names_field("| started_by | word |", "started_by") and not names_field("restarted_by_hand", "started_by")
    assert ident({"id": "pln_1", "age_ms": 1}) == ident({"id": "pln_1", "age_ms": 2})
    assert ident({"scenario": "a", "seed": 1, "before": None}) == ident({"scenario": "a", "seed": 1, "before": {}})
    assert ident({"n": 1, "line": "a"}) != ident({"n": 1, "line": "b"})


def test_a_recorded_command_is_read_for_a_path_and_an_instant(tmp_path):
    from poisson_contract_tests.tests.support import passed, passed_instant, passed_path

    file = tmp_path / "repo" / "agent" / "tools.py"
    file.parent.mkdir(parents=True)
    file.write_text("")
    assert passed_path(["x", "--file", str(file)], file) and passed_path(["x", f"--file={file}"], file)
    assert passed_path(["x", f"cs-agents:{file}"], file) and not passed_path(["x", "--file", "agent/tools.py"], file)
    assert passed_instant(["--at", "2026-11-07T09:00:00+00:00"], ["2026-11-07T09:00:00Z"])
    assert passed_instant(["--at=1794042000"], ["2026-11-07T09:00:00Z"]) and not passed_instant(["--at", "never"], ["2026-11-07T09:00:00Z"])
    assert passed(["--here", "cs-agents"], "cs-agents") and not passed(["--here"], "cs-agents")


def test_a_driver_states_its_scripts_or_is_refused():
    from poisson_contract_tests import clients

    class Driver:
        word, scripts = "cli", ("everything", "verdict")

        def session(self, world, script):
            raise NotImplementedError(script)

    assert clients.scripts_problem(Driver) is None and clients.has(Driver, "verdict") and not clients.has(Driver, "sign_in")
    assert clients.shown(Driver(), None, "sign_in") is None
    with pytest.raises(pytest.fail.Exception, match="states the `verdict` script"):
        clients.shown(Driver(), None, "verdict")
    assert "everything" in clients.scripts_problem(type("D", (), {"scripts": ("verdict",)}))
    assert "not scripts" in clients.scripts_problem(type("D", (), {"scripts": ("everything", "dance")}))
    done = run_pytest("--collect-only", "-q", "--contract-client=stub_backend:DriverWithoutScripts")
    assert done.returncode != 0 and "scripts" in done.stdout + done.stderr


def test_ot46_is_the_one_test_that_waits_on_tools():
    """Since 1.2 the gate is `tools_waiting`: the marker `waits_on_tools`."""
    waiting = [p.name for p in sorted(TESTS.glob("test_*.py")) if "waits_on_tools" in p.read_text()]
    assert waiting == ["test_group_o_1.py"]
    assert (TESTS / "test_group_o_1.py").read_text().count("waits_on_tools(") == 1
    assert not [p.name for p in sorted(TESTS.glob("test_*.py")) if "needs_tools" in p.read_text()]


# ---------------------------------------------------------------- 1.1.2: the 1.1 additions

def test_every_project_name_the_tests_use_is_a_slug(tmp_path):
    """Wherever the contract means a project's name it matches
    `^[a-z0-9]+(-[a-z0-9]+)*$`. Every project name of the fixture, of each scene, and of the bodies the
    tests send follows it; the names that do not are the ones FT100 sends to see C22.3 refuse them."""
    from poisson_contract_tests import client_folder
    from poisson_contract_tests.tests import test_group_f_product as F
    from poisson_contract_tests.tests import test_group_f_runner as RN

    assert PROJECT_NAME.pattern == "^[a-z0-9]+(-[a-z0-9]+)*$"
    for good in ("cs-agents", "a", "7", "a1-b2-c3"):
        assert PROJECT_NAME.match(good), good
    for bad in ("", "CS Agents", "cs_agents", "cs--agents", "-cs", "cs-", "cs.agents", "cs agents", "Cs"):
        assert not PROJECT_NAME.match(bad), bad
    names = {F.NEW_PROJECT["name"], RN.CLONE_BODY["repo"], client_folder.ClientFolder(client_folder.build(tmp_path / "client")).project}
    for scene in fixture_module.scenes():
        fx = fixture_module.Fixture(fixture_module.build(scene, tmp_path / scene))
        names |= {fx.project, fx.system, fx.manifest["second"]["name"]} | {line["project"] for line in fx.ledger}
        names |= {row["project"] for rows in fx.planted_audit.values() for row in rows if "project" in row}
    assert len(names) >= 3, names
    for name in sorted(names):
        assert PROJECT_NAME.match(name), f"the fixture's project name {name!r} is not a slug"
    assert not any(PROJECT_NAME.match(name) for name in F.NOT_SLUGS.values())


def test_sorted_keys_moves_schema_from_the_front_and_changes_no_value():
    from poisson_contract_tests.tests.support import OUTCOME_KEYS, sorted_keys

    document = {"schema": "poisson.orchestration/1", "try": 1, "arms": [{"marks": [], "arm": "all-before"}], "attempt": 1}
    for reverse in (False, True):
        ordered = sorted_keys(document, reverse)
        assert ordered == document and list(ordered) != list(document) and next(iter(ordered)) != "schema"
    assert list(sorted_keys(document)["arms"][0]) == ["arm", "marks"]
    assert sorted(OUTCOME_KEYS)[0] != "schema" and sorted(OUTCOME_KEYS)[-1] != "schema"


def test_the_refused_settings_name_every_case_of_the_ruling():
    """The contract's "A `PUT` refuses what the runner could not use", case by case, each one bad
    value with the field its reason names: every duration at zero, below it and not whole, the
    shorter wait three ways (each naming `longest_wait_s`), `pairs`, `min_runs`, `lease_hours`, the
    event kind, the three decimals."""
    from poisson_contract_tests.tests import test_group_f_product as F

    cases = F.refused_settings(600, 3600)
    sent = [body for body, _ in cases]
    named = {json.dumps(body, sort_keys=True): field for body, field in cases}
    for field in F.DURATIONS:
        assert {field: 0} in sent and {field: -1} in sent and {field: 1.5} in sent
    assert len(F.DURATIONS) == 6 and all(d.endswith("_s") for d in F.DURATIONS)
    waits = [{"longest_wait_s": 599}, {"quiet_s": 3601}, {"quiet_s": 900, "longest_wait_s": 899}]
    assert all(body in sent and named[json.dumps(body, sort_keys=True)] == "longest_wait_s" for body in waits)
    assert {"pairs": 0} in sent and {"min_runs": -1} in sent and {"lease_hours": 0} in sent
    assert all({field: text} in sent for field in F.DECIMALS for text in F.NOT_DECIMAL)
    assert sum(1 for body in sent if "events" in body) == 3  # a third kind, beside a good one, and (1.2) no kind
    assert {"events": [{"name": "wrong_refund"}]} in sent and all({f: t} in sent for f in F.DECIMALS for t in (".5", "5."))
    for body, field in cases:
        assert field in body or (field == "longest_wait_s" and "quiet_s" in body), (body, field)
        assert len(body) == 1 or set(body) == {"quiet_s", "longest_wait_s"}, f"more than one bad value: {body}"
    assert {"min_runs": 0} not in sent and {"pairs": 1} not in sent and F.SMALLEST["min_runs"] == 0 and F.SMALLEST["pairs"] == 1
    assert all(re.fullmatch(r"[0-9]+(\.[0-9]+)?", F.SMALLEST[field]) for field in F.DECIMALS)


# ---- contract 1.1 final (1.1.3) ------------------------------------------------------------------

def test_ft97_to_ft100_are_named_as_the_contract_names_them():
    """Contract 1.1 final: the four tests added to group F, by number and name, and where the
    contract lists them."""
    named = {id: catalogue.BY_ID[id].name for id in ("FT97", "FT98", "FT99", "FT100b")}
    assert named == {"FT97": "change_trigger_on_needs_a_cap", "FT98": "change_settings_refuse_what_the_runner_cannot_use",
                     "FT99": "change_settings_need_who", "FT100b": "project_name_is_one_text_everywhere"}  # split at 1.3; FT100a is 1.3's
    assert all(catalogue.BY_ID[id].listed == "the full backend's own calls"
               and (catalogue.BY_ID[id].holds.startswith("(1.1 final) ") or id == "FT100b") for id in named)


def test_the_catalogue_holds_1_1_finals_amended_sentences():
    """Contract 1.1 final's three amended tests, FT38's note, and what FT94 and FT74 hold beside FT98
    and FT99: the catalogue's sentences are the contract's own."""
    holds = {e.id: e.holds for e in catalogue.ENTRIES}
    assert "names the project it belongs to in `project`, `{id, name}` of a project C22.1 lists" in holds["FT47b"]
    assert "for the arm's own lease and for a lease that does not exist" in holds["FT80"]
    assert "with a nineteenth 400 `unknown_field`" in holds["FT86"] and "in any order" in holds["FT86"]
    assert "400 `unknown_field` is the error word, not a reason of `bad_request`" in holds["FT38"]
    assert holds["FT74"] == "C22.7's `PUT` then `GET` returns what was set, money as strings, and `PUT` needs `approve`"
    assert holds["FT94"].endswith("a duration that is not a whole number of seconds answers `bad_request` and changes nothing")
    assert "`invalid_<that field>`" in holds["FT98"] and "without `by`" in holds["FT99"] and "`invalid_name`" in holds["FT100a"]


def test_the_names_ft100_sends_are_each_outside_the_pattern_in_one_way():
    """FT100's sentence names six ways a name is not a slug; each name sent is a slug but for that one thing."""
    from poisson_contract_tests.tests import test_group_f_product as F

    assert list(F.NOT_SLUGS) == ["a capital", "a space", "a leading dash", "a trailing dash", "two dashes together",
                                 "an underscore", "a typed name"]
    mended = {"a capital": lambda n: n.lower(), "a space": lambda n: n.replace(" ", "-"), "a leading dash": lambda n: n[1:],
              "a trailing dash": lambda n: n[:-1], "two dashes together": lambda n: n.replace("--", "-"),
              "an underscore": lambda n: n.replace("_", "-"), "a typed name": lambda n: n.lower().replace(" ", "-")}
    for what, name in F.NOT_SLUGS.items():
        assert not PROJECT_NAME.match(name) and mended[what](name) == F.NEW_PROJECT["name"], (what, name)


def test_a_missing_header_is_asked_of_the_calls_that_need_no_token():
    """Since 1.1 final the header rule covers `GET /health` and `GET /contract`. The three paths OT7
    asks with no token and no header are the call table's open `GET`s that need no token."""
    token_free = sorted(c.path for c in calls.OPEN if not c.token and c.method == "GET")
    assert {"/health", "/contract", "/results/format"} <= set(token_free), token_free


# ---- fixes found running the local server (1.1.2) ------------------------------------------------

def _fixture_folder() -> Path:
    import poisson_contract_tests

    return Path(poisson_contract_tests.__file__).parent / "fixture"


def test_every_setup_file_of_the_fixture_names_its_system():
    """poisson-graph's run-layer writer refuses a setup whose `[system]` has no `name` (OT65)."""
    import tomllib

    files = sorted(_fixture_folder().rglob("poisson.toml"))
    assert len(files) >= 4, files
    for file in files:
        system = tomllib.loads(file.read_text())["system"]
        assert system.get("name") == system["id"], f"{file}: [system] is {system}"
    assert tomllib.loads((_fixture_folder() / "second" / "poisson.toml").read_text())["system"]["name"] == "cs-returns"


def test_every_registration_of_the_fixture_holds_its_setup_files_digest():
    import hashlib
    import json

    folder = _fixture_folder()
    manifest = json.loads((folder / "fixture.json").read_text())
    digest = hashlib.sha256((folder / "repo" / "poisson.toml").read_bytes()).hexdigest()
    assert manifest["system"]["setup_sha256"] == digest
    seen = 0
    for registration in sorted(folder.rglob("registration.json")):
        held = json.loads(registration.read_text())["setup_sha256"]
        if held is None:
            continue  # the `unknown_checkout` scene: nothing was accepted
        setup = registration.parents[2] / "poisson.toml"
        setup = setup if setup.is_file() else folder / "repo" / "poisson.toml"
        assert held == hashlib.sha256(setup.read_bytes()).hexdigest(), registration
        seen += 1
    assert seen >= 3


def test_the_fixtures_sweep_document_has_proves_cost_object():
    """Prove 0.5.0's `cost` of `sweep/1`: six keys, and `total_usd` the sum of the two parts (OT20, OT25)."""
    import json
    from decimal import Decimal

    folder = _fixture_folder()
    manifest = json.loads((folder / "fixture.json").read_text())
    cost = json.loads((folder / manifest["prove"]["documents"]["sweep"]).read_text())["cost"]
    assert list(cost) == ["compute_usd", "agent_usd_per_rollout", "agent_usd", "agent_basis", "total_usd", "cap_usd"]
    assert Decimal(str(cost["total_usd"])) == Decimal(str(cost["compute_usd"])) + Decimal(str(cost["agent_usd"]))
    plans = manifest["script"]["plans"]
    assert Decimal(str(cost["total_usd"])) > Decimal(plans["over_cap"]["cap_usd"]), "OT25's plan must be over its cap"
    assert Decimal(str(cost["total_usd"])) <= Decimal(plans["compare"]["cap_usd"])
    assert Decimal(str(cost["cap_usd"])) == Decimal(plans["compare"]["cap_usd"])


#: The downstream command as the local server's loader records it (`tests/contract/standins/change_library.py`),
#: for a `files` question: what `tool_commands()` gave when that stand-in was run with poisson-graph's own ask.
def _local_form(root: Path, paths: list[str]) -> list[str]:
    return ["poisson-graph", "downstream", "ask=AskFiles", f"ask.paths={paths!r}", "ask.repo_paths=[]",
            f"setup={root}/repo/poisson.toml", "map_file=null", "environment=null", 'repos={"cs-policies": "/x/cs-policies"}',
            "home=cs-agents", f"layer={root}/repo/.poisson/upstream", "core_changed_at=2026-11-14T12:00:00Z", "min_runs=5",
            "as_of=2026-11-14T12:00:00Z"]


def test_the_readers_read_the_downstream_command_in_the_local_loaders_form(tmp_path):
    from poisson_contract_tests.tests import support

    file = tmp_path / "repo" / "agent" / "tools.py"
    file.parent.mkdir(parents=True)
    file.write_text("")
    full = _local_form(tmp_path, [str(file)])
    assert support.passed_path(full, file) and not support.passed_as_sent(full, "agent/tools.py")
    assert support.passed(full, "cs-agents") and support.passed(full, "cs-policies") and support.passed(full, "/x/cs-policies")
    assert support.passed_instant(full, ["2026-11-14T12:00:00Z"])
    sent = _local_form(tmp_path, ["agent/tools.py"])
    assert not support.passed_path(sent, file) and support.passed_as_sent(sent, "agent/tools.py")
    other = _local_form(tmp_path, [str(tmp_path / "elsewhere" / "agent" / "tools.py")])
    assert not support.passed_path(other, file)


def test_the_readers_still_read_the_downstream_command_as_a_command_line(tmp_path):
    from poisson_contract_tests.tests import support

    file = tmp_path / "repo" / "agent" / "tools.py"
    file.parent.mkdir(parents=True)
    file.write_text("")
    for command in (["poisson-graph", "downstream", "--file", str(file)], ["poisson-graph", "downstream", f"--file={file}"],
                    ["poisson-graph", "downstream", "--file", f"cs-agents:{file}"]):
        assert support.passed_path(command, file) and not support.passed_as_sent(command, "agent/tools.py"), command
    for command in (["poisson-graph", "downstream", "--file", "agent/tools.py"], ["poisson-graph", "downstream", "--file=agent/tools.py"]):
        assert not support.passed_path(command, file) and support.passed_as_sent(command, "agent/tools.py"), command


def _graph_reads(words: list[str], setup: Path) -> dict:
    """What poisson-graph's own `downstream` command makes of these words: the arguments it calls
    `poisson_graph.downstream.downstream` with. The command is the package's public `run`; for the length of the call
    the function it would call is stood in for, in whichever module defines `run`, by one that keeps its arguments and
    answers nothing. A word the command does not take never reaches the function, and that fails here."""
    graph = pytest.importorskip("poisson_graph.downstream")
    home = sys.modules[graph.run.__module__]
    assert getattr(home, "downstream", None) is graph.downstream, "poisson-graph's command no longer calls its public function by that name"
    seen: list[dict] = []

    def keep(**call):
        seen.append(call)
        raise ValueError("kept for the harness's test")

    home.downstream = keep
    try:
        code = graph.run([*words, "--setup", str(setup)])
    finally:
        home.downstream = graph.downstream
    assert len(seen) == 1, f"poisson-graph downstream took none of it (exit {code}): {words}"
    return seen[0]


def _asked(call: dict) -> tuple:
    ask = call["ask"]
    return (type(ask).__name__, {name: getattr(ask, name) for name in ("name", "change_kind", "paths", "repo_paths", "since",
                                                                         "base", "head", "repo") if hasattr(ask, name)})


def _the_ask(request: dict, folder: Path | None) -> tuple:
    """The ask poisson-graph should read for one of the fixture's questions, a relative file under `folder`."""
    if request["ask"] == "node":
        return ("AskNode", {"name": request["node"], "change_kind": request.get("change_kind")})
    if request["ask"] == "files":
        plain = [f for f in request["files"] if not isinstance(f, dict)]
        return ("AskFiles", {"paths": tuple(os.path.abspath(f) if folder is None else str(folder / f) for f in plain),
                             "repo_paths": tuple((f["repo"], f["path"]) for f in request["files"] if isinstance(f, dict))})
    if request["ask"] == "working_tree":
        return ("AskWorkingTree", {"since": request.get("since")})
    return ("AskPullRequest", {"base": request.get("base"), "head": request.get("head"), "repo": request.get("repo")})


def test_the_reference_backends_downstream_command_is_one_poisson_graph_reads(tmp_path):
    """For each of the fixture's questions, the command the reference backend records is a `poisson-graph downstream`
    command line as the released tool reads it: the tool takes every word, reads the question's own ask from them,
    and reads which declared repo the checkout is, the declared repos' folders and the accept time."""
    import proof_backend
    from poisson_contract_tests.fixture import parse_utc

    fx = fixture_module.Fixture(fixture_module.build("base", tmp_path / "fixture"))
    work = tmp_path / "work"
    work.mkdir()
    backend = proof_backend.local.start(fx.folder, work, {fx.environ_names["key"]: fx.markers["key"]})
    try:
        api = Api(backend.address, backend.token, TEST_INSTALL)
        folder = backend.setup_file().parent
        cases = fx.manifest["upstream"]["cases"]
        assert {c["request"]["ask"] for c in cases} == {"node", "files", "working_tree", "pull_request"}
        for case in cases:
            reply = api.post(f"/systems/{fx.system}/downstream", case["request"]).must_be(200).json
            command = [str(a) for a in backend.tool_commands()[-1]]
            assert command[:2] == ["poisson-graph", "downstream"], command
            call = _graph_reads(command[2:], backend.setup_file())
            assert _asked(call) == _the_ask(case["request"], folder), command
            assert call["home"] == fx.registration["here"], command
            assert call["as_of"] == parse_utc(fx.accepted_at), command
            assert sorted(call["repos"]) == sorted(fx.registration["repos"]), command
            assert call["core_changed_at"] is not None, command
            assert reply["ran"] == " ".join(command)
    finally:
        backend.close()


def test_the_fakes_ran_line_is_one_poisson_graph_reads(tmp_path):
    """The fake's `ran` for each of the fixture's questions is a command line the released tool reads as that
    question's ask."""
    import shlex

    from poisson_contract_tests.fake import FakeBackend, downstream_words

    fx = fixture_module.Fixture(fixture_module.build("base", tmp_path / "fixture"))
    fake = FakeBackend(fx)
    for case in fx.manifest["upstream"]["cases"]:
        ran = fake._O19(None, None, dict(case["request"]))["ran"]
        words = shlex.split(ran)
        assert words[:2] == ["poisson-graph", "downstream"] and words[2:] == downstream_words(case["request"]), ran
        assert _asked(_graph_reads(words[2:], tmp_path / "poisson.toml")) == _the_ask(case["request"], None), ran


# ---- contract 1.2 (1.2.0) ------------------------------------------------------------------------

def test_the_catalogue_holds_1_2s_fifty_and_fourteen():
    """The 50 tests 1.2 adds are listed together in the contract, and the 14 it amends keep their
    sentence and add 1.2's."""
    added = [f"OT{n}" for n in range(93, 125)] + ["LT16"] + [f"FT{n}b" if n in SPLIT else f"FT{n}" for n in range(101, 117)] + ["KT16"]
    assert len(added) == 50 and all(catalogue.BY_ID[i].listed == "1.2's additions" for i in added)
    amended = ["OT3", "OT20", "OT22", "OT46", "OT69", "OT70", "OT92", "LT11", "LT15", "FT47b", "FT98", "FT99", "KT1", "KT2"]
    assert [e.id for e in catalogue.ENTRIES if "(amended at 1.2: " in e.holds] == amended


def test_the_1_2_additions_lie_beside_the_fixture_and_build(tmp_path):
    """The 1.2 scenes and files are laid over every built folder from `fixture_1_2/`, never written into
    `fixture/`, which `tools/build_fixture.py` writes whole; each scene builds."""
    added = [name for name, spec in fixture_module.scenes().items() if spec.get("added")]
    assert {"wording_plain", "span_ids_long", "one_scenario", "setup_unaccepted", "setup_invalid", "foreign_run",
            "schema_other", "wording_api", "tool_hosts", "plain_http_host"} <= set(added)
    for scene in added:
        fx = fixture_module.Fixture(fixture_module.build(scene, tmp_path / scene))
        assert fx.added and (fx.folder / "bare-agent").is_dir() and fx.scene == scene
    assert not list((fixture_module.SOURCE / "scenes").glob("wording_plain*"))


def test_the_schema_other_scene_lays_an_id_of_no_family_over_schema_2(tmp_path):
    """The `schema_other` scene's `schema_2` comparison carries `acme.diff/2`, an id of no family a backend
    reads, and the base's carries Prove's `diff/2`: OT37's two reasons, `schema` and `tool_too_new`."""
    base = fixture_module.Fixture(fixture_module.build("base", tmp_path / "base"))
    other = fixture_module.Fixture(fixture_module.build("schema_other", tmp_path / "other"))
    rel = other.comparison("schema_2")["diff"]
    assert other.added["scenes"]["schema_other"] == "acme.diff/2" == other.doc(rel)["schema"]
    assert base.doc(rel)["schema"] == "poisson-prove.diff/2"
    assert {k: v for k, v in other.doc(rel).items() if k != "schema"} == {k: v for k, v in base.doc(rel).items() if k != "schema"}


# ---- contract 1.3 (1.3.0) ------------------------------------------------------------------------

def test_the_catalogue_holds_what_1_3_adds_and_restates():
    """The tests 1.3 adds are listed together, and each one it restates keeps its sentence and says how."""
    added = [f"OT{n}" for n in (129, 130, 131, 132, 133, 134, 135)] + ["LT17"] + [f"FT{n}a" for n in SPLIT] + [f"FT{n}" for n in range(117, 137)]
    added += [f"KT{n}" for n in (17, 18, 19, 20, 21, 23, 24, 25, 27, 28, 29, 30)]
    assert sorted(e.id for e in catalogue.ENTRIES if e.listed == "1.3's additions") == sorted(added)
    assert all(catalogue.BY_ID[i].holds.startswith("(1.3) ") or i.endswith("a") for i in added)
    restated = [e.id for e in catalogue.ENTRIES if "restated at 1.3: " in e.holds]
    assert {"OT1", "OT2", "OT3", "OT7", "OT72", "OT74", "LT1", "FT1", "FT3", "FT13"} <= set(restated), restated


def test_a_backend_with_no_checkout_runs_the_open_tests_of_what_it_serves():
    """On `limits.checkout` false, a group O test of a call it does not serve is skipped and says so, one that loads
    its own backend among them; OT131, which is of such a backend alone, is skipped where there is a checkout."""
    from poisson_contract_tests import plugin

    done = run_pytest("-rs", "-q", "-p", "no:randomly", "--contract-loader=proof_cloud:records", "--contract-groups=O", "-k",
                      "OT11_ or OT24_ or OT72_ or OT86_ or OT129_ or OT131_ or OT135_")
    assert re.search(r"\b4 passed, 3 skipped\b", done.stdout), done.stdout + done.stderr
    assert "skipped: no checkout" in done.stdout
    word, text = outcome("--contract-loader=stub_backend:local", "-k", "test_OT131_")
    assert word == "skipped" and "skipped: checkout is true" in text
    assert plugin.ONLY_WITH_NO_CHECKOUT < plugin.WITH_NO_CHECKOUT


def test_a_test_frozen_for_a_later_minor_runs_where_the_loader_names_it():
    word, text = outcome("--contract-loader=proof_full:full", "-k", "test_FT48_")
    assert word == "skipped" and "frozen for the minor in which" in text
    word, text = outcome("--contract-loader=proof_full:later", "-k", "test_FT48_")
    assert word == "passed", text


def test_the_1_3_additions_lie_beside_the_fixture(tmp_path):
    """The kept records a backend with no checkout is asked to store, and the pull request that made one of the
    comparisons, are laid over a built folder from `fixture_1_3/`; each record is one the format names."""
    fx = fixture_module.Fixture(fixture_module.build("base", tmp_path / "base"))
    files = fx.added["records"]["files"]
    assert len(files) >= 4 and {fx.comparison("worse")["name"], fx.comparison("model_swap")["name"]} <= set(files)
    assert len({json.loads(fx.bytes(file))["id"] for file in files.values()}) == len(files)
    assert "started_by_pull_request" not in fx.flags
    pulled = fixture_module.Fixture(fixture_module.build("pull_request", tmp_path / "pull_request")).flags["started_by_pull_request"]
    assert set(pulled["pr"]) == {"number", "title", "branch", "commit", "base_branch", "base_commit", "merge_base", "url"}
