"""A demo folder that holds an edit of the person's own, with the system's keys found. Lane S.

The demo's recorded replies cover its own two versions, and the sentence a plan gives for any
other tree says to set a key for the system's model and run it live. With the key found, a run of
that tree is planned as on any system: live, with its hosts and keys listed, capped, and started
only by a person. With no key the sentence stands. The unedited demo and the planted change
replay at $0 and look for no key, whatever keys are set.

The live runs here go to a scripted provider on loopback (`kd_provider.Provider`) with a made-up
word for a key, so nothing calls a model and nothing is spent.
"""

from __future__ import annotations

from typing import Any

import pytest

import f11_format as fmt
import kd_support as s
from kd_world import PLAIN_KEY

pytestmark = pytest.mark.server

REPLAYS = "It replays recorded replies: no key is used and no model is called."
RECORDED_BASELINE = "The baseline it is compared with ran on the demo's recorded replies."
OWN_EDIT = ("prompts/system.md", "Always thank the customer twice.\n")


def provider_for(world: Any) -> Any:
    """Point the demo folder's model host at a scripted provider on loopback, as a person's own
    setup edit, accepted. The setup file is not one of the files the demo's two versions are
    told by."""
    import kd_provider

    provider = kd_provider.Provider()
    world._undo.append(provider.close)
    world.edit_setup("https://api.openai.com/v1", provider.url("openai") + "/v1")
    return provider


def own_edit(world: Any) -> None:
    path, more = OWN_EDIT
    with open(world.folder / path, "a", encoding="utf-8") as file:
        file.write(more)


def model_calls(provider: Any) -> int:
    with provider._lock:
        return len([got for got in provider.got if got.route.endswith("/chat/completions")])


def ledger(world: Any, job: str) -> list[str]:
    path = world.job_folder(job) / "ledger.jsonl"
    return path.read_text(encoding="utf-8").splitlines() if path.is_file() else []


def planned(world: Any, kind: str, **body: Any) -> dict:
    return world.planned(kind, cap_usd="5.00", **body)


# ---------------------------------------------------------------- with the key found

def test_an_edited_demo_tree_plans_a_live_comparison_when_its_key_is_found(world: Any) -> None:
    """With the system's key found and an edit of the person's own, a comparison is a live plan:
    not `no_recording`, with its key and its hosts listed and no line that says it replays. It
    is not measured until a live conversation of the tree has run, as on any system; after that
    smoke it is ready, priced and capped, makes no job until a person starts it, and runs to a
    verdict against the scripted provider. It says its baseline ran on recorded replies."""
    s.lab(s.DEMO)
    world.lay()
    world.done("baseline")
    provider = provider_for(world)
    own_edit(world)
    world._setenv("OPENAI_API_KEY", PLAIN_KEY)

    plan = planned(world, "compare", all=True)
    assert (plan["not_ready"] or {}).get("reason") != "no_recording", plan["not_ready"]
    assert REPLAYS not in plan["says"] and RECORDED_BASELINE in plan["says"], plan["says"]
    assert [(key["name"], key["found"], key["where"]) for key in plan["keys"]] == [("OPENAI_API_KEY", True, "shell")], plan["keys"]
    assert plan["hosts"], "a live plan lists the hosts it calls"
    assert plan["not_ready"]["reason"] == "not_measured" and plan["not_ready"]["next"]["kind"] == "smoke", plan["not_ready"]
    assert model_calls(provider) == 0 and plan["job"] is None, "a plan called the provider or made a job"

    smoke = world.planned(**{"kind": plan["not_ready"]["next"]["kind"], "cap_usd": "5.00",
                             **{k: v for k, v in plan["not_ready"]["next"].items() if k != "kind"}})
    assert smoke["ready"] is True and REPLAYS not in smoke["says"], (smoke["not_ready"], smoke["says"])
    assert model_calls(provider) == 0
    measured = world.wait(world.start(smoke["name"]).must_be(202).json["name"])
    assert measured["status"] == "done", (measured, world.log(measured["name"]))
    assert model_calls(provider) > 0, "the smoke of an edited tree did not call the provider"

    plan = planned(world, "compare", all=True)
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["estimate_usd"] is not None and plan["cap_usd"] == "5.00", (plan["estimate_usd"], plan["cap_usd"])
    before = model_calls(provider)
    assert world.api.get(f"/plans/{plan['name']}").must_be(200).json["job"] is None
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert job["status"] == "done", (job, world.log(job["name"]))
    assert model_calls(provider) > before and job["result"]["kind"] == "comparison"
    assert not (world.job_folder(job["name"]) / "replay.json").exists(), "a live run wrote a replay report"
    assert ledger(world, job["name"]), "a live run left no ledger"
    for kept in s.holding(world.kept_roots(), [PLAIN_KEY]):
        raise AssertionError(f"the key's value was kept: {kept}")


def test_an_edited_demo_tree_plans_a_live_baseline_and_smoke_too(world: Any) -> None:
    """The same holds for a smoke and a baseline of the edited tree: each is a live plan, the
    smoke of the setup's own first scenario and not the demo's one recorded conversation."""
    s.lab(s.DEMO)
    world.lay()
    world.done("baseline")
    provider_for(world)
    own_edit(world)
    world._setenv("OPENAI_API_KEY", PLAIN_KEY)
    for kind in ("smoke", "baseline"):
        plan = planned(world, kind)
        assert (plan["not_ready"] or {}).get("reason") in (None, "not_measured"), (kind, plan["not_ready"])
        assert REPLAYS not in plan["says"] and plan["keys"] and all(key["found"] for key in plan["keys"]), (kind, plan["says"], plan["keys"])


# ---------------------------------------------------------------- with no key, and the demo's own versions

def test_with_no_key_an_edited_demo_tree_keeps_its_sentence(world: Any) -> None:
    """With no key found, the plan of an edited tree is not ready, `no_recording`, with the
    edited-demo sentence, and no job can be started."""
    s.lab(s.DEMO)
    world.lay()
    world.done("baseline")
    provider = provider_for(world)
    own_edit(world)
    for kind in ("smoke", "baseline", "compare"):
        plan = planned(world, kind)
        assert plan["ready"] is False and plan["not_ready"]["reason"] == "no_recording", (kind, plan["not_ready"])
        assert plan["not_ready"]["sentence"] == s.EDITED and plan["keys"] == [] and REPLAYS in plan["says"]
        refused = world.start(plan["name"])
        assert 400 <= refused.status < 500, refused.status
    assert model_calls(provider) == 0


def test_the_demos_own_versions_replay_whatever_keys_are_set(world: Any) -> None:
    """The unedited demo and the planted change still replay at $0 with a key set: their plans
    list no key, say they replay, and their runs call no provider."""
    s.lab(s.DEMO)
    world.lay()
    provider = provider_for(world)
    world._setenv("OPENAI_API_KEY", PLAIN_KEY)
    plan, job = world.done("baseline")
    assert plan["keys"] == [] and REPLAYS in plan["says"] and plan["hosts"] == [], (plan["keys"], plan["says"])
    plan, job = world.done("compare")
    assert plan["keys"] == [] and REPLAYS in plan["says"] and RECORDED_BASELINE not in plan["says"]
    assert job["result"]["kind"] == "comparison"
    assert model_calls(provider) == 0, "a run of the demo's own versions called a provider"
    assert not fmt.holds([plan, job, world.log(job["name"])], PLAIN_KEY)


def test_a_plan_made_on_recorded_replies_never_runs_live(world: Any) -> None:
    """A job follows its plan. A comparison planned on the planted change (recorded replies, no
    key, $0), then the tree edited and a key set before it is started: the job does not run the
    edit live. It fails for want of a recording and the provider receives nothing."""
    s.lab(s.DEMO)
    world.lay()
    world.done("baseline")
    provider = provider_for(world)
    plan = planned(world, "compare")
    assert plan["ready"] is True and REPLAYS in plan["says"], plan["not_ready"]
    own_edit(world)
    world._setenv("OPENAI_API_KEY", PLAIN_KEY)
    started = world.start(plan["name"])
    if started.status == 202:
        job = world.wait(started.json["name"])
        assert job["status"] == "failed", (job, world.log(job["name"]))
        assert world.job_file(job["name"])["failed"]["reason"] in ("no_recording", "tape_miss"), world.job_file(job["name"])["failed"]
    else:
        assert 400 <= started.status < 500, started.status
    assert model_calls(provider) == 0, "a plan made on recorded replies ran live"


def test_with_the_edit_undone_the_plan_replays_again(world: Any) -> None:
    """With the person's edit undone, the tree is the planted change again and its plan replays,
    key or no key."""
    s.lab(s.DEMO)
    world.lay()
    world.done("baseline")
    provider_for(world)
    path, _ = OWN_EDIT
    kept = (world.folder / path).read_bytes()
    own_edit(world)
    world._setenv("OPENAI_API_KEY", PLAIN_KEY)
    assert REPLAYS not in planned(world, "compare")["says"]
    (world.folder / path).write_bytes(kept)
    plan = planned(world, "compare")
    assert plan["ready"] is True and REPLAYS in plan["says"] and plan["keys"] == [], (plan["not_ready"], plan["says"])


# ---------------------------------------------------------------- what the demo cannot show

def test_a_fix_check_on_the_demo_says_the_demo_cannot_show_one(world: Any) -> None:
    """On the demo as laid down the planted change is not committed, so a fix check has no
    commit for the old code. Its plan is not ready and says so as the demo's own limit, not as
    something for the person to name."""
    s.lab(s.DEMO)
    world.lay()
    world.done("baseline")
    world.done("compare")
    plan = world.planned("fix", cap_usd="5.00", max_mde="0.20")
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "old_commit_unknown", plan["not_ready"]
    said = plan["not_ready"]["sentence"]
    assert said.startswith("The demo cannot show a fix check as it is laid down") and "no commit for the old code" in said, said
    assert "--base" not in said


def test_the_mcp_plan_tool_says_the_same_of_a_fix_check_on_the_demo(world: Any) -> None:
    """A coding agent that asks the `plan` tool for a fix check on the demo is told the same:
    the demo cannot show one. It is not told to name a commit, which would not help."""
    s.lab(s.DEMO)
    world.lay()
    world.done("baseline")
    world.done("compare")
    text, _ = world.mcp("plan", {"kind": "fix", "max_mde": "0.20", "cap_usd": "5.00"})
    assert "The demo cannot show a fix check as it is laid down" in text, text[:1500]
    assert "Name it with base" not in text
