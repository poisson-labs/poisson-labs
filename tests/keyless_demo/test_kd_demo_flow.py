"""`poisson demo`, the six steps in order and where each line comes from (KD.52 to KD.57).

The command is run at a pseudo-terminal 92 columns wide on fixture demos that are not the real
recording: another made-up system with other requests, goals and counts (`fixture/story`), the
same system with an edit that makes a request better (`fixture/story_better`), and the same
system with an agent that names no model in its code. So a line that is printed from the lab's
own source, and not from the run, shows.
"""

from __future__ import annotations

import json
import re
import subprocess
import time
import tomllib
from pathlib import Path
from typing import Any

import pytest

import kd_demo as kd
import kd_support as s

stages = kd.make_fixture()


def cited(line: str) -> list[str]:
    return re.findall(r"([\w][\w./-]*\.[A-Za-z0-9]+:[0-9]+)", line)


def comparison_of(ran: Any) -> dict:
    _, _, system, number = ran.shown.address()
    listed = ran.stage.items(f"/systems/{kd.q(system)}/comparisons")
    assert len(listed) == 1 and number == 1, f"the demo made one comparison, change 1: {[c['name'] for c in listed]}, {number}"
    return ran.stage.get(f"/comparisons/{kd.q(listed[0]['name'])}")


# ================================================================ KD.52

def test_kd_52_the_opening_the_six_steps_and_the_closing_are_printed_in_order(story_ran: Any) -> None:
    """KD.52: the opening, the Recorded and Not recorded lines, six steps headed "1 of 6" to
    "6 of 6" with their headings, each once and in order, then the closing."""
    shown = story_ran.ok().shown
    assert [(n, title) for n, title, _ in shown.headings] == [*kd.HEADINGS.items(), (None, kd.CLOSING)], shown.headings
    opening = [line.strip() for line in shown.opening if line.strip()]
    assert opening[0].startswith("$") is False and kd.OPENING in opening, opening[:3]
    recorded = next(i for i, line in enumerate(opening) if line.startswith(kd.RECORDED))
    not_recorded = next(i for i, line in enumerate(opening) if line.startswith(kd.NOT_RECORDED))
    assert opening.index(kd.OPENING) < recorded < not_recorded, opening
    assert "Six steps" in " ".join(opening)


@pytest.mark.parametrize("step", [3, 5])
def test_kd_52_a_runs_heading_is_on_the_screen_before_its_run_is_started(stages: Any, story_demo: Any, step: int) -> None:
    """KD.52: when the command is about to ask its server to start a run, that step's heading
    is already printed, and the next step's is not. The command is held at the request."""
    stage = stages(story_demo)
    k = {3: 1, 5: 2}[step]
    screen = stage.screen("--no-open", env=stage.env(**stage.hold(kd.PLAN_STARTED_AT, k)))
    stage.held(k, screen)
    before = len(stage.jobs())
    shown = screen.shown()
    assert step in shown.steps and (step + 1) not in shown.steps, \
        f"held before the start of step {step}'s run, the screen holds the headings {sorted(shown.steps)}"
    assert before == k - 1, f"{before} jobs exist before the start of run {k} is sent"
    stage.release(k)
    assert screen.end(240) == 0, screen.text[-2500:]


@pytest.mark.parametrize("step", [3, 5])
def test_kd_52_no_heading_is_printed_while_the_step_before_it_still_runs(stages: Any, story_demo: Any, step: int) -> None:
    """KD.52: while a step's run is in Prove's hands, the next step's heading is not on the
    screen. Each conversation of a run is slowed, so that a run lasts some seconds; the screen is
    read once the step's run has reached Prove, and that run is seen to be unfinished after the
    reading."""
    stage = stages(story_demo)
    (stage.looker.standin / "f11.json").write_text(json.dumps({"delay_ms": 400}), encoding="utf-8")
    screen = stage.screen("--no-open")
    wanted = {3: 1, 5: 2}[step]

    def in_the_sweep() -> bool:
        assert screen.child.poll() is None, f"the command ended before its run reached Prove:\n{screen.text[-2500:]}"
        return len(stage.looker.sweeps(dry=False)) >= wanted

    kd.lk.drain_until(screen, in_the_sweep, 240)
    screen.read_for(1.5)
    shown = screen.shown()
    finished = len(stage.looker.printed("sweep"))
    assert len(stage.looker.sweeps(dry=False)) == wanted and finished < wanted, \
        f"the run was over before the screen was read ({finished} runs finished): slow it more"
    assert step in shown.steps and (step + 1) not in shown.steps, \
        f"with step {step}'s run not finished, the screen holds the headings {sorted(shown.steps)}"
    (stage.looker.standin / "f11.json").write_text("{}", encoding="utf-8")
    assert screen.end(240) == 0, screen.text[-2500:]


# ================================================================ KD.53

def looks(shown: kd.Shown) -> dict[int, list[str]]:
    """Each step's "Look:" lines, as the commands they print."""
    return {n: [line.split(kd.LOOK, 1)[1].strip() for line in lines if line.strip().startswith(kd.LOOK)] for n, lines in shown.steps.items()}


def sh(command: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["/bin/sh", "-c", command], cwd=str(cwd), env=s.clean_env(**s.GIT_ENV), capture_output=True, text=True, timeout=60)


def printed_diff(shown: kd.Shown, file: str) -> list[str]:
    """The lines step 4 prints under the edited file's name, up to the first empty line."""
    out = []
    for line in kd.between(shown.steps[4], file):
        if not line.strip():
            break
        out.append(line.strip())
    return out


def changed_words(diff: str) -> list[str]:
    """The words of a `git diff`'s added and removed lines, each line led by its sign."""
    out: list[str] = []
    for line in diff.splitlines():
        if line[:1] in "+-" and not line.startswith(("+++", "---")):
            out += [line[0], *line[1:].split()]
    return out


def printed_words(lines: list[str]) -> list[str]:
    """The same of the lines the screen printed: a line led by `+` or `-` opens a diff line, and
    a line without one is the line above it, wrapped."""
    out: list[str] = []
    for line in lines:
        if line[:2] in ("+ ", "- ") or line in ("+", "-"):
            out += [line[0], *line[1:].split()]
        else:
            out += line.split()
    return out


def test_kd_53_the_first_two_looks_name_what_is_there_when_they_are_printed(stages: Any, story_demo: Any) -> None:
    """KD.53: when steps 1 and 2 are on the screen and no run has started, each one's "Look:"
    line, run as printed from the folder the command was run in, works: the folder is listed,
    and its `poisson.toml` is printed."""
    stage = stages(story_demo)
    screen = stage.screen("--no-open", env=stage.env(**stage.hold(kd.PLAN_STARTED_AT, 1)))
    stage.held(1, screen)
    found = looks(screen.shown())
    system = kd.Told(story_demo).system
    assert found.get(1) == [f"ls {system}"] and found.get(2) == [f"cat {system}/poisson.toml"], found
    listed, read = sh(found[1][0], stage.cwd), sh(found[2][0], stage.cwd)
    assert listed.returncode == 0 and "poisson.toml" in listed.stdout.split(), listed.stderr
    assert read.returncode == 0 and read.stdout == (stage.cwd / system / "poisson.toml").read_text(encoding="utf-8"), read.stderr
    stage.release(1)
    assert screen.end(240) == 0, screen.text[-2500:]


def test_kd_53_step_fours_look_is_a_git_diff_that_equals_the_lines_printed(stages: Any, story_demo: Any) -> None:
    """KD.53: when step 4 is on the screen and the second run has not started, its "Look:" line
    is a `git diff` in the folder that is not empty, and the added and removed lines step 4
    printed are that diff's, word for word and in order."""
    stage = stages(story_demo)
    told = kd.Told(story_demo)
    screen = stage.screen("--no-open", env=stage.env(**stage.hold(kd.PLAN_STARTED_AT, 2)))
    stage.held(2, screen)
    shown = screen.shown()
    found = looks(shown)
    assert found.get(4) == [f"git -C {told.system} diff"], found
    diff = sh(found[4][0], stage.cwd)
    assert diff.returncode == 0 and changed_words(diff.stdout), f"git diff in the folder is empty when step 4 says the file is edited:\n{diff.stderr}"
    assert f'"{told.label}"' in shown.flat(4), shown.step(4)
    assert printed_words(printed_diff(shown, told.file)) == changed_words(diff.stdout), (printed_diff(shown, told.file), diff.stdout)
    assert sh(f"git -C {told.system} status --porcelain", stage.cwd).stdout.split() == ["M", told.file], "one file is edited, and nothing is committed"
    stage.release(2)
    assert screen.end(240) == 0, screen.text[-2500:]


def test_kd_53_every_look_printed_works_and_the_closings_address_answers(story_ran: Any) -> None:
    """KD.53: steps 1, 2 and 4 each hold one "Look:" line and no step holds two; each, run as
    printed after the command has ended, exits 0; and the address in the closing answers 200
    with the dashboard's page for the one change the server holds."""
    shown, stage = story_ran.ok().shown, story_ran.stage
    found = looks(shown)
    assert [n for n in (1, 2, 4) if len(found[n]) != 1] == [] and all(len(v) <= 1 for v in found.values()) and found[6] == [], found
    for command in [c for lines in found.values() for c in lines]:
        done = sh(command, stage.cwd)
        assert done.returncode == 0 and done.stdout.strip(), f"{command}: {done.stderr}"
    address, port, system, _ = shown.address()
    assert port == stage.port and system == kd.Told(stage.demo).system
    status, page = stage.page(address)
    assert status == 200 and "<html" in page.lower(), f"{address} answered {status}"
    assert comparison_of(story_ran)["verdict"]


# ================================================================ KD.54

LABELS = {"entry": kd.STARTS_AT, "model": kd.MODEL_CALLED, "tools": kd.TOOLS_USED}


def first_block(shown: kd.Shown) -> list[str]:
    return [line for line in kd.between(shown.steps[2], kd.READ_FROM_THE_CODE, kd.A_SETUP_FILE_SAYS) if line.strip()]


def held_to_the_reader(ran: Any, tmp_path: Path) -> dict[str, dict]:
    """Step 2's first block against the setup reader's own findings on the laid folder with its
    `poisson.toml` set aside. Gives the findings."""
    shown, folder = ran.ok().shown, ran.stage.folder()
    found = kd.reader_findings(folder, tmp_path)
    block = first_block(shown)
    for what, label in LABELS.items():
        lines = [line for line in block if label in line]
        if what not in found:
            assert lines == [], f"the reader found no {what} and step 2 prints: {lines}"
            continue
        assert len(lines) == 1, f"the reader found {what} and step 2 holds {len(lines)} lines of it:\n" + "\n".join(block)
        finding = found[what]
        if what == "tools":
            names = list(finding["value"])
            assert re.search(rf"\b{len(names)}\b", lines[0]) and any(name in lines[0] for name in names), (lines[0], names)
        else:
            assert cited(lines[0]) == finding["cited"][:1], f"step 2 cites {cited(lines[0])} for {what}; the reader returned {finding['cited']}"
            path, line = finding["cited"][0].rsplit(":", 1)
            assert len((folder / path).read_text(encoding="utf-8").splitlines()) >= int(line), f"{finding['cited'][0]} is not a line of the folder"
        if what == "model":
            assert str(finding["value"]) in lines[0], lines[0]
    assert all(place in [c for f in found.values() for c in f.get("cited", [])] for line in block for place in cited(line)), \
        f"step 2's first block cites a place the reader did not return:\n" + "\n".join(block)
    return found


def test_kd_54_step_twos_first_block_is_the_setup_readers_findings(story_ran: Any, tmp_path: Path) -> None:
    """KD.54: on the story demo each line of "Read from the code" is a finding the reader made on
    the laid folder, with the `path:line` the reader returned; a finding it did not make (this
    agent's tools are plain dictionaries the reader does not list) has no line."""
    found = held_to_the_reader(story_ran, tmp_path)
    assert "entry" in found and "model" in found, f"the reader finds this agent's entry and its model: {sorted(found)}"


def test_kd_54_with_no_model_found_there_is_no_model_line_and_nothing_stands_in(no_model_ran: Any, tmp_path: Path) -> None:
    """KD.54: on a demo whose agent reads its model's name from the environment, the reader
    finds no model: step 2's first block holds no model line, and the name the setup file gives
    (`[model] requested`) is not printed in its place."""
    found = held_to_the_reader(no_model_ran, tmp_path)
    assert "model" not in found and "entry" in found, f"this fixture's agent names no model in its code: {sorted(found)}"
    requested = kd.Told(no_model_ran.stage.demo).setup["model"]["requested"]
    block = "\n".join(first_block(no_model_ran.shown))
    assert kd.MODEL_CALLED not in block and requested not in block, block


# ================================================================ KD.55

def test_kd_55_step_twos_second_block_is_the_folders_setup_file(story_ran: Any) -> None:
    """KD.55: "what customers ask for" gives the count of the setup file's scenarios, the line
    its first one starts on and the shortest opening message; "what counts as resolved" gives
    the count of its rules, the first one's line, and the first rule for the success outcome
    in words."""
    shown, told = story_ran.ok().shown, kd.Told(story_ran.stage.demo)
    block = [line for line in kd.between(shown.steps[2], kd.A_SETUP_FILE_SAYS, kd.LOOK) if line.strip()]
    flat = " ".join(" ".join(block).split())
    asked = next(line for line in block if kd.ASKED_FOR in line)
    assert re.search(rf"\b{len(told.scenarios)} requests\b", asked) and f"poisson.toml:{told.line_of('scenarios')}" in asked, asked
    shortest = min((one["input"] for one in told.scenarios), key=len)
    assert f'e.g. "{shortest}"' in flat, flat
    counts = next(line for line in block if kd.COUNTS_AS in line)
    assert f"{kd.COUNTS_AS} {told.success}" in " ".join(counts.split()), counts
    assert re.search(rf"\b{len(told.rules)} rules\b", counts) and f"poisson.toml:{told.line_of('rule')}" in counts, counts
    rule = next(rule for rule in told.rules if rule["outcome"] == told.success)
    assert rule["when"] == "tool_called" and f"e.g. {rule['scenarios'][0]}: {rule['value']} was called" in flat, flat


def test_kd_55_step_threes_rows_are_the_baselines_own(story_ran: Any) -> None:
    """KD.55: step 3 says how many requests are played how many times, and gives one row for
    each scenario: its count of conversations that ended in the success outcome, read from the
    baseline's rows, its id and its goal from the setup file ("The customer" printed as "a
    customer", a goal longer than two lines cut with "…"), highest count first, then the total."""
    shown, stage, told = story_ran.ok().shown, story_ran.stage, kd.Told(story_ran.stage.demo)
    comparison = comparison_of(story_ran)
    resolved = {one["id"]: 0 for one in told.scenarios}
    for row in stage.items(f"/runs/{kd.q(comparison['runs']['before']['name'])}/rows"):
        resolved[row["scenario"]] += row["outcome"] == told.success
    total = len(told.scenarios) * told.replicates
    flat = shown.flat(3)
    assert f"Each of the {len(told.scenarios)} requests is played {told.replicates} times" in flat, flat
    assert f"{total} of {total} conversations" in flat, flat
    lines = shown.steps[3]
    at = {name: next(i for i, line in enumerate(lines) if re.search(rf"\b{re.escape(name)}\b", line)) for name in resolved}
    for name, count in resolved.items():
        assert lines[at[name]].split()[:3] == [str(count), "of", str(told.replicates)], lines[at[name]]
    order = sorted(resolved, key=lambda name: at[name])
    assert [resolved[name] for name in order] == sorted(resolved.values(), reverse=True), [(name, resolved[name]) for name in order]
    for k, name in enumerate(order):
        end = at[order[k + 1]] if k + 1 < len(order) else next(i for i, line in enumerate(lines) if kd.BASELINE in line)
        said = " ".join(" ".join(lines[at[name]:end]).split()).split(name, 1)[1].strip()
        goal = told.goal_as_printed(name)
        assert end - at[name] <= 2, f"{name}'s goal takes {end - at[name]} lines"
        if said.endswith("…"):
            assert goal.startswith(said[:-1].rstrip()) and len(said) < len(goal), (said, goal)
        else:
            assert said == goal, (said, goal)
    long = max(told.scenarios, key=lambda one: len(one["goal"]))["id"]
    assert " ".join(lines[at[long]:at[long] + 2]).rstrip().endswith("…"), f"{long}'s goal does not fit two lines and is printed whole"
    assert f"{sum(resolved.values())} of {total} {told.success}. {kd.BASELINE}" in flat, flat


def test_kd_55_step_fives_reach_is_the_comparisons_plan(story_ran: Any) -> None:
    """KD.55: step 5 counts the conversations of the plan the comparison ran from, which leaves
    no scenario out, and says that every request runs. Here recorded runs showed the edit reaching
    each of them, so it says nothing more of that."""
    shown, stage = story_ran.ok().shown, story_ran.stage
    comparison = comparison_of(story_ran)
    plans = [p for p in stage.items(f"/systems/{kd.q(comparison['system'] if 'system' in comparison else shown.address()[2])}/plans")
             if p["kind"] == "compare"]
    assert len(plans) == 1, [p["name"] for p in plans]
    plan = plans[0]
    assert f"{plan['episodes']} of {plan['episodes']} conversations" in shown.flat(5), shown.step(5)
    told = kd.Told(stage.demo)
    assert plan["leaves_out"] == [] and sorted(plan["covers"]) == sorted(one["id"] for one in told.scenarios)
    five = shown.flat(5)
    assert five.count(f"All {len(told.scenarios)} requests run.") == 1, five
    assert "not seen" not in five and "--reached" not in five and "left out" not in five and "skipped" not in five, five


def test_kd_55_on_the_real_demo_step_five_names_the_request_not_seen_to_use_the_edit(real_ran: Any) -> None:
    """KD.55, on the installed demo wheel: the comparison runs every request. One was not seen to
    use what the edit touches: step 5 names it, says in how many recorded conversations, and how
    to leave it out, and names no other. It counts the plan's own conversations."""
    shown, stage = real_ran.ok().shown, real_ran.stage
    plans = [p for p in stage.items(f"/systems/{kd.q(shown.address()[2])}/plans") if p["kind"] == "compare"]
    assert len(plans) == 1, [p["name"] for p in plans]
    plan = plans[0]
    scenarios = [one["id"] for one in tomllib.loads((stage.folder() / "poisson.toml").read_text(encoding="utf-8"))["scenarios"]]
    assert plan["leaves_out"] == [] and sorted(plan["covers"]) == sorted(scenarios)
    assert f"{plan['episodes']} of {plan['episodes']} conversations" in shown.flat(5), shown.step(5)
    (name,), played = plan["not_seen"]["scenarios"], plan["not_seen"]["conversations"]
    assert name in scenarios and played == plan["episodes"] // len(scenarios)
    five = shown.flat(5)
    assert five.count(f"All {len(scenarios)} requests run. {name} was not seen to use what the edit touches, in {played} recorded conversations. "
                      "/plan compare --reached leaves it out.") == 1, five
    for one in scenarios:
        assert (one in five) == (one == name), f"{one} in step 5:\n{shown.step(5)}"


# ================================================================ KD.56

def verdict_line(shown: kd.Shown) -> str:
    return next(line.strip() for line in shown.steps[6] if line.strip())


def test_kd_56_step_sixs_verdict_and_counts_are_the_comparisons(story_ran: Any) -> None:
    """KD.56: step 6 opens with the verdict word of the comparison's own document, in capitals,
    and a sentence naming the edited file and how many of the requests that ran got worse; each
    request Prove called worse has a line with its success count before and after, as Prove's
    document counts them."""
    shown, told = story_ran.ok().shown, kd.Told(story_ran.stage.demo)
    comparison = comparison_of(story_ran)
    cells = comparison["prove"]["by_event"][told.success]["cells"]
    worse = [cell for cell in cells if cell["verdict"] == "worse"]
    first = verdict_line(shown)
    assert first.split()[0] == str(comparison["verdict"]).upper(), (first, comparison["verdict"])
    assert Path(told.file).name in first and f"{len(worse)} of the {len(cells)} requests worse" in " ".join(shown.flat(6).split()), first
    assert len(worse) == 1, [cell["config"]["scenario"] for cell in worse]
    for cell in worse:
        name = cell["config"]["scenario"]
        line = next(" ".join(line.split()) for line in shown.steps[6] if line.strip().startswith(name))
        assert f"{told.success} {cell['events_a']} of {cell['n_a']} before the edit, {cell['events_b']} of {cell['n_b']} after" in line, line


def test_kd_56_step_sixs_conversation_is_the_pair_the_rows_give(story_ran: Any) -> None:
    """KD.56: the one conversation step 6 quotes is of the first request Prove called worse, the
    first pair in row order that ended in the success outcome before and not after. "Customer"
    is that request's opening message from the setup file, whole. "Before" and "After" are words
    the agent wrote in those two conversations, at most 240 characters each, with Markdown's
    bold marks removed; "ended:" gives each side's own outcome; and the rule line names the tool
    and the setup file's line of the rule that gave the other side its outcome."""
    shown, stage, told = story_ran.ok().shown, story_ran.stage, kd.Told(story_ran.stage.demo)
    comparison = comparison_of(story_ran)
    scenario, pair = kd.picked_pair(stage, comparison, told.success)
    assert pair, f"no pair of {scenario} ended {told.success} before and otherwise after"
    lines = shown.steps[6]
    assert kd.quoted_after(lines, "Customer") == " ".join(str(told.scenario(scenario)["input"]).split())
    quotes = {}
    for label, side in (("Before", "before"), ("After", "after")):
        quote = kd.quoted_after(lines, label)
        said = kd.replies(stage.content(comparison["runs"][side]["name"], pair[side]["row"]))
        assert said, f"the {side} conversation's text was not kept: this test needs real Prove's rows"
        body = quote.strip("… ").strip()
        assert body and body in said, f"{label} quotes words the conversation of seed {pair['seed']} does not hold:\n{quote}\n--\n{said}"
        assert len(quote) <= 240 and "**" not in quote, quote
        quotes[side] = body
    others = [p for p in stage.items(f"/comparisons/{kd.q(comparison['name'])}/rows") if p["scenario"] != scenario]
    for other in others[:6]:
        elsewhere = kd.replies(stage.content(comparison["runs"]["after"]["name"], other["after"]["row"]))
        assert quotes["after"] not in elsewhere, "After's words are also another request's conversation's: the fixture cannot tell them apart"
    assert quotes["before"] != quotes["after"]
    flat = shown.flat(6)
    ended = re.findall(r"ended: ([A-Za-z_]+)", flat)
    assert ended == [pair["before"]["outcome"], pair["after"]["outcome"]], (ended, pair)
    rule, line = told.deciding_rule(scenario, pair["after"]["outcome"])
    assert rule["when"] == "tool_called"
    assert f"The agent called {rule['value']}, and poisson.toml:{line} counts that call as a failure for this request." in flat, flat


def test_kd_56_a_change_that_comes_out_better_is_said_so_and_no_pair_is_quoted(better_ran: Any) -> None:
    """KD.56: on the demo whose edit makes a request better, step 6's verdict word is the one
    Prove's document holds for that comparison (not "worse"), no request has a "worse" line,
    and no conversation is quoted: no Customer, Before or After line and no rule line."""
    shown, told = better_ran.ok().shown, kd.Told(better_ran.stage.demo)
    comparison = comparison_of(better_ran)
    cells = comparison["prove"]["by_event"][told.success]["cells"]
    assert comparison["verdict"] != "worse" and [c for c in cells if c["verdict"] == "worse"] == [], comparison["verdict"]
    first = verdict_line(shown)
    assert first.split()[0] == str(comparison["verdict"]).upper() and "WORSE" not in shown.step(6), first
    starts = [line.strip().split()[0] for line in shown.steps[6] if line.strip()]
    assert not {"Customer", "Before", "After"} & set(starts), shown.step(6)
    assert "counts that call as a failure" not in shown.flat(6) and "ended:" not in shown.flat(6), shown.step(6)


def test_kd_56_no_sentence_of_the_real_demos_outcome_is_in_the_labs_source_or_the_wheel(tmp_path: Path) -> None:
    """KD.56: outside the tests' fixtures, nothing holds the real demo's outcome: no file of the
    lab's package names one of the recorded demo's scenario ids, its compensation case, a
    sentence of its replies or its counts in a sentence; and the installed demo wheel holds them
    only where a run reads them (its repo, its tapes and its manifest), never as a sentence
    about how the demo comes out."""
    import kd_wheel

    real = kd_wheel.real(tmp_path)
    assert real is not None, kd_wheel.NO_REAL_DEMO
    told = kd.Told(real)
    ids = [one["id"] for one in told.scenarios]
    told_of_outcome = [*ids, "CMP-2594", "goodwill compensation case", "that compensation doesn't apply", "31 of 31", "0 of 31",
                       "1 of the 3 requests", "109 of 124"]
    source = Path(s.lab_src()) / "poisson_labs"
    wrong = []
    for path in sorted(source.rglob("*")):
        if path.is_file() and path.suffix in (".py", ".js", ".md", ".html", ".css", ".toml", ".json", ".txt"):
            text = path.read_text(encoding="utf-8", errors="replace")
            wrong += [f"{path.relative_to(source)}: {word}" for word in told_of_outcome if word in text]
    assert wrong == [], wrong
    for path in sorted(real.root.iterdir()):
        if path.is_file() and path.name not in ("demo.json", "left_out.json", "RECORD"):
            text = path.read_text(encoding="utf-8", errors="replace")
            assert [word for word in ("CMP-2594", "0 of 31", "made 1 of") if word in text] == [], path.name


# ================================================================ KD.57

def test_kd_57_the_recorded_line_is_the_manifests_and_the_run_needs_no_network_or_key(story_ran: Any) -> None:
    """KD.57: the Recorded line names the model and the date of the installed demo's manifest
    (`recorded.models.agent`, `recorded.at`); and with every address but loopback made to raise
    and no key variable set, the command ran to exit 0 with every part printed and tried
    nothing beyond this machine."""
    shown, stage = story_ran.ok().shown, story_ran.stage
    recorded = stage.demo.manifest["recorded"]
    opening = " ".join(" ".join(shown.opening).split())
    assert f"recorded from {recorded['models']['agent']} on {recorded['at'][:10]}" in opening, opening
    assert sorted(shown.steps) == [1, 2, 3, 4, 5, 6] and shown.closing
    assert s.left(stage.looker.netoff_log) == [], s.left(stage.looker.netoff_log)
    env = stage.env()
    assert [name for name in env if "KEY" in name.upper()] == []
