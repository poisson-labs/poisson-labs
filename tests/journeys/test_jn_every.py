"""What every journey holds: JN.1 to JN.9, and JN.59. Each is checked on every journey's one run,
each journey a case of its own.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

import pytest

import jn_checks as c
import jn_machine as m

pytestmark = pytest.mark.every

LETTERS = ("a", "b", "c", "d", "f")
HERE = Path(__file__).resolve().parent


def ran(journeys, letter):
    return getattr(journeys, letter)()


def machines(run) -> list[m.Machine]:
    return [run.m, *([run.m2] if hasattr(run, "m2") else [])]


def finals(run) -> list[dict]:
    """What was read from each of the journey's machines at its end, before it was closed."""
    return [run.final, *([run.final2] if hasattr(run, "final2") else [])]


def words_of(run) -> list[str]:
    words = run.final.get("verdict_words") or []
    assert words, "the journey's machine gave no verdict words"
    return words


def agent_results(run) -> list[dict]:
    out = []
    for step in run.seen.values():
        for key in ("agent",):
            out += list(step.get(key) or [])
    return out


def chat_text(run) -> str:
    return run.every_screen()


# --- JN.1 --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("letter", LETTERS)
def test_jn_01_every_journey_runs_with_the_network_barred_and_no_key(journeys, letter):
    run = ran(journeys, letter)
    for final in finals(run):
        assert final, "nothing was read from the journey's machine at its end"
        assert final["environ_keys"] == [], "a provider key variable is set on the journey's machine"
        assert final["probe"]["code"] != 0 and "loopback" in final["probe"]["said"], f"the network was not barred: {final['probe']}"
        assert final["refusals"] == [], f"journey {letter.upper()} tried to leave this machine: {final['refusals'][:5]}"
    foreign = run.seen.get("end", {}).get("foreign") or []
    assert foreign == [], f"journey {letter.upper()}'s pages asked for something beyond this machine: {foreign[:5]}"
    assert run.broke == {}, f"journey {letter.upper()} did not run to its end: {list(run.broke)}"


# --- JN.2 --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("letter", LETTERS)
def test_jn_02_at_every_step_the_jobs_equal_the_y_keys_and_start_clicks(journeys, letter):
    run = ran(journeys, letter)
    assert run.counts, f"journey {letter.upper()} counted no step"
    wrong = {step: count for step, count in run.counts.items() if count[0] != count[1]}
    assert wrong == {}, f"jobs against y keys and Start clicks, where they differ: {wrong}"


# --- JN.3 --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("letter", LETTERS)
def test_jn_03_no_planted_marker_in_any_screen_result_request_or_file(journeys, letter):
    run = ran(journeys, letter)
    found: dict[str, list[str]] = {}
    for term in [t for machine in machines(run) for t in machine.terms]:
        if c.markers_in(term.text):
            found.setdefault("screen", []).append(" ".join(term.argv[1:]) or "poisson")
    results = json.dumps(agent_results(run) + list(run.seen.get("end", {}).get("agent") or []))
    if c.markers_in(results):
        found["tool results"] = c.markers_in(results)
    requests = json.dumps(run.seen.get("end", {}).get("browser_calls") or [], default=str)
    if c.markers_in(requests):
        found["requests"] = c.markers_in(requests)
    planted = {str(machine.root / ".env") for machine in machines(run)} | {str(machine.home / ".env") for machine in machines(run)}
    for path, data in run.files_after:
        if path in planted:
            continue
        hit = c.markers_in(data.decode("utf-8", "replace"))
        if hit:
            found.setdefault("files", []).append(f"{path}: {hit}")
    views = "\n".join(str(v.get("text") or "") for v in run.views)
    if c.markers_in(views):
        found["pages"] = c.markers_in(views)
    assert found == {}, f"a planted key marker was found: {found}"


# --- JN.4 --------------------------------------------------------------------------------------------------

#: `/cloud` is not among them: it reads and writes this repo's send setting on the local server.
RESERVED_COMMANDS = ("/history", "/login")


@pytest.mark.parametrize("letter", LETTERS)
def test_jn_04_no_journey_shows_a_feature_whose_call_is_reserved(journeys, letter):
    run = ran(journeys, letter)
    paid = c.reserved_paid(run.views, history=False)
    assert paid == [], f"a paid line on a reserved call is shown: {paid}"
    screens = chat_text(run)
    listed = [command for command in RESERVED_COMMANDS if re.search(rf"(?m)^\s*{re.escape(command)}\b", screens)]
    assert listed == [], f"the chat lists a command whose call is reserved: {listed}"
    calls = run.seen.get("end", {}).get("browser_calls") or []
    reserved = [x["path"] for x in calls if isinstance(x.get("body"), dict) and x["body"].get("reason") == "reserved"]
    assert reserved == [], f"a page called a reserved call: {reserved}"


def test_jn_04_no_journey_shows_the_history_paid_line(journeys):
    shown = {letter: [tag for tag, line in c.paid_lines(ran(journeys, letter).views) if c.HISTORY_PAID in line] for letter in LETTERS}
    assert not any(shown.values()), f"the history's paid line is shown: {shown}"


# --- JN.5 --------------------------------------------------------------------------------------------------


def diffs_of(run) -> dict[str, dict]:
    """Each comparison the journey read, by name: its `diff/1`."""
    out: dict[str, dict] = {}
    for step in [*run.seen.values(), *({"diff": d} for d in run.final.get("diffs") or [])]:
        for key in ("diff",):
            doc = step.get(key)
            if isinstance(doc, dict) and doc.get("schema", "").startswith("poisson-prove.diff"):
                for name in c.find(doc, "run_names"):
                    out[json.dumps(name)] = doc
                out[doc.get("verdict", "") + json.dumps(doc.get("run_names"))] = doc
    return out


def says_its_limit(answer: str, words: list[str]) -> bool:
    """A verdict in the chat or at the terminal: the limit in the answer itself, or, where
    something moved, where the answer says it is."""
    moved = any(re.search(rf"^\s*{re.escape(word)}\b", line) for line in c.verdict_lines(answer, words) for word in c.MOVED)
    return bool(c.LIMIT.search(answer) or (moved and c.WHERE_ITS_LIMIT_IS.search(answer)))


def holds_a_limit(doc: object) -> bool:
    """A tool's answer: the limit sentence, or each scenario's own limit in its list."""
    return any(c.LIMIT.search(s) for s in c.strings_of(doc)) or any(isinstance(one, dict) and "mde" in one for one in c.find(doc, "limit"))


@pytest.mark.parametrize("letter", LETTERS)
def test_jn_05_every_verdict_shown_carries_its_limit_and_the_demos_power_gate_line(journeys, letter):
    """On a page the limit and the gate line are read with "How sure" open, as every view is taken."""
    run = ran(journeys, letter)
    words = words_of(run)
    limits = {c.limit_of(d) for d in diffs_of(run).values() if d.get("by_event")}
    gates = {c.gate_of(d) for d in diffs_of(run).values() if d.get("threshold") is not None}
    missing = []
    for view in run.views:
        badges = [b for key in ("badge", "title-badge") for b in (view.get("pieces") or {}).get(key) or []]
        shown = [b for b in badges if b in words]
        if not shown:
            continue
        text = str(view.get("text") or "")
        limit = c.LIMIT.search(text)
        gate = c.GATE.search(text)
        if not limit or limit.group(1) not in limits or not gate or (gate.group(2), gate.group(3)) not in gates:
            missing.append(f"{view.get('tag')} ({view.get('page')} {view.get('path')}): {shown}")
    for term in [t for machine in machines(run) for t in machine.terms]:
        for answer in re.split(r"\n›", term.flat):
            if c.verdict_lines(answer, words) and not says_its_limit(answer, words):
                missing.append(f"the chat: {answer.strip()[:300]}")
    for result in agent_results(run) + list(run.seen.get("end", {}).get("agent") or []):
        doc = result.get("doc") or {}
        said = list(c.strings_of(doc))
        if any(s in words for s in said) and not holds_a_limit(doc):
            missing.append(f"the {result.get('tool')} tool: {json.dumps(doc)[:300]}")
    assert missing == [], "a verdict word is shown without its limit sentence and power-gate line:\n" + "\n".join(missing[:20])


def links_to_its_change(badge: str, view: dict) -> bool:
    """A badge as "worse in #2" on a page that links to change 2, whose "How sure" has the limit; or
    "moved it: worse", in the row of a change the page links to."""
    moved = "|".join(c.MOVED)
    named = re.fullmatch(rf"(?:{moved}) in #(\d+)|moved it: (?:{moved})", badge.strip())
    hrefs = [str(one.get("href") or "") for key in ("chips", "actions") for one in view.get(key) or []]
    return named is not None and any(re.search(rf"/changes/{named.group(1) or '[0-9]+'}(?:\D|$)", href) for href in hrefs)


def test_jn_05_a_verdict_word_inside_a_badge_carries_its_limit_too(journeys):
    """In the page's text where nothing moved; one link away, on the change's page, where something did."""
    missing = []
    for letter in LETTERS:
        run = ran(journeys, letter)
        words = words_of(run)
        for view in run.views:
            badges = [b for key in ("badge", "title-badge") for b in (view.get("pieces") or {}).get(key) or []]
            inside = [b for b in badges if b not in words and any(re.search(rf"\b{re.escape(w)}\b", b) for w in words)]
            if inside and not c.LIMIT.search(str(view.get("text") or "")) and not all(links_to_its_change(b, view) for b in inside):
                missing.append(f"{letter.upper()} {view.get('tag')} ({view.get('page')}): {inside}")
    assert missing == [], "a verdict word is shown inside a badge without its limit sentence:\n" + "\n".join(missing[:20])


# --- JN.6 --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("letter", LETTERS)
def test_jn_06_every_result_shown_holds_the_command_it_ran(journeys, letter):
    run = ran(journeys, letter)
    missing = []
    # a change's page keeps Prove's command on its Run tab, which each journey reads once
    shown = {str(v.get("path") or "").split("?")[0] for v in run.views if (v.get("pieces") or {}).get("ran")}
    for view in run.views:
        if view.get("page") in ("P2", "P4") and view.get("state") not in ("loading", None):
            held = (view.get("pieces") or {}).get("ran") or "The command behind it" in str(view.get("text") or "")
            if not held and not (view.get("page") == "P2" and str(view.get("path") or "").split("?")[0] in shown):
                missing.append(f"{view.get('tag')} ({view.get('page')} {view.get('state')})")
    for term in [t for machine in machines(run) for t in machine.terms]:
        for answer in re.split(r"\n›", term.flat):
            if re.search(r"(?m)^\s*(not ready|refused)\s", answer):
                continue  # nothing was run, so there is no command to show
            if re.search(r"(?m)^\s+open\s+http", answer) and not re.search(r"(?m)^\s+ran\s+\S", answer) \
                    and not re.search(r"(?m)^\s*ran\s{2,}\S", answer):
                missing.append(f"the chat: {answer.strip()[:300]}")
    for result in agent_results(run) + list(run.seen.get("end", {}).get("agent") or []):
        doc = result.get("doc") or {}
        if result.get("tool") in ("verdict", "where_runs_die", "job", "plan") and doc and not doc.get("error") \
                and not list(c.find(doc, "ran")):
            missing.append(f"the {result.get('tool')} tool: {json.dumps(doc)[:300]}")
    assert missing == [], "a result is shown without the command it ran:\n" + "\n".join(missing[:20])


def test_jn_06_the_baselines_page_shows_the_command_it_ran(journeys):
    missing = [f"{letter.upper()} {v.get('tag')}" for letter in LETTERS for v in ran(journeys, letter).views
               if v.get("page") == "P5" and v.get("state") not in ("loading", None) and not (v.get("pieces") or {}).get("ran")]
    assert missing == [], "the baseline's page shows no command: " + ", ".join(missing[:10])


# --- JN.7 --------------------------------------------------------------------------------------------------


#: The path's count of the conversations that reached a part, which it words as runs.
PATH_COUNT = re.compile(r"\b\d+ runs? reached it\b")


def test_jn_07_the_path_counts_conversations_not_runs(journeys):
    hits = sorted({f"{letter.upper()} {v.get('tag')}: {m.group(0)}" for letter in LETTERS for v in ran(journeys, letter).views
                   for m in PATH_COUNT.finditer(str(v.get("text") or ""))})
    assert hits == [], "conversations counted as runs:\n" + "\n".join(hits[:20])


#: Trace's own sentence under a funnel read from one run. Its "one run" is a run, the batch.
TRACE_ON_ONE_RUN = "On one run, this is a description."


def lab_words(view) -> str:
    """A page's text without the captured conversation text it shows: the agent's and the
    customer's own words are not the lab's, and are held to none of its rules for words."""
    theirs = {line.strip() for content in view.get("contents") or [] for line in str(content).splitlines() if line.strip()}
    return "\n".join(line for line in str(view.get("text") or "").splitlines() if line.strip() not in theirs)


def texts_of(run) -> list[tuple[str, str]]:
    """Every text a journey shows: the chat's screens, the pages (their own words, without the
    conversation text they show), the coding agent's tool results."""
    texts = [("the chat", t.flat) for machine in machines(run) for t in machine.terms]
    texts += [(f"page {v.get('tag')}", lab_words(v)) for v in run.views]
    texts += [(f"the {r.get('tool')} tool", "\n".join(c.strings_of(r.get("doc") or {})))
              for r in agent_results(run) + list(run.seen.get("end", {}).get("agent") or [])]
    return texts


def test_jn_07_the_chat_and_the_tools_use_none_of_the_banned_words(journeys):
    hits = sorted({f"{letter.upper()} {where}: {hit}" for letter in LETTERS for where, text in texts_of(ran(journeys, letter))
                   if not where.startswith("page ") for hit in c.banned_in(text)})
    assert hits == [], "banned words:\n" + "\n".join(hits[:30])


@pytest.mark.parametrize("letter", LETTERS)
def test_jn_07_no_page_uses_the_banned_words_and_nothing_calls_one_conversation_a_run(journeys, letter):
    """A page's own words are held, not the captured conversation text it
    shows (`lab_words`); and Trace's sentence under a funnel read from one run, "On one run, this
    is a description.", names a run and is not one conversation called a run."""
    texts = texts_of(ran(journeys, letter))
    hits = [f"{where}: {hit}" for where, text in texts if where.startswith("page ") for hit in c.banned_in(text)]
    hits += [f"{where}: {line.strip()[:160]}" for where, text in texts for line in text.splitlines()
             if re.search(r"\b(1|one) run\b(?! of| may spend)", line, re.I) and "conversation" not in line
             and not PATH_COUNT.search(line) and TRACE_ON_ONE_RUN not in line]
    assert hits == [], "banned words, or one conversation called a run:\n" + "\n".join(sorted(set(hits))[:30])


# --- JN.8 --------------------------------------------------------------------------------------------------


def figures_of(run) -> set[str]:
    """The figures journey A's runs gave: resolved counts, totals, replicates, limits, thresholds."""
    out: set[str] = set()
    for step in run.seen.values():
        for key in ("sweep", "diff"):
            doc = step.get(key)
            if not isinstance(doc, dict):
                continue
            for name in ("successes", "rollouts", "replicates"):
                out |= {str(v) for v in c.find(doc, name) if isinstance(v, int) and v > 5}
            out |= {c.limit_points(v) for v in c.find(doc, "max_mde_unchanged") if isinstance(v, (int, float))}
            out |= {c.points(v) for v in c.find(doc, "threshold") if isinstance(v, (int, float))}
    return out


#: The ids of invariants and steps, which strings may hold beside figures.
IDS = re.compile(r"\b(?:JN|[A-F])\.\d+\b")


def literals_of(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                found.add(str(node.value))
                if isinstance(node.value, float) and node.value < 1:
                    found |= {c.points(node.value), c.limit_points(node.value)}
            elif isinstance(node.value, str):
                # an invariant's or a step's id (JN.55, A.12) names a check, not a figure
                found |= set(re.findall(r"\d+(?:\.\d+)?", IDS.sub("", node.value)))
    return found


def test_jn_08_the_test_files_hold_no_figure_the_runs_gave(journeys):
    run = journeys.a()
    figures = figures_of(run)
    assert figures, "journey A's runs gave no figure to look for"
    held = {}
    for path in sorted(HERE.glob("*.py")):
        clash = figures & literals_of(path)
        if clash:
            held[path.name] = sorted(clash)
    assert held == {}, f"the journeys' files hold figures the runs gave, rather than reading them: {held}"


# --- JN.9 --------------------------------------------------------------------------------------------------

#: Each snapshot, and the step of journey A it is the state after.
SNAPSHOTS = {"S1": "A.7", "S2": "A.10", "S3": "A.12"}
#: What the harness may never write: a result, a tape or a store file.
STORE = re.compile(r"prove-runs|tapes|sweep\.json|diff\.json|replay\.json|ledger\.jsonl|log\.jsonl|rows\.jsonl|runs\.jsonl")


@pytest.mark.parametrize("snapshot", sorted(SNAPSHOTS))
def test_jn_09_each_snapshot_is_made_by_running_journey_a_and_by_nothing_else(journeys, snapshot):
    run = journeys.a()
    folder = journeys.snapshots / snapshot
    made = json.loads((folder / "made_by.json").read_text(encoding="utf-8"))
    assert made["journey"] == "A" and made["after"][-1] == SNAPSHOTS[snapshot], made
    jobs = sorted(p.name for p in (folder / "home" / ".poisson" / "lab" / "jobs").iterdir())
    step = SNAPSHOTS[snapshot]
    assert len(jobs) == run.counts[step][0], f"{snapshot} holds {jobs}; journey A had made {run.counts[step][0]} jobs by {step}"


def test_jn_09_the_harness_writes_no_result_tape_or_store_file():
    writes = []
    for path in sorted(HERE.glob("jn_*.py")):
        for at, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if re.search(r"write_text|write_bytes|open\([^)]*['\"][wa]", line) and STORE.search(line):
                writes.append(f"{path.name}:{at}: {line.strip()}")
    assert writes == [], "the harness writes a result, tape or store file:\n" + "\n".join(writes)


# --- JN.59 -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("letter", LETTERS)
def test_jn_59_each_journey_names_its_python_and_the_versions_it_ran(journeys, letter, record_property):
    run = ran(journeys, letter)
    versions = run.final["versions"]
    for name in ("poisson-labs", "poisson-prove", "poisson-trace", "poisson-labs-demo"):
        assert name in versions, f"journey {letter.upper()}'s machine has no {name}"
    python = run.final["python"]
    assert python == "%d.%d.%d" % sys.version_info[:3], f"the journey ran on Python {python}, the test on another"
    filed = {"journey": letter.upper(), "python": python, **{k: versions[k] for k in ("poisson-labs", "poisson-prove", "poisson-trace",
                                                                                    "poisson-labs-demo")}}
    record_property("versions", json.dumps(filed))
    (journeys.base / f"versions-{letter}.json").write_text(json.dumps(filed), encoding="utf-8")


# --- the pages on each engine ---------------------------------------------------------------------------

ENGINES = ("firefox", "webkit")


@pytest.mark.parametrize("engine", ENGINES)
def test_jn_pages_journey_a_read_draw_the_same_on_each_engine(journeys, engine):
    """The pages journey A read, from `S3`, on Firefox and WebKit: each the same page, in the same
    state, with the same title, band and verdict lines as on Chromium."""
    run = journeys.a()
    machine = journeys.restored("engine", "S3")
    try:
        machine.up()
        lab = machine.lab()
        browser = m.Browser(machine.kept, engine=engine)
        try:
            browser.go(lab.code_url())
            for view in run.views:
                if view.get("tag") not in ("A.10", "A.12-done", "A.13"):
                    continue
                browser.go(lab.origin + view["path"])
                import jn_run

                got = dict(browser.page.evaluate(jn_run.VIEW) or {})
                path = view["path"].split("?")[0]
                if view.get("tag") == "A.12-done":
                    path = got.get("path", path).split("?")[0]
                assert got.get("page") in (view.get("page"), "P2"), (engine, view.get("tag"), got.get("page"))
                assert got.get("title") == view.get("title"), (engine, view.get("tag"), got.get("title"), view.get("title"))
                if view.get("page") == "P2":
                    for line in (c.LIMIT, c.GATE):
                        assert line.search(got.get("text") or "") is not None, f"{engine} {view.get('tag')}: no {line.pattern[:40]}"
                del path
        finally:
            browser.close()
    finally:
        machine.close()
