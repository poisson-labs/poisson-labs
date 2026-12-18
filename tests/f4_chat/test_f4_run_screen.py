"""The chat's run screen: a plan started only by a `y` at its question, the run's line, the stop,
`poisson approve NAME`, and the setup review (F4.42 to F4.46).

Each test drives the chat, or `poisson approve`, against the stand-in local server of
`f4_run_server.py` on loopback. A test at a terminal runs the chat on a pseudo-terminal; a script
pipes its lines in; plain lines type them at a terminal whose output is a pipe.
"""

from __future__ import annotations

import ast
import re
import stat
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from f4_run_server import (
    EXPIRED,
    NOT_FOUND,
    NOT_THE_SYSTEMS,
    RAN,
    RUN_IT,
    STOP_ASK,
    STOPPED,
    VERDICT_WORDS,
    change_document,
    env_for,
    plan_document,
    running_rows,
    Stand,
    home_for,
    squeezed,
    windows_while,
)
from f4_support import Box, after_home

CHAT = Path(__file__).resolve().parents[2] / "src" / "poisson_labs" / "chat"
RUNNING = re.compile(r"^running\s+(\d+) of (\d+) conversations( · \$[0-9.]+ of \$[0-9.]+)?( · about [^·]+ left)?$")


@pytest.fixture
def stands(box: Box) -> Iterator[Any]:
    """Makes a stand-in local server, points the box's lab home at it and gives the project its
    setup file; every one made is shut when the test ends."""
    made: list[Stand] = []

    def make(**how: Any) -> Stand:
        stand = Stand(**how)
        made.append(stand)
        home_for(box, stand)
        box.setup()
        return stand

    yield make
    for one in made:
        one.close()


def at_home(box: Box, **env: str | None) -> Any:
    term = box.terminal(env=env_for(box, **env))
    term.home()
    return term


def asked_plan(term: Any) -> None:
    term.submit("/plan baseline")
    term.wait_for(RUN_IT, timeout=20)


def started(term: Any, stand: Any) -> None:
    """A `y` typed at the plan's question, and the job it starts read once."""
    term.type("y")
    term.key("enter")
    deadline = time.monotonic() + 20
    while not stand.starts() and time.monotonic() < deadline:
        term.quiet(idle=0.1, timeout=0.3)
    assert stand.starts(), "the y started nothing:\n" + term.text()


def files_of(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*"))
            if p.is_file() and ".poisson" not in p.relative_to(folder).parts}


# --- F4.42 ------------------------------------------------------------------------------------------


def test_f4_42_in_script_mode_a_y_line_starts_nothing(box: Box, stands: Any) -> None:
    """It catches a planted mistake: in script mode a `y` line starts a plan."""
    stand = stands()
    ran = box.script("/plan baseline", "y", "/plan baseline", "yes", env=env_for(box))
    assert ran.code == 0, ran.said
    assert stand.asked("POST", "/plans"), "no plan was made"
    assert stand.starts() == [], [s.path for s in stand.starts()]


@pytest.mark.parametrize("answer", ["", "n", "yes", "Y", "y please", " "], ids=["Enter", "n", "yes", "Y", "y-and-more", "a space"])
def test_f4_42_in_plain_lines_any_answer_but_y_starts_nothing(box: Box, stands: Any, answer: str) -> None:
    stand = stands()
    ran = box.plain("/plan baseline", answer, env=env_for(box, TERM="dumb"))
    assert RUN_IT in ran.out, ran.said
    assert stand.starts() == []


def test_f4_42_in_plain_lines_y_starts_it_once(box: Box, stands: Any) -> None:
    stand = stands()
    ran = box.plain("/plan baseline", "y", env=env_for(box, TERM="dumb"))
    assert RUN_IT in ran.out, ran.said
    assert len(stand.starts()) == 1 and stand.starts()[0].body == {}, [(s.path, s.body) for s in stand.starts()]


def test_f4_42_at_the_end_of_input_nothing_starts(box: Box, stands: Any) -> None:
    stand = stands()
    ran = box.plain("/plan baseline", env=env_for(box, TERM="dumb"))
    assert RUN_IT in ran.out, ran.said
    assert stand.starts() == []


@pytest.mark.parametrize("keys", [["enter"], ["n", "enter"], ["ctrl-c"], ["ctrl-d"], ["Y", "enter"], ["esc"]],
                         ids=["Enter", "n", "Ctrl-C", "Ctrl-D", "Y", "Esc"])
def test_f4_42_at_a_terminal_only_y_starts_it(box: Box, stands: Any, keys: list[str]) -> None:
    stand = stands()
    with at_home(box) as term:
        asked_plan(term)
        for one in keys:
            term.type(one) if len(one) == 1 else term.key(one)
        term.quiet(idle=1.0)
        assert stand.starts() == [], keys
        term.leave()
    assert stand.starts() == []


def test_f4_42_at_a_terminal_y_starts_that_plan(box: Box, stands: Any) -> None:
    stand = stands()
    with at_home(box) as term:
        asked_plan(term)
        started(term, stand)
        term.leave()
    made = [s for s in stand.asked("POST", "/plans")]
    assert len(made) == 1 and len(stand.starts()) == 1
    assert stand.starts()[0].path.endswith("/plans/plan-1/start")


def test_f4_42_a_plan_over_its_cap_is_refused_before_the_question(box: Box, stands: Any) -> None:
    stand = stands()
    stand.next_plan = plan_document(estimate_usd="3.10", ready=False, not_ready={
        "reason": "over_cap", "sentence": "This plan's estimate of $3.10 is over its cap of $2.00.", "next": None, "names": None})
    with at_home(box) as term:
        term.submit("/plan baseline")
        term.quiet(idle=1.0)
        assert "over its cap" in term.text()
        assert RUN_IT not in term.text()
        term.type("y")
        term.key("enter")
        term.quiet(idle=1.0)
        term.leave()
    assert stand.starts() == []


# --- F4.43 ------------------------------------------------------------------------------------------


def _requests_in(function: ast.AST) -> list[tuple[str, ast.Call]]:
    """The calls in this function that build a request to O24 or O28, by which."""
    found = []
    for node in ast.walk(function):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "post" and node.args:
            first = node.args[0]
            route = first.value if isinstance(first, ast.Constant) and isinstance(first.value, str) else \
                "".join(p.value if isinstance(p, ast.Constant) else "{}" for p in first.values) if isinstance(first, ast.JoinedStr) else ""
            if re.search(r"/plans/.+/start$", route):
                found.append(("O24", node))
            elif re.search(r"/jobs/.+/stop$", route):
                found.append(("O28", node))
    return found


def _functions() -> list[tuple[str, ast.FunctionDef]]:
    out = []
    for path in sorted(CHAT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out.append((f"{path.name}:{node.name}", node))
    return out


def test_f4_43_one_key_handler_builds_o24_and_one_builds_o28() -> None:
    """It catches a planted mistake: the run starts from a helper the model's route can call.
    The chat's source builds O24 in one function and O28 in one function, and nowhere else; a
    function inside another is counted as its own."""
    holders: dict[str, list[str]] = {"O24": [], "O28": []}
    for name, function in _functions():
        inner = {id(n) for child in ast.walk(function) if child is not function and isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                 for n in ast.walk(child)}
        for which, call in _requests_in(function):
            if id(call) not in inner:
                holders[which].append(name)
    assert len(holders["O24"]) == 1, holders
    assert len(holders["O28"]) == 1, holders


def test_f4_43_each_request_is_built_only_after_the_terminals_answer_is_read() -> None:
    """In each of the two, the request is built after a question is asked of the terminal
    (`ask`), and under the `if` that reads its answer: nothing the function is handed decides."""
    for name, function in _functions():
        for which, call in _requests_in(function):
            asks = [n for n in ast.walk(function) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "ask"]
            assert asks, f"{name} builds {which} and asks nothing"
            assert min(a.lineno for a in asks) < call.lineno, f"{name} builds {which} before it asks"
            guarded = [n for n in ast.walk(function) if isinstance(n, ast.If)
                       and any(isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and x.func.attr == "ask" for x in ast.walk(n.test))]
            assert guarded, f"{name} builds {which} with no if on the terminal's answer"


def test_f4_43_a_model_route_and_its_words_start_nothing(box: Box, stands: Any) -> None:
    """Free text the model routes to `/plan baseline` (a form it may not name), then a `y`
    typed as free text, start nothing: only the key at a plan's own question does."""
    stand = stands()
    box.model(route=[{"command": "/plan", "args": ["baseline"]}, {"command": "none", "args": []}],
              word=[{"sentences": ["y"]}, {"sentences": ["y"]}])
    with at_home(box) as term:
        term.submit("run the baseline for me")
        term.quiet(idle=1.0)
        term.submit("y")
        term.quiet(idle=1.0)
        term.leave()
    assert stand.starts() == []


def test_f4_43_scripted_lines_never_stop_a_running_job(box: Box, stands: Any) -> None:
    stand = stands()
    stand.job("job-1")
    ran = box.script("/plan baseline", "y", "stop", "/exit", env=env_for(box))
    assert ran.code == 0, ran.said
    assert stand.stops() == [] and stand.starts() == []


# --- F4.44 ------------------------------------------------------------------------------------------


def test_f4_44_the_running_line_is_one_line_redrawn_in_place(box: Box, stands: Any) -> None:
    stand = stands()
    with at_home(box) as term:
        asked_plan(term)
        started(term, stand)
        windows = windows_while(term, 4.0)
        term.leave()
    rows = running_rows(windows)
    assert rows, "no running line was drawn"
    assert len({at for at, _ in rows}) == 1, "the running line moved instead of being redrawn in place"
    shown = [squeezed(row) for _, row in rows]
    for one in shown:
        assert RUNNING.match(one.replace("running ", "running ", 1)), one
    counts = [int(RUNNING.match(one).group(1)) for one in shown]  # type: ignore[union-attr]
    assert len(set(counts)) > 1, "the running line was not redrawn as the job went on"
    assert any(" · $" in one and "of $2" in one for one in shown), shown
    assert any("left" in one for one in shown), shown


def test_f4_44_the_job_is_read_at_most_once_a_second(box: Box, stands: Any) -> None:
    stand = stands()
    with at_home(box) as term:
        asked_plan(term)
        started(term, stand)
        windows_while(term, 5.0)
        term.leave()
    reads = stand.job_reads("job-1")
    assert len(reads) >= 3, reads
    gaps = [b - a for a, b in zip(reads, reads[1:], strict=False)]
    assert min(gaps) >= 0.9, gaps


def test_f4_44_with_nothing_priced_the_spend_is_left_out(box: Box, stands: Any) -> None:
    stand = stands()
    stand.priced = False
    with at_home(box) as term:
        asked_plan(term)
        started(term, stand)
        windows = windows_while(term, 3.0)
        term.leave()
    shown = [squeezed(row) for _, row in running_rows(windows)]
    assert shown and not any("$" in one for one in shown), shown


def test_f4_44_failures_not_the_systems_are_a_second_line(box: Box, stands: Any) -> None:
    stand = stands()
    stand.failed_not_agent = 2
    with at_home(box) as term:
        asked_plan(term)
        started(term, stand)
        windows = windows_while(term, 3.0)
        term.leave()
    line = NOT_THE_SYSTEMS.format(n="2 failures")
    # At 80 columns the line is wider than the window, so it may be wrapped onto a second row.
    assert any(squeezed(line) in squeezed(" ".join(window)) for window in windows), windows[-1]
    running = [at for at, _ in running_rows(windows)]
    assert running and not any(" failures " in row for _, row in running_rows(windows)), "the failures are on the running line"


def test_f4_44_ctrl_c_asks_once_and_anything_but_y_stops_nothing(box: Box, stands: Any) -> None:
    stand = stands()
    with at_home(box) as term:
        asked_plan(term)
        started(term, stand)
        windows_while(term, 1.5)
        term.key("ctrl-c")
        term.wait_for(STOP_ASK, timeout=10)
        assert term.text().count(STOP_ASK) == 1
        term.key("enter")
        windows = windows_while(term, 2.0)
        assert stand.stops() == []
        assert running_rows(windows[-3:]), "the running line is gone after the stop was refused"
        term.key("ctrl-c")
        term.wait_for(lambda s: "\n".join(s.logical()).count(STOP_ASK) == 2, timeout=10)
        term.type("n")
        term.key("enter")
        term.quiet(idle=1.0)
        term.leave()
    assert stand.stops() == []
    assert stand.jobs["job-1"]["status"] == "running"


def test_f4_44_y_at_the_question_stops_the_run_and_the_answer_reads_stopped(box: Box, stands: Any) -> None:
    stand = stands()
    with at_home(box) as term:
        asked_plan(term)
        started(term, stand)
        windows_while(term, 2.5)
        term.key("ctrl-c")
        term.wait_for(STOP_ASK, timeout=10)
        term.type("y")
        term.key("enter")
        term.wait_for("Stopped.", timeout=15)
        after = windows_while(term, 1.5)
        text = term.text()
        term.leave()
    assert len(stand.stops()) == 1 and stand.stops()[0].path.endswith("/jobs/job-1/stop")
    assert stand.stops()[0].body == {}
    done = stand.jobs["job-1"]["progress"]["episodes_done"]
    assert squeezed(STOPPED.format(k=done, n=10)) in squeezed(text), text[-1500:]
    assert re.search(r"(?m)^\s*stopped\s", text), text[-1500:]
    tail = text[text.index(STOP_ASK):].lower()
    assert not any(re.search(rf"\b{re.escape(word)}\b", tail) for word in VERDICT_WORDS), tail
    assert not running_rows(after[-2:]), "the running line is still drawn after the run stopped"


def test_f4_44_on_a_team_container_the_stop_names_no_person(box: Box, stands: Any) -> None:
    stand = stands()
    with at_home(box, POISSON_TEAM="team-a") as term:
        asked_plan(term)
        started(term, stand)
        windows_while(term, 1.5)
        term.key("ctrl-c")
        term.wait_for(STOP_ASK, timeout=10)
        term.type("y")
        term.key("enter")
        term.wait_for("Stopped.", timeout=15)
        term.leave()
    assert [s.body for s in stand.stops()] == [{"by": None}]


def test_f4_44_leaving_the_chat_leaves_the_job_running(box: Box, stands: Any) -> None:
    stand = stands()
    with at_home(box) as term:
        asked_plan(term)
        started(term, stand)
        windows_while(term, 1.5)
        code = term.leave()
    assert code == 0
    assert stand.stops() == []
    assert stand.jobs["job-1"]["status"] == "running"


def test_f4_44_opening_the_chat_while_a_job_runs_shows_its_running_line(box: Box, stands: Any) -> None:
    stand = stands()
    stand.job("job-1", done=3)
    with at_home(box) as term:
        windows = windows_while(term, 3.0)
        term.leave()
    assert running_rows(windows), "the chat opened while a job runs shows no running line:\n" + "\n".join(windows[-1])
    assert stand.stops() == []


def test_f4_44_a_job_started_elsewhere_while_the_chat_waits_is_followed(box: Box, stands: Any) -> None:
    stand = stands()
    with at_home(box) as term:
        windows_while(term, 1.5)
        stand.job("job-1", done=0)
        windows = windows_while(term, 4.0)
        term.leave()
    assert running_rows(windows), "a job started on the dashboard is not followed:\n" + "\n".join(windows[-1])


def test_f4_44_when_the_job_ends_its_line_is_replaced_by_the_answer(box: Box, stands: Any) -> None:
    stand = stands()
    with at_home(box) as term:
        asked_plan(term)
        started(term, stand)
        windows_while(term, 2.0)
        stand.finish("job-1")
        term.wait_for(lambda s: re.search(r"(?m)^\s*done\s", "\n".join(s.logical())) is not None, timeout=15)
        after = windows_while(term, 2.0)
        term.leave()
    assert not running_rows(after[-2:]), "the running line is still drawn after the run ended"


def test_f4_44_a_job_that_ends_done_says_the_command_it_ran(box: Box, stands: Any) -> None:
    """The answer that takes the running line's place when the job ends done holds the command
    its run ran, read from the plan that started it, as every result shown does."""
    stand = stands()
    with at_home(box) as term:
        asked_plan(term)
        started(term, stand)
        windows_while(term, 2.0)
        stand.finish("job-1")
        term.wait_for(lambda s: re.search(r"(?m)^\s*done\s", "\n".join(s.logical())) is not None, timeout=15)
        windows_while(term, 2.0)
        text = "\n".join(term.screen.logical())
        term.leave()
    after = text[[m.start() for m in re.finditer(r"(?m)^\s*done\s", text)][-1]:]
    assert re.search(r"(?m)^\s*ran\s+" + re.escape(RAN), after), after


def test_f4_44_a_done_runs_answer_is_printed_whole_after_the_verdict_is_read(box: Box, stands: Any) -> None:
    """The answer that ends a run comes as one: the `done` line is not shown while the verdict
    under it is still being read, so a slow read never leaves `done` on screen alone."""
    stand = stands()
    with at_home(box) as term:
        asked_plan(term)
        started(term, stand)
        windows_while(term, 2.0)
        stand.slow_comparisons = 3.0
        answered_before = len(stand.comparisons_answered)
        stand.finish("job-1")
        term.wait_for(lambda s: re.search(r"(?m)^\s*done\s", "\n".join(s.logical())) is not None, timeout=20)
        shown_at = time.monotonic()
        with stand.lock:
            answered = stand.comparisons_answered[answered_before:]
        term.leave()
    assert answered and answered[0] <= shown_at, "done was shown before the verdict was read"


def test_f4_44_in_plain_lines_the_runs_answer_is_printed_when_it_ends(box: Box, stands: Any) -> None:
    """At a terminal that is not drawn (plain lines), the answer that ends a run the chat
    follows is printed when the run ends, with no further line typed."""
    stand = stands()
    with box.terminal(env=env_for(box, TERM="dumb")) as term:
        term.wait_for("›", timeout=30)
        term.submit("/plan baseline")
        term.wait_for(RUN_IT, timeout=20)
        started(term, stand)
        stand.finish("job-1")
        term.wait_for(lambda s: re.search(r"(?m)^\s*done\s", "\n".join(s.logical())) is not None, timeout=15)
        term.leave()


def test_f4_44_a_job_the_server_no_longer_holds_is_let_go(box: Box, stands: Any) -> None:
    """A job the server answers 404 for is no longer followed: its line goes, nothing is stopped,
    and the chat goes on taking lines."""
    stand = stands()
    with at_home(box) as term:
        asked_plan(term)
        started(term, stand)
        windows_while(term, 2.0)
        stand.jobs.pop("job-1")
        after = windows_while(term, 3.0)
        term.leave()
    assert not running_rows(after[-2:]), "the line of a job the server does not hold is still drawn"
    assert stand.stops() == []


# --- F4.45 ------------------------------------------------------------------------------------------


def approve(box: Box, name: str, **env: str | None) -> Any:
    return box.terminal(args=["approve", name], env=env_for(box, **env))


@pytest.mark.parametrize(("made_by", "made_by_name", "shown"), [
    ("mcp", "Claude Code", "planned by Claude Code"),
    ("dashboard", None, "planned by the dashboard"),
    ("chat", None, "planned by the chat"),
    ("cli", None, None),
], ids=["a coding agent", "the dashboard", "the chat", "this command"])
def test_f4_45_approve_shows_the_plan_and_who_planned_it(box: Box, stands: Any, made_by: str, made_by_name: str | None, shown: str | None) -> None:
    stand = stands()
    stand.plan("plan-1", made_by=made_by, made_by_name=made_by_name)
    with approve(box, "plan-1") as term:
        term.wait_for(RUN_IT, timeout=20)
        text = term.text()
        term.type("n")
        assert term.left() == 0
    assert re.search(r"(?m)^\s*plan\s+plan-1", text), text
    if shown is None:
        assert "planned by" not in text, text
    else:
        assert shown in text, text
    assert stand.starts() == []


@pytest.mark.parametrize("key", ["n", "\r", "x", "\x04"], ids=["n", "Enter", "another key", "Ctrl-D"])
def test_f4_45_approve_starts_nothing_on_any_key_but_y(box: Box, stands: Any, key: str) -> None:
    stand = stands()
    stand.plan("plan-1")
    with approve(box, "plan-1") as term:
        term.wait_for(RUN_IT, timeout=20)
        term.send(key.encode("utf-8"))
        assert term.left() == 0
    assert stand.starts() == []


def test_f4_45_approve_starts_the_plan_on_y_and_follows_it_with_the_running_line(box: Box, stands: Any) -> None:
    stand = stands()
    stand.plan("plan-1")
    with approve(box, "plan-1") as term:
        term.wait_for(RUN_IT, timeout=20)
        term.type("y")
        windows = windows_while(term, 4.0)
        stand.finish("job-1")
        assert term.left(30) == 0
    assert len(stand.starts()) == 1 and stand.starts()[0].body == {}
    rows = running_rows(windows)
    assert rows and len({at for at, _ in rows}) == 1, windows[-1]


def test_f4_45_the_chats_own_plan_names_no_planner(box: Box, stands: Any) -> None:
    """"planned by" names another client: the plan the chat made, shown in the chat, says
    nothing of who planned it."""
    stands()
    with at_home(box) as term:
        asked_plan(term)
        text = "\n".join(term.screen.logical())
        term.type("n")
        term.key("enter")
        term.wait_for("not started", timeout=10)
        term.leave()
    assert "planned by" not in text, text


def test_f4_45_approve_lets_go_of_a_job_the_server_does_not_hold(box: Box, stands: Any) -> None:
    """A job the server answers 404 for ends the following: the command says the run goes on
    at the lab's local server and exits 0, stopping nothing."""
    stand = stands()
    stand.plan("plan-1")
    with approve(box, "plan-1") as term:
        term.wait_for(RUN_IT, timeout=20)
        term.type("y")
        windows_while(term, 2.0)
        stand.jobs.pop("job-1")
        assert term.left(20) == 0
        assert "the run goes on at the lab's local server." in squeezed(term.text())
    assert stand.stops() == []


def test_f4_45_ctrl_c_while_approve_follows_asks_once_and_y_stops_it(box: Box, stands: Any) -> None:
    stand = stands()
    stand.plan("plan-1")
    with approve(box, "plan-1") as term:
        term.wait_for(RUN_IT, timeout=20)
        term.type("y")
        windows_while(term, 2.0)
        term.key("ctrl-c")
        term.wait_for(STOP_ASK, timeout=10)
        term.type("y")
        term.wait_for("Stopped.", timeout=15)
        term.left(30)
    assert [s.body for s in stand.stops()] == [{}]


def test_f4_45_n_at_approves_stop_question_leaves_the_run_going(box: Box, stands: Any) -> None:
    """Ctrl-C while `poisson approve` follows asks once; an `n` there stops nothing, and the
    command ends with the run still going on the lab's local server."""
    stand = stands()
    stand.plan("plan-1")
    with approve(box, "plan-1") as term:
        term.wait_for(RUN_IT, timeout=20)
        term.type("y")
        windows_while(term, 2.0)
        term.key("ctrl-c")
        term.wait_for(STOP_ASK, timeout=10)
        term.type("n")
        assert term.left(20) == 0
        assert term.text().count(STOP_ASK) == 1
    assert stand.stops() == []
    assert stand.jobs["job-1"]["status"] == "running"


def test_f4_45_approve_with_input_not_a_terminal_starts_nothing(box: Box, stands: Any) -> None:
    stand = stands()
    stand.plan("plan-1")
    ran = box.script("y", "y", args=["approve", "plan-1"], form="script", env=env_for(box))
    assert ran.code == 0, ran.said
    assert "plan-1" in ran.out
    assert stand.starts() == []


def test_f4_45_an_unknown_plan_exits_1_with_the_contracts_sentence_and_next(box: Box, stands: Any) -> None:
    stand = stands()
    ran = box.script(args=["approve", "plan-404"], form="script", env=env_for(box))
    assert ran.code == 1, ran.said
    assert NOT_FOUND in ran.out and re.search(r"(?m)^next\s+poisson, then /plan$", ran.out), ran.out
    assert stand.starts() == []


def test_f4_45_an_expired_plan_exits_1_with_the_contracts_sentence(box: Box, stands: Any) -> None:
    stand = stands()
    stand.plan("plan-1", expires_at="2000-01-01T00:00:00Z")
    with approve(box, "plan-1") as term:
        term.wait_for(RUN_IT, timeout=20)
        term.type("y")
        assert term.left(20) == 1
        text = term.text()
    assert EXPIRED in text, text
    assert stand.jobs == {}


# --- F4.46 ------------------------------------------------------------------------------------------


def reviewed(box: Box, stand: Any, *keys: str, **env: str | None) -> str:
    """`/setup` at a terminal, each key typed when the chat has gone quiet."""
    with at_home(box, **env) as term:
        term.submit("/setup")
        for one in keys:
            term.quiet(idle=0.6)
            term.type(one) if len(one) == 1 else term.key(one)
        term.quiet(idle=1.0)
        text = term.text()
        term.leave()
    return text


def test_f4_46_the_behind_notice_names_setup_to_review(box: Box, stands: Any) -> None:
    stand = stands()
    stand.changes = [change_document(1)]
    with at_home(box) as term:
        text = term.text()
        term.leave()
    assert "poisson.toml is 1 change behind · /setup to review" in squeezed(text).replace("note: ", ""), text


def test_f4_46_s_skips_through_o15_and_a_accepts_through_o14(box: Box, stands: Any) -> None:
    stand = stands()
    stand.changes = [change_document(1), change_document(2, alters="map")]
    before = files_of(box.project)
    text = reviewed(box, stand, "s", "a")
    writes = [(s.method, s.path.rsplit("/", 2)[-2:], s.body) for s in stand.writes()]
    assert writes == [("POST", ["change-1", "skip"], {}), ("POST", ["change-2", "accept"], {})], writes
    assert "changes what your results mean" in text and "scenarios/added_1.md:1" in text, text
    assert files_of(box.project) == before


def test_f4_46_capital_a_accepts_all_that_remain(box: Box, stands: Any) -> None:
    stand = stands()
    stand.changes = [change_document(1), change_document(2), change_document(3)]
    reviewed(box, stand, "A")
    assert [s.path.rsplit("/", 2)[-2:] for s in stand.writes()] == [["change-1", "accept"], ["change-2", "accept"], ["change-3", "accept"]]


def test_f4_46_on_a_team_container_a_write_names_no_person(box: Box, stands: Any) -> None:
    stand = stands()
    stand.changes = [change_document(1), change_document(2)]
    reviewed(box, stand, "a", "s", POISSON_TEAM="team-a")
    assert [s.body for s in stand.writes()] == [{"by": None}, {"by": None}]


def test_f4_46_e_opens_the_editor_and_writes_nothing(box: Box, stands: Any) -> None:
    stand = stands()
    stand.changes = [change_document(1)]
    editor = box.bin / "made-up-editor"
    ran = box.harness / "editor-ran.txt"
    editor.write_text(f"#!/bin/sh\necho \"$@\" >> '{ran}'\n", encoding="utf-8")
    editor.chmod(editor.stat().st_mode | stat.S_IXUSR)
    before = files_of(box.project)
    reviewed(box, stand, "e", "enter", EDITOR=str(editor), VISUAL=None)
    assert ran.exists(), "the editor was not opened"
    assert stand.writes() == [], [(s.path, s.body) for s in stand.writes()]
    assert files_of(box.project) == before


@pytest.mark.parametrize("keys", [["enter"], ["x", "enter"], ["esc"], ["ctrl-c"]], ids=["Enter", "another key", "Esc", "Ctrl-C"])
def test_f4_46_any_other_key_writes_nothing(box: Box, stands: Any, keys: list[str]) -> None:
    stand = stands()
    stand.changes = [change_document(1)]
    reviewed(box, stand, *keys)
    assert stand.writes() == []


def test_f4_46_in_script_mode_the_review_writes_nothing(box: Box, stands: Any) -> None:
    stand = stands()
    stand.changes = [change_document(1)]
    ran = box.script("/setup", "a", "A", env=env_for(box))
    assert ran.code == 0, ran.said
    assert stand.writes() == []
    assert "scenarios/added_1.md:1" in ran.out and "nothing was written" in after_home(ran.out), ran.out


def test_f4_46_in_plain_lines_a_typed_a_accepts(box: Box, stands: Any) -> None:
    stand = stands()
    stand.changes = [change_document(1)]
    box.plain("/setup", "a", env=env_for(box, TERM="dumb"))
    assert [s.path.rsplit("/", 2)[-2:] for s in stand.writes()] == [["change-1", "accept"]]


NOT_ACCEPTED = ("poisson.toml has not been accepted by a person as it stands, so a change to it cannot be accepted on its own. "
                "Accept the file first, with poisson approve.")


def test_f4_46_an_accept_names_the_file_the_changes_were_read_against(box: Box, stands: Any) -> None:
    """`/setup`, `a` on a change: the accept carries the digest of the setup file as the server
    read it when the changes were shown."""
    import hashlib

    stand = stands()
    stand.setup_text = shown = ACCEPTABLE.replace("  # confirm", "")
    stand.changes = [change_document(1)]
    reviewed(box, stand, "a")
    assert [(s.path.rsplit("/", 2)[-2:], s.body) for s in stand.writes()] == \
        [(["change-1", "accept"], {"setup_sha256": hashlib.sha256(shown.encode("utf-8")).hexdigest()})]


def test_f4_46_a_refused_accept_says_the_servers_sentence_and_its_next_step(box: Box, stands: Any) -> None:
    """`/setup`, `A` with two changes, and the server refuses the first accept because the file
    is not accepted as it stands: its sentence and the approve command it names are shown, and
    no accept is sent for the second change."""
    stand = stands()
    stand.setup_text = shown = ACCEPTABLE.replace("  # confirm", "")
    stand.changes = [change_document(1), change_document(2)]
    stand.accept_refused = (409, {"schema": "poisson.api.error/1", "error": "refused", "reason": "setup_unaccepted",
                                  "sentence": NOT_ACCEPTED, "next": "poisson approve cs-agents-smoke-3"})
    text = squeezed(reviewed(box, stand, "A"))
    assert "has not been accepted by a person as it stands" in text and "next poisson approve cs-agents-smoke-3" in text, text
    assert "nothing more was written." in text and "accepted · wrote" not in text, text
    assert [s.path.rsplit("/", 2)[-2:] for s in stand.writes()] == [["change-1", "accept"]]


ACCEPTABLE = """\
[system]
name = "cs-agents"
id = "cs-agents"

[[scenarios]]  # confirm
id = "refund_request"

[outcomes]  # confirm
resolved = "issue_resolved"

[cap]
usd = 2.00
"""


def test_f4_46_a_file_no_person_accepted_is_walked_and_written_through_o12(box: Box, stands: Any) -> None:
    stand = stands()
    box.setup(ACCEPTABLE)
    stand.setup_text, stand.accepted_at = ACCEPTABLE, None
    before = files_of(box.project)
    text = reviewed(box, stand, "a", "a", "a", "a")
    writes = [(s.method, s.path.rsplit("/", 1)[-1], s.body) for s in stand.writes()]
    assert len(writes) == 1 and writes[0][:2] == ("PUT", "setup"), writes
    sent = writes[0][2]
    assert set(sent) == {"text"} and "# confirm" not in sent["text"] and 'resolved = "issue_resolved"' in sent["text"], sent
    assert "wrote poisson.toml" in text
    assert files_of(box.project) == before, "the chat wrote the file itself"


def test_f4_46_a_walk_stopped_part_way_writes_nothing(box: Box, stands: Any) -> None:
    stand = stands()
    box.setup(ACCEPTABLE)
    stand.setup_text, stand.accepted_at = ACCEPTABLE, None
    reviewed(box, stand, "a", "s")
    assert stand.writes() == []


def test_f4_46_setup_is_listed_once_the_server_answers(box: Box, stands: Any) -> None:
    stands()
    ran = box.script("/help", env=env_for(box))
    assert re.search(r"(?m)/setup\s", after_home(ran.out)), ran.out


def test_f4_46_the_review_is_reached_only_from_the_chats_own_slash_command() -> None:
    """A model may not name `/setup`: no route reaches the review."""
    import importlib

    text = importlib.import_module("poisson_labs.chat._text")
    text.list_results(True)
    try:
        assert "/setup" in text.NAMES
        assert "/setup" not in text.MAY_NAME
    finally:
        text.list_results(False)
