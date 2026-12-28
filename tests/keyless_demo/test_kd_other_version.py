"""A demo folder whose recorded replies are not on this machine any more.

The lab holds the replies of one version of the demo, the one it is installed with. A person who
ran the demo and then upgraded has a folder an earlier version laid (or, after a downgrade, a
later one). Its record is not the installed demo's, so nothing in it can be replayed. It is not
an ordinary agent for that: a plan made there would go from a free replay to a run that calls a
model. So a plan of any kind there is not ready, says that this was the demo and how to get a
free one, lists no key and starts nothing, and `poisson demo` says where the folder is and gives
commands that work as they are printed. The folder is never written or removed by the lab.

A person who wants the agent as their own deletes the demo's record: the folder is an ordinary
system from then on.

The upgrade is a real one here: the demo is laid with one version of the fixture's wheel
installed, and the next version is put in its place. Live runs go to a scripted provider on
loopback with a made-up word for a key, so nothing calls a model and nothing is spent.
"""

from __future__ import annotations

import importlib
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import kd_demo as kd
import poisson_labs
import kd_support as s
from kd_world import PLAIN_KEY
from test_kd_live_edit import RECORDED_BASELINE, model_calls, own_edit, provider_for
from test_kd_look_stays import env_of, lab_home, look, lookers, run_through, staying, system_of  # noqa: F401 - `lookers` and `staying` are fixtures

EARLIER, LATER = "0.0.9", "99.0.0"
KEY = "OPENAI_API_KEY"

WAS_THE_DEMO = ("This was the demo, and its recorded replies are not on this machine any more. For a fresh demo, which is free, run "
                "`poisson demo`. To run this agent live as your own instead, delete .poisson/lab/demo.json in its folder: each run then "
                "calls a model and costs money, and asks you before it starts.")
NOT_LAID_AGAIN = ("The demo is already on this machine, laid down by {which} version of it, so nothing was written. `poisson demo` says "
                  "where it is and how to get a fresh one, which is free. Or use a folder of your own with poisson --dir FOLDER.")
OF_ANOTHER = ("This folder is from {which} version of the demo. Its recorded replies are not on this machine any more, so it cannot be "
              "played again. Nothing in it was changed.")
NOT_THE_DEMO_NOW = "This folder has the demo's name and is not the demo. Nothing in it was changed."
OLD_SERVER = "The lab's local server is still running from another version of Poisson Labs. Stop it, then run the demo again:"
OLD, NOW = "0.0.1", poisson_labs.__version__
MOVED = f"The lab's server was still version {OLD}. It now runs {NOW}."
LEFT = f"The lab's server is still version {OLD} and a run is going on. When the run ends: poisson down, then poisson up."
#: The command run from an environment that `uvx` made for it alone.
UNINSTALLED = "import sys; from poisson_labs import _tools, cli; _tools.ephemeral = lambda *_: True; sys.exit(cli.main(sys.argv[1:]))"
KEEPS = "What you ran in it stays in it. The dashboard shows those conversations only while the folder has the name it has now."
ASIDE = "For a fresh demo, which is free, rename the folder and run the demo again:"


# ---------------------------------------------------------------- an upgrade


@pytest.fixture(scope="module")
def earlier_demo(tmp_path_factory: pytest.TempPathFactory) -> Any:
    import kd_wheel

    return kd_wheel.build(tmp_path_factory.mktemp("earlier-demo"), version=EARLIER)


@pytest.fixture(scope="module")
def later_demo(tmp_path_factory: pytest.TempPathFactory) -> Any:
    import kd_wheel

    return kd_wheel.build(tmp_path_factory.mktemp("later-demo"), version=LATER)


def swap(world: Any, demo: Any) -> None:
    """Install another version of the demo in place of the one the world has."""
    old = str(world.demo.site)
    os.environ["PYTHONPATH"] = os.environ["PYTHONPATH"].replace(old, str(demo.site))
    sys.path[:] = [str(demo.site) if path == old else path for path in sys.path]
    world._undo.append(lambda: sys.path.remove(str(demo.site)) if str(demo.site) in sys.path else None)
    world.demo = demo
    importlib.invalidate_caches()


@pytest.fixture
def old(worlds: Any, earlier_demo: Any) -> Any:
    """The demo laid by the earlier version, nothing run yet."""
    world = worlds(demo=earlier_demo)
    s.lab(s.DEMO)
    world.lay()
    return world


def kept(folder: Path) -> dict[str, str]:
    return s.tree(folder)


def told(plan: dict) -> None:
    """A plan that says this was the demo, and gives nothing that leads to a paid run."""
    assert plan["ready"] is False, "a plan of a folder that was the demo is ready"
    assert plan["not_ready"]["reason"] == "no_recording" and plan["not_ready"]["sentence"] == WAS_THE_DEMO, plan["not_ready"]
    assert plan["not_ready"]["next"] == "poisson demo", plan["not_ready"]
    assert plan["keys"] == [] and (plan.get("hosts") or []) == [] and (plan.get("says") or []) == [], (plan["keys"], plan.get("hosts"), plan.get("says"))
    assert plan["estimate_usd"] is None, plan["estimate_usd"]


def older_server(monkeypatch: pytest.MonkeyPatch) -> None:
    """The local server of before the upgrade, still running: it knows nothing of folders that
    were the demo. The commands a person types are the new version's."""
    monkeypatch.setattr(s.lab(s.DEMO), "held", lambda plan, folder: plan, raising=False)


# ---------------------------------------------------------------- a plan, of every kind


def pin_of(world: Any, job: dict) -> dict:
    row = next(r for r in world.rows(job["name"]) if r["outcome"] == "resolved")
    return {"run": world.job_file(job["name"])["runs"][0]["name"], "scenario": row["config"]["scenario"], "seed": int(row["seed"])}


BODIES: dict[str, dict] = {
    "smoke": {"kind": "smoke"},
    "baseline": {"kind": "baseline"},
    "compare": {"kind": "compare"},
    "the smaller compare": {"kind": "compare", "all": False},
    "compare another model": {"kind": "compare", "arm": {"kind": "model", "model": "gpt-4.1"}},
    "compare a commit": {"kind": "compare", "arm": {"kind": "ref", "ref": "HEAD"}},
    "fix": {"kind": "fix", "max_mde": "0.20"},
    "experiment": {"kind": "experiment", "max_mde": "0.20",
                   "arms": {"a": {"kind": "working_tree"}, "b": {"kind": "model", "model": "gpt-4.1"}}},
    "pin": {"kind": "pin"},
}


@pytest.mark.server
@pytest.mark.parametrize("what", list(BODIES))
def test_no_plan_of_a_folder_that_was_the_demo_is_ready(old: Any, fixture_demo: Any, what: str) -> None:
    """With the key a live run needs found, so that nothing else would hold the plan back: the
    plan says that this was the demo and what gives a free one, and it can start nothing."""
    provider = provider_for(old)
    _, job = old.done("smoke")
    old.done("baseline")
    swap(old, fixture_demo)
    old._setenv(KEY, PLAIN_KEY)
    body = dict(BODIES[what])
    if what == "pin":
        body["pin_of"] = pin_of(old, job)
    before, jobs = kept(old.folder), len(old.jobs())
    plan = old.planned(body.pop("kind"), cap_usd="5.00", **body)
    told(plan)
    assert old.api.get(f"/plans/{plan['name']}").must_be(200).json["ready"] is False
    refused = old.start(plan["name"])
    assert refused.status == 409 and refused.json["sentence"] == WAS_THE_DEMO, (refused.status, refused.json)
    assert len(old.jobs()) == jobs and model_calls(provider) == 0
    assert kept(old.folder) == before, s.moved(before, kept(old.folder))


@pytest.mark.server
@pytest.mark.parametrize("state", ["a later version laid it", "the person edited it", "it was renamed", "no version is installed",
                                   "the person made the demo's name their own"])
def test_it_holds_in_every_state_the_folder_can_be_in(worlds: Any, earlier_demo: Any, later_demo: Any, fixture_demo: Any, state: str) -> None:
    world = worlds(demo=later_demo if state.startswith("a later") else earlier_demo)
    world.lay()
    provider_for(world)
    if state == "the person edited it":
        own_edit(world)
    if state == "no version is installed":
        os.environ["PYTHONPATH"] = os.pathsep.join(p for p in os.environ["PYTHONPATH"].split(os.pathsep) if p != str(world.demo.site))
        sys.path.remove(str(world.demo.site))
        importlib.invalidate_caches()
        assert s.lab(s.DEMO).installed() is None
    else:
        swap(world, fixture_demo)
    world._setenv(KEY, PLAIN_KEY)
    if state in ("it was renamed", "the person made the demo's name their own"):
        moved = world.folder.with_name("my-agent")
        world.folder.rename(moved)
        (world.home / "systems" / f"{world.sys}.json").unlink()
        text = (moved / "poisson.toml").read_text(encoding="utf-8")
        if state != "it was renamed":
            text = text.replace(f'"{world.sys}"', '"my-agent"').replace(f"[depends.{world.sys}]", "[depends.my-agent]").replace(f'"{world.sys}:', '"my-agent:')
            (moved / "poisson.toml").write_text(text, encoding="utf-8")
        world.sys, world.folder = world.api.post("/systems", {"dir": str(moved)}).must_be(201).json["name"], moved
        world.accept(text)
    told(world.planned("smoke", cap_usd="5.00"))


@pytest.mark.server
def test_a_plan_made_before_the_upgrade_is_told_the_same_and_plays_nothing(old: Any, fixture_demo: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A free plan made and not started before the upgrade. Read again, alone or in the list, it
    is not ready any more and says why. A start sent all the same, as a page left open sends it,
    makes a job that ends failed and says the same, with no gateway started and no key read."""
    from test_kd_no_place_asked import NO_RECORDING, gateways, keys_read

    plan = old.planned("baseline")
    assert plan["ready"] is True, plan["not_ready"]
    swap(old, fixture_demo)
    told(old.api.get(f"/plans/{plan['name']}").must_be(200).json)
    told(next(one for one in old.api.items(f"/systems/{old.sys}/plans") if one["name"] == plan["name"]))
    seen, read = gateways(monkeypatch), keys_read(monkeypatch)
    job = old.wait(old.start(plan["name"]).must_be(202).json["name"])
    assert job["status"] == "failed" and old.job_file(job["name"])["failed"]["reason"] == "no_recording", job
    last = old.log(job["name"])[-1]
    assert NO_RECORDING in last and last.endswith(WAS_THE_DEMO), last
    assert seen == [] and read == []


@pytest.mark.server
def test_a_live_plan_of_the_persons_edit_made_before_the_upgrade_starts_nothing(old: Any, fixture_demo: Any) -> None:
    provider = provider_for(old)
    own_edit(old)
    old._setenv(KEY, PLAIN_KEY)
    plan = old.planned("smoke", cap_usd="5.00")
    assert plan["ready"] is True and s.REPLAYS not in plan["says"], (plan["not_ready"], plan["says"])
    swap(old, fixture_demo)
    told(old.api.get(f"/plans/{plan['name']}").must_be(200).json)
    refused = old.start(plan["name"])
    assert refused.status == 409 and refused.json["sentence"] == WAS_THE_DEMO, (refused.status, refused.json)
    assert old.jobs() == [] and model_calls(provider) == 0


@pytest.mark.server
def test_the_folder_a_plan_was_revised_in_is_told_the_same(old: Any, fixture_demo: Any) -> None:
    plan = old.planned("baseline")
    swap(old, fixture_demo)
    old._setenv(KEY, PLAIN_KEY)
    told(old.api.post(f"/plans/{plan['name']}/revise", {}).must_be(201).json)


@pytest.mark.server
def test_a_replay_of_the_persons_own_recording_still_plays(old: Any, fixture_demo: Any) -> None:
    """Replies the person recorded themselves are in the lab's home, not in the demo's package:
    they are still on this machine, and a replay of them is free."""
    provider = provider_for(old)
    old.done("baseline")
    own_edit(old)
    old._setenv(KEY, PLAIN_KEY)
    _, recorded = old.done("smoke", cap_usd="5.00", record=True)
    swap(old, fixture_demo)
    calls = model_calls(provider)
    scenario = old.rows(recorded["name"])[0]["config"]["scenario"]
    plan = old.planned("compare", arm={"kind": "replay"}, recording=recorded["name"], scenarios=[scenario])
    assert (plan["not_ready"] or {}).get("sentence") != WAS_THE_DEMO and s.REPLAYS in plan["says"], (plan["not_ready"], plan["says"])
    assert model_calls(provider) == calls


# ---------------------------------------------------------------- the agent as the person's own


@pytest.mark.server
def test_with_the_record_deleted_it_runs_live_once_a_person_starts_it(old: Any, fixture_demo: Any) -> None:
    """The way the sentence gives: with the demo's record deleted the folder is an ordinary
    system. Its plan does not say it replays, names the key and the host, and calls nothing until
    it is started."""
    provider = provider_for(old)
    swap(old, fixture_demo)
    old._setenv(KEY, PLAIN_KEY)
    before = old.planned("smoke", cap_usd="5.00")
    told(before)
    (old.folder / ".poisson" / "lab" / "demo.json").unlink()
    assert old.api.get(f"/plans/{before['name']}").must_be(200).json["ready"] is True, "a plan made before the record was deleted is held for good"
    plan = old.planned("smoke", cap_usd="5.00")
    assert plan["ready"] is True, plan["not_ready"]
    assert s.REPLAYS not in plan["says"] and [one["name"] for one in plan["keys"]] == [KEY] and plan["hosts"]
    assert model_calls(provider) == 0 and old.jobs() == []
    job = old.wait(old.start(plan["name"]).must_be(202).json["name"])
    assert job["status"] == "done" and model_calls(provider) > 0, (job, old.log(job["name"]))


# ---------------------------------------------------------------- what was run stays readable


@pytest.mark.server
def test_the_runs_made_before_the_upgrade_read_as_before(old: Any, fixture_demo: Any) -> None:
    old.done("baseline")
    plan, job = old.done("compare")
    name = job["result"]["name"]

    def read() -> list[Any]:
        return [sorted(one["name"] for one in old.api.items(f"/systems/{old.sys}/{what}")) for what in ("runs", "comparisons")] + [
            [one["status"] for one in old.jobs()], {k: v for k, v in old.comparison(name).items() if k != "demo"}, old.pairs(name), old.log(job["name"]),
            old.api.get(f"/plans/{plan['name']}").must_be(200).json]

    before = read()
    swap(old, fixture_demo)
    assert read() == before
    assert before[4], "the comparison has no conversations to read"


# ---------------------------------------------------------------- the chat, the terminal, the coding agent's tool


@pytest.fixture(params=["this version's server", "the server of before the upgrade"])
def upgraded(request: pytest.FixtureRequest, old: Any, fixture_demo: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """The upgrade done, with a key at hand and a live run possible, on a server of this version
    or on the one still running from before."""
    old.provider = provider_for(old)
    swap(old, fixture_demo)
    old._setenv(KEY, PLAIN_KEY)
    if request.param.startswith("the server of before"):
        older_server(monkeypatch)
        assert old.planned("smoke", cap_usd="5.00")["ready"] is True, "the older server would not run this live: the test shows nothing"
    return old


@pytest.mark.chat
def test_the_chat_says_so_and_asks_nothing(upgraded: Any) -> None:
    term = upgraded.terminal()
    try:
        assert term.until("poisson", 60)
        at = term.type("/plan smoke")
        assert term.until(re.compile(r"before it starts\.|" + re.escape(s.RUN_IT)), 30, after=at), term.text[-2000:]
        said = term.flat[at:]
        assert WAS_THE_DEMO in said and "not ready" in said, said
        assert s.RUN_IT not in said and KEY not in said, said
        term.type("/exit")
    finally:
        term.end(30)
    assert upgraded.jobs() == [] and model_calls(upgraded.provider) == 0


@pytest.mark.chat
def test_approve_says_so_and_asks_nothing(upgraded: Any) -> None:
    plan = upgraded.planned("smoke", cap_usd="5.00")
    term = upgraded.terminal("approve", plan["name"])
    assert term.end(90) == 1, term.text[-2000:]
    said = term.flat
    assert WAS_THE_DEMO in said and s.RUN_IT not in term.text and KEY not in said, said
    assert upgraded.jobs() == [] and model_calls(upgraded.provider) == 0


@pytest.mark.chat
def test_the_coding_agents_tool_says_so(upgraded: Any) -> None:
    text, held = upgraded.mcp("plan", {"kind": "smoke", "cap_usd": "5.00"})
    assert held["result"] == "not_ready", held
    lines = [line for line in held["answer"]["lines"] if line.get("about") == "not_ready"]
    assert [(line["sentence"], line["next"]) for line in lines] == [(WAS_THE_DEMO, "poisson demo")], held["answer"]
    assert KEY not in text and KEY not in json.dumps(held), "a key is named to the coding agent"
    assert upgraded.jobs() == []


@pytest.mark.server
def test_the_dashboard_is_given_the_same_and_its_start_starts_nothing(old: Any, fixture_demo: Any) -> None:
    provider = provider_for(old)
    swap(old, fixture_demo)
    old._setenv(KEY, PLAIN_KEY)
    body = {"kind": "smoke", "where": "this_machine", "cap_usd": "5.00"}
    cookie = old.lab.cookie()

    def page(method: str, path: str, sent: Any = None) -> Any:
        return old.lab.as_dashboard(method, path, cookie, sent, **{"Idempotency-Key": secrets.token_hex(8), "Origin": old.lab.origin,
                                                                   "X-Poisson-Client": "dashboard"})

    shown = page("POST", f"/systems/{old.sys}/plans", {**body, "preview": True})
    assert shown.status == 200, shown
    told(shown.json)
    made = page("POST", f"/systems/{old.sys}/plans", body)
    assert made.status == 201, made
    told(page("GET", f"/plans/{made.json['name']}").json)
    pressed = page("POST", f"/plans/{made.json['name']}/start", {})
    assert pressed.status == 409 and pressed.json["sentence"] == WAS_THE_DEMO, (pressed.status, pressed.json)
    assert old.jobs() == [] and model_calls(provider) == 0


# ---------------------------------------------------------------- the demo asked for again, through the server


@pytest.mark.git
@pytest.mark.parametrize("where", ["beside it", "in another folder"])
def test_the_demo_is_not_laid_again_and_the_refusal_says_what_does_it(old: Any, fixture_demo: Any, where: str) -> None:
    """The chat's first choice asks the server for the demo. Beside the old folder, or in another
    one while the old one is there, nothing is written and the refusal names `poisson demo`."""
    swap(old, fixture_demo)
    at = old.work if where == "beside it" else old.tmp.parent / "somewhere"
    at.mkdir(exist_ok=True)
    before = kept(old.work)
    reply = old.lay_reply(at)
    assert reply.status == 409 and reply.json["sentence"] == NOT_LAID_AGAIN.format(which="an earlier"), reply.json
    assert kept(old.work) == before and (where == "beside it" or list(at.iterdir()) == [])


# ---------------------------------------------------------------- `poisson demo`


class Machine:
    """A person's machine with the demo of one version laid in `projects`, then upgraded."""

    def __init__(self, looker: Any, demo: Any, upgrade: Any) -> None:
        self.looker, self.before, self.after = looker, demo, upgrade
        looker.demo = demo
        self.cwd = looker.tmp / "my projects"
        self.cwd.mkdir()
        self.name = system_of(demo)
        self.folder = self.cwd / self.name

    def laid(self, *, through: bool = False) -> Machine:
        from test_kd_look_stays import down

        env = env_of(self.looker)
        if through:
            run_through(self.looker, cwd=self.cwd)
            down(self.looker, env)
        else:
            code = ("import json, sys; from poisson_labs.server import client; lab = client.started('cli'); "
                    "r = lab.post('/systems', {'demo': True, 'dir': sys.argv[1]}); sys.exit(0 if r.status == 201 else str(r.body))")
            subprocess.run([sys.executable, "-c", code, str(self.cwd)], env=env, check=True, timeout=120)
            down(self.looker, env)
        self.looker.demo = self.after
        return self

    def demo(self, cwd: Path | None = None) -> Any:
        return self.looker.run("--demo", cwd=cwd or self.cwd, env=env_of(self.looker))

    def left_running(self, version: str = OLD, *, lock: bool = True) -> None:
        """The server of another version of the lab, and of the demo it came with, left running.
        One of 0.1.2 or earlier takes no `lock` on its home."""
        lab = self.looker.tmp / "another-lab"
        shutil.copytree(Path(s.lab_src()) / "poisson_labs", lab / "poisson_labs", ignore=shutil.ignore_patterns("__pycache__"))
        file = lab / "poisson_labs" / "__init__.py"
        text, n = re.subn(r'(?m)^__version__ = ".*"$', f'__version__ = "{version}"', file.read_text(encoding="utf-8"))
        assert n == 1
        file.write_text(text, encoding="utf-8")
        if not lock:
            with (lab / "poisson_labs" / "server" / "_files.py").open("a", encoding="utf-8") as more:
                more.write("\n\ndef take_home(home):\n    return None\n")
        env = env_of(self.looker)
        env["PYTHONPATH"] = env["PYTHONPATH"].replace(str(s.lab_src()), str(lab)).replace(str(self.after.site), str(self.before.site))
        subprocess.run([sys.executable, "-m", "poisson_labs", "up"], cwd=self.looker.tmp, env=env, check=True, capture_output=True, timeout=60)

    def _lab(self) -> Any:
        from poisson_labs.server import client

        lab = client.find("cli", home=lab_home(self.looker))
        assert lab is not None, "no server is up"
        return lab

    def version(self) -> str:
        """The version of the lab whose server is running."""
        return str(self._lab().get("/contract").body["backend"]["version"])

    def run_started(self) -> str:
        """The demo's first run, started on the server that is running: the job's name."""
        lab = self._lab()
        plan = lab.post(f"/systems/{self.name}/plans", {"kind": "baseline", "where": "this_machine"})
        assert plan.ok and plan.body["ready"], plan.body
        job = lab.post(f"/plans/{plan.body['name']}/start", lab.decided_by())
        assert job.ok, job.body
        return str(job.body["name"])

    def job(self, name: str) -> dict[str, Any]:
        return dict(self._lab().get(f"/jobs/{name}").body)

    def comparisons(self) -> dict[str, int]:
        """Each comparison the server lists, with how many of its conversations it shows."""
        from poisson_labs.server import client

        lab = client.find("cli", home=lab_home(self.looker))
        assert lab is not None, "no server is up"
        listed = [one["name"] for one in lab.get(f"/systems/{self.name}/comparisons").body["items"]]
        return {name: len(lab.get(f"/comparisons/{name}/rows").body["items"]) for name in listed}

    def sweeps(self) -> int:
        return len(self.looker.sweeps(dry=False))


@pytest.fixture
def machine(staying: Any, earlier_demo: Any, fixture_demo: Any) -> Iterator[Any]:  # noqa: F811
    yield Machine(staying(), earlier_demo, fixture_demo)


def flat(done: Any) -> str:
    """What was printed, with a sentence that goes over a line's end as one."""
    return " ".join(done.out.split())


def commands(out: str) -> list[str]:
    """The lines printed to be typed: four spaces in, and a program's name first."""
    return [line.strip() for line in out.splitlines() if line.startswith("    ") and line.split()[0] in ("mv", "poisson")]


def after_down(machine: Machine, lines: list[str]) -> list[str]:
    """`poisson down`, typed where it is printed, and the lines that are left."""
    from test_kd_look_stays import down

    assert lines.count("poisson down") == 1 and lines.index("poisson down") == len(lines) - 2, lines
    down(machine.looker, env_of(machine.looker))
    return [line for line in lines if line != "poisson down"]


def typed(machine: Machine, lines: list[str], cwd: Path) -> Any:
    """What was printed, typed as it was printed, in the folder the person is in."""
    assert [line.split()[0] for line in lines] == ["mv", "poisson"] and lines[1] == "poisson demo", lines
    subprocess.run(["/bin/sh", "-c", lines[0]], cwd=str(cwd), check=True, timeout=30)
    return machine.demo(cwd)


def refused(done: Any, machine: Machine, said: str, folder: Path | None = None) -> list[str]:
    lines = [line.strip() for line in done.out.splitlines()]
    assert done.code == 1, done.text[-1500:]
    assert said in lines and KEEPS in lines and ASIDE in lines, done.out[-1500:]
    assert look().ELSEWHERE not in lines and str(folder or machine.folder) in done.out
    assert s.RUN_IT not in done.out and not [line for line in lines if kd.HEADING.match(line)]
    return commands(done.out)


def whole_demo(done: Any) -> None:
    assert done.code == 0, done.text[-2500:]
    shown = kd.Shown(done.out)
    assert sorted(shown.steps) == [1, 2, 3, 4, 5, 6] and "WORSE" in shown.flat(6), shown.headings


@pytest.mark.chat
@pytest.mark.parametrize("where", ["beside it", "inside it", "in another folder"])
def test_the_command_says_whose_folder_it_is_and_its_commands_work(machine: Any, where: str) -> None:
    """`poisson demo` after the upgrade says that the folder is from an earlier version, where it
    is, and what gives a fresh demo. The two commands, typed as printed from the folder the
    person is in, end in a whole demo. The old folder is as it was, under its new name."""
    machine.laid()
    (machine.folder / "notes of mine.txt").write_text("worked here\n", encoding="utf-8")
    cwd = {"beside it": machine.cwd, "inside it": machine.folder, "in another folder": machine.looker.tmp / "another"}[where]
    cwd.mkdir(exist_ok=True)
    before, sweeps = kept(machine.folder), machine.sweeps()
    lines = refused(machine.demo(cwd), machine, OF_ANOTHER.format(which="an earlier"))
    assert kept(machine.folder) == before and machine.sweeps() == sweeps
    aside = Path(shlex.split(lines[0])[2])
    if where == "inside it":
        subprocess.run(["/bin/sh", "-c", lines[0]], cwd=str(cwd), check=True, timeout=30)
        done = machine.demo(aside)                      # the shell is still in the folder, under its new name
    else:
        done = typed(machine, lines, cwd)
    whole_demo(done)
    assert kept(aside) == before, s.moved(before, kept(aside))
    fresh = (cwd if where == "in another folder" else machine.cwd) / machine.name
    assert s.read_json(fresh / ".poisson" / "lab" / "demo.json")["version"] == machine.after.version


@pytest.mark.chat
def test_a_demo_played_before_the_upgrade_is_not_shown_as_this_ones(machine: Any) -> None:
    """Both runs done before the upgrade: the command shows no old result as the demo's, and what
    it prints leads to a fresh one."""
    machine.laid(through=True)
    lines = refused(machine.demo(), machine, OF_ANOTHER.format(which="an earlier"))
    old = machine.comparisons()
    assert len(old) == 1 and min(old.values()) > 0, old
    aside = Path(shlex.split(lines[0])[2])
    whole_demo(typed(machine, lines, machine.cwd))
    # What the command said of the conversations: they leave the dashboard with the folder's name,
    # their result stays listed, and with the name back they are there again.
    name = next(iter(old))
    now = machine.comparisons()
    assert len(now) == 2 and now[name] == 0, now
    machine.folder.rename(machine.cwd / "fresh")
    aside.rename(machine.folder)
    assert machine.comparisons()[name] == old[name]


@pytest.mark.chat
@pytest.mark.parametrize("folder", ["the earlier demo is there", "no demo is there"])
def test_a_server_left_running_from_before_the_upgrade_is_stopped_first(machine: Any, folder: str) -> None:
    """That server would lay the demo it was started with, whose replies this version has not. The
    command stops it and starts it again as this version, as `poisson up` does, and says so."""
    if folder.startswith("the earlier"):
        machine.laid()
        machine.left_running()
        first = machine.demo()
        assert MOVED in flat(first), first.text[-1500:]
        lines = refused(first, machine, OF_ANOTHER.format(which="an earlier"))
        assert machine.version() == NOW
        done = typed(machine, lines, machine.cwd)
        assert "still version" not in flat(done), "the server was moved once"
    else:
        machine.looker.demo = machine.after
        machine.left_running()
        done = machine.demo()
        assert MOVED in flat(done), done.text[-1500:]
        assert machine.version() == NOW
        assert s.read_json(machine.folder / ".poisson" / "lab" / "demo.json")["version"] == machine.after.version
    whole_demo(done)


@pytest.mark.chat
def test_with_a_run_going_on_that_server_is_left_and_nobody_is_told_to_stop_it(machine: Any) -> None:
    from test_kd_look_stays import slowed

    machine.laid()
    machine.left_running()
    slowed(machine.looker, True)
    job = machine.run_started()
    first = machine.demo()
    assert first.code == 1 and LEFT in first.out.splitlines(), first.text[-1500:]
    assert commands(first.out) == ["poisson demo"] and OLD_SERVER not in first.out
    assert machine.version() == OLD and machine.job(job)["status"] in ("queued", "running"), "the run was stopped"
    slowed(machine.looker, False)
    s.until(lambda: machine.job(job)["status"] == "done", 120)
    again = machine.demo()
    assert MOVED in flat(again) and machine.version() == NOW, again.text[-1500:]


@pytest.mark.chat
@pytest.mark.parametrize("why", ["it holds no lock", "nothing is installed", "it is a later version's"])
def test_a_server_the_demo_does_not_move_is_named_with_the_command_that_stops_it(machine: Any, why: str) -> None:
    """A server of 0.1.2 or earlier does not say that it holds its home. A command that leaves
    nothing installed does not put its own server in the place of a person's. And only a newer lab
    moves an older server."""
    other = "99.0.0" if why.startswith("it is a later") else OLD
    machine.looker.demo = machine.after
    machine.left_running(other, lock=why != "it holds no lock")
    if why == "nothing is installed":
        machine.looker.argv = lambda *args: [sys.executable, "-c", UNINSTALLED, "look", *args]
    first = machine.demo()
    assert first.code == 1 and OLD_SERVER in first.out.splitlines(), first.text[-1500:]
    assert machine.version() == other and not machine.folder.exists(), "the other version's server laid its own demo"
    lines = [line.strip() for line in first.out.splitlines()]
    assert lines[lines.index(OLD_SERVER) + 1:] == ["poisson down", "then the command you just ran, again" if why == "nothing is installed" else "poisson demo"]
    if why != "nothing is installed":
        assert after_down(machine, commands(first.out)) == ["poisson demo"]
        whole_demo(machine.demo())


@pytest.mark.chat
def test_the_new_name_is_one_that_is_free(machine: Any) -> None:
    machine.laid()
    first = Path(shlex.split(refused(machine.demo(), machine, OF_ANOTHER.format(which="an earlier"))[0])[2])
    first.mkdir()
    (first / "kept.txt").write_text("an older one\n", encoding="utf-8")
    lines = refused(machine.demo(), machine, OF_ANOTHER.format(which="an earlier"))
    second = Path(shlex.split(lines[0])[2])
    assert second != first and not second.exists()
    whole_demo(typed(machine, lines, machine.cwd))
    assert (first / "kept.txt").is_file() and (second / "poisson.toml").is_file()


@pytest.mark.chat
def test_the_old_folder_deleted_by_hand_the_demo_is_laid_afresh(machine: Any) -> None:
    machine.laid()
    shutil.rmtree(machine.folder)
    whole_demo(machine.demo())


@pytest.mark.chat
def test_a_folder_a_later_version_laid_is_not_called_an_earlier_one(staying: Any, later_demo: Any, fixture_demo: Any) -> None:  # noqa: F811
    machine = Machine(staying(), later_demo, fixture_demo).laid()
    refused(machine.demo(), machine, OF_ANOTHER.format(which="a later"))


@pytest.mark.chat
def test_a_folder_made_the_persons_own_is_not_called_another_folder(machine: Any) -> None:
    """The demo's record deleted, as the plan's sentence says: the folder is not the demo any
    more, and `poisson demo` beside it says that and gives the same two commands."""
    machine.laid()
    (machine.folder / ".poisson" / "lab" / "demo.json").unlink()
    before = kept(machine.folder)
    lines = refused(machine.demo(), machine, NOT_THE_DEMO_NOW)
    assert kept(machine.folder) == before
    whole_demo(typed(machine, lines, machine.cwd))


def test_the_live_edits_sentence_is_not_this_one() -> None:
    """The sentence of an edited demo of this version tells the person to set a key. This one is
    of a folder no reply is left for, and names no key."""
    assert KEY not in WAS_THE_DEMO and s.EDITED != WAS_THE_DEMO and RECORDED_BASELINE not in WAS_THE_DEMO
