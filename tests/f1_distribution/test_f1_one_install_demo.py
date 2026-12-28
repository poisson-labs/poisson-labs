"""F1.34, steps 17 to 21, and F1.38 for them: the demo's first run on the installed wheel, with
every address but loopback barred and no key in the shell (lane E).

The journey is made once for the run, in a fresh environment of its own (`f1_one_install_demo.py`):
`poisson` at a pseudo-terminal in a new empty folder, then the baseline and the comparison
planned and started over loopback the way the dashboard's pages do it. Each test reads one step
of what it saw. A step that broke is that step's failure, and the steps after it say which step
they wait on.

No figure is written here. The demo's manifest is read from the installed distribution; every
count, verdict and limit is read from the documents and the store Prove wrote for the runs the
journey made. A stand-in Prove replays nothing and a stand-in demo holds no repo, so the tests
of steps 18 to 21, and of laying the demo down at step 17, fail plainly while one is installed.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tomllib
from collections.abc import Iterator
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from typing import Any

import pytest

import f1_one_install as s5
import f1_one_install_demo as d
import f1_support as s
from f1_one_install_demo import at_step, the_demo
from f1_support import Lab

pytest_plugins = ("f1_one_install_start",)

#: The tools the install brings, in the banner's order.
BROUGHT = ("prove", "trace", "tasks", "break", "graph")
FIRST_RUN = "Poisson tells you whether a change made your system better or worse, and how sure the measurement is."
STARTED = re.compile(r"started the local server at localhost:(\d+)")
STAYS = "it keeps running after the chat closes; poisson down stops it."
MODEL_STEP = "setup 1 of 3 · the model"
KEYS_STEP = "setup 2 of 3 · keys"
REPO_STEP = "setup 3 of 3 · the repo"
#: The model step's three lines, the free space being the machine's own.
MODEL_LINES = re.compile(
    re.escape("Poisson words its answers with a small open model on your machine: qwen3:4b-instruct-2507-q4_K_M through Ollama, "
              "a 2.5 GB download (")
    + r"\d+(\.\d)? GB free here\)\. "
    + re.escape("It never decides a verdict, a number or a bound. Every slash command works without it.")
)  # fmt: skip
PULL_IT = "Pull it now? [y/N]"
NOT_INSTALLED = "Ollama is not installed. install Ollama: https://ollama.com/download · or word answers with an API: /model api"
#: The other state lines a machine that has Ollama may be in.
WITH_OLLAMA = (
    re.compile(re.escape("Ollama is installed and not running. start it: ollama serve")),
    re.compile(re.escape("qwen3:4b-instruct-2507-q4_K_M is already on this machine.")),
    re.compile(r"Not enough free space: 2\.5 GB to download and \d+(\.\d)? GB free\. Nothing was pulled\."),
)
DEMO_CHOICE = "an airline support system with recorded model replies: no key, $0"
OWN_CHOICE = "2 Use this repo"
DECISIONS = ("how the system is called", "the scenarios", "what counts as not resolved", "the spending cap")
REPLAYS = "It replays recorded replies: no key is used and no model is called."
LIMIT = "This run catches a change of {L} points or more at least 4 times in 5, and can miss a smaller one."
LET_THROUGH = ("Prove's default asks a design to catch a change of 20 points; this demo's {replicates} conversations a scenario a side "
               "were let through at {points} points.")  # fmt: skip
VERDICT_WORDS = re.compile(r"\b(?:worse|better|mixed|unchanged)\b|too small to tell")
#: A sum of no dollars as a screen prints it: `$0`, and no figure after it.
NO_DOLLARS = re.compile(r"\$0(?!\.?\d)")
CITE = re.compile(r"(?<![\w./-])([\w-][\w./-]*\.[A-Za-z]\w*):(\d+)\b")
#: Where the journey may write under its home folder: the lab's home, the chat's state folder,
#: and Prove's own cache folder, which Prove writes on its first run.
MAY_WRITE = (".poisson/lab/", ".local/state/poisson-labs/", ".cache/poisson-prove/")


# --- reading what the journey kept ------------------------------------------------------------------


def place(screen: str, what: str, tail: int = 3000) -> int:
    at = screen.find(what)
    assert at >= 0, f"the screen does not say {what!r}:\n{screen[-tail:]}"
    return at


def between(screen: str, start: str, *ends: str) -> str:
    """The screen from `start` to the first of `ends` after it, or to its end."""
    began = place(screen, start)
    stops = [at for at in (screen.find(end, began + len(start)) for end in ends) if at >= 0]
    return screen[began : min(stops) if stops else len(screen)]


def strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for held in value.values():
            yield from strings(held)
    elif isinstance(value, list):
        for held in value:
            yield from strings(held)


def names(jobs: list[dict[str, Any]]) -> list[str]:
    return sorted(job["name"] for job in jobs)


def job_of(demo: d.Demo, kind: str) -> dict[str, Any]:
    """What step 21 read of the one job of a kind: the job, the files it kept, and the
    conversations Prove stored for it."""
    held = [one for one in at_step(demo, "21")["jobs"].values() if one["job"]["kind"] == kind]
    assert len(held) == 1, f"{len(held)} jobs of kind {kind!r}: {[one['job']['name'] for one in at_step(demo, '21')['jobs'].values()]}"
    return held[0]


def success(demo: d.Demo) -> str:
    """The outcome that counts as resolved, from the demo's own setup file as it was laid down."""
    return str(tomllib.loads(at_step(demo, "21")["setup"])["outcomes"]["success"])


def resolved(rows: list[dict[str, Any]], word: str, key: str = "outcome") -> dict[str, tuple[int, int]]:
    """For each scenario, how many of its conversations resolved, and how many there are."""
    out: dict[str, tuple[int, int]] = {}
    for row in rows:
        done, of = out.get(row["scenario"], (0, 0))
        out[row["scenario"]] = (done + (1 if row[key] == word else 0), of + 1)
    return out


def tape_of(row: dict[str, Any]) -> str:
    """The file name of the tape a conversation is recorded under."""
    return f"{row['config_hash']}-{int(row['seed'])}.jsonl.gz"


def limit_sentence(diff: dict[str, Any]) -> str:
    """The limit sentence for a comparison, its figure read from Prove's own document: the
    limit of the event the verdict's lines are about, as points to one decimal, rounded up."""
    by_event = diff["by_event"]
    panel = by_event["resolved"] if "resolved" in by_event else by_event[diff["events"][0]]
    figure = panel["max_mde_unchanged"]
    assert figure is not None, "every scenario moved, so the demo's comparison has no limit to state"
    points = (Decimal(str(figure)) * 100).quantize(Decimal("0.1"), rounding=ROUND_CEILING)
    return LIMIT.format(L=f"{points:.1f}")


def let_through(manifest: dict[str, Any]) -> str:
    """The demo's second line beside the limit, its two figures the installed manifest's: the
    conversations a scenario a side, and the size the design was let through at, as points."""
    points = (Decimal(str(manifest["design"]["max_mde"])) * 100).normalize()
    return LET_THROUGH.format(replicates=manifest["replicates"], points=format(points, "f"))


# --- F1.38: the bar itself ------------------------------------------------------------------------------


def test_f1_38_the_loopback_only_bar_refuses_what_is_not_loopback_and_lets_loopback_through(tmp_path: Path) -> None:
    # The check can fail: under the bar a connection or a lookup beyond loopback raises, before
    # anything leaves the machine, and is written down; a loopback connection is not refused.
    code = (
        "import os, socket\n"
        "listener = socket.socket(); listener.bind(('127.0.0.1', 0)); listener.listen(1)\n"
        "socket.create_connection(listener.getsockname(), timeout=5).close()\n"
        "socket.getaddrinfo('localhost', 80)\n"
        "print('loopback: let through')\n"
        "for name, reach in (('connect', lambda: socket.socket().connect(('192.0.2.1', 9))),\n"
        "                    ('datagram', lambda: socket.socket(type=socket.SOCK_DGRAM).sendto(b'x', ('192.0.2.1', 9))),\n"
        "                    ('lookup', lambda: socket.getaddrinfo('example.invalid', 80))):\n"
        "    try:\n"
        "        reach()\n"
        "    except OSError as error:\n"
        "        print(name + ': ' + str(error))\n"
        "    else:\n"
        "        print(name + ': NOT REFUSED')\n"
        "socket.socket().connect(('192.0.2.1', 9))\n"
    )
    log = tmp_path / "refused.log"
    ran = s.run([sys.executable, "-c", code], env={"PATH": "/usr/bin:/bin", "PYTHONPATH": d.LOOPBACK_ONLY, d.REFUSED_LOG: str(log)})
    refused = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
    said = ran.out.splitlines()
    assert said[:1] == ["loopback: let through"], str(ran)
    assert len(said) == 4 and all("bar the network" in line for line in said[1:]), str(ran)
    assert ran.code != 0 and "bar the network" in ran.err, str(ran)
    assert [line.split(" ", 1)[1] for line in refused] == ["connect 192.0.2.1:9", "connect 192.0.2.1:9", "lookup 'example.invalid'",
                                                           "connect 192.0.2.1:9"], refused  # fmt: skip


# --- F1.34, step 17: `poisson` in a new empty folder, the network off, no key ---------------------------


def test_f1_34_step_17_starts_in_a_fresh_environment_with_no_key_and_every_python_barred_but_for_loopback(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "install")
    assert demo.journey.kept["2"].code == 0, str(demo.journey.kept["2"])
    checked = demo.journey.kept["3"]
    assert seen["check"] == 0 and "No broken requirements found." in checked.out, str(checked)
    assert demo.versions[s.NAME] == lab.wheel.version, "the lab installed is not this build"
    environ = demo.environ()
    assert not [key for key in environ if key.endswith("_API_KEY") or key.endswith("_TOKEN")], "a key is set in the shell"
    assert environ["PYTHONPATH"] == d.LOOPBACK_ONLY, "the journey's Pythons are not barred"
    # a clean machine's own defaults: the lab's home and the state folder are where HOME puts them
    assert "POISSON_LAB_HOME" not in environ and "XDG_STATE_HOME" not in environ
    assert environ["HOME"] == str(demo.home) != os.path.expanduser("~") and str(lab.tmp) in environ["HOME"]
    assert demo.journey.folder.name == "journey-demo" and demo.env.folder.parent == demo.journey.folder
    assert demo.acted.parent == demo.journey.folder, "the folder poisson is run in is not this journey's own"


def test_f1_34_step_17_the_banner_names_every_tool_the_install_brought_each_with_its_installed_version(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "17")
    lines = [line.strip() for line in seen["lines"].splitlines() if line.strip()]
    name = f"poisson labs  {demo.versions[s.NAME]}"
    assert name in lines, f"no line is {name!r}:\n{seen['lines'][:2000]}"
    tools = " · ".join(f"{word} {demo.versions[f'poisson-{word}']}" for word in BROUGHT)
    assert lines[lines.index(name) + 1] == tools, f"the line under the name is not {tools!r}:\n{seen['lines'][:2000]}"
    # No line counts the tools.
    for at, term in enumerate(demo.terms):
        assert not re.search(r"(?i)\b(four|five|4|5) tools\b", term.text), f"chat {at + 1} counts the tools:\n{term.text[:3000]}"


def test_f1_34_step_17_the_first_run_sentence_then_the_local_server_started_at_its_port(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "17")
    screen = seen["screen"]
    sentence = place(screen, FIRST_RUN)
    started = STARTED.search(screen)
    assert started is not None, f"no line says the local server was started at localhost and a port:\n{seen['lines'][:3000]}"
    assert place(screen, f"poisson labs  {demo.versions[s.NAME]}".replace("  ", " ")) < sentence < started.start() < place(screen, MODEL_STEP)
    # the line says the server outlives the chat, and what stops it
    assert STAYS in screen[started.end() : started.end() + 120], screen[started.start() : started.end() + 120]
    # the server it names is this journey's own, and it answers
    assert seen["port"] is not None and int(started.group(1)) == seen["port"], (started.group(0), seen["port"])
    assert seen["health"] == 200, f"the local server did not answer its health call: {seen['health']}"
    assert (demo.lab_home / "service.token").is_file() and demo.lab_home == demo.home / ".poisson" / "lab"


def test_f1_34_step_17_the_local_server_takes_the_port_the_journey_gives_it_never_7878(lab: Lab) -> None:
    """The journey hands every command it runs a port of its own in `POISSON_LAB_TEST_PORT`, as
    every other test box does, so the first run's server never takes 7878, which another run on
    the same computer may hold; and the server step 17 started listens there."""
    if str(Path(__file__).resolve().parents[1]) not in sys.path:
        sys.path.append(str(Path(__file__).resolve().parents[1]))
    from lab_ports import TEST_PORT_VARIABLE

    demo = the_demo(lab)
    given = demo.environ().get(TEST_PORT_VARIABLE)
    assert given is not None and given.isdecimal() and given != "7878", f"the journey gives the server no port of its own: {given!r}"
    assert demo.environ().get(TEST_PORT_VARIABLE) == given, "the journey's port changed between its commands"
    seen = at_step(demo, "17")
    assert seen["port"] == int(given), (seen["port"], given)


def test_f1_34_step_17_setup_1_of_3_is_the_model_step_with_this_machines_state_or_its_question_answered_n(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "17")
    step = between(seen["screen"], MODEL_STEP, KEYS_STEP, REPO_STEP, d.USE_THE_DEMO)
    found = MODEL_LINES.match(step, len(MODEL_STEP) + 1)
    assert found is not None, f"the model step's three lines are not under its header:\n{step}"
    then = step[found.end() :].strip()
    path = demo.environ()["PATH"]
    absent = shutil.which("ollama", path=path) is None and not (sys.platform == "darwin" and Path("/Applications/Ollama.app").exists())
    if absent:
        # a machine without Ollama: the state's line in place of the question, and nothing asked
        assert then.startswith(NOT_INSTALLED), f"the model step does not say Ollama is not installed:\n{step}"
        assert "[y/N]" not in step and "n" not in seen["typed"], (step, seen["typed"])
    elif then.startswith(PULL_IT):
        assert "n" in seen["typed"], f"the question was not answered n: {seen['typed']}"
    else:
        assert any(line.match(then) for line in WITH_OLLAMA), f"the model step ends in none of its states:\n{step}"
    # nothing was pulled, and the chat went on with no model
    assert not (demo.home / ".ollama").exists(), "a model folder was made with no y"
    assert "y" not in seen["typed"] and seen["reached"]


def test_f1_34_step_17_setup_2_of_3_says_no_key_was_found_and_the_demo_needs_none(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "17")
    screen = seen["screen"]
    assert place(screen, MODEL_STEP) < place(screen, KEYS_STEP) < place(screen, REPO_STEP)
    step = between(screen, KEYS_STEP, REPO_STEP)
    assert re.search(r"(?i)\bno keys? (was |were |is |are )?found\b|\bnone (was |were )?found\b|\bfound none\b|\bmissing\b", step), \
        f"the keys step does not say no key was found:\n{step}"
    assert "needs none" in step, f"the keys step does not say the demo needs none:\n{step}"


def test_f1_34_step_17_the_keys_step_looked_in_a_stand_in_keychain_and_never_in_this_computers_own(lab: Lab) -> None:
    """The journey's machine puts a stand-in `security` first on its PATH, as journey A's machine
    does, so the keys step's look-ups reach it and none reaches `/usr/bin/security`: what the step
    shows never depends on what this computer's keychain holds, and nothing is written to it."""
    demo = the_demo(lab)
    seen = at_step(demo, "17")
    stand_in = getattr(demo, "keychain", None)
    assert stand_in is not None, "the demo's machine has no stand-in keychain"
    path = demo.environ()["PATH"]
    assert shutil.which("security", path=path) == str(stand_in), f"the security found on the journey's PATH is not the stand-in: {path}"
    folders = path.split(os.pathsep)
    assert folders.index(str(stand_in.parent)) < folders.index("/usr/bin"), path
    lines = demo.keychain_lines()
    step = between(seen["screen"], KEYS_STEP, REPO_STEP)
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        assert name in step, step
        assert any(line.split()[:1] == ["find-generic-password"] and name in line.split() for line in lines), \
            f"the keys step's look-up of {name} did not reach the stand-in: {lines}"
    assert not any(line.split()[:1] == ["-i"] or "add-generic-password" in line for line in lines), lines


def test_f1_34_step_17_setup_3_of_3_offers_the_demo_repo_and_this_repo(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "17")
    step = between(seen["screen"], REPO_STEP)
    assert place(step, d.USE_THE_DEMO) < place(step, DEMO_CHOICE) < place(step, OWN_CHOICE), step
    assert seen["ended"] is None, "the chat ended before the repo was chosen"


def test_f1_34_step_17_choosing_1_lays_the_demo_down_in_a_new_folder_named_for_its_system_with_its_path_in_one_line(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "17-demo")
    folder = demo.demo_folder
    assert folder == demo.acted / demo.manifest["system"]
    assert seen["laid"] and seen["here"] == [demo.manifest["system"]], f"the folder acted in holds {seen['here']}"
    assert (folder / "poisson.toml").is_file() and (folder / ".git").is_dir()
    assert tomllib.loads((folder / "poisson.toml").read_text(encoding="utf-8"))["system"]["name"] == demo.manifest["system"]
    # The path is whole on one line of what the chat printed after the `1`.
    said = demo.terms[0].text
    paths = {str(folder), os.path.realpath(folder)}
    assert [line for line in said.splitlines() if any(path in line for path in paths)], f"no line holds the demo's path {folder}:\n{said[-3000:]}"
    assert any(path in seen["screen"] for path in paths)


def test_f1_34_step_17_the_setup_review_shows_the_four_decisions_and_the_plan_for_one_conversation_follows(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "17-demo")
    screen = seen["screen"]
    assert seen["followed"], ("after the demo was laid down the same chat did not go on to the plan for one conversation:\n"
                              + demo.terms[0].text[-3000:])  # fmt: skip
    review = screen[: screen.index(d.RUN_IT)]
    for decision in DECISIONS:
        assert decision in review, f"the review does not show {decision!r}:\n{review}"
    # each decision's evidence is a file and a line of the demo as it was laid down
    cites = sorted(set(CITE.findall(review)))
    assert len(cites) >= len(DECISIONS), f"the review cites {cites}"
    for file, line in cites:
        held = demo.demo_folder / file
        assert held.is_file(), f"the review cites {file}:{line}, and the demo holds no such file"
        assert 1 <= int(line) <= len(held.read_text(encoding="utf-8", errors="replace").splitlines()), f"{file} has no line {line}"
    # the demo's file is accepted as it ships: nothing is marked for confirming and nothing is asked before the plan
    assert "# confirm" not in review and "[y/N]" not in review, review


def test_f1_34_step_17_nothing_printed_names_poisson_cloud_or_login(lab: Lab) -> None:
    demo = the_demo(lab)
    at_step(demo, "17")
    assert demo.terms, "no chat was run"
    for at, term in enumerate(demo.terms):
        found = re.search(r"(?i)poisson cloud|\blog ?in\b", term.text)
        assert found is None, f"chat {at + 1} printed {found.group(0)!r}:\n{term.text[max(0, found.start() - 400) : found.end() + 200]}"
    if not demo.stand_ins:
        # it is held for the whole journey: every later step printed in the same chats
        at_step(demo, "21")


# --- step 18: `y` at the plan for one conversation ------------------------------------------------------


def test_f1_34_step_18_the_plan_for_one_conversation_says_it_replays_recorded_replies_at_no_dollars(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "18")
    said = seen["before_y"]
    assert said.rstrip().endswith(d.RUN_IT), said[-600:]
    assert REPLAYS in said, f"the plan does not say it replays recorded replies:\n{said}"
    assert NO_DOLLARS.search(said), f"the plan does not say $0:\n{said}"
    assert re.search(r"(?<![\d.,])1 conversations?\b", said), f"the plan is not for one conversation:\n{said}"
    assert re.search(r"\bcap \$\d", said), f"the plan does not show its cap:\n{said}"
    # nothing ran before the y, and the plan it started is the one-conversation plan, needing no key
    assert seen["jobs_before"] == [], f"a job was there before the y: {names(seen['jobs_before'])}"
    plan = seen["plan"]
    assert plan is not None and plan["kind"] == "smoke" and plan["episodes"] == 1, plan
    assert plan["keys"] == [] and plan["estimate_usd"] is not None and Decimal(plan["estimate_usd"]) == 0, (plan["keys"], plan["estimate_usd"])


def test_f1_34_step_18_y_runs_the_one_conversation_and_it_is_replayed_from_a_tape_of_the_baselines_side(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "18")
    job = seen["job"]
    assert job["kind"] == "smoke" and job["status"] == "done", (job, demo.screens(2000))
    assert job["started"]["client"] == "chat", job["started"]
    held = job_of(demo, "smoke")
    assert held["job"]["name"] == job["name"]
    smoke = demo.manifest["smoke"]
    assert [(row["scenario"], row["replicate_index"]) for row in held["rows"]] == [(smoke["scenario"], smoke["replicate"])], held["rows"]
    assert tape_of(held["rows"][0]) in {tape["file"] for tape in demo.manifest["sides"]["base"]["tapes"]}
    assert held["replay"] is not None and held["replay"]["misses"] == [], held["replay"]


def test_f1_34_step_18_the_answer_is_the_resolved_count_prove_stored_for_that_conversation(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "18")
    (done, of), = resolved(job_of(demo, "smoke")["rows"], success(demo)).values()
    assert of == 1
    wanted = f"{demo.manifest['system']} resolved {done} of 1 conversation"
    assert wanted in seen["after_y"], f"the answer does not say {wanted!r}:\n{seen['after_y']}"
    # one conversation has no verdict
    found = VERDICT_WORDS.search(seen["after_y"])
    assert found is None, f"the answer for one conversation says {found.group(0)!r}:\n{seen['after_y']}"


# --- step 19: in the dashboard the chat opened, Run baseline, then Start -------------------------------


def test_f1_34_step_19_the_chat_opened_the_dashboard_on_the_systems_changes_and_printed_the_same_address(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "18")
    assert not seen["other_chat"], "the chat that laid the demo down did not go on to the one conversation, so it opened nothing"
    port = at_step(demo, "17")["port"]
    address = f"http://localhost:{port}/{d.q(demo.manifest['system'])}/changes"
    opened = seen["opened"]
    assert len(opened) == 1, f"the browser was asked to open {opened}"
    assert opened[0].split("?")[0] == address, f"the browser was opened on {opened[0].split('?')[0]}, not {address}"
    assert address in seen["after_y"], f"the chat does not print {address}:\n{seen['after_y']}"
    # the one-time code that opens the session is in the address the browser is given, and never on the screen
    code = dict(part.partition("=")[::2] for part in opened[0].partition("?")[2].split("&")).get("code")
    assert code, f"the address the browser was given holds no one-time code: {opened[0].split('?')[0]}"
    assert all(code not in term.text for term in demo.terms), "the one-time code was printed"
    assert at_step(demo, "19")["session"] == "the address the chat opened"


def test_f1_34_step_19_run_baseline_plans_the_manifests_replicates_a_scenario_at_no_dollars_and_makes_no_job(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "19")
    manifest, plan = demo.manifest, seen["plan"]
    assert plan["kind"] == "baseline" and plan["ready"] is True, plan.get("not_ready")
    assert sorted(plan["covers"]) == sorted(manifest["scenarios"]), plan["covers"]
    assert plan["episodes"] == manifest["replicates"] * len(manifest["scenarios"]), plan["episodes"]
    assert plan["estimate_usd"] is not None and Decimal(plan["estimate_usd"]) == 0, plan["estimate_usd"]
    assert plan["keys"] == [], f"the plan's key check lists {plan['keys']}"
    assert REPLAYS in list(strings(plan)), "the plan does not say it replays recorded replies"
    # a plan is no job: the job is there only after Start
    assert names(seen["jobs_after_plan"]) == names(seen["jobs_before"]), "planning the baseline made a job"
    assert seen["plan_before_start"]["job"] is None
    assert names(seen["jobs_after"]) == sorted([*names(seen["jobs_before"]), seen["job"]["name"]]), "Start did not make exactly one job"
    # the demo is as committed while the baseline is planned: its one edit is not made yet
    assert seen["record_before"]["change_applied_at"] is None and seen["status_before"].strip() == "", seen["status_before"]


def test_f1_34_step_19_start_runs_the_baseline_and_its_page_is_served_the_resolved_counts_prove_stored(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "19")
    manifest, job = demo.manifest, seen["job"]
    assert job["kind"] == "baseline" and job["status"] == "done", job
    assert job["started"]["client"] == "dashboard" and job["started"]["plan"] == seen["plan"]["name"], job["started"]
    assert job["progress"]["episodes_done"] == seen["plan"]["episodes"], job["progress"]
    held = job_of(demo, "baseline")
    assert seen["baseline"]["run"]["name"] in [run["name"] for run in held["file"]["runs"]], "the baseline served is not this job's run"
    # what the baseline's page is served: every conversation, and the outcome that counts as resolved
    word = seen["setup"]["parsed"]["outcomes"]["success"]
    assert word == success(demo)
    served = resolved(seen["rows"], word)
    assert {scenario: of for scenario, (_, of) in served.items()} == {scenario: manifest["replicates"] for scenario in manifest["scenarios"]}, served
    assert served == resolved(held["rows"], word), "the page is served other counts than Prove stored for the run"


# --- step 20: Back to changes, Run simulation, then Start ---------------------------------------------


def test_f1_34_step_20_run_simulation_plans_the_working_tree_with_the_demos_one_edit_against_the_baseline(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "20")
    manifest, plan = demo.manifest, seen["plan"]
    # the working tree holds the demo's planted change, and no other
    change = manifest["change"]
    assert seen["record"]["change_applied_at"] is not None, seen["record"]
    assert seen["status"].splitlines() == [f" M {change['file']}"], seen["status"]
    edited = (seen["system"].get("demo") or {}).get("edited") or {}
    assert (edited.get("label"), edited.get("file")) == (change["label"], change["file"]), seen["system"].get("demo")
    assert plan["kind"] == "compare" and plan["ready"] is True, plan.get("not_ready")
    assert plan["arm"]["kind"] == "working_tree" and plan["arm"]["ref"] is None, plan["arm"]
    assert plan["episodes"] == manifest["replicates"] * len(plan["covers"]), (plan["episodes"], plan["covers"])
    assert plan["estimate_usd"] is not None and Decimal(plan["estimate_usd"]) == 0 and plan["keys"] == [], (plan["estimate_usd"], plan["keys"])
    assert REPLAYS in list(strings(plan))
    assert names(seen["jobs_after_plan"]) == names(seen["jobs_before"]) and seen["plan_before_start"]["job"] is None, "planning made a job"
    job = seen["job"]
    assert job["kind"] == "compare" and job["status"] == "done", job
    assert job["started"]["client"] == "dashboard" and job["result"]["kind"] == "comparison", (job["started"], job["result"])
    assert seen["comparison"]["runs"]["before"]["name"] == at_step(demo, "19")["baseline"]["run"]["name"], seen["comparison"]["runs"]


def test_f1_34_step_20_the_change_page_is_served_proves_verdict_worse_with_the_limit_and_the_let_through_line(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "20")
    assert "comparison" in seen, f"the comparison's job made no comparison: {seen['job']}"
    diff = job_of(demo, "compare")["diff"]
    assert diff is not None, "the job kept no document of Prove's diff"
    assert diff["verdict"] == "worse", diff["verdict"]
    comparison = seen["comparison"]
    assert comparison["verdict"] == "worse" == seen["job"]["result"]["verdict"], (comparison["verdict"], seen["job"]["result"])
    assert comparison["prove"] == diff, "the page is served another document than the one Prove printed"
    assert comparison["sentence"] == diff["sentence"]
    # the page's lines, asked the way the page asks for them
    assert seen["wording"]["status"] == 200, seen["wording"]
    lines = json.loads(seen["wording"]["text"])["lines"]
    limit = limit_sentence(diff)
    assert limit in lines, f"the page's lines hold no {limit!r}: {lines}"
    assert lines[lines.index(limit) + 1 : lines.index(limit) + 2] == [let_through(demo.manifest)], lines


def test_f1_34_step_20_the_chat_says_the_same_verdict_and_its_stats_the_same_limit_and_let_through_line(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "20")
    diff = job_of(demo, "compare")["diff"]
    assert diff is not None and diff["verdict"] == "worse", diff and diff["verdict"]
    chat = seen["chat"]
    assert re.search(r"\bworse\b", chat), f"the chat's answer does not say worse:\n{chat}"
    both = f"{limit_sentence(diff)} {let_through(demo.manifest)}"
    assert both in seen["stats"], f"the limit and the let-through line are not in /stats:\n{seen['stats']}"
    assert "catches a change of" not in chat and "let through at" not in chat, f"the limit is in an answer that says what got worse:\n{chat}"
    assert "/stats" in chat, f"the chat's answer does not say where the figures are:\n{chat}"


# --- step 21: the checks after step 20 -----------------------------------------------------------------


def test_f1_34_step_21_the_system_is_the_installed_demos_and_there_is_one_job_for_each_y_and_start(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "21")
    manifest = demo.manifest
    assert [system["name"] for system in seen["systems"]] == [manifest["system"]], seen["systems"]
    assert seen["record"]["version"] == demo.versions[s5.DEMO], (seen["record"], demo.versions[s5.DEMO])
    assert tomllib.loads(seen["setup"])["system"]["name"] == manifest["system"]
    assert sorted(path.name for path in demo.acted.iterdir()) == [manifest["system"]]
    jobs = [seen["jobs"][name]["job"] for name in seen["order"]]
    assert [(job["kind"], job["status"], job["started"]["client"]) for job in jobs] == [
        ("smoke", "done", "chat"), ("baseline", "done", "dashboard"), ("compare", "done", "dashboard")], jobs  # fmt: skip
    assert {job["system"] for job in jobs} == {manifest["system"]}


def test_f1_34_step_21_each_side_ran_the_manifests_replicates_a_scenario(lab: Lab) -> None:
    demo = the_demo(lab)
    manifest = demo.manifest
    word = success(demo)
    baseline = {scenario: of for scenario, (_, of) in resolved(job_of(demo, "baseline")["rows"], word).items()}
    assert baseline == {scenario: manifest["replicates"] for scenario in manifest["scenarios"]}, baseline
    covers = at_step(demo, "20")["plan"]["covers"]
    change = {scenario: of for scenario, (_, of) in resolved(job_of(demo, "compare")["rows"], word).items()}
    assert covers and change == {scenario: manifest["replicates"] for scenario in covers}, change
    # and the page of the change is served each of those conversations on both sides
    pairs = [pair for pair in at_step(demo, "20")["pairs"] if pair["scenario"] in covers]
    assert len(pairs) == manifest["replicates"] * len(covers) and all(pair["before"] is not None and pair["after"] is not None for pair in pairs)


def test_f1_34_step_21_the_comparison_covers_every_scenario_and_its_plan_names_those_not_seen_to_be_reached(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "20")
    design = demo.manifest["design"]
    assert seen["reach"]["status"] == 200, seen["reach"]
    walked = json.loads(seen["reach"]["text"])["downstream"]["walk"]["scenarios"]
    outcome = {row["scenario"]: row["outcome"] for row in walked}
    wanted = sorted(demo.manifest["scenarios"])
    assert sorted(seen["plan"]["covers"]) == wanted and seen["plan"]["leaves_out"] == [], (seen["plan"]["covers"], seen["plan"]["leaves_out"])
    assert sorted({row["scenario"] for row in job_of(demo, "compare")["rows"]}) == wanted
    # those the walk calls not seen are run and named: one whose reach is not known is not among them
    unseen = [scenario for scenario, how in outcome.items() if how == "not_seen"]
    assert unseen and set(unseen) < set(wanted), f"the walk calls none of the scenarios not seen, or all of them: {outcome}"
    assert sorted(seen["plan"]["not_seen"]["scenarios"]) == sorted(unseen), (seen["plan"]["not_seen"], outcome)
    assert seen["plan"]["not_seen"]["conversations"] == sum(row["runs"] for row in walked if row["outcome"] == "not_seen"), (seen["plan"]["not_seen"], walked)
    if isinstance(design["outcome"], dict) and "scenario" in design["outcome"]:
        assert design["outcome"]["scenario"] not in unseen, "the scenario the design says should move was not seen to be reached"


@pytest.mark.parametrize(("kind", "side"), [("smoke", "base"), ("baseline", "base"), ("compare", "change")])
def test_f1_34_step_21_every_conversation_was_served_from_a_tape_its_side_names_with_no_miss(lab: Lab, kind: str, side: str) -> None:
    demo = the_demo(lab)
    held = job_of(demo, kind)
    named = {tape["file"] for tape in demo.manifest["sides"][side]["tapes"]}
    assert len(named) == demo.manifest["sides"][side]["count"]
    rows = held["rows"]
    assert rows and len(rows) == held["job"]["progress"]["episodes_total"] == held["job"]["progress"]["episodes_done"], held["job"]["progress"]
    asked = {tape_of(row) for row in rows}
    assert len(asked) == len(rows) and asked <= named, f"conversations with no tape of their name on {side}: {sorted(asked - named)}"
    if kind == "baseline":
        assert asked == named, "the baseline did not run every recorded conversation of its side"
    assert all(row["outcome"] is not None for row in rows), "a conversation has no outcome"
    assert held["replay"] is not None and held["replay"]["misses"] == [], held["replay"]


def test_f1_34_step_21_the_let_through_lines_figures_are_the_runs_under_the_designs_setting(lab: Lab) -> None:
    demo = the_demo(lab)
    design = demo.manifest["design"]
    diff = job_of(demo, "compare")["diff"]
    assert diff is not None
    assert diff["threshold_source"] == "recorded", diff["threshold_source"]
    assert Decimal(str(diff["threshold"])) == Decimal(str(design["max_mde"])), (diff["threshold"], design["max_mde"])
    assert design["replicates"] == demo.manifest["replicates"]
    line = let_through(demo.manifest)
    seen = at_step(demo, "20")
    assert line in json.loads(seen["wording"]["text"])["lines"] and line in seen["stats"], line


def test_f1_34_step_21_every_job_spent_nothing_and_the_gateways_ledger_holds_no_line(lab: Lab) -> None:
    demo = the_demo(lab)
    seen = at_step(demo, "21")
    assert len(seen["jobs"]) == 3, sorted(seen["jobs"])
    for name, held in seen["jobs"].items():
        spent = held["job"]["progress"]["spent_usd"]
        assert isinstance(spent, str) and Decimal(spent) == 0, f"{name} spent {spent!r}"
        assert not (held["ledger"] or "").strip(), f"{name}'s ledger holds a line:\n{held['ledger']}"
    ledgers = sorted(demo.lab_home.rglob("ledger.jsonl"))
    assert [str(file) for file in ledgers if file.read_text(encoding="utf-8").strip()] == []


def test_f1_38_steps_17_to_21_open_no_connection_and_make_no_lookup_but_loopback(lab: Lab) -> None:
    demo = the_demo(lab)
    at_step(demo, "21")
    assert demo.environ()["PYTHONPATH"] == d.LOOPBACK_ONLY and demo.environ()[d.REFUSED_LOG] == str(demo.refused)
    assert demo.refused_lines == [], "a Python of the journey reached beyond loopback:\n" + "\n".join(demo.refused_lines)
    for at, term in enumerate(demo.terms):
        assert "bar the network" not in term.text, f"chat {at + 1} printed a refusal of the bar:\n{term.text[-2000:]}"


def test_f1_34_step_21_nothing_was_written_outside_the_environment_the_folder_acted_in_the_labs_home_and_the_state_folder(lab: Lab) -> None:
    demo = the_demo(lab)
    at_step(demo, "21")
    moved = sorted(path for path in set(demo.before) | set(demo.after) if demo.before.get(path) != demo.after.get(path))
    assert moved, "nothing was seen written at all"
    outside = [path for path in moved if not path.startswith(MAY_WRITE)]
    assert outside == [], f"written under the home folder, outside the lab's home, the state folder and Prove's cache: {outside[:40]}"
    # the two folders are where a clean machine has them, and both were written
    assert any(path.startswith(MAY_WRITE[0]) for path in moved) and any(path.startswith(MAY_WRITE[1]) for path in moved), moved[:40]
    assert (demo.state / "first-run").is_file() and (demo.lab_home / "install").is_file()
    # beside the home folder the journey's own folder holds the environment, the folder acted in, and this test's records
    assert demo.left == ["empty", "env", "home", "kept"], demo.left
    assert sorted(path.name for path in demo.acted.iterdir()) == [demo.manifest["system"]]


def test_f1_34_step_21_the_chat_is_left_and_poisson_down_stops_the_local_server(lab: Lab) -> None:
    demo = the_demo(lab)
    at_step(demo, "21")
    assert demo.terms[-1].code == 0, f"the chat did not leave on /exit: {demo.terms[-1].code}\n{demo.terms[-1].text[-1500:]}"
    down = demo.journey.kept["down"]
    assert down.code == 0, str(down)
    assert demo.still_answering is False, "the local server still answered after poisson down"
    assert not (demo.lab_home / "service.address").exists()
