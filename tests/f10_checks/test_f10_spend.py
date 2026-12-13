"""PR.50 to PR.54, PR.56, PR.58 and PR.59, lanes N and G: what a check may spend, whose settings
those are, stopping, and a baseline.
"""

from __future__ import annotations

import os
import re
import signal
import time
from decimal import Decimal
from typing import Any

import pytest

import f10_backend as b
import f10_support as s
import f10_text as t
from test_f10_run import ALL, advance_main, descriptions, final, is_note, nothing_planned, nothing_started

pytestmark = pytest.mark.run
MONEY = re.compile(r"^[0-9]+(\.[0-9]{1,6})?$")


def cap_of(scene: s.Scene) -> Decimal:
    assert len(scene.planned) == 1, scene.backend.asked
    assert MONEY.match(scene.planned[0]["cap_usd"]), f"not a money string: {scene.planned[0]['cap_usd']!r}"
    return Decimal(scene.planned[0]["cap_usd"])


def raise_cap(scene: s.Scene, **settings: Any) -> None:
    """A pull request whose own copy of the workflow file raises the caps."""
    r = scene.runner
    r.branch("raise-cap", {t.WORKFLOW_PATH: s.workflow_text(**settings), "agent/tools.py": "# a change beside the file's\n"})
    r.pull_request("raise-cap")
    scene.backend.ending["commit_sha"] = r.head


# ---------------------------------------------------------------- PR.50

@pytest.mark.git
def test_pr_50_the_cap_comes_from_the_base_branchs_copy_not_the_heads_or_the_process(scene: s.Scene) -> None:
    raise_cap(scene, cap="500.00", month="9000.00")
    assert scene.runner.environ()["POISSON_CAP_USD"] == "500.00", "the scene no longer gives the process the head's cap"
    done = scene.run(env={"POISSON_CAP_USD": "500"})
    assert cap_of(scene) == Decimal("2.00")
    assert "capped at $2.00" in descriptions(done)[1]
    assert t.ALSO_EDITS in re.sub(r"\s+", " ", done.summary)


@pytest.mark.git
def test_pr_50_the_month_cap_comes_from_the_base_branchs_copy_too(scene: s.Scene) -> None:
    raise_cap(scene, cap="2.00", month="9000.00")
    scene.backend.jobs_before = [s.month_job("19.90", n=1), s.month_job("19.90", n=2)]
    done = scene.run()
    is_note(done, "over_month_cap")
    for text in (done.out, done.summary):
        assert any(all(f in line for f in ("$0.61", "$0.20", "$40.00")) for line in text.splitlines()), text[-1500:]
    nothing_started(scene)


@pytest.mark.git
def test_pr_50_a_pull_request_that_lowers_the_cap_still_runs_under_the_base_copy(scene: s.Scene) -> None:
    raise_cap(scene, cap="0.01", month="0.01")
    scene.run()
    assert cap_of(scene) == Decimal("2.00") and len(scene.started) == 1


@pytest.mark.git
def test_pr_50_a_pull_request_that_leaves_the_file_alone_has_no_edit_line(scene: s.Scene) -> None:
    done = scene.run()
    assert "also edits poisson.yml" not in done.summary


@pytest.mark.git
def test_pr_50_the_base_copy_is_the_base_branchs_as_the_event_names_it(scene: s.Scene) -> None:
    """Main's own file is changed after the branch was cut: the check takes the event's base SHA."""
    advance_main(scene, {t.WORKFLOW_PATH: s.workflow_text(cap="1.25")})
    scene.runner.pull_request(s.BRANCH)
    scene.run()
    assert cap_of(scene) == Decimal("1.25")


# ---------------------------------------------------------------- PR.51

@pytest.mark.git
def test_pr_51_no_file_on_the_base_branch_gives_not_on_base_and_no_plan(scenes: Any) -> None:
    scene = scenes(workflow=None, event=False)
    r = scene.runner
    r.branch("add-poisson", {t.WORKFLOW_PATH: s.workflow_text(), "agent/tools.py": "# changed\n"})
    r.pull_request("add-poisson")
    done = scene.run()
    is_note(done, "not_on_base")
    nothing_planned(scene)
    assert done.code == 0


def spoil(how: str) -> str:
    text = s.workflow_text()
    cap, month = '      POISSON_CAP_USD: "2.00"\n', '      POISSON_MONTH_CAP_USD: "40.00"\n'
    return {
        "missing_month": text.replace(month, ""),
        "missing_cap": text.replace(cap, ""),
        "missing_systems": text.replace('      POISSON_SYSTEMS: "."\n', ""),
        "repeated_cap": text.replace(cap, cap + '      POISSON_CAP_USD: "500.00"\n'),
        "repeated_month": text.replace(month, month + month),
        "cap_not_money": text.replace(cap, '      POISSON_CAP_USD: "two dollars"\n'),
        "cap_negative": text.replace(cap, '      POISSON_CAP_USD: "-2.00"\n'),
        "month_not_money": text.replace(month, '      POISSON_MONTH_CAP_USD: "40,00"\n'),
        "cap_not_quoted": text.replace(cap, "      POISSON_CAP_USD: 2.00\n"),
        "cap_an_expression": text.replace(cap, '      POISSON_CAP_USD: "${{ vars.CAP }}"\n'),
        "scenarios_other": text.replace('POISSON_SCENARIOS: "reached"', 'POISSON_SCENARIOS: "some"'),
        "text_other": text.replace('POISSON_RESULT_TEXT: "no"', 'POISSON_RESULT_TEXT: "maybe"'),
        "push_other": text.replace('POISSON_BASELINE_ON_PUSH: "no"', 'POISSON_BASELINE_ON_PUSH: "true"'),
    }[how]


@pytest.mark.git
@pytest.mark.parametrize("how", ["missing_month", "missing_cap", "missing_systems", "repeated_cap", "repeated_month", "cap_not_money",
                                 "cap_negative", "month_not_money", "cap_not_quoted", "cap_an_expression", "scenarios_other", "text_other",
                                 "push_other"])
def test_pr_51_a_missing_repeated_or_malformed_setting_gives_settings_not_read_and_no_plan(scenes: Any, how: str) -> None:
    scene = scenes(workflow=spoil(how))
    done = scene.run()
    is_note(done, "settings_not_read")
    nothing_planned(scene)
    assert done.code == 0


@pytest.mark.git
def test_pr_51_a_good_file_in_the_process_does_not_stand_in_for_a_spoilt_base_copy(scenes: Any) -> None:
    scene = scenes(workflow=spoil("missing_cap"))
    done = scene.run(env={"POISSON_CAP_USD": "2.00"})
    is_note(done, "settings_not_read")
    nothing_planned(scene)


# ---------------------------------------------------------------- PR.52

def refused_without_spending(scene: s.Scene) -> None:
    assert scene.started == [], "O24 was called"
    assert scene.backend.jobs == {}, "a job exists"
    assert len(scene.planned) == 1, "the refused check's plan was not made"


def test_pr_52_no_estimate_is_never_taken_as_zero(scene: s.Scene) -> None:
    scene.backend.estimate = None
    done = scene.run()
    is_note(done, "no_estimate")
    refused_without_spending(scene)
    assert done.code == 0


@pytest.mark.parametrize("estimate", ["2.01", "2.000001", "500.00", "10"])
def test_pr_52_an_estimate_above_the_cap_is_over_cap(scene: s.Scene, estimate: str) -> None:
    scene.backend.estimate = estimate
    done = scene.run()
    is_note(done, "over_cap", estimate=estimate, cap="2.00")
    refused_without_spending(scene)


@pytest.mark.parametrize("estimate", ["2.00", "2", "1.999999", "0"])
def test_pr_52_an_estimate_at_or_under_the_cap_starts(scene: s.Scene, estimate: str) -> None:
    scene.backend.estimate = estimate
    scene.run()
    assert len(scene.started) == 1


def test_pr_52_an_estimate_above_what_is_left_of_the_month_is_over_month_cap(scene: s.Scene) -> None:
    scene.backend.jobs_before = [s.month_job("39.00", n=1), s.month_job("0.50", n=2)]
    done = scene.run()
    is_note(done, "over_month_cap")
    for text in (done.out, done.summary):
        assert any(all(f in line for f in ("$0.61", "$0.50", "$40.00")) for line in text.splitlines()), text[-1500:]
    refused_without_spending(scene)


def test_pr_52_an_estimate_equal_to_what_is_left_starts(scene: s.Scene) -> None:
    scene.backend.jobs_before = [s.month_job("39.00", n=1), s.month_job("0.39", n=2)]
    scene.run()
    assert len(scene.started) == 1 and cap_of(scene) == Decimal("0.61")


def test_pr_52_what_is_left_is_worked_out_in_decimal(scenes: Any) -> None:
    """0.1 + 0.2 is 0.3: in binary floating point the month would have a hair less left than the estimate."""
    scene = scenes(workflow=s.workflow_text(cap="0.61", month="0.91"))
    scene.backend.jobs_before = [s.month_job("0.1", n=1), s.month_job("0.2", n=2)]
    scene.run()
    assert len(scene.started) == 1 and cap_of(scene) == Decimal("0.61")


def test_pr_52_a_month_already_spent_leaves_nothing_never_less(scene: s.Scene) -> None:
    scene.backend.jobs_before = [s.month_job("41.50", n=1)]
    done = scene.run()
    is_note(done, "over_month_cap")
    for text in (done.out, done.summary):
        assert any(re.search(r"\$0(\.0+)?(?![.\d])", line) and "$40.00" in line for line in text.splitlines()), text[-1500:]
        assert "-$" not in text and "$-" not in text, text[-1500:]
    nothing_planned(scene)                  # nothing left of the month makes no plan
    nothing_started(scene)


def test_pr_52_the_refusal_is_in_the_result_file(scene: s.Scene) -> None:
    scene.backend.estimate = "2.01"
    done = scene.run()
    status = done.manifest()["status"]
    assert status == {"state": "pending", "description": t.note("over_cap", estimate="2.01", cap="2.00"), "reason": "over_cap"}
    assert done.manifest()["comparison"] is None


# ---------------------------------------------------------------- PR.53, PR.54

def left_after(scene: s.Scene, month: str = "6.00") -> Decimal:
    """What the run took as left of the month: the cap it planned under, with a per-run cap far above."""
    scene.run()
    return cap_of(scene)


@pytest.fixture
def tight(scenes: Any) -> s.Scene:
    """A month cap of $6.00 under a per-run cap of $50.00: the plan's cap is what is left of the month."""
    return scenes(workflow=s.workflow_text(cap="50.00", month="6.00"))


def test_pr_53_the_months_count_is_the_decimal_sum_of_the_actions_jobs_this_month(tight: s.Scene) -> None:
    tight.backend.jobs_before = [s.month_job("1.10", n=1), s.month_job("2.20", n=2, kind="baseline"), s.month_job("0.000001", n=3, status="stopped")]
    assert left_after(tight) == Decimal("2.699999")


def test_pr_53_a_job_whose_spend_is_not_known_counts_as_its_cap(tight: s.Scene) -> None:
    tight.backend.jobs_before = [s.month_job("1.10", n=1), s.month_job(None, n=2, cap="2.00")]
    assert left_after(tight) == Decimal("2.90")


def test_pr_53_a_job_of_last_month_counts_for_nothing(tight: s.Scene) -> None:
    tight.backend.jobs_before = [s.month_job("1.10", n=1), s.month_job("30.00", n=2, at=s.this_month(28, months_back=1)),
                                 s.month_job("30.00", n=3, at=s.this_month(1, months_back=12))]
    assert left_after(tight) == Decimal("4.90")


@pytest.mark.parametrize("client", ["chat", "dashboard", "cli", "mcp"])
def test_pr_53_a_job_a_person_started_counts_for_nothing(tight: s.Scene, client: str) -> None:
    tight.backend.jobs_before = [s.month_job("1.10", n=1), s.month_job("30.00", n=2, client=client), s.month_job(None, n=3, client=client, cap="60.00")]
    assert left_after(tight) == Decimal("4.90")


def test_pr_53_a_job_that_started_nothing_counts_for_nothing(tight: s.Scene) -> None:
    filed = s.month_job("30.00", n=2)
    filed["started"] = None
    tight.backend.jobs_before = [s.month_job("1.10", n=1), filed]
    assert left_after(tight) == Decimal("4.90")


def test_pr_53_a_month_that_has_ended_no_longer_counts(tight: s.Scene) -> None:
    """Every job is the action's and dated in the month before this one: the month starts from nothing."""
    tight.backend.jobs_before = [s.month_job("5.99", n=n, at=s.this_month(n, months_back=1)) for n in (1, 2, 3)]
    assert left_after(tight) == Decimal("6.00")


def test_pr_53_moving_the_servers_clock_past_the_months_end_resets_the_count(tight: s.Scene) -> None:
    import datetime

    tight.backend.jobs_before = [s.month_job("5.99", n=n, at=s.this_month(n + 20)) for n in (1, 2, 3)]
    tight.backend.now = datetime.datetime(b.NOW.year + (b.NOW.month == 12), b.NOW.month % 12 + 1, 1, 0, 0, 5, tzinfo=datetime.UTC)
    assert left_after(tight) == Decimal("6.00")


def test_pr_53_the_last_second_of_the_month_still_counts(tight: s.Scene) -> None:
    import datetime

    first = datetime.datetime(b.NOW.year, b.NOW.month, 1, tzinfo=datetime.UTC)
    tight.backend.jobs_before = [s.month_job("1.00", n=1, at=first.strftime("%Y-%m-%dT%H:%M:%SZ")),
                                 s.month_job("30.00", n=2, at=(first - datetime.timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))]
    assert left_after(tight) == Decimal("5.00")


def test_pr_53_the_count_is_read_from_the_servers_jobs(tight: s.Scene) -> None:
    tight.run()
    asked = tight.backend.asked
    assert "O25" in asked and asked.index("O25") < asked.index("O24")


def test_pr_53_the_summary_says_the_months_spend_against_the_months_cap(scene: s.Scene) -> None:
    scene.backend.jobs_before = [s.month_job("6.79", n=1)]
    done = scene.run()
    assert re.search(r"\$7\.40 of \$40\.00 spent by this workflow this month on this runner\.", done.summary), \
        "the month's line: what the earlier jobs spent and this one's $0.61, against the month's cap"


@pytest.mark.parametrize(("spent", "cap"), [("0", "2.00"), ("37.99", "2.00"), ("38.00", "2.00"), ("38.75", "1.25"), ("39.39", "0.61")])
def test_pr_54_the_plans_cap_is_the_smaller_of_the_run_cap_and_what_is_left(scene: s.Scene, spent: str, cap: str) -> None:
    scene.backend.jobs_before = [s.month_job(spent, n=1)]
    done = scene.run()
    assert cap_of(scene) == Decimal(cap)
    assert len(scene.started) == 1
    assert re.search(rf"capped at \${re.escape(str(Decimal(cap)))}\b|capped at \${re.escape(cap)}", descriptions(done)[1])


def test_pr_54_a_baselines_cap_is_the_smaller_too(scene: s.Scene) -> None:
    scene.backend.jobs_before = [s.month_job("38.75", n=1)]
    scene.runner.dispatch("baseline")
    scene.run()
    assert cap_of(scene) == Decimal("1.25")


# ---------------------------------------------------------------- PR.56

def lay_others_plans(scene: s.Scene) -> list[str]:
    """Ready plans already on the server: a person's from the chat, a coding agent's, and one the
    action made in an earlier run."""
    names = []
    for n, client in enumerate(("chat", "mcp", "dashboard", "action"), start=1):
        name = f"{b.SYSTEM}-compare-{n}"
        out = b.record("plan", "pln", name)
        out.update(system=b.SYSTEM, kind="compare", arm={"kind": "working_tree", "ref": None, "model": None}, from_node=None, scenarios=None,
                   where="this_machine", does={"kind": "compare", "against": f"{b.SYSTEM}-base-7"}, calls=None, episodes=192,
                   estimate_usd="0.10", estimate_source="spec", cap_usd="900.00", covers=list(b.SCENARIOS), leaves_out=[], sweep=None, keys=[],
                   ready=True, not_ready=None, approve_with={"command": f"poisson approve {name}", "url": None}, expires_at=b.EXPIRES,
                   made_by=client, replaced_by=None, job=None, ran=None)
        scene.backend.plans[name] = out
        names.append(name)
    return names


def test_pr_56_the_run_starts_only_the_plan_this_invocation_made(scene: s.Scene) -> None:
    others = lay_others_plans(scene)
    scene.run()
    assert len(scene.planned) == 1
    made = [name for name in scene.backend.plans if name not in others]
    assert len(made) == 1
    assert [seen.path for seen in scene.started] == [f"/plans/{made[0]}/start"]
    assert list(scene.backend.jobs) == made
    assert all(scene.backend.plans[name]["job"] is None for name in others)
    assert scene.backend.of("O23") == []


def test_pr_56_a_refused_check_starts_no_plan_of_anyone(scene: s.Scene) -> None:
    lay_others_plans(scene)
    scene.backend.estimate = "9.00"
    scene.run()
    assert scene.started == [] and scene.backend.jobs == {}


def test_pr_56_o24_is_called_exactly_once_for_the_system(scene: s.Scene) -> None:
    scene.backend.statuses = ["queued", "running", "done"]
    scene.run(timeout=90)
    assert len(scene.started) == 1 and len(scene.planned) == 1


def keys_of(scene: s.Scene) -> list[str]:
    return [seen.headers["idempotency-key"] for seen in scene.started]


def test_pr_56_the_same_attempt_run_twice_starts_one_job(scene: s.Scene) -> None:
    scene.run()
    scene.run()
    keys = keys_of(scene)
    assert len(keys) == 2 and keys[0] == keys[1], f"a retry inside one attempt sent another key: {keys}"
    assert len(scene.backend.jobs) == 1


def test_pr_56_a_new_attempt_and_a_new_run_each_send_another_key(scene: s.Scene) -> None:
    scene.run()
    scene.runner.attempt = 2
    scene.github.run["run_attempt"] = 2
    scene.run()
    scene.runner.attempt, scene.runner.run_id = 1, 9120444
    scene.github.run.update(run_attempt=1, id=9120444)
    scene.run()
    keys = keys_of(scene)
    assert len(set(keys)) == 3, f"a person's re-run is a new start: {keys}"
    assert len(scene.backend.jobs) == 3


@pytest.mark.git
def test_pr_56_two_systems_in_one_file_each_get_one_start_under_a_key_of_their_own(scenes: Any) -> None:
    scene = scenes(workflow=s.workflow_text(systems=".:billing"), event=False)
    r = scene.runner
    advance_main(scene, {"billing/poisson.toml": (r.ws / "poisson.toml").read_text(encoding="utf-8").replace('"cs-agents"', '"cs-billing"')})
    scene.backend.baseline["sha"] = r.main
    r.branch("both", {"agent/tools.py": "# changed\n", "billing/notes.md": "changed\n"})
    r.pull_request("both")
    scene.lay(s.REACHED_3)
    done = scene.run()
    contexts = [one["context"] for one in done.statuses]
    assert sorted(set(contexts)) == ["poisson / cs-agents", "poisson / cs-billing"]
    assert contexts.index("poisson / cs-billing") > max(i for i, c in enumerate(contexts) if c == "poisson / cs-agents"), "not one after another"
    assert len(scene.started) == 2 and len(set(keys_of(scene))) == 2
    assert [os.path.realpath(body["dir"]) for body in scene.backend.bodies("O8")] == [os.path.realpath(r.ws), os.path.realpath(r.ws / "billing")]
    assert sorted(p.name for p in done.result.iterdir()) == ["cs-agents", "cs-billing"]


# ---------------------------------------------------------------- PR.58

def interrupted(scene: s.Scene, sig: int = signal.SIGINT, *, before: Any = None) -> tuple[int | None, float, str]:
    """Start the check, wait until its job runs, send the runner's interrupt, and time its end."""
    scene.backend.statuses = ["running"]
    child = scene.runner.start()
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and not (scene.backend.of("O26") and any(one["description"].startswith("simulating ") for one in scene.github.statuses)):
        assert child.poll() is None, f"the command ended before its job ran:\n{child.stdout.read().decode()}"
        time.sleep(0.05)
    assert scene.backend.of("O26"), "the job was never watched"
    if before:
        before()
    at = time.monotonic()
    os.kill(child.pid, sig)
    try:
        out, _ = child.communicate(timeout=30)
    except Exception:
        os.killpg(child.pid, signal.SIGKILL)
        out, _ = child.communicate()
        return None, time.monotonic() - at, out.decode("utf-8", "replace")
    return child.returncode, time.monotonic() - at, out.decode("utf-8", "replace")


def test_pr_58_cancelled_while_its_job_runs_it_stops_the_job_posts_stopped_and_exits_within_5_seconds(scene: s.Scene) -> None:
    code, seconds, out = interrupted(scene)
    assert code is not None and seconds <= 5.0, f"it took {seconds:.1f} s to end:\n{out[-800:]}"
    job = list(scene.backend.jobs)[0]
    assert [seen.path for seen in scene.backend.of("O28")] == [f"/jobs/{job}/stop"]
    last = scene.github.statuses[-1]
    assert last["description"] == t.note("stopped", done=30, conversations=72) and last["state"] == "pending"
    assert last["sha"] == scene.head and last["context"] == s.CONTEXT
    assert t.verdict_words_in(" ".join(one["description"] for one in scene.github.statuses)) == []


def test_pr_58_when_the_pull_requests_head_has_moved_it_posts_superseded(scene: s.Scene) -> None:
    """GitHub's run does not say why it was cancelled; the pull request's head does."""
    newer = scene.runner.branch("newer", {"agent/tools.py": "# a second commit\n"}, base=s.BRANCH)

    def push_a_second_commit() -> None:
        scene.github.pulls[7] = s.pull_doc(7, head=newer, head_ref=s.BRANCH, base=scene.runner.main)

    code, seconds, out = interrupted(scene, before=push_a_second_commit)
    assert seconds <= 5.0
    last = scene.github.statuses[-1]
    assert last["description"] == t.note("superseded") and last["state"] == "pending"
    assert last["sha"] == scene.head, "superseded is posted on the run's own commit, not the newer one"
    assert len(scene.github.calls("pull")) == 1 and scene.github.other() == []
    assert len(scene.backend.of("O28")) == 1


def test_pr_58_a_cancelled_pull_request_check_asks_for_the_pull_request_once_and_only_then(scene: s.Scene) -> None:
    interrupted(scene)
    pulls = scene.github.calls("pull")
    assert len(pulls) == 1 and pulls[0]["path"].endswith("/pulls/7")
    assert scene.github.requests.index(pulls[0]) > scene.github.requests.index(scene.github.calls("status")[1])


def test_pr_58_a_cancelled_baseline_posts_stopped(scene: s.Scene) -> None:
    scene.runner.dispatch("baseline")
    code, seconds, _ = interrupted(scene)
    assert seconds <= 5.0
    last = scene.github.statuses[-1]
    assert last["context"] == s.BASELINE_CONTEXT and last["state"] == "pending"
    assert last["description"] == t.note("stopped", done=30, conversations=192)
    assert scene.github.calls("pull") == []


def test_pr_58_sigterm_ends_it_the_same_way(scene: s.Scene) -> None:
    code, seconds, _ = interrupted(scene, signal.SIGTERM)
    assert seconds <= 5.0 and len(scene.backend.of("O28")) == 1
    assert scene.github.statuses[-1]["description"] == t.note("stopped", done=30, conversations=72)


def test_pr_58_what_finished_is_kept_and_its_spend_is_in_the_months_count(scenes: Any) -> None:
    scene = scenes(workflow=s.workflow_text(cap="0.80", month="0.80"))
    interrupted(scene)
    assert scene.backend.of("O23") == [] and len(scene.backend.jobs) == 1, "the stopped job is still the server's record"
    scene.backend.statuses = ["done"]
    scene.runner.attempt = 2
    scene.github.run["run_attempt"] = 2
    done = scene.run()
    is_note(done, "over_month_cap")
    for text in (done.out, done.summary):
        assert any(all(f in line for f in ("$0.61", "$0.54", "$0.80")) for line in text.splitlines()), text[-1500:]


def test_pr_58_the_summary_is_written_when_it_is_cancelled(scene: s.Scene) -> None:
    interrupted(scene)
    summary = scene.runner.summary_file.read_text(encoding="utf-8") if scene.runner.summary_file.is_file() else ""
    assert "## poisson / cs-agents" in summary and t.note("stopped", done=30, conversations=72) in summary


def test_pr_58_the_job_is_watched_every_10_seconds(scene: s.Scene) -> None:
    scene.backend.statuses = ["running", "running", "running", "done"]
    done = scene.run(timeout=90)
    polls = [seen for seen in scene.backend.requests if seen.call is not None and seen.call.id == "O26"]
    assert len(polls) >= 3 and done.code == 0
    assert 18.0 <= done.seconds <= 45.0, f"three reads of a running job took {done.seconds:.0f} s: not 10 seconds apart"


# ---------------------------------------------------------------- PR.59

def test_pr_59_a_baseline_started_by_hand_plans_every_scenario_inside_both_caps(scene: s.Scene) -> None:
    scene.runner.dispatch("baseline")
    done = scene.run()
    assert len(scene.planned) == 1 and len(scene.started) == 1
    body = scene.planned[0]
    assert body["kind"] == "baseline" and body.get("arm") is None and body.get("where", "this_machine") == "this_machine"
    assert body.get("scenarios") is None or sorted(body["scenarios"]) == sorted(ALL)
    assert body["cap_usd"] == "2.00"
    assert scene.backend.of("O19") == [], "a baseline asks nothing about a pull request"
    assert done.code == 0


def test_pr_59_a_baselines_statuses(scene: s.Scene) -> None:
    scene.runner.dispatch("baseline")
    done = scene.run()
    assert descriptions(done)[0] == t.BASELINE_RUNNING.replace("{N conversations}", "192 conversations").replace("${cap}", "$2.00")
    assert [one["state"] for one in done.statuses] == ["pending", "success"]
    assert {one["context"] for one in done.statuses} == {s.BASELINE_CONTEXT} and {one["sha"] for one in done.statuses} == {scene.runner.main}
    assert t.note("starting") not in descriptions(done)


def test_pr_59_a_baselines_green_line_is_f5s_baseline_line(scene: s.Scene) -> None:
    """The baseline's line reads the count of resolved conversations, which Prove 0.6.0 prints in
    a finished sweep's `outcomes` (`successes`), of the sweep's `rows`."""
    scene.runner.dispatch("baseline")
    done = scene.run()
    assert done.last(s.BASELINE_CONTEXT)["description"] == "cs-agents resolved 180 of 192 conversations."


def test_pr_59_a_baselines_green_line_holds_no_per_scenario_figure_and_no_word_of_f5_8_3(scene: s.Scene) -> None:
    scene.runner.dispatch("baseline")
    done = scene.run()
    line = done.last(s.BASELINE_CONTEXT)["description"]
    assert done.last(s.BASELINE_CONTEXT)["state"] == "success"
    assert not [name for name in ALL if name in line], f"a scenario is named: {line}"
    assert t.forbidden_in(line) == [] and t.verdict_words_in(line) == []
    assert not re.search(r"\bchance\b|%|\bpts\b|\bpoints\b", line), line
    assert len(line) <= t.LIMIT


@pytest.mark.git
def test_pr_59_a_push_whose_file_says_yes_makes_a_baseline_of_the_pushed_commit(scenes: Any) -> None:
    scene = scenes(workflow=s.workflow_text(push=True, cap="1.50"))
    scene.runner.push("main")
    done = scene.run()
    assert len(scene.planned) == 1 and scene.planned[0]["kind"] == "baseline" and scene.planned[0]["cap_usd"] == "1.50"
    assert len(scene.started) == 1
    assert {one["sha"] for one in done.statuses} == {scene.runner.main} and done.last(s.BASELINE_CONTEXT)["state"] == "success"


@pytest.mark.git
def test_pr_59_a_baselines_settings_are_the_commits_own(scene: s.Scene) -> None:
    """Started by hand on a branch whose copy of the file has another cap: that commit's copy rules."""
    r = scene.runner
    r.branch("release-9", {t.WORKFLOW_PATH: s.workflow_text(cap="0.75"), "README.md": "a release branch\n"})
    r.dispatch("baseline", ref="release-9")
    done = scene.run()
    assert cap_of(scene) == Decimal("0.75")
    assert {one["sha"] for one in done.statuses} == {s.git(r.ws, "rev-parse", "release-9")}


@pytest.mark.parametrize(("how", "reason", "slots"), [
    ("estimate", "over_cap", dict(estimate="2.01", cap="2.00")),
    ("none", "no_estimate", {}),
    ("month", "over_month_cap", dict(estimate="0.61", left="0.20", month_cap="40.00")),
])
def test_pr_59_a_baseline_outside_a_cap_is_not_run_and_is_yellow(scene: s.Scene, how: str, reason: str, slots: dict[str, Any]) -> None:
    if how == "estimate":
        scene.backend.estimate = "2.01"
    elif how == "none":
        scene.backend.estimate = None
    else:
        scene.backend.jobs_before = [s.month_job("39.80", n=1)]
    scene.runner.dispatch("baseline")
    done = scene.run()
    status = done.last(s.BASELINE_CONTEXT)
    assert status["description"] == t.note(reason, **slots) and status["state"] == "pending"
    if reason == "over_month_cap":      # the figures are in the log and the summary, not the line
        figures = [t.money(slots[k]) for k in ("estimate", "left", "month_cap")]
        for text in (done.out, done.summary):
            assert any(all(f in line for f in figures) for line in text.splitlines()), text[-1500:]
    nothing_started(scene)


def test_pr_59_a_baseline_that_broke_is_error(scene: s.Scene) -> None:
    scene.backend.statuses = ["failed"]
    scene.runner.dispatch("baseline")
    done = scene.run()
    status = done.last(s.BASELINE_CONTEXT)
    assert status["state"] == "error" and status["description"].startswith(t.DID_NOT_FINISH) and done.code == 1
