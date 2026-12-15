"""The demo through the look (KD.47 to KD.49).

`poisson look --demo` is run at a pseudo-terminal, as a person runs the command their coding agent
handed them, with the fixture demo installed (`fixture/demo`), this folder's stand-in Prove, the
network made to raise and no key variable set. Nothing is called and nothing is spent.

The verdict, the counts and the limit are read back from the documents the stand-in Prove printed
for that very run, which it keeps outside the look's temporary folder.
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
        self.at = 0

    def question(self, seconds: float = 120.0) -> None:
        assert self.term.until(s.RUN_IT, seconds, after=self.at), f"no question:\n{self.term.text[-2500:]}"

    def answer(self, typed: str) -> None:
        self.at = self.term.type(typed)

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


def started(looker: Any) -> list[dict]:
    return [r for r in looker.requests() if r["look"] and r["method"] == "POST" and re.search(r"/plans/[^/]+/start$", r["path"])]


def run_both(looker: Any, **how: Any) -> Demo:
    demo = Demo(looker, **how)
    demo.question()
    demo.answer("y")
    demo.question()
    demo.answer("y")
    assert demo.term.until(s.REMOVED, 180, after=demo.at), demo.text[-2500:]
    return demo


# ================================================================ KD.47

@pytest.mark.chat
def test_kd_47_the_demo_is_laid_down_inside_the_work_folder_and_nowhere_else(lookers: Any, fixture_demo: Any) -> None:
    """KD.47: at the first question the demo is laid down inside `<work>` (a
    checkout with its demo record, its path printed as data), the lab's home is inside `<work>`,
    no tape was copied, and nothing was written in the folder the command runs in, the home
    folder or the temporary folder."""
    looker = lookers(with_demo=True)
    installed = s.snapshot(fixture_demo.site)
    demo = Demo(looker)
    demo.question()
    want = expected(fixture_demo)
    folder = demo.folder()
    assert folder == demo.work / want["system"], folder
    record = s.read_json(folder / ".poisson" / "lab" / "demo.json")
    assert record["schema"] == s.RECORD_SCHEMA and record["change_applied_at"] is None, record
    assert (folder / ".git").is_dir() and (demo.work / "home").is_dir()
    assert str(folder) in demo.text or os.path.realpath(folder) in demo.text, "the demo's path is not printed"
    assert not list(demo.work.rglob("*.jsonl.gz")), "the tapes were copied"
    assert os.listdir(demo.cwd) == [], f"the look wrote in the folder it ran in: {os.listdir(demo.cwd)}"
    assert s.moved(demo.machine["home"], s.snapshot(looker.home)) == []
    assert sorted(os.listdir(looker.temp)) == demo.machine["temp"]
    assert s.moved(installed, s.snapshot(fixture_demo.site)) == [], "the installed demo was written"
    demo.answer("n")
    assert demo.end() == 0
    assert lk.left_behind(looker, demo.machine, demo.work) == []


@pytest.mark.chat
def test_kd_47_it_asks_at_the_baselines_plan_and_at_the_comparisons(lookers: Any, fixture_demo: Any) -> None:
    """KD.47: `Run it? [y/N]` is asked twice, at the baseline's plan and at the
    comparison's, each after the plan's sentences with the recorded-replies sentence. No run
    exists before its own `y`; each `y` starts exactly one. Between them the demo's one edit is
    said, with its label and file from the demo's record."""
    looker = lookers(with_demo=True)
    want = expected(fixture_demo)
    demo = Demo(looker)
    demo.question()
    first = demo.text
    assert lk.PLAN_MADE in first and s.REPLAYS in first, first[-1500:]
    assert f"{want['conversations']} conversations" in first, first[-1500:]
    assert looker.sweeps(dry=False) == [] and started(looker) == [], "a run was started before the first y"
    demo.answer("y")
    demo.question()
    second = demo.text[len(first):]
    assert len(looker.sweeps(dry=False)) == 1 and len(started(looker)) == 1, "the first y did not start exactly one run"
    assert s.MADE_EDIT.format(label=want["label"], file=want["file"]) in demo.lines(), second
    assert lk.PLAN_MADE in second and s.REPLAYS in second and "about" in second, second
    assert re.search(r"\bsame\b", second) and "baseline" in second, "the plan does not say they are the baseline's same conversations"
    assert f"{want['resolved']} of {want['conversations']}" in second, "the baseline's resolved count is not Prove's"
    demo.answer("y")
    assert demo.term.until(s.REMOVED, 180, after=demo.at), demo.text[-2500:]
    assert demo.end() == 0
    assert demo.text.count(s.RUN_IT) == 2, demo.text.count(s.RUN_IT)
    assert len(looker.sweeps(dry=False)) == 2 and len(started(looker)) == 2
    assert len([r for r in looker.stdin_reads()]) == 2, f"the look read standard input {len(looker.stdin_reads())} times"
    assert demo.text.rstrip().endswith(lk.handoff().rstrip()), demo.text[-600:]


@pytest.mark.chat
@pytest.mark.parametrize("stdin", [None, "y\ny\n", "y\n" * 20], ids=["nobody", "y-piped-twice", "y-piped-many"])
def test_kd_47_with_input_not_a_terminal_it_prints_the_plan_and_runs_nothing(lookers: Any, stdin: str | None) -> None:
    """KD.47: with standard input not a terminal, `--demo` prints the
    baseline's plan and "The demo's runs start only when a person types y at a terminal. Paste
    the command into your own terminal.", makes no job whatever was piped in, removes `<work>`
    and exits 0."""
    looker = lookers(with_demo=True)
    cwd = looker.tmp / "elsewhere"
    cwd.mkdir()
    work, machine = looker.tmp / "work", lk.machine(looker)
    done = looker.run("--demo", "--work", str(work), cwd=cwd, stdin=stdin, env=looker.env(netoff=True))
    assert done.code == 0, done.text[-1500:]
    lines = [line.strip() for line in done.out.splitlines() if line.strip()]
    assert lk.PLAN_MADE in lines and s.REPLAYS in lines and s.NEEDS_A_TERMINAL in lines, done.out[-1500:]
    assert lines.index(lk.PLAN_MADE) < lines.index(s.NEEDS_A_TERMINAL)
    assert looker.sweeps(dry=False) == [] and started(looker) == [], "a run was started with nobody at a terminal"
    assert len(looker.sweeps(dry=True)) == 1, "more than the baseline's plan was made"
    assert done.out.endswith(lk.handoff())
    assert lk.left_behind(looker, machine, work) == []
    assert s.left(looker.netoff_log) == []


@pytest.mark.chat
@pytest.mark.parametrize("typed", ["n", "", "N", "no"], ids=["n", "enter", "N", "no"])
@pytest.mark.parametrize("at", [1, 2], ids=["at-the-baseline", "at-the-comparison"])
def test_kd_47_n_or_enter_makes_no_further_job(lookers: Any, typed: str, at: int) -> None:
    """KD.47: `n` or Enter at either question ends the command with nothing more run: at the
    baseline's, no run at all; at the comparison's, the baseline and no comparison. `<work>` is
    removed and the exit is 0."""
    looker = lookers(with_demo=True)
    demo = Demo(looker)
    demo.question()
    if at == 2:
        demo.answer("y")
        demo.question()
    demo.answer(typed)
    assert demo.term.until(s.REMOVED, 60, after=demo.at), demo.text[-1500:]
    assert demo.end() == 0
    assert len(looker.sweeps(dry=False)) == at - 1 and len(started(looker)) == at - 1
    assert looker.printed("diff") == [], "a comparison was made"
    assert lk.left_behind(looker, demo.machine, demo.work) == []


# ================================================================ KD.48

@pytest.mark.server
def test_kd_48_with_y_twice_what_is_printed_is_proves_own(lookers: Any, fixture_demo: Any) -> None:
    """KD.48: with `y` twice, the verdict word, the before and after counts and the limit sentence
    printed are those of the `diff/1` Prove printed for that run, the scenario that got worse is
    given as data, and the runs hold what KD.13 to KD.21 hold: the network made to raise and no
    key variable set (KD.13), zero misses and nothing left unasked (KD.15), no job before its
    `y` (KD.16), the baseline's seeds (KD.18), the limit beside the verdict (KD.19), no judge
    served (KD.20)."""
    words = s.lab("poisson_labs.words")
    looker = lookers(with_demo=True)
    want = expected(fixture_demo)
    demo = Demo(looker)
    assert not [k for k in looker.env() if "API_KEY" in k], "a key variable is set"
    demo.question()
    demo.answer("y")
    demo.question()
    replays = [s.read_json(p) for p in (demo.work / "home" / "jobs").glob("*/replay.json")]
    assert len(replays) == 1 and replays[0]["schema"] == s.REPLAY_SCHEMA, replays
    assert replays[0]["misses"] == [] and replays[0]["unconsumed"] == [] and replays[0]["judge_served"] is False, replays[0]
    record = s.read_json(demo.folder() / ".poisson" / "lab" / "demo.json")
    assert record["change_applied_at"], "the demo's edit was not made after the baseline"
    demo.answer("y")
    assert demo.term.until(s.REMOVED, 180, after=demo.at), demo.text[-2500:]
    assert demo.end() == 0
    documents = looker.printed("diff")
    assert len(documents) == 1, f"Prove's diff was asked {len(documents)} times"
    diff = documents[0]
    lines = demo.lines()
    answer = lines[max(i for i, line in enumerate(lines) if line.startswith(s.RUN_IT.split("?")[0])) + 1:]
    assert diff["verdict"] in answer, f"Prove's verdict word, {diff['verdict']!r}, is not printed on a line of its own: {answer}"
    assert diff["verdict"] == "worse", "the fixture's comparison did not come out worse"
    for word in ("safer", "better", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed"):
        assert word not in answer, f"a second verdict word, {word!r}, is printed"
    panel = diff["by_event"][want["success"]]
    moved = [c for c in panel["cells"] if c["verdict"] != "unchanged"]
    assert moved, diff
    text = "\n".join(answer)
    for cell in moved:
        assert f"{cell['events_a']} of {cell['n_a']}" in text and f"{cell['events_b']} of {cell['n_b']}" in text, text
        scenario = cell["config"]["scenario"]
        assert any(scenario in line for line in answer), f"the scenario that got worse, {scenario}, is not given"
    assert words.limit_sentence(panel["max_mde_unchanged"]) in answer, answer
    assert diff["seed_identity_match"] is True
    runs = looker.sweeps(dry=False)
    assert len(runs) == 2 and "--pair-with" in runs[1] and "--pair-with" not in runs[0], runs
    assert s.left(looker.netoff_log) == [], s.left(looker.netoff_log)
    hosts = {r["host"] for r in looker.requests()}
    assert hosts <= {"127.0.0.1", "localhost", "::1"}, hosts
    sweeps = looker.printed("sweep")
    assert [d["rows"] for d in sweeps][0] == want["conversations"] and all(d["no_outcome"] == 0 for d in sweeps), sweeps


@pytest.mark.chat
def test_kd_48_what_the_design_was_let_through_at_is_printed_under_the_limit(tmp_path: Path, fixture_demo: Any, gated_demo: Any) -> None:
    """Where the demo's design states the gate's setting its recording ran
    under, the line saying Prove's default and what this demo was let through at is printed on
    the line after the limit sentence, with the figures of the `diff/1` Prove printed for that
    run. The fixture demo's design states none, and its look prints no such line."""
    assert lk.built(), "the lab holds no look yet"
    words = s.lab("poisson_labs.words")
    said = {}
    for name, built in (("gated", gated_demo), ("plain", fixture_demo)):
        looker = lk.Looker(tmp_path / name, demo=built)
        try:
            demo = run_both(looker)
            assert demo.end() == 0
            (diff,) = looker.printed("diff")
            said[name] = (demo.lines(), diff)
        finally:
            looker.close()
    lines, diff = said["gated"]
    assert diff["threshold_source"] == "recorded", diff
    panel = diff["by_event"][expected(gated_demo)["success"]]
    line = words.let_through(diff["threshold"], gated_demo.manifest["replicates"])
    assert line, diff
    at = lines.index(words.limit_sentence(panel["max_mde_unchanged"]))
    assert lines[at + 1] == line, lines[at:at + 3]
    lines, diff = said["plain"]
    assert diff["threshold_source"] == "default", diff
    assert not [one for one in lines if "let through" in one], lines


@pytest.mark.server
def test_kd_48_run_again_in_a_fresh_folder_it_prints_the_same(lookers: Any) -> None:
    """KD.48 (KD.21 for the look's runs): run twice, each in fresh folders, the look prints the
    same verdict word, the same counts and the same limit."""
    said = []
    for _ in range(2):
        demo = run_both(lookers(with_demo=True))
        assert demo.end() == 0
        lines = demo.lines()
        start = max(i for i, line in enumerate(lines) if line.startswith(s.RUN_IT.split("?")[0])) + 1
        said.append([line for line in lines[start:lines.index(s.REMOVED)] if "running" not in line])
    assert said[0] == said[1] and said[0], said


@pytest.mark.server
@pytest.mark.waits("the recorded demo run in the poisson-labs-demo wheel, and Prove 0.5.0 on PyPI")
def test_kd_48_on_the_real_recording_with_real_prove_the_verdict_is_proves_worse(lookers: Any) -> None:
    """KD.48 on the real demo: the wheel the recorded demo run ships in, replayed under real
    Prove, with `y` twice. The verdict word printed is the one real Prove's `diff/1` holds, it is
    `worse`, and the limit sentence is the words layer's from that document. Waits on the
    recording and on the Prove release whose spec takes `[cost]`."""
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
    demo = run_both(looker, env=env)
    assert demo.end() == 0
    diffs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(kept.glob("*-diff.json"))]
    assert len(diffs) == 1 and diffs[0]["schema"] == "poisson-prove.diff/1", diffs
    lines = demo.lines()
    assert diffs[0]["verdict"] == "worse" and "worse" in lines, lines[-30:]
    assert words.limit_sentence(s.limit_panel(diffs[0]).get("max_mde_unchanged")) in lines
    assert s.left(looker.netoff_log) == []


# ================================================================ KD.49

@pytest.mark.chat
@pytest.mark.parametrize("given", [True], ids=["work-given"])
def test_kd_49_after_the_verdict_nothing_is_left(lookers: Any, given: bool) -> None:
    """KD.49: after the verdict, `<work>` does not exist, no process the look started runs, no
    port it opened listens, and the home folder is unchanged. This is the demo given a work
    folder. With none the demo's folder stays, and `test_kd_look_stays.py` holds what is left."""
    looker = lookers(with_demo=True)
    demo = run_both(looker, work=given)
    assert demo.end() == 0
    assert lk.left_behind(looker, demo.machine, demo.work) == []
    assert os.listdir(demo.cwd) == []


@pytest.mark.chat
@pytest.mark.parametrize("at", [1, 2], ids=["at-the-baseline", "at-the-comparison"])
def test_kd_49_after_ctrl_c_at_a_question_nothing_is_left(lookers: Any, at: int) -> None:
    """KD.49: Ctrl-C at either question ends the command with 130 and nothing more run, and
    KD.33 holds."""
    looker = lookers(with_demo=True)
    demo = Demo(looker)
    demo.question()
    if at == 2:
        demo.answer("y")
        demo.question()
    demo.term.interrupt()
    code = demo.end(60)
    assert code == 130, (code, demo.text[-1200:])
    assert len(looker.sweeps(dry=False)) == at - 1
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
    demo.question()
    demo.answer("y")
    if run == 2:
        demo.question()
        demo.answer("y")
    lk.drain_until(demo.term, lambda: len(looker.sweeps(dry=False)) == run and any(demo.work.rglob("events.jsonl")), 90)
    if number == signal.SIGINT:
        demo.term.interrupt()
    else:
        demo.term.signal(number)
    code = demo.end(90)
    assert code not in (0, None), (code, demo.text[-1200:])
    if number == signal.SIGINT:
        assert code == 130, code
    assert looker.printed("diff") == [], "a stopped run gave a verdict"
    assert not [line for line in demo.lines() if line in ("worse", "safer", "better")]
    assert lk.left_behind(looker, demo.machine, demo.work) == []
