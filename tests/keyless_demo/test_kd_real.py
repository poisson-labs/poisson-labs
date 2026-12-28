"""The demo's runs on the real recording and real Prove (KD.13, KD.15, KD.17 to KD.21). Each waits.

`test_kd_runs.py` holds these invariants on this folder's fixture tapes and the stand-in Prove,
whose `diff` arithmetic is made up. These tests hold the same on real Prove, replaying the airline
agent's own recorded conversations. That cannot be held until two things exist, and each test here
is red until both do, on any build:

- the recorded demo run, built into the wheel `poisson-labs-demo` and installed;
- Prove 0.5.0 on PyPI and installed: `[cost]` in a spec, the `cost` object, `seed_identity_match`
  stated stable.

Each runs the same assertions as its twin in `test_kd_runs.py`, on a world whose demo is the
installed wheel and whose `poisson-prove` is the installed command. They have not been run:
nothing they need exists. When it does, a failure here is the demo's or the recording's to
answer, and never a reason to change an assertion.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import conftest
import kd_support as s
import kd_wheel as w
import test_kd_runs as runs

RECORDING = "the recorded demo run in the wheel poisson-labs-demo, installed"
PROVE = "Prove 0.5.0 on PyPI, installed"
pytestmark = [pytest.mark.server, pytest.mark.waits(f"{RECORDING}; and {PROVE}")]


def the_real_things() -> w.Built:
    """The installed demo wheel and the installed Prove, or a failure that says which is not there."""
    from importlib import metadata

    s.lab(s.DEMO)
    demo = w.installed_real()
    assert demo is not None, "the real demo wheel is not installed: this test waits on " + RECORDING
    try:
        version = metadata.version("poisson-prove")
    except metadata.PackageNotFoundError:
        version = None
    assert version is not None and shutil.which("poisson-prove"), "Prove is not installed: this test waits on " + PROVE
    release = tuple(int(part) for part in version.split(".")[:2] if part.isdigit())
    assert release >= (0, 5), f"Prove {version} is installed: this test waits on " + PROVE
    return demo


@pytest.fixture
def real_worlds(tmp_path: Path) -> Iterator[Any]:
    made: list[Any] = []

    def make(**options: Any) -> Any:
        if not conftest.built():
            return None
        import kd_world

        world = kd_world.World(tmp_path / f"real{len(made)}", demo=the_real_things(), real_prove=True, **options)
        made.append(world)
        return world

    yield make
    for world in reversed(made):
        world.close()


def test_kd_13_on_the_real_recording_the_four_runs_end_done_with_the_network_made_to_raise(real_worlds: Any) -> None:
    the_real_things()
    runs.test_kd_13_the_four_runs_end_done_with_the_network_made_to_raise_and_no_key(real_worlds)


def test_kd_14_on_the_real_recording_planted_keys_are_read_by_no_run(real_worlds: Any) -> None:
    the_real_things()
    runs.test_kd_14_planted_keys_are_read_by_no_run(real_worlds)


def test_kd_15_on_the_real_recording_every_call_is_on_tape(real_worlds: Any) -> None:
    demo = the_real_things()
    runs.test_kd_15_each_run_ends_with_no_miss_and_no_exchange_left_unasked(real_worlds(), demo)


def test_kd_17_on_the_real_recording_real_prove_says_worse(real_worlds: Any) -> None:
    """KD.17: the verdict Prove itself computes for the airline agent's
    recorded change is `worse`, and "Run all instead" gives `worse` on the same scenario."""
    demo = the_real_things()
    runs.test_kd_17_the_first_comparison_is_worse_and_so_is_the_smaller_one_on_the_same_scenario(real_worlds(), demo)


def test_kd_17_on_the_real_recording_the_verdict_follows_the_runs(real_worlds: Any) -> None:
    the_real_things()
    runs.test_kd_17_the_verdict_follows_the_runs(real_worlds())


def test_kd_18_on_the_real_recording_proves_own_seed_match_is_true(real_worlds: Any) -> None:
    the_real_things()
    runs.test_kd_18_the_comparison_runs_the_baselines_same_conversations(real_worlds())


def test_kd_19_on_the_real_recording_the_limit_is_proves_own(real_worlds: Any) -> None:
    the_real_things()
    runs.test_kd_19_the_limit_sentence_is_beside_the_verdict_on_every_surface(real_worlds())


def test_kd_20_on_the_real_recording_no_model_decided_an_outcome(real_worlds: Any) -> None:
    the_real_things()
    runs.test_kd_20_every_outcome_was_decided_by_a_rule_and_steps_are_captured(real_worlds())


def test_kd_21_on_the_real_recording_two_fresh_folders_agree(real_worlds: Any) -> None:
    the_real_things()
    runs.test_kd_21_two_fresh_folders_give_the_same_verdict_counts_and_limit(real_worlds)


def test_on_the_real_demos_untouched_repo_the_setup_is_not_behind(real_worlds: Any) -> None:
    """The real demo's own setup file, as laid down, is
    accepted as shipped, so no plan on its untouched repo says the file is behind; a change of
    the repo made after the lay is still said, as a change and not as never accepted."""
    the_real_things()
    import test_kd_setup_current as current

    world = current.laid(real_worlds)
    setup = current.s.lab("poisson_labs.setup")
    basis = current.s.read_json(world.folder / ".poisson" / "lab" / "basis.json")
    assert basis["keys"] and {key: held["evidence_sha256"] for key, held in basis["keys"].items()} == setup.digests(str(world.folder))
    assert current.pending(world) == [], [(c["key"], c["evidence"][0]["value"]) for c in current.pending(world)]
    assert world.system()["setup_behind"] == 0
    plan = world.planned("baseline")
    assert plan["setup_behind"] == 0
    said = current.s.lab("poisson_labs.mcp_plan").plan_sentences(plan)
    assert not any("behind" in line for line in said), said
    current.a_change_of_the_repo_after_the_lay_is_still_said(
        world, "python-backend/airline/agents.py", 'or "gpt-5.2"', 'or "gpt-5.2-mini"', "system.model")


def test_kd_3_the_real_design_was_stated_before_the_recording() -> None:
    """KD.3: the real manifest's design names the change, the outcome, the scenarios
    expected to move, the replicates and the size of fall it was sized to catch, and the
    recording names its recorder, its Prove and each model called, by role."""
    demo = the_real_things()
    doc = demo.manifest
    assert {"change", "outcome", "scenarios", "replicates", "sized_to_catch"} <= set(doc["design"]), sorted(doc["design"])
    assert set(doc["design"]["scenarios"]) <= set(doc["scenarios"]) and doc["design"]["replicates"] == doc["replicates"]
    assert {"agent", "user"} <= set(doc["recorded"]["models"]), doc["recorded"]["models"]
    assert set(doc["cost_when_recorded_usd"]) == {"base", "change"}


def test_on_the_real_demo_its_three_runs_each_have_an_agent_version(real_worlds: Any) -> None:
    """The one conversation, the baseline and the comparison of the demo a person gets each record
    which agent ran, and none says that a file it opened is not named in `poisson.toml`. The
    baseline ran the agent as it was laid, as the one conversation did, and the comparison ran
    another: the demo's own edit is between them."""
    the_real_things()
    world = real_worlds()
    world.lay()
    version = {}
    for kind in ("smoke", "baseline", "compare"):
        world.done(kind)
        newest = world.api.items(f"/systems/{world.sys}/runs")[0]
        assert newest["agent_version"] is not None, (kind, newest["not_versioned"], newest["not_versioned_files"])
        version[kind] = newest["agent_version"]["id"]
    assert version["smoke"] == version["baseline"] != version["compare"], version
