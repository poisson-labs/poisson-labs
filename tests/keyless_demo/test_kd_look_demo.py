"""The demo through the look, as a throwaway (KD.47 to KD.49).

`poisson look --demo --work FOLDER` is `poisson demo --work FOLDER`: the six steps, run at a
pseudo-terminal as a person runs the command their coding agent handed them, with the fixture
demo installed (`fixture/demo`), this folder's stand-in Prove, the network made to raise and no
key variable set. Nothing is called and nothing is spent.

The command asks nothing: its two runs replay recorded replies for $0 with no key, and it starts
them itself (`test_kd_demo_yes.py` holds where it still asks). So where a test must look at the
machine between two steps, the command is held just before it asks its server for a plan, and
let go again.

The verdict and the counts are read back from the documents the stand-in Prove printed for that
very run, which it keeps outside the look's temporary folder.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
from pathlib import Path
from typing import Any

import pytest

import f11_format as fmt
import kd_demo as kd
import kd_look as lk
import kd_support as s

samples, lookers = lk.make_fixtures()


class Demo:
    """One `poisson look --demo` at a terminal, in an empty folder of its own."""

    def __init__(self, looker: Any, *, work: bool = True, env: dict | None = None, shell: str | None = None) -> None:
        self.looker = looker
        self.cwd = looker.tmp / "elsewhere"
        self.cwd.mkdir(exist_ok=True)
        self.work = looker.tmp / "work" if work else None
        self.machine = lk.machine(looker)
        args = ["--demo", *(["--work", str(self.work)] if work else [])]
        self.term = looker.terminal(*args, cwd=self.cwd, env=env or looker.env(netoff=True), shell=shell)

    def held(self, k: int, seconds: float = 120.0) -> None:
        """Wait until the command is about to ask for its k-th plan (see `held_before`)."""
        mark = self.looker.control / f"held-{k}"
        lk.drain_until(self.term, lambda: mark.exists() or self.term.child.poll() is not None, seconds)
        assert mark.exists(), f"the command ended before it asked for plan {k}:\n{self.term.text[-2500:]}"
        self.term.until("\x00never\x00", 0.5)

    def removed(self, seconds: float = 180.0) -> None:
        """Wait until the command says its folder is removed: it has run to its end."""
        lk.unasked(self.term, lambda: s.REMOVED in self.term.flat or self.term.child.poll() is not None, seconds)
        self.term.until(s.REMOVED, 5)
        assert s.REMOVED in self.term.flat, f"the command ended without removing its folder:\n{self.text[-2500:]}"

    def let_go(self, k: int) -> None:
        (self.looker.control / f"hold-{k}").unlink(missing_ok=True)

    def step(self, number: int, seconds: float = 120.0) -> None:
        mark = f"{number} of 6 ──"
        lk.unasked(self.term, lambda: mark in self.term.flat or self.term.child.poll() is not None, seconds)
        assert mark in self.term.flat, f"step {number} was not reached:\n{self.term.text[-2500:]}"

    def shown(self) -> Any:
        return kd.Shown(self.text)

    def end(self, seconds: float = 120.0) -> int | None:
        return self.term.end(seconds)

    @property
    def text(self) -> str:
        return self.term.text

    def lines(self) -> list[str]:
        return [line.strip() for line in self.text.splitlines() if line.strip()]

    def folder(self) -> Path:
        """Where the demo was laid: the one folder under `<work>` that holds a demo record."""
        root = self.work if self.work is not None else self.default_work()
        found = [p.parent.parent.parent for p in root.glob("*/.poisson/lab/demo.json")]
        assert len(found) == 1, f"the demo is laid once under {root}: {found}"
        return found[0]

    def default_work(self) -> Path:
        made = [n for n in os.listdir(self.looker.temp) if n not in self.machine["temp"]]
        assert len(made) == 1, f"the look made {made} under the temporary folder"
        return self.looker.temp / made[0]


def expected(demo_built: Any) -> dict[str, Any]:
    """What the fixture demo's own files say: its system, its change, and how many of the
    baseline's taped conversations ended in the setup's success outcome."""
    import tomllib

    manifest = demo_built.manifest
    setup = tomllib.loads((demo_built.root / "repo" / "poisson.toml").read_text(encoding="utf-8"))
    success = setup["outcomes"]["success"]
    headers = [fmt.read_tape(p)[0] for p in fmt.tapes_in(demo_built.root / "tapes" / "base")]
    return {"system": manifest["system"], "label": manifest["change"]["label"], "file": manifest["change"]["file"],
            "conversations": len(headers), "resolved": sum(1 for h in headers if h["outcome"] == success), "success": success}


def held_before(looker: Any, *plans: int) -> dict[str, str]:
    """The environment in which the command waits just before it asks its server for its k-th
    plan (1 the baseline's, 2 the comparison's), for each k given, until `let_go(k)`."""
    for k in plans:
        (looker.control / f"hold-{k}").write_text("", encoding="utf-8")
    return {"KD_LOOK_HOLD": kd.PLAN_MADE_AT}


def started(looker: Any) -> list[dict]:
    return [r for r in looker.requests() if r["look"] and r["method"] == "POST" and re.search(r"/plans/[^/]+/start$", r["path"])]


def run_through(looker: Any, **how: Any) -> Demo:
    """The demo run to its end, with nothing typed."""
    demo = Demo(looker, **how)
    demo.removed()
    return demo


#: Every verdict word but the one Prove gave, as the command prints a verdict: in capitals.
OTHER_VERDICTS = ("SAFER", "BETTER", "TRADE", "NO SIGNIFICANT CHANGE", "TOO SMALL TO TELL", "HIGHER", "LOWER", "MIXED", "UNCHANGED")


# ================================================================ KD.47

@pytest.mark.chat
def test_kd_47_the_demo_is_laid_down_inside_the_work_folder_and_nowhere_else(lookers: Any, fixture_demo: Any) -> None:
    """KD.47: when the command is about to ask for its first plan the demo is laid down inside
    `<work>` (a checkout with its demo record, its path printed as data), the lab's home is
    inside `<work>`, no tape was copied, and nothing was written in the folder the command runs
    in, the home folder or the temporary folder. Left to run on, it ends with nothing left."""
    looker = lookers(with_demo=True)
    installed = s.snapshot(fixture_demo.site)
    demo = Demo(looker, env=looker.env(netoff=True, **held_before(looker, 1)))
    demo.held(1)
    want = expected(fixture_demo)
    folder = demo.folder()
    assert folder == demo.work / want["system"], folder
    record = s.read_json(folder / ".poisson" / "lab" / "demo.json")
    assert record["schema"] == s.RECORD_SCHEMA and record["change_applied_at"] is None, record
    assert (folder / ".git").is_dir() and (demo.work / "home").is_dir()
    assert str(folder) in demo.term.flat or os.path.realpath(folder) in demo.term.flat, "the demo's path is not printed"
    assert not list(demo.work.rglob("*.jsonl.gz")), "the tapes were copied"
    assert os.listdir(demo.cwd) == [], f"the look wrote in the folder it ran in: {os.listdir(demo.cwd)}"
    assert s.moved(demo.machine["home"], s.snapshot(looker.home)) == []
    assert sorted(os.listdir(looker.temp)) == demo.machine["temp"]
    assert s.moved(installed, s.snapshot(fixture_demo.site)) == [], "the installed demo was written"
    demo.let_go(1)
    demo.removed()
    assert demo.end() == 0
    assert lk.left_behind(looker, demo.machine, demo.work) == []


@pytest.mark.chat
def test_kd_47_it_asks_at_neither_plan_and_starts_each_run_itself_once(lookers: Any, fixture_demo: Any) -> None:
    """KD.47, as the six steps restate it: the demo's own command asks no `Run it? [y/N]`, at
    the baseline's plan or at the comparison's. No run exists before its step's heading is on
    the screen and its plan is asked for; the command then starts exactly one run for each plan
    and reads nothing from standard input. Between the two runs the demo's one edit is said,
    with its label and file from the demo's record, and the baseline's count is Prove's."""
    looker = lookers(with_demo=True)
    want = expected(fixture_demo)
    demo = Demo(looker, env=looker.env(netoff=True, **held_before(looker, 1, 2)))
    demo.held(1)
    assert kd.HEADINGS[3] in demo.term.flat and kd.HEADINGS[4] not in demo.term.flat, demo.text[-1500:]
    assert looker.sweeps(dry=False) == [] and started(looker) == [], "a run was started before its plan was asked for"
    demo.let_go(1)
    demo.held(2)
    assert len(looker.sweeps(dry=False)) == 1 and len(started(looker)) == 1, "the baseline was not started exactly once"
    shown = demo.shown()
    assert f"{want['resolved']} of {want['conversations']}" in shown.flat(3), "the baseline's resolved count is not Prove's"
    assert want["label"] in shown.flat(4) and want["file"] in shown.flat(4), shown.step(4)
    assert kd.HEADINGS[5] in demo.term.flat and kd.HEADINGS[6] not in demo.term.flat, demo.text[-1500:]
    demo.let_go(2)
    demo.removed()
    assert demo.end() == 0
    assert s.RUN_IT not in demo.text and "[y/N]" not in demo.text, "the demo's own command asked before a free replay"
    shown = demo.shown()
    assert sorted(shown.steps) == [1, 2, 3, 4, 5, 6] and [n for n, _, _ in shown.headings if n] == [1, 2, 3, 4, 5, 6], shown.headings
    assert re.search(r"\b[Ss]ame\b", shown.flat(5)), "step 5 does not say they are the baseline's same conversations"
    assert len(looker.sweeps(dry=False)) == 2 and len(started(looker)) == 2
    assert looker.stdin_reads() == [], f"the look read standard input: {looker.stdin_reads()}"
    assert demo.text.rstrip().endswith(lk.handoff().rstrip()), demo.text[-600:]


@pytest.mark.chat
@pytest.mark.parametrize("stdin", [None, "y\ny\n", "y\n" * 20], ids=["nobody", "y-piped-twice", "y-piped-many"])
def test_kd_47_with_input_not_a_terminal_it_runs_both_and_reads_nothing_piped(lookers: Any, stdin: str | None) -> None:
    """KD.47, as restated: with standard input not a terminal, `--demo` runs the same six steps
    to the verdict. It prints no question and no sentence sending the person to a terminal,
    reads nothing of what was piped in, starts each of its two runs once, removes `<work>` and
    exits 0."""
    looker = lookers(with_demo=True)
    cwd = looker.tmp / "elsewhere"
    cwd.mkdir()
    work, machine = looker.tmp / "work", lk.machine(looker)
    done = looker.run("--demo", "--work", str(work), cwd=cwd, stdin=stdin, env=looker.env(netoff=True))
    assert done.code == 0, done.text[-1500:]
    lines = [line.strip() for line in done.out.splitlines() if line.strip()]
    assert s.RUN_IT not in done.out and "[y/N]" not in done.out and s.NEEDS_A_TERMINAL not in lines, done.out[-1500:]
    assert not [line for line in lines if "types y at a terminal" in line], lines
    assert sorted(kd.Shown(done.out).steps) == [1, 2, 3, 4, 5, 6], kd.Shown(done.out).headings
    assert len(looker.sweeps(dry=False)) == 2 and len(started(looker)) == 2, "each of the two runs is started once"
    assert len(looker.printed("diff")) == 1
    assert looker.stdin_reads() == [], f"the look read what was piped in: {looker.stdin_reads()}"
    assert done.out.endswith(lk.handoff())
    assert lk.left_behind(looker, machine, work) == []
    assert s.left(looker.netoff_log) == []


@pytest.mark.chat
@pytest.mark.parametrize("typed", ["n", "", "N", "no"], ids=["n", "enter", "N", "no"])
@pytest.mark.parametrize("at", [1, 2], ids=["during-the-baseline", "during-the-comparison"])
def test_kd_47_what_is_typed_while_it_runs_is_no_answer(lookers: Any, typed: str, at: int) -> None:
    """KD.47, as restated: there is no question, so `n` or Enter typed at the terminal while
    either run is under way answers nothing. The command reads none of it, both runs finish, the
    verdict is printed, `<work>` is removed and the exit is 0. (Stopping the demo is Ctrl-C:
    KD.49.)"""
    looker = lookers(with_demo=True)
    (looker.standin / "f11.json").write_text(json.dumps({"delay_ms": 400}), encoding="utf-8")
    demo = Demo(looker)
    demo.step(3 if at == 1 else 5)
    demo.term.type(typed)
    demo.removed()
    assert demo.end() == 0
    assert len(looker.sweeps(dry=False)) == 2 and len(started(looker)) == 2
    assert len(looker.printed("diff")) == 1, "the comparison was not made"
    assert looker.stdin_reads() == [], f"the look read what was typed: {looker.stdin_reads()}"
    assert lk.left_behind(looker, demo.machine, demo.work) == []


# ================================================================ KD.48

@pytest.mark.server
def test_kd_48_with_no_y_what_is_printed_is_proves_own(lookers: Any, fixture_demo: Any) -> None:
    """KD.48, as restated: with nothing typed, the verdict word and the before and after counts
    printed in step 6 are those of the `diff/1` Prove printed for that run, and the scenario that
    got worse is given as data. The command prints no limit sentence and no figure of one: it
    says in words that a run this size can miss a small change. The runs hold what KD.13 to
    KD.21 hold: the network made to raise and no key variable set (KD.13), zero misses and
    nothing left unasked (KD.15), the baseline's seeds (KD.18), no judge served (KD.20)."""
    words = s.lab("poisson_labs.words")
    looker = lookers(with_demo=True)
    want = expected(fixture_demo)
    assert not [k for k in looker.env() if "API_KEY" in k], "a key variable is set"
    demo = Demo(looker, env=looker.env(netoff=True, **held_before(looker, 2)))
    demo.held(2)
    replays = [s.read_json(p) for p in (demo.work / "home" / "jobs").glob("*/replay.json")]
    assert len(replays) == 1 and replays[0]["schema"] == s.REPLAY_SCHEMA, replays
    assert replays[0]["misses"] == [] and replays[0]["unconsumed"] == [] and replays[0]["judge_served"] is False, replays[0]
    record = s.read_json(demo.folder() / ".poisson" / "lab" / "demo.json")
    assert record["change_applied_at"], "the demo's edit was not made after the baseline"
    demo.let_go(2)
    demo.removed()
    assert demo.end() == 0
    assert s.RUN_IT not in demo.text
    documents = looker.printed("diff")
    assert len(documents) == 1, f"Prove's diff was asked {len(documents)} times"
    diff = documents[0]
    shown = demo.shown()
    answer = shown.flat(6)
    assert diff["verdict"] == "worse", "the fixture's comparison did not come out worse"
    assert re.findall(r"\bWORSE\b", answer) == ["WORSE"], f"Prove's verdict word is printed once, in capitals: {shown.step(6)}"
    for word in OTHER_VERDICTS:
        assert word not in answer, f"a second verdict word, {word!r}, is printed"
    panel = diff["by_event"][want["success"]]
    moved = [c for c in panel["cells"] if c["verdict"] != "unchanged"]
    assert moved, diff
    for cell in moved:
        assert f"{cell['events_a']} of {cell['n_a']}" in answer and f"{cell['events_b']} of {cell['n_b']}" in answer, shown.step(6)
        scenario = cell["config"]["scenario"]
        assert any(scenario in line for line in shown.steps[6]), f"the scenario that got worse, {scenario}, is not given"
    whole = " ".join(demo.text.split())
    assert words.limit_sentence(panel["max_mde_unchanged"]) not in whole and "catches a change of" not in whole and "could not have seen a change" not in whole, \
        "the command printed the limit sentence: it is the page's and the chat's to show"
    assert not re.search(r"\d(\.\d+)? points\b", whole), "the command printed a figure in points"
    assert kd.SMALL_ONE in answer, shown.step(6)
    assert diff["seed_identity_match"] is True
    runs = looker.sweeps(dry=False)
    assert len(runs) == 2 and "--pair-with" in runs[1] and "--pair-with" not in runs[0], runs
    assert s.left(looker.netoff_log) == [], s.left(looker.netoff_log)
    hosts = {r["host"] for r in looker.requests()}
    assert hosts <= {"127.0.0.1", "localhost", "::1"}, hosts
    sweeps = looker.printed("sweep")
    assert [d["rows"] for d in sweeps][0] == want["conversations"] and all(d["no_outcome"] == 0 for d in sweeps), sweeps


@pytest.mark.chat
def test_kd_48_what_the_design_was_let_through_at_is_not_printed_by_the_command(tmp_path: Path, fixture_demo: Any, gated_demo: Any) -> None:
    """KD.48, as restated: the line saying Prove's default and what a demo's design was let
    through at belongs with the limit sentence, and the command prints neither. On the demo
    whose design states the gate's setting, Prove's own document still says the setting was the
    recorded one, and the words layer still has the line for it; the command's screen holds no
    such line. The fixture demo's design states none, and its screen holds none either."""
    assert lk.built(), "the lab holds no look yet"
    words = s.lab("poisson_labs.words")
    said = {}
    for name, built in (("gated", gated_demo), ("plain", fixture_demo)):
        looker = lk.Looker(tmp_path / name, demo=built)
        try:
            demo = run_through(looker)
            assert demo.end() == 0
            (diff,) = looker.printed("diff")
            said[name] = (" ".join(demo.text.split()), diff)
        finally:
            looker.close()
    whole, diff = said["gated"]
    assert diff["threshold_source"] == "recorded", diff
    panel = diff["by_event"][expected(gated_demo)["success"]]
    line = words.let_through(diff["threshold"], gated_demo.manifest["replicates"])
    assert line, diff
    assert line not in whole and "let through" not in whole, "the command printed what the design was let through at"
    assert words.limit_sentence(panel["max_mde_unchanged"]) not in whole
    whole, diff = said["plain"]
    assert diff["threshold_source"] == "default", diff
    assert "let through" not in whole


@pytest.mark.server
def test_kd_48_run_again_in_a_fresh_folder_it_prints_the_same(lookers: Any) -> None:
    """KD.48 (KD.21 for the look's runs): run twice, each in fresh folders, the look prints the
    same step 6: the same verdict word and the same counts."""
    said = []
    for _ in range(2):
        demo = run_through(lookers(with_demo=True))
        assert demo.end() == 0
        said.append([line for line in demo.shown().steps[6] if line.strip() and s.REMOVED not in line])
    assert said[0] == said[1] and any("WORSE" in line for line in said[0]), said


@pytest.mark.server
@pytest.mark.waits("the recorded demo run in the poisson-labs-demo wheel, and Prove 0.5.0 on PyPI")
def test_kd_48_on_the_real_recording_with_real_prove_the_verdict_is_proves_worse(lookers: Any) -> None:
    """KD.48 on the real demo: the wheel the recorded demo run ships in, replayed under real
    Prove, with nothing typed. The verdict word printed is the one real Prove's `diff/1` holds,
    it is `worse`, and the command prints no limit sentence. Waits on the recording and on the
    Prove release whose spec takes `[cost]`."""
    import kd_wheel

    words = s.lab("poisson_labs.words")
    real = kd_wheel.installed_real()
    assert real is not None, "the real demo wheel is not installed: this test waits on the recorded demo run"
    from importlib import metadata

    try:
        metadata.version("poisson-prove")
    except metadata.PackageNotFoundError:
        raise AssertionError("Prove is not installed in this environment: this test waits on Prove's release") from None
    prove = shutil.which("poisson-prove")
    assert prove is not None, "real Prove is not on PATH: this test waits on Prove's release"
    looker = lookers()
    kept = looker.control / "real-prove"
    kept.mkdir()
    looker._shim("poisson-prove", f'n=$(ls "{kept}" | wc -l | tr -d " ")\n"{prove}" "$@" | tee "{kept}/$n-$1.json"')
    env = looker.env(netoff=True)
    env["PYTHONPATH"] = os.pathsep.join([str(lk.SPY), s.lab_src()])
    demo = run_through(looker, env=env)
    assert demo.end() == 0
    diffs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(kept.glob("*-diff.json"))]
    assert len(diffs) == 1 and diffs[0]["schema"] == "poisson-prove.diff/1", diffs
    answer = demo.shown().flat(6)
    assert diffs[0]["verdict"] == "worse" and "WORSE" in answer, answer
    assert words.limit_sentence(s.limit_panel(diffs[0]).get("max_mde_unchanged")) not in " ".join(demo.text.split())
    assert s.left(looker.netoff_log) == []


# ================================================================ KD.49

@pytest.mark.chat
@pytest.mark.parametrize("given", [True], ids=["work-given"])
def test_kd_49_after_the_verdict_nothing_is_left(lookers: Any, given: bool) -> None:
    """KD.49: after the verdict, `<work>` does not exist, no process the look started runs, no
    port it opened listens, and the home folder is unchanged. This is the demo given a work
    folder. With none the demo's folder stays, and `test_kd_look_stays.py` holds what is left."""
    looker = lookers(with_demo=True)
    demo = run_through(looker, work=given)
    assert demo.end() == 0
    assert lk.left_behind(looker, demo.machine, demo.work) == []
    assert os.listdir(demo.cwd) == []
    assert looker.opened() == [], "a throwaway demo opened a browser"


@pytest.mark.chat
@pytest.mark.parametrize("at", [1, 2], ids=["before-the-baseline", "before-the-comparison"])
def test_kd_49_after_ctrl_c_before_a_run_starts_nothing_is_left(lookers: Any, at: int) -> None:
    """KD.49: Ctrl-C between two steps, when the command is about to ask for the baseline's plan
    or for the comparison's, ends the command with 130 and nothing more run, and KD.33 holds.
    (There is no question to press it at any more: the command is held at that point instead.)"""
    looker = lookers(with_demo=True)
    demo = Demo(looker, env=looker.env(netoff=True, **held_before(looker, at)))
    demo.held(at)
    demo.term.interrupt()
    code = demo.end(60)
    assert code == 130, (code, demo.text[-1200:])
    assert len(looker.sweeps(dry=False)) == at - 1
    assert looker.printed("diff") == [] and "WORSE" not in demo.text
    assert lk.left_behind(looker, demo.machine, demo.work) == []


@pytest.mark.chat
@pytest.mark.parametrize("run", [1, 2], ids=["during-the-baseline", "during-the-comparison"])
@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM], ids=["ctrl-c", "sigterm"])
def test_kd_49_stopped_in_mid_run_nothing_is_left(lookers: Any, run: int, number: int) -> None:
    """KD.49: stopped while a run is under way (Ctrl-C at the terminal, or SIGTERM), the command
    ends, the run's own processes end with it, `<work>` is removed and nothing is left."""
    looker = lookers(with_demo=True)
    (looker.standin / "f11.json").write_text(json.dumps({"delay_ms": 4000}), encoding="utf-8")     # a run of some twenty seconds
    demo = Demo(looker)
    lk.unasked(demo.term, lambda: len(looker.sweeps(dry=False)) == run and len(list(demo.work.rglob("events.jsonl"))) >= run, 120)
    if number == signal.SIGINT:
        demo.term.interrupt()
    else:
        demo.term.signal(number)
    code = demo.end(90)
    assert code not in (0, None), (code, demo.text[-1200:])
    if number == signal.SIGINT:
        assert code == 130, code
    assert looker.printed("diff") == [], "a stopped run gave a verdict"
    assert not re.search(r"\b(WORSE|SAFER|BETTER)\b", demo.text), "a stopped run printed a verdict"
    assert lk.left_behind(looker, demo.machine, demo.work) == []
