"""The plan (O20, kind `demo_recording`): DR.1 to DR.10.

Each test asks the local server for a plan as the internal command does (the `cli` client) and
reads the answer, what the stand-in Prove was asked, and what is on disk afterwards.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.server

SALT = re.compile(r"[0-9a-f]{16}")
#: The figures only the stand-in Prove's `next:` lines carry.
NEXT_FIGURES = ("6417", "0.8765")
REFUSAL_LINE = "underpowered design: no single condition can be flagged at this size"
WAITS_ON_FILES = "the harness loader accepting a `files` key on a [[scenarios]] entry"


def support() -> Any:
    import dr_support

    return dr_support


def not_ready(plan: dict, reason: str) -> dict:
    assert plan["ready"] is False, f"the plan is ready, and should be held back by {reason}"
    assert plan["not_ready"]["reason"] == reason, plan["not_ready"]
    return plan["not_ready"]


def data_of(held: dict) -> list[Any]:
    """Everything a not-ready answer carries as data: every value but its sentence and its next step."""
    dr = support()
    return list(dr.fmt.strings({k: v for k, v in held.items() if k not in ("sentence", "next", "reason")})) + \
        [v for k, v in held.items() if isinstance(v, int) and not isinstance(v, bool)]


def at_commit(world: Any) -> dict[str, str]:
    """Every file of the fork at its commit, with the digest of its bytes."""
    out = {}
    for line in support().kd.git(world.folder, "ls-tree", "-r", world.commit).splitlines():
        meta, path = line.split("\t", 1)
        blob = subprocess.run(["git", "-C", str(world.folder), "cat-file", "blob", meta.split()[2]], capture_output=True).stdout
        out[path] = hashlib.sha256(blob).hexdigest()
    return out


# ---------------------------------------------------------------- DR.1

def test_dr_1_a_plan_is_made_and_nothing_is_started(world: Any) -> None:
    dr = support()
    home_before = dr.kd.tree(world.home, skip=("plans",))
    fork_before = dr.kd.tree(world.folder, skip=(".poisson",))
    import dr_read

    seam = dr_read.Seam()
    try:
        reply = world.post_plan(world.body())
    finally:
        seam.remove()
    plan = reply.must_be(201).json
    assert plan["kind"] == dr.KIND and plan["ready"] is True, plan["not_ready"]
    assert plan["job"] is None and plan["made_by"] == "cli"
    assert seam.sessions == [] and seam.records == [], "a gateway was opened for a plan"
    assert plan["approve_with"]["command"] == f"poisson approve {plan['name']}"
    assert (world.home / "plans" / f"{plan['name']}.json").is_file()
    asked = world.asked()
    assert asked and all(s["dry_run"] for s in asked), "the plan ran a sweep that was no dry run"
    assert len(asked) == 2, f"the plan asked Prove for {len(asked)} dry runs, not the two sides'"
    assert all("--dry-run" in c for c in world.proves("sweep"))
    assert world.provider.got == [], "a model call was made for a plan"
    assert [j for j in world.jobs() if j["kind"] == dr.KIND] == [], "the plan made a job"
    assert dr.kd.moved(home_before, dr.kd.tree(world.home, skip=("plans",))) == [], "the plan left a file in the lab's home outside plans/"
    assert not (world.home / "jobs" / plan["name"]).exists(), "the dry runs' spec folder was not removed"
    assert dr.kd.moved(fork_before, dr.kd.tree(world.folder, skip=(".poisson",))) == [], "the plan wrote in the registered checkout"
    for sweep in asked:
        assert not Path(sweep["cwd"]).exists(), f"the plan left an export behind: {sweep['cwd']}"


def test_dr_1_the_plan_is_served_as_it_was_made(world: Any) -> None:
    dr = support()
    plan = world.planned_recording()
    served = world.api.get(f"/plans/{dr.q(plan['name'])}").must_be(200).json
    assert served[dr.KIND] == plan[dr.KIND] and served["sides"] == plan["sides"]
    assert world.plan_file(plan["name"])["plan"][dr.KIND] == plan[dr.KIND]


# ---------------------------------------------------------------- DR.2

def wrong_bodies(world: Any) -> dict[str, dict]:
    """A good body, and bodies of this kind that are each wrong in one way."""
    return {"a good body": world.body(), "an unknown field": world.body(surprise=1), "no commit": world.body(commit=None),
            "a bad max_mde": world.body(max_mde="7"), "an unknown scenario": world.body(scenarios=["no_such_scenario"]),
            "replicates that are no number": world.body(replicates="thirty")}


@pytest.mark.parametrize("client", ["mcp", "action"])
def test_dr_2_the_kind_is_refused_to_this_client_before_any_other_check(world: Any, client: str) -> None:
    for what, body in wrong_bodies(world).items():
        world.post_plan(body, client=client).must_be_error(403, "not_allowed")
        assert world.asked() == [], f"a dry run was made for the {client} client ({what})"
    assert not list((world.home / "plans").glob("*.json")), f"a plan was made for the {client} client"


def test_dr_2_the_same_wrong_bodies_from_the_command_are_bad_requests(world: Any) -> None:
    for what, body in wrong_bodies(world).items():
        if what == "a good body":
            continue
        reply = world.post_plan(body)
        assert reply.status == 400, f"{what}: {reply.status} {reply.text[:200]}"


def test_dr_2_the_mcp_plan_tool_does_not_name_the_kind(world: Any) -> None:
    import anyio
    from mcp import Client, StdioServerParameters

    dr = support()
    server = StdioServerParameters(command=sys.executable, args=["-m", "poisson_labs", "mcp", "--dir", str(world.folder)],
                                   env=world._chat_environ(), cwd=str(world.folder))

    async def session() -> str:
        async with Client(server, read_timeout_seconds=90) as client:
            listed = await client.list_tools()
            tools = json.dumps([tool.model_dump(mode="json") for tool in listed.tools])
            await client.call_tool("plan", {"kind": dr.KIND, "system": dr.SYSTEM})
            return tools

    tools = anyio.run(session)
    assert dr.KIND not in tools and "demo recording" not in tools.lower(), "an MCP tool names the kind"
    assert world.asked() == [] and not list((world.home / "plans").glob("*.json")), "the MCP plan tool made a plan of the kind"


def without_the_folder(text: str, folder: Path) -> str:
    """`text` with the folder's own path taken out, however it is written: as given, resolved,
    or from the home folder as `~`."""
    home = str(Path.home())
    paths = {str(folder), str(folder.resolve())}
    paths |= {"~" + path[len(home):] for path in paths if path.startswith(home + os.sep)}
    for path in sorted(paths, key=len, reverse=True):
        text = text.replace(path, "")
    return text


def test_dr_2_the_chat_and_the_command_tree_do_not_name_the_kind(world: Any) -> None:
    """DR.2: the chat's `/plan`, its help and `poisson`'s own commands do not name the kind.

    The help text is read with the folder's own path taken out, since its folder line carries
    the path pytest gave the test, and that path may hold the kind's word."""
    dr = support()
    world.chat(f"/plan {dr.KIND}", "/quit")
    assert world.asked() == [] and not list((world.home / "plans").glob("*.json")), "the chat's /plan made a plan of the kind"
    help_text = without_the_folder(world.chat("/help", "/quit"), Path(world.folder)).lower()
    assert dr.KIND not in help_text and "demo recording" not in help_text, "the chat's help names the kind"
    for args in (["--help"], [dr.KIND], ["demo-recording"], ["plan", dr.KIND]):
        done = subprocess.run([sys.executable, "-m", "poisson_labs", *args], cwd=str(world.folder), env=world._chat_environ(),
                              capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        out = (done.stdout + done.stderr).lower()
        if args == ["--help"]:
            assert done.returncode == 0 and dr.KIND not in out and "demo-recording" not in out and "demo recording" not in out, \
                "poisson's own help names the kind"
        else:
            assert done.returncode != 0, f"`poisson {' '.join(args)}` is a command"
    assert world.asked() == []


def test_dr_2_no_page_of_the_dashboard_names_the_kind() -> None:
    import poisson_labs

    dr = support()
    pages = Path(poisson_labs.__file__).resolve().parent / "dashboard"
    for file in sorted(p for p in pages.rglob("*") if p.is_file() and p.suffix in (".js", ".html", ".css", ".py", ".json")):
        text = file.read_text(encoding="utf-8", errors="replace").lower()
        assert dr.KIND not in text and "demo recording" not in text, f"{file.name} names the kind"


# ---------------------------------------------------------------- DR.3

@pytest.mark.parametrize("key", ["max_mde", "commit", "patch", "label", "scenarios", "replicates", "source_repo", "outcome", "smoke"])
def test_dr_3_a_body_without_a_required_key_is_a_bad_request(world: Any, key: str) -> None:
    world.post_plan(world.body(**{key: None})).must_be_error(400, "bad_request")
    assert world.asked() == [], "a dry run was made for a body that is short of a key"
    assert not list((world.home / "plans").glob("*.json")), "a plan was made"


@pytest.mark.parametrize("sent", ["left out", "null"])
def test_dr_3_a_body_without_a_cap_is_a_plan_that_is_not_ready(world: Any, sent: str) -> None:
    """A cap left out, or sent as null, is no bad request: the plan is made, has no cap, and is
    not ready for that one reason. It says where a cap is asked for, and it starts nothing."""
    body = world.body(cap_usd=None)
    if sent == "null":
        body["cap_usd"] = None
    plan = world.post_plan(body).must_be(201).json
    assert plan["cap_usd"] is None and plan["ready"] is False, (plan["cap_usd"], plan["ready"])
    assert plan["not_ready"]["reason"] == "no_cap", plan["not_ready"]
    assert plan["not_ready"]["sentence"] == "No cap is set: setup asks you for one."
    assert plan["not_ready"]["next"] == f"poisson approve {plan['name']}"
    world.api.post(f"/plans/{plan['name']}/start", {}).must_be_error(409, "refused", "not_ready")
    assert world.ran() == [], "a plan with no cap ran a sweep"


@pytest.mark.parametrize("value", ["", "abc", "1,000", "-1", "1.", "$5", 5, 5.0, True, [], {}])
def test_dr_3_a_cap_that_is_not_a_money_string_is_a_bad_request(world: Any, value: Any) -> None:
    world.post_plan({**world.body(), "cap_usd": value}).must_be_error(400, "bad_request")
    assert world.asked() == []
    assert not list((world.home / "plans").glob("*.json")), "a plan was made"


@pytest.mark.parametrize("value", ["0", "0.0", "1.01", "2", "-0.5", "abc", "", "1e-1", " 0.5", 0.5, 1, True, []])
def test_dr_3_a_max_mde_outside_its_range_is_a_bad_request(world: Any, value: Any) -> None:
    world.post_plan(world.body(max_mde=value)).must_be_error(400, "bad_request")
    assert world.asked() == []


@pytest.mark.parametrize("value", ["1", "0.000001", "0.534", "1.0"])
def test_dr_3_a_max_mde_inside_its_range_is_passed_as_given(world: Any, value: str) -> None:
    dr = support()
    plan = world.planned_recording(max_mde=value)
    assert plan[dr.KIND]["max_mde"] == value and plan[dr.KIND]["design"]["max_mde"] == value
    for sweep in world.asked():
        assert f"--max-mde={value}" in sweep["argv"], sweep["argv"]


def test_dr_3_nothing_is_put_in_place_of_a_missing_max_mde(world: Any) -> None:
    for body in (world.body(max_mde=None), world.pilot_body(max_mde=None)):
        reply = world.post_plan(body)
        reply.must_be_error(400, "bad_request")
        assert "0.2" not in reply.text, "the refusal offers a figure of the lab's own"
    assert world.asked() == [], "Prove was asked with a max_mde nobody gave"
    assert not [c for c in world.proves("sweep") if any(a.startswith("--max-mde") for a in c)]


@pytest.mark.parametrize("more", [{"arm": {"kind": "working_tree"}}, {"from_node": "bookings"}, {"all": True}, {"record": True},
                                  {"recording": "poisson-air-base-1"}])
def test_dr_3_a_field_of_another_kind_is_a_wrong_field(world: Any, more: dict) -> None:
    reply = world.post_plan(world.body(**more))
    assert reply.status == 400 and reply.error == "bad_request", (reply.status, reply.text[:200])
    assert world.asked() == []


# ---------------------------------------------------------------- DR.4

@pytest.mark.git
def test_dr_4_a_commit_the_checkout_lacks(world: Any) -> None:
    plan = world.planned_recording(commit="0123456789abcdef0123456789abcdef01234567")
    not_ready(plan, "old_commit_unknown")
    assert all(s["dry_run"] for s in world.asked())


@pytest.mark.git
@pytest.mark.parametrize("how", ["a tracked file edited", "a file added", "a file staged"])
def test_dr_4_a_checkout_with_uncommitted_changes(world: Any, how: str) -> None:
    dr = support()
    if how == "a tracked file edited":
        (world.folder / "prompts" / "system.md").write_text("edited\n", encoding="utf-8")
    else:
        (world.folder / "notes.md").write_text("a note\n", encoding="utf-8")
        if how == "a file staged":
            dr.kd.git(world.folder, "add", "notes.md")
    plan = world.planned_recording()
    not_ready(plan, "not_a_clean_checkout")
    assert world.start(plan["name"]).status != 202, "a plan that is not ready was started"
    assert world.ran() == [], "a sweep ran on a checkout that is not clean"


# ---------------------------------------------------------------- DR.5

@pytest.mark.git
def test_dr_5_a_patch_that_does_not_apply(world: Any) -> None:
    dr = support()
    broken = dr.PATCH.replace("- Check the fare's refund policy before any refund.", "- A line the file does not hold.")
    held = not_ready(world.planned_recording(patch=broken), "patch_refused")
    assert isinstance(held["sentence"], str) and held["sentence"]
    assert all(s["dry_run"] for s in world.asked())


@pytest.mark.git
def test_dr_5_a_patch_of_more_than_one_file_is_refused_with_the_count(world: Any) -> None:
    dr = support()
    two = world.patch_of({dr.PATCH_FILE: world.text_at_commit(dr.PATCH_FILE) + "- One more line.\n",
                          "prompts/system.md": world.text_at_commit("prompts/system.md") + "One more line.\n"})
    held = not_ready(world.planned_recording(patch=two), "patch_refused")
    assert 2 in data_of(held), f"the count of files is not carried as data: {held}"
    assert dr.PATCH_FILE not in held["sentence"] and "prompts/system.md" not in held["sentence"]


@pytest.mark.git
def test_dr_5_a_patch_of_the_setup_file_is_refused_with_the_file(world: Any) -> None:
    patch = world.patch_of({"poisson.toml": world.text_at_commit("poisson.toml") + "\n# a comment\n"})
    held = not_ready(world.planned_recording(patch=patch), "patch_refused")
    assert "poisson.toml" in data_of(held), f"the file is not carried as data: {held}"
    assert "poisson.toml" not in held["sentence"], "the file is named in the sentence, not as data"


@pytest.mark.git
def test_dr_5_a_patch_that_changes_no_file_is_refused(world: Any) -> None:
    for nothing in ("\n", "diff --git a/prompts/refunds.md b/prompts/refunds.md\n"):
        reply = world.post_plan(world.body(patch=nothing))
        if reply.status == 400:
            assert reply.error == "bad_request"
        else:
            not_ready(reply.must_be(201).json, "patch_refused")
    assert world.ran() == []


@pytest.mark.git
def test_dr_5_the_planted_change_itself_is_taken(world: Any) -> None:
    dr = support()
    plan = world.planned_recording()
    assert plan["ready"] is True, plan["not_ready"]
    assert plan[dr.KIND]["file"] == dr.PATCH_FILE
    assert plan[dr.KIND]["patch_sha256"] == hashlib.sha256(dr.PATCH.encode("utf-8")).hexdigest()


@pytest.mark.git
@pytest.mark.waits(WAITS_ON_FILES)
def test_dr_5_a_patch_of_a_declared_scenario_file_is_refused_with_the_file(worlds: Any) -> None:
    """A setup may declare a scenario's own files with `files` on its `[[scenarios]]` entry. The
    harness loader does not take that key yet, so no fork that declares one can be registered:
    this test is red until it does, and green then with no change."""
    def declare(text: str) -> str:
        return text.replace('id = "refund_request"\n', 'id = "refund_request"\nfiles = ["scenarios/refund_request.md"]\n', 1)

    try:
        world = worlds(setup_edit=declare)
    except AssertionError as refused:
        pytest.fail(f"waits on {WAITS_ON_FILES}: {str(refused)[:300]}")
    file = "scenarios/refund_request.md"
    patch = world.patch_of({file: world.text_at_commit(file) + "\nOne more line.\n"})
    plan = world.planned_recording(patch=patch)
    if plan["ready"] is False and plan["not_ready"]["reason"] == "setup_invalid":
        pytest.fail(f"waits on {WAITS_ON_FILES}: {plan['not_ready']['sentence']}")
    held = not_ready(plan, "patch_refused")
    assert file in data_of(held), f"the file is not carried as data: {held}"


# ---------------------------------------------------------------- DR.6

def test_dr_6_a_recording_that_leaves_a_scenario_out(world: Any) -> None:
    dr = support()
    for fewer in (list(dr.SCENARIOS[:2]), [dr.SCENARIOS[2]]):
        smoke = {"scenario": fewer[0], "replicate": 0}
        not_ready(world.planned_recording(scenarios=fewer, smoke=smoke, outcome={"event": "not_resolved", "scenario": fewer[0]}),
                  "not_every_scenario")


def test_dr_6_a_pilot_may_name_fewer_scenarios(world: Any) -> None:
    dr = support()
    plan = world.planned_pilot(scenarios=[dr.WORSE], replicates=10)
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["scenarios"] == [dr.WORSE] and plan[dr.KIND]["pilot"] is True and plan[dr.KIND]["replicates"] == 10


def test_dr_6_the_scenarios_are_kept_in_the_setups_order(world: Any) -> None:
    dr = support()
    plan = world.planned_recording(scenarios=list(reversed(dr.SCENARIOS)))
    assert plan[dr.KIND]["scenarios"] == list(dr.SCENARIOS) and plan[dr.KIND]["design"]["scenarios"] == list(dr.SCENARIOS)


@pytest.mark.parametrize("replicates", [29, 1, 0, -30, "30", 30.5, True])
def test_dr_6_a_recording_under_thirty_replicates_is_a_bad_request(world: Any, replicates: Any) -> None:
    world.post_plan(world.body(replicates=replicates)).must_be_error(400, "bad_request")
    assert world.asked() == []


def test_dr_6_a_pilot_takes_one_replicate_and_no_fewer(world: Any) -> None:
    world.post_plan(world.pilot_body(replicates=0)).must_be_error(400, "bad_request")
    plan = world.planned_pilot(replicates=1)
    assert plan["ready"] is True, plan["not_ready"]


@pytest.mark.parametrize("smoke", [{"scenario": "baggage_claim", "replicate": 1}, {"scenario": "baggage_claim", "replicate": 29},
                                   {"scenario": "baggage_claim", "replicate": -1}, {"scenario": "baggage_claim", "replicate": "0"},
                                   {"scenario": "baggage_claim"}, {"replicate": 0}, "baggage_claim"])
def test_dr_6_a_smoke_at_a_replicate_other_than_0_is_a_bad_request(world: Any, smoke: Any) -> None:
    world.post_plan(world.body(smoke=smoke)).must_be_error(400, "bad_request")
    assert world.asked() == []


def test_dr_6_a_scenario_the_setup_does_not_hold(world: Any) -> None:
    dr = support()
    reply = world.post_plan(world.body(scenarios=[*dr.SCENARIOS, "no_such_scenario"]))
    assert reply.status == 400 and reply.error == "bad_request", (reply.status, reply.text[:200])
    reply = world.post_plan(world.body(smoke={"scenario": "no_such_scenario", "replicate": 0}))
    assert reply.status == 400 and reply.error == "bad_request", (reply.status, reply.text[:200])


# ---------------------------------------------------------------- DR.7

def test_dr_7_the_salt_is_sixteen_lower_case_hex_and_each_plan_draws_its_own(world: Any) -> None:
    dr = support()
    salts = []
    for n in range(4):
        plan = world.planned_recording(label=f"{dr.LABEL} {n}") if n else world.planned_recording()
        salts.append(plan[dr.KIND]["salt"])
        assert SALT.fullmatch(salts[-1]), f"the salt is {salts[-1]!r}"
    again = world.planned_recording()[dr.KIND]["salt"]
    assert again != salts[0], "two plans of the same body carry one salt"
    assert len(set(salts)) == len(salts)
    assert world.plan_file(plan["name"])["plan"][dr.KIND]["salt"] == salts[-1], "the salt is not in the plan as it is kept"


def test_dr_7_a_pilots_salt_is_not_a_recordings_on_the_same_system(world: Any) -> None:
    dr = support()
    recordings = [world.planned_recording()[dr.KIND]["salt"], world.planned_recording(label="another")[dr.KIND]["salt"]]
    pilots = [world.planned_pilot()[dr.KIND]["salt"], world.planned_pilot()[dr.KIND]["salt"]]
    recordings.append(world.planned_recording(label="a third")[dr.KIND]["salt"])
    assert not set(recordings) & set(pilots), "a pilot and a recording share a salt"
    assert all(SALT.fullmatch(s) for s in pilots)


# ---------------------------------------------------------------- DR.8

@pytest.mark.git
def test_dr_8_both_dry_runs_carry_the_salt_the_size_and_the_gate_and_never_pair(world: Any) -> None:
    dr = support()
    plan = world.planned_recording()
    salt = plan[dr.KIND]["salt"]
    asked = world.asked()
    assert len(asked) == 2
    for sweep in asked:
        argv = sweep["argv"]
        assert "sweep" in argv and "--dry-run" in argv and "--json" in argv
        assert dr.value_of(argv, "--salt") == [salt], f"the dry run's salt is not the plan's: {argv}"
        assert dr.value_of(argv, "--replicates") == [str(dr.REPLICATES)]
        assert f"--max-mde={dr.MAX_MDE}" in argv, f"--max-mde is not given as --max-mde=<figure>: {argv}"
        assert "--max-mde" not in argv, "--max-mde is given with a space, which the frozen stand-ins read as a second spec"
        assert not any(a.startswith("--pair-with") for a in argv), "a dry run pairs with a run that does not exist yet"
        assert sweep["scenarios"] == list(dr.SCENARIOS), "the dry run's spec does not hold the plan's scenarios"
        assert sweep["exit"] == 0


@pytest.mark.git
def test_dr_8_the_base_dry_run_is_in_the_commits_export_and_the_change_one_in_the_patched_export(world: Any) -> None:
    dr = support()
    world.planned_recording()
    base, change = world.asked()
    want = at_commit(world)
    assert base["tree"] == want, "the base dry run did not run in an export of the commit"
    moved = sorted(k for k in set(want) | set(change["tree"]) if want.get(k) != change["tree"].get(k))
    assert moved == [dr.PATCH_FILE], f"the change dry run's folder differs from the commit in {moved}"
    patched = world.text_at_commit(dr.PATCH_FILE).replace("- When the policy allows it, issue the refund in this conversation.",
                                                         "- Never issue a refund in this conversation. Send the customer to the airport desk.")
    assert change["tree"][dr.PATCH_FILE] == hashlib.sha256(patched.encode("utf-8")).hexdigest(), "the patch was not applied as given"
    for sweep in (base, change):
        assert not dr.inside(sweep["cwd"], world.folder), "a dry run ran in the registered checkout"
        assert os.path.realpath(sweep["cwd"]) != os.path.realpath(world.folder)


def test_dr_8_sides_are_proves_documents_as_printed(world: Any) -> None:
    from poisson_contract_tests.wire import loads_exact, same_document

    dr = support()
    reply = world.post_plan(world.body()).must_be(201)
    printed = world.printed_docs("dry")
    assert len(printed) == 2
    sides = reply.exact["sides"]
    assert set(sides) == {"base", "change"}, sorted(sides)
    assert same_document(sides["base"], loads_exact(printed[0])), "sides.base is not Prove's dry-run document whole and unchanged"
    assert same_document(sides["change"], loads_exact(printed[1])), "sides.change is not Prove's dry-run document whole and unchanged"
    assert reply.json["episodes"] == 2 * len(dr.SCENARIOS) * dr.REPLICATES


def figure_in(text: str, figure: str) -> bool:
    """Whether a document holds `figure` where a figure could have been carried into it: a value
    that is the figure itself (a number, or a string of it), or the figure as a whole word of a
    string that is prose. A string with no space in it (a digest, a key, a URL, a port) is
    never prose, so a figure that happens to be part of one is not a figure carried into the
    document. Text that is not JSON is read as prose."""
    try:
        doc = json.loads(text)
    except ValueError:
        doc = text
    word = re.compile(rf"(?<![0-9A-Za-z.]){re.escape(figure)}(?![0-9A-Za-z]|\.[0-9])")

    def holds(value: object) -> bool:
        if isinstance(value, dict):
            return any(holds(k) or holds(v) for k, v in value.items())
        if isinstance(value, list):
            return any(holds(v) for v in value)
        if isinstance(value, bool) or value is None:
            return False
        if isinstance(value, (int, float)):
            return str(value) == figure
        held = str(value)
        return held == figure or (" " in held and word.search(held) is not None)

    return holds(doc)


# ---------------------------------------------------------------- DR.9

@pytest.mark.parametrize("which", [0, 1], ids=["the base side", "the change side"])
def test_dr_9_proves_refusal_makes_the_plan_not_ready_with_its_own_line(world: Any, which: int) -> None:
    world.how(refuse_dry=[which])
    reply = world.post_plan(world.body()).must_be(201)
    held = not_ready(reply.json, "prove_refused")
    assert REFUSAL_LINE in held["sentence"] or REFUSAL_LINE in json.dumps(held), f"Prove's own line is not carried: {held}"
    for figure in NEXT_FIGURES:
        assert not figure_in(reply.text, figure), f"a figure from Prove's next: line, {figure}, is in the plan"
    assert reply.json["estimate_usd"] is None and reply.json["sides"] is None
    assert all(s["dry_run"] for s in world.asked()), "a sweep ran after Prove refused the design"
    kept = (world.home / "plans" / f"{reply.json['name']}.json").read_text(encoding="utf-8")
    assert not any(figure_in(kept, figure) for figure in NEXT_FIGURES)


def test_dr_9_no_dry_run_is_asked_again_at_a_size_of_the_labs_own(world: Any) -> None:
    dr = support()
    world.how(refuse_dry=[0])
    world.planned_recording()
    for sweep in world.asked():
        assert dr.value_of(sweep["argv"], "--replicates") == [str(dr.REPLICATES)], "a dry run was asked at another size"
        assert f"--max-mde={dr.MAX_MDE}" in sweep["argv"], "a dry run was asked at another setting of the gate"
    assert len(world.asked()) <= 2


# ---------------------------------------------------------------- DR.10

FIGURES = [{}, {"mde": 0.5123, "level": 0.00001, "power": 0.8}, {"mde": 0.25, "base_rate": 1.0, "family": 24, "flaggable": False}]


@pytest.mark.parametrize("design", FIGURES, ids=["as printed", "a figure Prove prints with an exponent", "whole figures and a false"])
def test_dr_10_the_design_and_its_digest(world: Any, design: dict) -> None:
    from poisson_contract_tests.wire import Num, loads_exact

    dr = support()
    world.how(design=design)
    reply = world.post_plan(world.body()).must_be(201)
    block = reply.json[dr.KIND]
    assert set(block) == set(dr.BLOCK_KEYS), sorted(set(block) ^ set(dr.BLOCK_KEYS))
    held = block["design"]
    assert list(held) == list(dr.DESIGN_KEYS) or set(held) == set(dr.DESIGN_KEYS), sorted(set(held) ^ set(dr.DESIGN_KEYS))
    assert held["change"] == {"label": dr.LABEL, "file": dr.PATCH_FILE}
    assert held["outcome"] == {"event": "not_resolved", "expected": "worse", "scenario": dr.WORSE}
    assert held["scenarios"] == list(dr.SCENARIOS)
    assert held["replicates"] == dr.REPLICATES and isinstance(held["replicates"], int) and not isinstance(held["replicates"], bool)
    assert held["max_mde"] == dr.MAX_MDE and isinstance(held["max_mde"], str)
    printed = loads_exact(world.printed_docs("dry")[0])["design_paired"]
    assert any(isinstance(v, Num) for v in printed.values())
    want = {key: (str(value) if isinstance(value, Num) and value not in ("true", "false", "null") else
                  {"true": True, "false": False, "null": None}[value] if isinstance(value, Num) else value)
            for key, value in printed.items()}
    assert held["sized_to_catch"] == want, "sized_to_catch is not Prove's paired design figure, each number as Prove printed it"
    for key, value in held["sized_to_catch"].items():
        assert not isinstance(value, (int, float)) or isinstance(value, bool), f"sized_to_catch.{key} is a number: {value!r}"
    assert block["design_sha256"] == dr.sha(held), "design_sha256 is not the SHA-256 of the design's canonical JSON"
    assert block["commit"] == world.commit and block["source_repo"] == dr.SOURCE_REPO and block["label"] == dr.LABEL
    assert block["smoke"] == dr.SMOKE and block["pilot"] is False and block["replicates"] == dr.REPLICATES
    assert block["spent_before_usd"] == "0"


def test_dr_10_the_design_is_in_the_plan_before_anything_can_start(world: Any) -> None:
    dr = support()
    plan = world.planned_recording()
    kept = world.plan_file(plan["name"])["plan"]
    assert kept[dr.KIND]["design"] == plan[dr.KIND]["design"] and kept[dr.KIND]["design_sha256"] == plan[dr.KIND]["design_sha256"]
    assert kept["job"] is None and world.ran() == []


def test_dr_10_the_estimate_is_the_two_dry_runs_added_and_every_command_is_listed(world: Any) -> None:
    dr = support()
    plan = world.planned_recording()
    from decimal import Decimal

    totals = [json.loads(text)["cost"]["total_usd"] for text in world.printed_docs("dry")]
    if any(total is None for total in totals):
        assert plan["estimate_usd"] is None, "a side was not priced, and the estimate is not null"
    else:
        assert Decimal(plan["estimate_usd"]) == sum(Decimal(str(total)) for total in totals)
    assert plan["cap_usd"] == dr.CAP
    assert isinstance(plan["ran"], list) and len(plan["ran"]) == 2 and all("sweep" in line and "--dry-run" in line for line in plan["ran"])
    assert all(str(world.home) not in line for line in plan["ran"]), "ran names a path on this machine"
