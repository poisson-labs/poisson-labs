"""PR.74 and PR.75, lane E: journey G's thirteen steps and its finish, in order, from the start
state, on the sandbox, against the stand-in GitHub, at $0.

The sandbox is `f10_world.World`: the contract fixture's system `cs-agents` in a real git
repository with a bare repository standing for the team's repo on GitHub; the lab's own local
server on the runner, through its loader; the action loop's shared stand-in Prove; and a second
machine, with a server and a home of its own, standing for the developer's. The journey runs
once for the module; each test reads one step of what it saw. A step that broke is that step's
test's failure, and the steps after it say which step they wait on.

PR.76, the same steps on a real pull request with a runner of the tester's choosing, is done by
hand.
"""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import time
import traceback
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f10_backend as b
import f10_support as s
import f10_text as t
from conftest import built
from f0_support import q

pytestmark = pytest.mark.journey
#: The file setup writes checks every scenario. Steps 3 to 8 run under it as it was written.
VERDICT = "worse: 1 of 8 scenarios (refund-simple 23 → 13 of 24); could not have seen under 16.9 pts"
RUNNING = "simulating 192 conversations of 8 scenarios, capped at $2.00"
#: From step 9 the file on `main` asks for the smaller check: what a pull request reaches.
SMALLER_VERDICT = "worse: 1 of 3 scenarios (refund-simple 23 → 13 of 24); could not have seen under 16.9 pts; 5 not run"
SMALLER_RUNNING = "simulating 72 conversations of 3 scenarios, capped at $2.00"
NONE_REACHED = {name: "not_seen" for name in b.SCENARIOS}


class Journey:
    def __init__(self, tmp: Path) -> None:
        from f10_world import World, zipped

        self.tmp, self.zipped = tmp, zipped
        self.seen: dict[int, dict[str, Any]] = {}
        self.broke: dict[int, str] = {}
        # One server of the loader's is alive at a time in a process (it stands the tools in through
        # the process's own environment). The developer's machine and the fresh runner are each made
        # inside their step and closed before it ends, which gives the runner's back its stand-ins.
        self.world = World(tmp / "runner-machine", workflow=None, file_records=False)
        self.w = self.world
        self.r = self.w.runner
        self.dones: list[s.Done] = []
        self.outputs: list[str] = []

    def close(self) -> None:
        self.world.close()

    def step(self, n: int, do: Any) -> None:
        if self.broke:
            self.broke[n] = f"step {n} was not reached: step {min(self.broke)} broke"
            return
        try:
            self.seen[n] = do() or {}
        except Exception:  # noqa: BLE001 - a step's failure is that step's test's
            self.broke[n] = traceback.format_exc(limit=6)

    def need(self, n: int) -> dict[str, Any]:
        assert n not in self.broke, f"journey G, step {n}:\n{self.broke.get(n)}"
        return self.seen[n]

    def ran(self, done: s.Done) -> s.Done:
        self.dones.append(done)
        self.outputs.append(done.out)
        return done

    # ---- the thirteen steps

    def one(self) -> dict[str, Any]:
        before = s.tree(self.w.folder)
        asked = s.setup(self.w.folder, {"cap": "2.00", "month": "40.00"}, write="", env={s.KEY_NAME: s.KEY_VALUE})
        self.outputs.append(asked.out)
        return {"asked": asked, "unchanged": s.tree(self.w.folder) == before}

    def two(self) -> dict[str, Any]:
        before, head = s.tree(self.w.folder), s.git(self.w.folder, "rev-parse", "HEAD")
        asked = s.setup(self.w.folder, {"cap": "2.00", "month": "40.00"}, write="y", env={s.KEY_NAME: s.KEY_VALUE})
        self.outputs.append(asked.out)
        after = s.tree(self.w.folder)
        return {"asked": asked, "new": sorted(set(after) - set(before)), "others": {k: v for k, v in after.items() if k != t.WORKFLOW_PATH} == before,
                "file": (self.w.folder / t.WORKFLOW_PATH).read_text(encoding="utf-8"),
                "head": s.git(self.w.folder, "rev-parse", "HEAD") == head, "staged": s.git(self.w.folder, "diff", "--cached", "--name-only")}

    def three(self) -> dict[str, Any]:
        r, w = self.r, self.w
        s.git(w.folder, "add", "--", t.WORKFLOW_PATH)
        s.git(w.folder, "commit", "-q", "-m", "Add the Poisson workflow")
        s.git(w.folder, "push", "-q", "origin", "main")
        r.main = s.git(w.folder, "rev-parse", "main")
        w.prove(replicates=24, each="0.01", cost_each="0.01", resolved=180)
        done = self.ran(w.baseline())
        return {"done": done, "jobs": w.made("baseline"), "main": r.main}

    def four(self) -> dict[str, Any]:
        w = self.w
        w.branch(s.BRANCH)
        w.lay(s.REACHED_3)
        w.verdict("worse", False, scenarios=w.scenarios)
        done = self.ran(w.check(s.BRANCH, number=7))
        job = w.made("compare")[-1]
        return {"done": done, "head": w.head, "job": job, "plan": w.api.get(f"/plans/{q(job['name'])}").must_be(200).json,
                "plans": len(w.plans()), "statuses": list(done.statuses)}

    def seven(self) -> dict[str, Any]:
        from f10_world import World

        done = self.seen[4]["done"]
        file = self.zipped(done.result, self.tmp / "downloads" / "poisson-result.zip")
        dev = World(self.tmp / "developer-machine", runner=False, register=False)
        try:
            home = self.tmp / "developer-home"
            home.mkdir()
            for name, text in (("service.address", dev.backend.address), ("service.token", dev.backend.token), ("install", "ins_" + "9" * 26)):
                (home / name).write_text(text + "\n", encoding="utf-8")
            log = self.tmp / "developer-connections.jsonl"
            ran = s.command(["open", "poisson-result.zip"], cwd=file.parent, home=home, log=log)
            self.outputs.append(ran.stdout + ran.stderr)
            # Named as its manifest names it (OT114), the import is reached by its comparison's id,
            # never this machine's.
            name = json.loads(done.files()["comparison.json"])["id"]
            served = dev.api.get(f"/comparisons/{q(name)}")
            out: dict[str, Any] = {"ran": ran, "status": served.status, "name": name, "home": home, "origin": dev.backend.origin,
                                   "hosts": [json.loads(line)["host"] for line in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else [],
                                   "systems": dev.api.items("/systems"), "token": dev.backend.token}
            if served.status == 200:
                out["served"] = json.loads(served.raw)
                out["manifest_name"] = done.manifest()["comparison"]
                run = out["served"]["runs"]["after"]["id"]
                rows = dev.api.items(f"/runs/{q(run)}/rows")
                reply = dev.api.get(f"/runs/{q(run)}/rows/{q(rows[0]['id'])}/content", headers={"X-Poisson-Content": "yes"})
                out["content"] = (reply.status, json.loads(reply.raw).get("reason"))
            return out
        finally:
            dev.close()

    def eight(self) -> dict[str, Any]:
        from f10_world import World

        fresh = World(self.tmp / "fresh-runner", file_records=False)        # a runner whose home has no baseline
        try:
            fresh.branch(s.BRANCH)
            done = self.ran(fresh.check(s.BRANCH))
            return {"done": done, "jobs": fresh.jobs(), "statuses": list(done.statuses)}
        finally:
            fresh.close()

    def nine(self) -> dict[str, Any]:
        w = self.w
        s.git(w.folder, "checkout", "-q", "main")
        file = w.folder / t.WORKFLOW_PATH
        text = file.read_text(encoding="utf-8")
        smaller, changed = re.subn(r'(POISSON_SCENARIOS: )"\w+"', r'\1"reached"', text)
        assert changed == 1
        self.r.main = s.commit(w.folder, "Check only what a pull request reaches",
                               {t.WORKFLOW_PATH: smaller, "docs/checks.md": "A check runs what a pull request reaches.\n"}, at="2026-11-21T09:10:00Z")
        s.git(w.folder, "push", "-q", "origin", "main")
        w.verdict("worse", False, scenarios=w.scenarios[:3])
        w.branch("docs-only", {"README.md": "# cs-agents\n\nHow to run it.\n"})
        w.lay(NONE_REACHED, changes=False)
        jobs, plans = len(w.jobs()), len(w.plans())
        done = self.ran(w.check("docs-only", number=8))
        return {"done": done, "new_jobs": len(w.jobs()) - jobs, "new_plans": len(w.plans()) - plans}

    def ten(self) -> dict[str, Any]:
        w = self.w
        text = (w.folder / t.WORKFLOW_PATH).read_text(encoding="utf-8") if (w.folder / t.WORKFLOW_PATH).is_file() else \
            s.git(w.folder, "show", f"main:{t.WORKFLOW_PATH}") + "\n"
        raised = text.replace('POISSON_CAP_USD: "2.00"', 'POISSON_CAP_USD: "500.00"')
        assert raised != text
        w.branch("raise-cap", {t.WORKFLOW_PATH: raised, "agent/tools.py": "# raise-cap\n"})
        w.lay(s.REACHED_3)
        done = self.ran(w.check("raise-cap", number=9, env={"POISSON_CAP_USD": "500.00"}))
        job = w.made("compare")[-1]
        return {"done": done, "plan": w.api.get(f"/plans/{q(job['name'])}").must_be(200).json}

    def eleven(self) -> dict[str, Any]:
        w = self.w
        w.branch("from-a-fork", {"agent/tools.py": "# from a fork\n"})
        plans = len(w.plans())
        first = self.ran(w.check("from-a-fork", number=10, fork=True))
        between = len(w.plans()) - plans
        w.runner.run_id += 1
        w.runner.dispatch("check", pr=10)
        second = self.ran(w.runner.run(timeout=180))
        return {"first": first, "new_plans_before_the_manual_start": between, "second": second, "head": w.runner.head}

    def twelve(self) -> dict[str, Any]:
        w, r = self.w, self.w.runner
        first = s.git(w.folder, "rev-parse", s.BRANCH)
        w.prove(delay_ms=150)                                   # the job now takes about ten seconds
        r.run_id += 1
        r.attempt = 1
        r.pull_request(s.BRANCH, number=7)
        at = len(self.w.github.requests)
        child = r.start()
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline and not any(x["call"] == "status" and (x["body"] or {}).get("description", "").startswith("simulating ")
                                                      for x in w.github.requests[at:]):
            assert child.poll() is None, child.stdout.read().decode()
            time.sleep(0.05)
        time.sleep(1.0)
        # The second commit is made elsewhere and pushed: the runner's workspace is not touched.
        clone = self.tmp / "developer-clone"
        subprocess.run([s.REAL_GIT, "clone", "-q", "--branch", s.BRANCH, str(r.origin), str(clone)], check=True, capture_output=True)
        second = s.commit(clone, "A second commit", {"agent/tools.py": "# a second commit\n"}, at="2026-11-21T09:30:00Z")
        s.git(clone, "push", "-q", "origin", s.BRANCH)
        s.git(w.folder, "fetch", "-q", "origin", s.BRANCH)
        s.git(w.folder, "branch", "-q", "-f", s.BRANCH, second)
        w.github.pulls[7] = s.pull_doc(7, head=second, head_ref=s.BRANCH, base=r.main)
        began = time.monotonic()
        os.kill(child.pid, signal.SIGINT)
        try:
            out, _ = child.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            out, _ = child.communicate()
        seconds = time.monotonic() - began
        self.outputs.append(out.decode("utf-8", "replace"))
        old = [x for x in w.github.requests[at:] if x["call"] == "status" and x["status"] == 201]
        stopped = w.made("compare")[-1]
        w.prove(delay_ms=0)
        done = self.ran(w.check(s.BRANCH, number=7))
        return {"first": first, "second": second, "old": old, "seconds": seconds, "stopped_job": stopped, "done": done}

    def thirteen(self) -> dict[str, Any]:
        w, r = self.w, self.w.runner
        r.run_id += 1
        r.pull_request(s.BRANCH, number=7)
        w.github.run["status"] = "completed"
        jobs, plans, statuses = len(w.jobs()), len(w.plans()), len(w.github.calls("status"))
        done = self.ran(r.run(timeout=60))
        return {"done": done, "new": (len(w.jobs()) - jobs, len(w.plans()) - plans, len(w.github.calls("status")) - statuses)}

    def finish(self) -> dict[str, Any]:
        w, r = self.w, self.w.runner
        s.git(w.folder, "checkout", "-q", "--detach", r.head)
        # The month's count: what each job the action started reports, and its cap where it
        # reports none.
        spent = sum((Decimal(j["progress"]["spent_usd"] if j["progress"]["spent_usd"] is not None else j["progress"]["cap_usd"])
                     for j in w.jobs() if (j.get("started") or {}).get("client") == "action"), Decimal(0))
        files: dict[str, bytes] = {}
        for root in (r.home, r.temp, r.user_home, w.folder, self.seen.get(7, {}).get("home") or r.home, self.tmp / "downloads"):
            for p in Path(root).rglob("*"):
                if p.is_file() and p.name != "service.token" and ".git/" not in str(p) + "/":
                    files[str(p.relative_to(self.tmp))] = p.read_bytes()
        return {"spent": spent, "porcelain": s.porcelain(w.folder), "files": files, "git": r.git_ran(), "hosts": r.hosts(),
                "other": w.github.other(), "pulls": w.github.calls("pull")}


@pytest.fixture(scope="module")
def journey(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Journey | None]:
    """Journey G, run once. Without the modules under test nothing runs: each test's own call
    fails first."""
    if not built():
        yield None
        return
    # The journey's agent names no output limit, and its runs are sized to end inside a $2.00
    # cap by what their calls really cost: its model is one with no known maximum output, so no
    # call holds the cost of the model's whole maximum output against that cap.
    import importlib

    prices = importlib.import_module("poisson_labs.tape._prices")
    shipped = prices.table
    rows = [{key: value for key, value in row.items() if not key.startswith("max_output")} for row in shipped()]
    prices.table = lambda: [dict(row) for row in rows]
    j = Journey(tmp_path_factory.mktemp("journey-g"))
    try:
        for n, do in ((1, j.one), (2, j.two), (3, j.three), (4, j.four), (7, j.seven), (8, j.eight), (9, j.nine), (10, j.ten),
                      (11, j.eleven), (12, j.twelve), (13, j.thirteen), (14, j.finish)):
            j.step(n, do)
        yield j
    finally:
        prices.table = shipped
        j.close()


def lines(done: s.Done, context: str = s.CONTEXT) -> list[tuple[str, str]]:
    return [(one["state"], one["description"]) for one in done.statuses if one["context"] == context]


# ---------------------------------------------------------------- PR.74

def test_pr_74_step_1_setup_shows_the_file_and_both_caps_and_writes_nothing(journey: Journey) -> None:
    seen = journey.need(1)
    asked = seen["asked"]
    shown = asked.text_of("write")
    assert t.WORKFLOW_PATH in shown and '+      POISSON_CAP_USD: "2.00"' in shown and '+      POISSON_MONTH_CAP_USD: "40.00"' in shown
    assert t.CAP_LINES.replace("${cap}", "$2.00").replace("${month}", "$40.00") in re.sub(r"\s+", " ", shown)
    assert shown.rstrip().endswith(t.WRITE_IT)
    assert seen["unchanged"], "a file was written before the y"


def test_pr_74_step_2_enter_writes_nothing_and_y_writes_the_one_file_and_commits_nothing(journey: Journey) -> None:
    seen = journey.need(2)
    assert seen["new"] == [t.WORKFLOW_PATH] and seen["others"] and seen["head"] and seen["staged"] == ""
    said = re.sub(r"\s+", " ", seen["asked"].out.split(t.WRITE_IT)[-1])
    assert t.BASELINE_COMMAND in said and t.BRANCH_RULE.format(slug="cs-agents") in said
    for must in ("self-hosted", "PATH", "git 2.44"):
        assert must in said, f"the four things a runner needs: no line says `{must}`"
    assert t.settings_of(seen["file"])["POISSON_SCENARIOS"] == ["all"]


def test_pr_74_step_3_a_baseline_started_by_hand(journey: Journey) -> None:
    seen = journey.need(3)
    done = seen["done"]
    got = lines(done, s.BASELINE_CONTEXT)
    assert got[0] == ("pending", t.BASELINE_RUNNING.replace("{N conversations}", "192 conversations").replace("${cap}", "$2.00"))
    assert got[-1][0] == "success" and len(got) == 2
    assert {one["sha"] for one in done.statuses} == {seen["main"]}
    assert not [name for name in b.SCENARIOS if name in got[-1][1]] and t.verdict_words_in(got[-1][1]) == []
    assert [j["status"] for j in seen["jobs"]] == ["done"] and done.code == 0


def test_pr_74_step_3_the_baselines_green_line(journey: Journey) -> None:
    """The baseline's line reads the count of resolved conversations, which Prove 0.6.0 prints in
    a finished sweep's `outcomes`."""
    assert lines(journey.need(3)["done"], s.BASELINE_CONTEXT)[-1] == ("success", "cs-agents resolved 180 of 192 conversations.")


def test_pr_74_step_4_a_pull_request_is_checked_with_no_person_present_inside_the_caps(journey: Journey) -> None:
    seen = journey.need(4)
    got = lines(seen["done"])
    assert got[:2] == [("pending", t.note("starting")), ("pending", RUNNING)]
    plan, job = seen["plan"], seen["job"]
    assert plan["made_by"] == "action" and plan["cap_usd"] == "2.00" and Decimal(plan["estimate_usd"]) <= Decimal("2.00")
    assert job["started"]["client"] == "action" and job["started"]["plan"] == plan["name"] and job["status"] == "done"
    assert plan["scenarios"] is None and sorted(plan["covers"]) == sorted(b.SCENARIOS)


def test_pr_74_step_5_the_status_on_the_head_commit(journey: Journey) -> None:
    seen = journey.need(4)
    done = seen["done"]
    assert lines(done) == [("pending", t.note("starting")), ("pending", RUNNING), ("failure", VERDICT)]
    assert {one["sha"] for one in done.statuses} == {seen["head"]} and done.code == 0
    assert t.forbidden_in(VERDICT) == [] and len(VERDICT) <= t.LIMIT


def test_pr_74_step_6_the_summary_behind_details(journey: Journey) -> None:
    import poisson_labs.words as words

    seen = journey.need(4)
    done, summary = seen["done"], seen["done"].summary
    comparison = journey.w.comparison(seen["job"]["name"])
    assert [summary.index(part) for part in t.PARTS] == sorted(summary.index(part) for part in t.PARTS)
    flat = re.sub(r"\s+", " ", summary)
    for line in words.verdict(comparison).lines:
        assert re.sub(r"\s+", " ", line.text) in flat.replace("`", ""), f"the verdict's line is missing: {line.text!r}"
    assert "This pull request reaches 1 agent and 3 tools. Of 8 scenarios: 3 reached, 5 not seen in recorded runs, 0 not known." in flat
    assert flat.count("5 scenarios were not seen to reach this change, in 195 conversations recorded 2026-11-03 to 2026-11-15.") == 1
    assert t.SAME_CONVERSATIONS.format(n=192) in flat and "8 of 8 scenarios" in flat
    assert "$1.92 of the $2.00 cap" in flat and "left out" not in flat and "scenario not run" not in flat
    assert "$3.84 of $40.00 spent by this workflow this month on this runner." in flat
    assert f"{t.STARTED_BY} · pull_request · run " in flat
    assert "poisson-prove sweep" in summary and "poisson-prove diff" in summary and "poisson-prove check" in summary
    assert t.OPEN_IT in summary
    for absent in ("agent/tools.py", s.KEY_VALUE, s.TOKEN, "Poisson Cloud", "worded by", "localhost"):
        assert absent not in summary, absent
    assert done.files()["summary.md"].decode("utf-8").strip() == summary.strip()


def test_pr_74_step_7_the_result_opens_on_the_developers_own_machine(journey: Journey) -> None:
    """Step 7: `poisson open` on the downloaded file prints a link on the developer's own machine,
    which serves the comparison apart from its own.

    The import is named as its manifest names it (OT114) and reached by its comparison's id,
    which cannot be this machine's."""
    import poisson_labs.words as words

    seen = journey.need(7)
    ran = seen["ran"]
    assert ran.returncode == 0, ran.stdout + ran.stderr
    port = seen["origin"].rsplit(":", 1)[1]
    assert re.search(rf"http://(127\.0\.0\.1|localhost):{port}/\S*", ran.stdout), f"no link to the change's page was printed: {ran.stdout!r}"
    assert seen["status"] == 200, f"no comparison named {seen['name']} on the developer's machine"
    served = seen["served"]
    assert (served["name"], served["id"]) == (seen["manifest_name"], seen["name"])
    assert words.status_line(served) == VERDICT
    assert served["started"] is None and served["imported"]["started_by"] == "action"
    assert seen["systems"] == [], "opening the file registered a system on the developer's machine"
    assert set(seen["hosts"]) <= {"127.0.0.1", "::1", "localhost"}
    assert seen["content"] == (404, "content_not_in_file")


def test_pr_74_step_8_a_runner_with_no_baseline_is_not_ready_and_yellow(journey: Journey) -> None:
    seen = journey.need(8)
    got = [(one["state"], one["description"]) for one in seen["statuses"] if one["context"] == s.CONTEXT]
    assert got[-1] == ("pending", t.note("no_baseline"))
    assert [j for j in seen["jobs"] if j["kind"] in ("compare", "baseline")] == [] and seen["done"].code == 0


def test_pr_74_step_9_a_docs_only_pull_request_is_green_at_no_spend(journey: Journey) -> None:
    seen = journey.need(9)
    assert lines(seen["done"]) == [("pending", t.note("starting")), ("success", t.none_seen(312, "2026-11-03", "2026-11-15"))]
    assert seen["new_jobs"] == 0, "a plan was started"
    assert "This pull request changes no file." in re.sub(r"\s+", " ", seen["done"].summary)


def test_pr_74_step_10_a_pull_request_that_raises_its_own_cap_runs_under_the_base_copy(journey: Journey) -> None:
    seen = journey.need(10)
    assert seen["plan"]["cap_usd"] == "2.00"
    assert lines(seen["done"])[1:] == [("pending", SMALLER_RUNNING), ("failure", SMALLER_VERDICT)]
    said = re.sub(r"\s+", " ", seen["done"].summary)
    assert t.ALSO_EDITS in said and said.count(t.left_out(5, 195, "2026-11-03", "2026-11-15")) == 1


def test_pr_74_step_11_a_fork_runs_only_when_a_maintainer_starts_it(journey: Journey) -> None:
    seen = journey.need(11)
    assert lines(seen["first"])[-1] == ("pending", t.note("fork"))
    assert seen["new_plans_before_the_manual_start"] == 0
    assert lines(seen["second"])[-1] == ("failure", SMALLER_VERDICT)
    assert {one["sha"] for one in seen["second"].statuses} == {seen["head"]}


def test_pr_74_step_12_a_second_commit_supersedes_the_running_check(journey: Journey) -> None:
    seen = journey.need(12)
    old = [(x["sha"], x["body"]["state"], x["body"]["description"]) for x in seen["old"]]
    assert old[-1] == (seen["first"], "pending", t.note("superseded")), old
    assert all(sha == seen["first"] for sha, _, _ in old)
    assert t.verdict_words_in(" ".join(d for _, _, d in old)) == [], "a verdict word on the first commit"
    assert seen["seconds"] <= 5.0
    assert seen["stopped_job"]["status"] == "stopped"
    assert lines(seen["done"])[-1] == ("failure", SMALLER_VERDICT) and {one["sha"] for one in seen["done"].statuses} == {seen["second"]}


def test_pr_74_step_13_typed_in_a_terminal_it_runs_nothing(journey: Journey) -> None:
    seen = journey.need(13)
    assert seen["done"].code == 2 and t.NOT_A_RUN in seen["done"].out
    assert seen["new"] == (0, 0, 0), f"(jobs, plans, statuses) made: {seen['new']}"


def test_pr_74_the_finish_statuses_and_calls(journey: Journey) -> None:
    seen = journey.need(14)
    w = journey.w
    for one in w.github.statuses:
        assert len(one["description"]) <= t.LIMIT
        assert re.fullmatch(re.escape(f"{s.SERVER_URL}/{s.REPOSITORY}/actions/runs/") + r"\d+/attempts/\d+", one["target_url"])
        assert one["context"] in (s.CONTEXT, s.BASELINE_CONTEXT)
    assert seen["other"] == [], "the stand-in GitHub received a call that is none of the three"
    assert all(x["path"].endswith(("/pulls/10", "/pulls/7")) for x in seen["pulls"])
    assert set(seen["hosts"]) <= {"127.0.0.1", "::1", "localhost"}


def test_pr_74_the_finish_the_months_count_is_what_the_jobs_report(journey: Journey) -> None:
    seen = journey.need(14)
    last = journey.need(12)["done"]
    told = re.search(r"\$([0-9.]+) of \$40\.00 spent by this workflow this month on this runner\.", last.summary)
    assert told, "the last check's summary has no month's line"
    assert Decimal(told.group(1)) == seen["spent"], f"the summary says ${told.group(1)}; the jobs report ${seen['spent']}"


def test_pr_74_the_finish_no_token_and_no_key_anywhere(journey: Journey) -> None:
    seen = journey.need(14)
    left: dict[str, bytes | str] = dict(seen["files"])
    left["statuses"] = json.dumps([x["body"] for x in journey.w.github.calls("status")])
    left["output"] = "\n".join(journey.outputs)
    for what, text in (("the made-up token", s.TOKEN), ("the planted key value", s.KEY_VALUE), ("the server's token", journey.w.backend.token)):
        assert s.holding(left, text) == [], f"{what} is in {s.holding(left, text)}"


# ---------------------------------------------------------------- PR.75

def test_pr_75_after_the_journey_the_workspace_is_clean(journey: Journey) -> None:
    assert journey.need(14)["porcelain"] == ""


def test_pr_75_no_git_command_that_writes_was_run_in_the_workspace(journey: Journey) -> None:
    ran = journey.need(14)["git"]
    verbs = [s.git_verb(argv) for argv in ran]
    assert len(verbs) > 20, "the git wrapper's log is all but empty: the run did not use git on its PATH"
    assert set(verbs) <= set(s.GIT_READS), f"git commands outside the read-only list: {sorted({str(v) for v in verbs} - set(s.GIT_READS))}"
    assert not [argv for argv in ran if s.git_verb(argv) in s.GIT_WRITES]
    assert not [argv for argv in ran if "--hard" in argv or "-f" in argv or "--force" in argv]
