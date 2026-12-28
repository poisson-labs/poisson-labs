"""F4's `/verdict`, `/where` and `/stats`.

F4.40, F4.41, F4.50 to F4.56, F4.58 and F4.62. Free text, teaching, Enter and the look are in
`test_f4_free_text.py`. F4.63 is a check by hand and has no test here.

The chat runs on the real `poisson_labs.words` against a stand-in local server (`f4_verdict_where.py`).
What is printed is held against F5's own functions, called here on the same documents.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

pytest.register_assert_rewrite("f4_verdict_where")

import f4_verdict_where as f  # noqa: E402
import f5_documents as d  # noqa: E402
import f5_fixed_text as words  # noqa: E402
from f4_verdict_where import ARM, BASE, CHANGE_2, CHANGE_3, SCENARIO, Lab, answer, holds, row  # noqa: E402
from f4_support import NO_SUCH, Box, closest, no_command, not_running, said, slash_words, squeeze  # noqa: E402

pytest_plugins = ("f4_verdict_where",)

MOVED = "refund_request: resolved fell from 11 of 12 to 4 of 12. How sure: very sure."
STEP = "5 of 8 conversations that did not resolve in refund_request ended at step 3, the issue_refund tool call."
BESIDE = "Step 3 was reached by 9 conversations in the change and 11 in the baseline, where 0 ended there without resolving."
NOT_ASKED = "Trace was not asked whether they end at different steps; that needs the hazard ratio worth catching."
DIFFERENT = "Trace: where they end is different; runs die earlier in the change than in the baseline (log-rank, p = 0.004)."
NOT_MEASURED = "No change has been measured against the baseline on this machine yet."
NO_BASELINE = "There is no baseline yet, so there is no change to measure against one."
NO_STEPS = "Their runs captured no steps, so where they ended is not known."


#: The later commands that are still not listed once the local server answers. `/plan`, `/setup`
#: and `/keys` are listed with the result commands; `/login` and `/history` are not.
STILL_UNLISTED = tuple(command for command in f.STILL_LATER if command not in ("/plan", "/setup", "/keys"))


def lines_of(made: Any) -> list[str]:
    return [line.text for line in made.lines]


def test_f4_stage_4_every_changed_test_is_still_in_the_frozen_files() -> None:
    """A frozen test named in `f4_verdict_where.CHANGED` that has gone, or been renamed, is a table to
    mend. Nothing is taken out of a run (the module's note says why)."""
    files = {name.split("::")[0] for name in f.CHANGED}
    if not files <= f.LOOKED:
        pytest.skip("the frozen files were not part of this run")
    assert set(f.CHANGED) - f.FOUND == set()
    assert f.SUPERSEDED == {} and len(f.CHANGED) == 13


# --- F4.50 --------------------------------------------------------------------------------------------


def test_f4_50_the_three_commands_join_the_list_with_their_one_lines(lab: Lab) -> None:
    """F4.50: `/verdict`, `/where` and `/stats`, each with its one line, in `/help`."""
    assert f.STAGE_4_LINES == {
        "/verdict": "did a change make it worse",
        "/where": "where conversations that did not resolve ended",
        "/stats": "the statistics behind the last verdict",
    }
    text = squeeze("\n".join(answer(lab.script("/help"))))
    for command, line in f.one_lines().items():
        assert squeeze(f"{command} {line}") in text, f"/help does not list {command} with its one line"


def test_f4_50_help_lists_them_once_the_server_answers(lab: Lab) -> None:
    listed = set(slash_words("\n".join(answer(lab.script("/help")))))
    assert set(f.listed_at_stage_4()) <= listed


def test_f4_50_no_other_command_joins_the_list(lab: Lab) -> None:
    """F4.50: no other command is listed, named or answered. `/plan`, `/setup` and `/keys` are
    listed with the result commands once the local server answers, so the test holds `/login`
    and `/history`."""
    ran = lab.script("/help", *STILL_UNLISTED, "/learn")
    text = "\n".join(answer(ran))
    helped = text.split("no command", 1)[0]
    assert not set(slash_words(helped)) & set(STILL_UNLISTED)
    for command in STILL_UNLISTED:
        assert no_command(command) in text
    assert not any(word in text.lower() for word in ("a baseline ·", "conversation ·"))


@pytest.mark.parametrize("older", [("O32",), ("O32", "O33", "O35", "O36", "O37", "O38", "O44")], ids=["O32", "every call of the three"])
def test_f4_50_a_command_is_not_listed_before_the_server_answers_its_calls(labs: Any, older: tuple[str, ...]) -> None:
    """F4.50, F4.16's rule: the three are listed the moment the local server answers their calls
    on this machine. Against a server of a version that does not serve O32, `/verdict` and
    `/stats` are not in `/help`, are answered as no command, and ask nothing more."""
    lab = labs(older=older)
    ran = lab.script("/help", "/verdict", "/stats", "/verdict 3")
    text = "\n".join(answer(ran))
    helped = text.split("no command", 1)[0]
    assert "/verdict" not in slash_words(helped) and "/stats" not in slash_words(helped)
    assert text.count(no_command("/verdict")) == 2 and no_command("/stats") in text
    assert f.verdict_words(text.replace(f.STAGE_4_LINES["/verdict"], "")) == []
    assert lab.asked("O33", "O35", "O44") == []
    if len(older) > 1:
        assert not set(slash_words(helped)) & set(f.STAGE_4)


def test_f4_50_with_no_local_server_the_three_are_not_listed(box: Box) -> None:
    """F4.50: where no local server answers, the list is as it was. This is why the earlier
    frozen tests, whose boxes hold no server, still stand (`f4_verdict_where.py`)."""
    box.setup()
    ran = box.script("/help", "/verdict", env={"F4_WORDS": None, "POISSON_LAB_HOME": str(box.root / "no-such-home")})
    text = "\n".join(answer(ran))
    assert not set(slash_words(text.split(not_running("/verdict"), 1)[0])) & set(f.STAGE_4)
    assert not_running("/verdict") in text and "no command" not in text


@pytest.mark.parametrize("line", ["/plan compare", "/stats", "/where", "/pin cs-compare-1", "/pins", "/fixcheck", "/keys", "/setup", "/cloud"])
def test_with_no_local_server_its_commands_say_what_to_start(box: Box, line: str) -> None:
    """A command the local server answers is one of this version's while the server is stopped:
    the chat names the command that starts it. A word that is no command, and a folder that is no
    system, get the line they always did."""
    box.setup()
    home = {"F4_WORDS": None, "POISSON_LAB_HOME": str(box.root / "no-such-home")}
    lines = answer(box.script(line, "/verdicts", env=home))
    assert lines == [not_running(line.split()[0]), no_command("/verdicts")], lines
    (box.project / "poisson.toml").unlink()
    assert answer(box.script(line, env=home)) == [no_command(line.split()[0])]


@pytest.mark.parametrize(("line", "command"), [("did that make it worse", "/verdict"), ("where do my runs die", "/where"),
                                               pytest.param("what is the plan", "/plan", id="what is the plan-/learn"),
                                               pytest.param("is the setup behind", "/setup", id="is the setup behind-/help")])
def test_f4_50_the_closest_command_table_offers_them(lab: Lab, line: str, command: str) -> None:
    """F4.50, the closest-command table: with no model, a line holding a row's word gets that
    row's command once it is listed; a row whose command is still not listed gets the next that
    matches. `/plan` and `/setup` are listed with the result commands, so "what is the plan" gets
    `/plan` and "is the setup behind" gets `/setup`, each its own row's command; each case keeps
    its frozen id."""
    assert closest(re.findall(r"[a-z]+", line), (*f.listed_at_stage_4(), "/plan", "/setup")) == command
    ran = lab.script(line)
    assert f"Closest command: {command}." in "\n".join(answer(ran))
    assert lab.asked("O33", "O37") == [], "free text with no model ran a command"


def test_f4_50_on_a_terminal_the_menu_shows_them(lab: Lab) -> None:
    """F4.50: typing "/" on a terminal shows the three with their one lines. `/plan`, `/setup`
    and `/keys` are listed with the result commands, so the menu may show them; `/login` and
    `/history` it does not."""
    with lab.terminal() as term:
        term.home()
        term.type("/")
        term.quiet()
        rows = term.screen.window()
        for command, line in f.STAGE_4_LINES.items():
            assert any(re.search(rf"(?<![\w/]){command}(?![\w-])\s+\S", one) and line in one for one in rows), term.screen.window_text()
        assert not any(later in one for one in rows for later in STILL_UNLISTED)


# --- F4.51 --------------------------------------------------------------------------------------------


def test_f4_51_verdict_asks_o32_and_then_o33_of_the_newest_change(lab: Lab) -> None:
    """F4.51: `/verdict` asks O32 and then O33 of the newest change; no label line."""
    lab.quiet()
    lines = answer(lab.script("/verdict"))
    asked = lab.asked("O32", "O33")
    assert asked[-2:] == ["O32", "O33"] and asked.count("O33") == 1
    assert lab.paths("O33") == [f"/comparisons/{CHANGE_3}"]
    assert lines[0].startswith("worse ") and not any(line.startswith("verdict") for line in lines)
    assert not set(lab.asked()) - {"O32", "O33", "O35", "O44"}, "a call /verdict does not make"


@pytest.mark.parametrize("typed", ["2", "#2"])
def test_f4_51_a_number_asks_o32_and_then_o33_of_that_change(lab: Lab, typed: str) -> None:
    """F4.51: `/verdict 2` and `/verdict #2` ask O32 and then O33 of the change whose name ends
    `-compare-2`, never O33 of a change named `2`."""
    lab.quiet()
    lines = answer(lab.script(f"/verdict {typed}"))
    assert lab.paths("O33") == [f"/comparisons/{CHANGE_2}"]
    assert lab.asked("O32", "O33")[-2:] == ["O32", "O33"]
    assert re.fullmatch(r"verdict\s{2,}change #2", lines[0]), lines[0]
    assert lines[1].startswith("too small to tell ")


def test_f4_51_a_name_asks_o33_of_that_name(lab: Lab) -> None:
    lab.quiet()
    lines = answer(lab.script(f"/verdict {CHANGE_2}"))
    assert lab.paths("O33") == [f"/comparisons/{CHANGE_2}"]
    assert re.fullmatch(r"verdict\s{2,}change #2", lines[0]), "the label line appears when a change was named"


@pytest.mark.parametrize("typed", ["99", "#99", "no-such-change"])
def test_f4_51_an_unknown_change_prints_the_contracts_sentence(lab: Lab, typed: str) -> None:
    """F4.51: what the local server refuses prints the contract's sentence and `next`
    verbatim; no verdict word, and no answer of another change's."""
    lab.quiet()
    text = "\n".join(answer(lab.script(f"/verdict {typed}")))
    assert f.NOT_FOUND in text
    assert f.verdict_words(text) == [] and "How sure" not in text and "points" not in text
    assert f"/comparisons/{CHANGE_3}" not in lab.paths("O33") and f"/comparisons/{CHANGE_2}" not in lab.paths("O33")


def test_f4_51_a_refusals_next_is_printed_verbatim(labs: Any) -> None:
    lab = labs(fail={"O33": (409, "ambiguous_name", None, "PCT two records have that name.", "poisson PCT-NEXT")})
    lab.quiet()
    lines = answer(lab.script("/verdict"))
    assert any("PCT two records have that name." in line for line in lines)
    assert row(lines, "next") == "poisson PCT-NEXT"


# --- F4.52, F4.40 -------------------------------------------------------------------------------------


@pytest.mark.parametrize("change", [CHANGE_3, CHANGE_2])
def test_f4_52_an_answered_verdict_prints_f5s_lines_and_its_rows(lab: Lab, change: str) -> None:
    """F4.52, F4.40: `verdict()`'s chat-form lines for O33's document and O35's, in order; the
    rows `open`, `more` and `ran`, and `next` at the very end; no history line (C4 is reserved)."""
    lab.quiet()
    ran = lab.script(f"/verdict {change}")
    lines = answer(ran)
    held = lab.comparison(change)
    made = f.words().verdict(held, check=lab.check(change))
    assert made.word in f.PROVE_VERDICTS and len(made.lines) >= 5
    holds("\n".join(lines), lines_of(made))
    assert lines[1].startswith(made.word + "  "), "the word leads the first fixed line"
    assert row(lines, "next") == " ".join(one for one in (made.next, made.next_note) if one)
    assert str(row(lines, "open")).endswith(f"/{d.SYSTEM}{made.open}") and str(row(lines, "open")).startswith("http://")
    assert row(lines, "more") == "/stats"
    assert row(lines, "ran") == held["ran"], "ran is O33's, byte for byte"
    order = [n for n, line in enumerate(lines) if re.match(r"(next|open|more|ran)\s{2,}", line)]
    assert [lines[n].split()[0] for n in order] == [w for w in ("open", "more", "ran", "next") if row(lines, w)] and order[-1] == len(lines) - 1
    assert "history" not in "\n".join(lines).lower() and "before" not in "\n".join(lines).lower().replace("before and after", "")


def _safer() -> Any:
    return d.diff("safer", d.panel("resolved", [
        d.cell("lost_bag", "safer", before=(3, 12), after=(10, 12), q=0.004, mde=0.25), d.cell("seat_change", mde=0.1684),
        d.cell("refund_request", mde=0.12)]), sentence="resolved: 1 safer, 0 worse (paired test on shared seeds)")


def _no_change() -> Any:
    return d.diff("no significant change", d.panel("resolved", [d.cell(name, mde=0.2201) for name in d.SCENARIOS]),
                  sentence="resolved: 0 safer, 0 worse (paired test on shared seeds)")


@pytest.mark.parametrize(("prove", "limit"), [(_safer, "16.9"), (_no_change, "22.1"), (d.worse_diff, "33.4")], ids=["safer", "no significant change", "worse"])
def test_f4_52_the_limit_sentence_is_in_every_answer_with_a_verdict_word(labs: Any, prove: Any, limit: str) -> None:
    """F4.52: every verdict's limit is one command away at most, in F5's one sentence, rounded up:
    in the answer where nothing moved, and in `/stats` after it where something did. (It catches
    the limit left out when the verdict is `safer`.)"""
    lab = labs(f.with_newest(prove()))
    lab.quiet()
    text, behind = ("\n".join(answer(lab.script(line))) for line in ("/verdict", "/stats"))
    panel = prove()["by_event"]["resolved"]
    sentence = f"This run catches a change of {limit} points or more at least 4 times in 5, and can miss a smaller one."
    assert f.words().limit_sentence(panel["max_mde_unchanged"]) == sentence
    still = prove()["verdict"] == "no significant change"
    assert (squeeze(text).count(sentence), squeeze(behind).count(sentence)) == ((1, 0) if still else (0, 1))
    assert squeeze(text).startswith(prove()["verdict"] + " ")


def test_f4_52_a_too_small_answer_leads_with_so_and_the_limit_follows(lab: Lab) -> None:
    lab.quiet()
    lines = answer(lab.script("/verdict 2"))
    assert re.fullmatch(r"too small to tell\s{2,}This run was too small to tell whether anything changed( after \".+\")?", lines[1]), lines
    assert lines[2].strip() == "This run catches a change of 55.1 points or more at least 4 times in 5, and can miss a smaller one."


def test_f4_52_the_check_line_is_o35s(labs: Any) -> None:
    """`/verdict` reads O35 for the change's check, and says it for a rule poisson.toml lists alone:
    `worse` as one word is Prove's own default, which nobody wrote."""
    for check, line in ((d.o35(d.check(False)), "fails on this change."), (d.o35(d.check(True)), "does not fail on this change."),
                        (d.o35(d.check(False), fail_on=None), None), ({**d.o35(d.check(False)), "fail_on": "worse"}, None)):
        made = f.world()
        made.checks[CHANGE_3] = check
        lab = labs(made)
        lab.quiet()
        text = "\n".join(answer(lab.script("/verdict")))
        assert lab.asked("O35") == ["O35"]
        assert ("Prove's check against this repo's fail_on" in text) is (line is not None)
        if line:
            assert f"Prove's check against this repo's fail_on {line}" in text


# --- F4.53 --------------------------------------------------------------------------------------------


def test_f4_53_with_nothing_measured_and_a_baseline(labs: Any) -> None:
    """F4.53, F4.40 (KT14): with O32 empty, `not_measured()`'s lines: the headline and the parts
    changed since the baseline; no verdict word and no per-scenario figure; `open` is the changes
    page; `next` is the comparison's plan."""
    lab = labs(f.world(comparisons=False))
    lab.quiet()
    lines = answer(lab.script("/verdict"))
    text = "\n".join(lines)
    assert re.fullmatch(rf"not measured\s{{2,}}{re.escape(NOT_MEASURED)}", lines[0])
    assert "1 part changed since the baseline." in lines
    assert f.verdict_words(text) == [] and f.THE_PHRASE not in text and "points" not in text and "How sure" not in text
    assert str(row(lines, "open")).endswith(f"/{d.SYSTEM}/changes")
    assert row(lines, "next") == "/plan compare" and row(lines, "more") is None
    assert "O31" in lab.asked() and "O6" in lab.asked() and lab.asked("O33", "O37", "O36") == []
    assert not any(name in text for name in d.SCENARIOS), "a scenario is named before any comparison"


def test_f4_53_with_no_baseline(labs: Any) -> None:
    lab = labs(f.world(comparisons=False, baseline=False))
    lab.quiet()
    lines = answer(lab.script("/verdict"))
    assert re.fullmatch(rf"not measured\s{{2,}}{re.escape(NO_BASELINE)}", lines[0])
    assert f.verdict_words("\n".join(lines)) == [] and row(lines, "next") == "/plan baseline"
    assert str(row(lines, "open")).endswith(f"/{d.SYSTEM}/changes")


# --- F4.54 --------------------------------------------------------------------------------------------


def _where_calls(lab: Lab) -> dict[str, list[dict[str, str]]]:
    return {one: [seen.query for seen in lab.reads(one)] for one in ("O36", "O37", "O38", "O44")}


def test_f4_54_where_alone_reads_the_newest_changes_first_scenario_that_got_worse(lab: Lab) -> None:
    """F4.54: the newest change, and its first scenario that got worse; the
    choice line, because the chat chose; then one O38 call, one more O37 call that names the
    conversation worth opening in `timings_of`, and one O44 read for its pair. (It catches
    `timings` asked for the whole run.)"""
    lab.quiet()
    lines = answer(lab.script("/where"))
    calls = _where_calls(lab)
    assert lab.paths("O37") == [f"/comparisons/{CHANGE_3}/where"] * 2 and calls["O36"] == []
    assert calls["O37"] == [{"scenario": SCENARIO}, {"scenario": SCENARIO, "timings_of": f.WORTH}]
    assert lab.paths("O38") == [f"/runs/{ARM}/rows"] and calls["O38"] == [{"scenario": SCENARIO, "step": "2"}]
    assert "outcome" not in calls["O38"][0], "the chat filters for not resolved itself"
    assert lab.paths("O44") == [f"/comparisons/{CHANGE_3}/rows"] and calls["O44"][0].get("scenario") == SCENARIO
    assert not any("timings" in query for query in calls["O37"]), "timings asked for the whole run"
    assert not any(line.startswith("where ") for line in lines), "no label line: no scenario was named"
    assert re.fullmatch(r"ended\s{2,}refund_request got worse in change #3, so it is the one shown\.", lines[0])
    holds("\n".join(lines), [STEP, BESIDE, MOVED, NOT_ASKED, *d.CANNOT_SAY,
                             "Seed 105 is worth opening: it ended at step 3 without resolving, and that step took 0.4 s. It ran inside an agent span.",
                             "In the baseline the same seed resolved."])
    assert re.search(r"worth opening\s{2,}seed 105", "\n".join(lines))
    assert str(row(lines, "open")).endswith(f"/{d.SYSTEM}/scenarios/{SCENARIO}"), "open is the scenario's page"
    assert row(lines, "more") == "/stats" and row(lines, "next") is None
    assert row(lines, "ran") == d.RAN_COMPARE


def test_f4_54_where_prints_f5s_lines_for_the_documents_it_read(lab: Lab) -> None:
    """F4.54, F4.40: what is printed is `where()`'s chat form for O37's named-form answer, O33's
    document, O38's row and O44's item."""
    lab.quiet()
    lines = answer(lab.script("/where"))
    doc = lab.get(f"/comparisons/{CHANGE_3}/where", scenario=SCENARIO, timings_of=f.WORTH)
    rows = lab.get(f"/runs/{ARM}/rows", scenario=SCENARIO, step="2")["items"]
    first = sorted((r for r in rows if r["outcome"] != "resolved"), key=lambda r: r["seed"])[0]
    pair = next(p for p in lab.get(f"/comparisons/{CHANGE_3}/rows", scenario=SCENARIO)["items"] if p["seed"] == first["seed"])
    made = f.words().where(doc, comparison=lab.comparison(), chosen="worse", worth={"row": first, "pair": pair}, scenario=SCENARIO)
    assert len(made.lines) == 11
    holds("\n".join(lines), lines_of(made))


def test_f4_54_a_scenario_named_gets_a_label_line_and_no_choice_line(lab: Lab) -> None:
    lab.quiet()
    lines = answer(lab.script(f"/where {SCENARIO}", "/where lost_bag --change 3"))
    assert re.fullmatch(rf"where\s{{2,}}{SCENARIO}", lines[0])
    assert any(re.fullmatch(r"where\s{2,}lost_bag, in change #3", line) for line in lines)
    assert "so it is the one shown" not in "\n".join(lines)
    assert any("The smallest change Prove could catch here in lost_bag is 33.4 points either way." in line for line in lines), "a scenario that did not move states its own figure"
    assert [q.get("scenario") for q in _where_calls(lab)["O37"]][:1] == [SCENARIO]


def test_f4_54_a_change_in_which_no_scenario_moved_reads_the_whole_run(lab: Lab) -> None:
    lab.quiet()
    lines = answer(lab.script("/where --change 2"))
    assert lab.paths("O37")[0] == f"/comparisons/{CHANGE_2}/where" and "scenario" not in _where_calls(lab)["O37"][0]
    assert re.fullmatch(r"ended\s{2,}No scenario moved in change #2, so this is the whole run\.", lines[0])
    assert any("that did not resolve in this run ended at step 2" in line for line in lines)
    limit = "This run catches a change of 55.1 points or more at least 4 times in 5, and can miss a smaller one."
    assert limit in lines, "for the whole run, the limit sentence"
    assert str(row(lines, "open")).endswith(f"/{d.SYSTEM}/changes/2")


def test_f4_54_a_run_named_reads_o36_and_has_no_pair(lab: Lab) -> None:
    """`--run RUN`: O36, O38 and the named O36 call; no comparison is read and none is chosen."""
    lab.quiet()
    lines = answer(lab.script(f"/where {SCENARIO} --run {ARM}"))
    calls = _where_calls(lab)
    assert lab.paths("O36") == [f"/runs/{ARM}/where"] * 2 and calls["O37"] == [] and calls["O44"] == []
    assert calls["O36"] == [{"scenario": SCENARIO}, {"scenario": SCENARIO, "timings_of": f.WORTH}]
    assert re.fullmatch(rf"where\s{{2,}}{SCENARIO}, in {ARM}", lines[0])
    text = "\n".join(lines)
    holds(text, [STEP, "No change has been measured, so there is no smallest change to state for refund_request.", *d.CANNOT_SAY,
                 "Seed 105 is worth opening"])
    assert "in the baseline" not in text and "Trace was not asked" not in text and f.THE_PHRASE not in text
    assert row(lines, "more") is None and row(lines, "ran") == d.RAN_WHERE


def test_f4_54_with_nothing_measured_it_reads_the_baselines_run(labs: Any) -> None:
    lab = labs(f.world(comparisons=False))
    lab.quiet()
    lines = answer(lab.script("/where"))
    assert lab.paths("O36")[0] == f"/runs/{BASE}/where" and "O31" in lab.asked()
    assert re.fullmatch(r"ended\s{2,}No change has been measured, so this is the baseline run\.", lines[0])
    assert any("1 of 1 conversation that did not resolve in this run ended at step 2" in line for line in lines)
    none = labs(f.world(comparisons=False, baseline=False))
    none.quiet()
    assert NO_BASELINE in "\n".join(answer(none.script("/where")))


def test_f4_54_a_run_that_captured_no_steps(lab: Lab) -> None:
    """F5's no-steps answer: the one line, with the setting as `next`; no step line and no 0."""
    lab.world.captured[ARM] = False
    lab.quiet()
    lines = answer(lab.script(f"/where {SCENARIO}"))
    text = "\n".join(lines)
    assert NO_STEPS in text and row(lines, "next") == d.CAPTURE_SETTING
    assert "ended at step" not in text and "worth opening" not in text and "0 of 0" not in text
    assert lab.asked("O38") == []


def test_f4_54_an_unknown_scenario_or_run_prints_the_contracts_sentence(lab: Lab) -> None:
    lab.quiet()
    for line in ("/where no_such_scenario", "/where --run no-such-run", "/where --change 99"):
        text = "\n".join(answer(lab.script(line)))
        assert f.NOT_FOUND in text and "ended at step" not in text, line


# --- F4.55 --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("typed", ["1.5", "2", "100"])
def test_f4_55_a_hazard_ratio_asks_o37_with_max_mde_hr_and_prints_traces_line(lab: Lab, typed: str) -> None:
    """F4.55: `/where --hazard-ratio X` on a change asks O37 with `max_mde_hr` X and prints
    Trace's comparison line, with Trace's own p."""
    lab.quiet()
    lines = answer(lab.script(f"/where --hazard-ratio {typed}"))
    asked = [query.get("max_mde_hr") for query in _where_calls(lab)["O37"]]
    assert asked and asked[-1] == typed and all(one in (None, typed) for one in asked)
    assert DIFFERENT in squeeze("\n".join(lines)) and NOT_ASKED not in "\n".join(lines)


def test_f4_55_without_it_the_not_asked_line_and_no_hazard_ratio_of_the_chats_own(lab: Lab) -> None:
    """F4.55: without it, on a change, the not-asked line, and no request carries a hazard
    ratio."""
    lab.quiet()
    lines = answer(lab.script("/where", f"/where {SCENARIO} --change 3", "/where --change 2"))
    text = "\n".join(lines)
    assert text.count(NOT_ASKED) == 3 and "Trace:" not in text and "hazard ratio below" not in text
    assert not any("max_mde_hr" in seen.query for seen in lab.reads("O36", "O37"))


WRONG = [
    f"/where --hazard-ratio 1.5 --run {ARM}",
    f"/where {SCENARIO} --run {ARM} --hazard-ratio 2",
    "/where --hazard-ratio 1",
    "/where --hazard-ratio 0.5",
    "/where --hazard-ratio 100.5",
    "/where --hazard-ratio -2",
    "/where --hazard-ratio many",
    "/where --hazard-ratio",
    f"/where --change 3 --run {ARM}",
    "/where --bogus",
    f"/where {SCENARIO} lost_bag",
    "/where --change",
]


@pytest.mark.parametrize("line", WRONG)
def test_f4_55_a_wrong_line_prints_the_one_sentence_and_asks_nothing(lab: Lab, line: str) -> None:
    """F4.55: `--hazard-ratio` on a run or with `--run`, a value that is not a number above 1
    and at most 100, `--change` with `--run`, an unknown flag: one line, and no call."""
    lab.quiet()
    lines = answer(lab.script(line))
    assert lines == [f.WRONG_WHERE]
    assert lab.asked("O33", "O36", "O37", "O38", "O44", "O31") == []


# --- F4.56 --------------------------------------------------------------------------------------------


def _stat_rows(lab: Lab, name: str) -> list[str]:
    made = f.words().stats(lab.comparison(name))
    return [f"{one.label} {one.values[0]}" for one in made.rows if one.label in d.SCENARIOS]


def test_f4_56_stats_prints_one_row_per_scenario_for_the_newest_change(lab: Lab) -> None:
    """F4.56, F4.40: `stats()` for the newest change: one row per cell with the held numbers."""
    lines = answer(lab.script("/stats"))
    assert lab.paths("O33") == [f"/comparisons/{CHANGE_3}"]
    rows = _stat_rows(lab, CHANGE_3)
    assert len(rows) == 4
    holds("\n".join(lines), rows)
    assert not any(re.fullmatch(r"stats\s{2,}change #\d+", line) for line in lines), "no label line: no change was named"
    assert row(lines, "next") is None and row(lines, "more") is None
    assert str(row(lines, "open")).endswith(f"/{d.SYSTEM}/changes/3") and row(lines, "ran") == lab.comparison()["ran"]


def test_f4_56_stats_of_a_named_change(lab: Lab) -> None:
    for typed in ("2", "#2", CHANGE_2):
        lines = answer(lab.script(f"/stats {typed}"))
        assert lab.paths("O33") == [f"/comparisons/{CHANGE_2}"]
        assert re.fullmatch(r"stats\s{2,}change #2", lines[0])
        holds("\n".join(lines), _stat_rows(lab, CHANGE_2))


def test_f4_56_stats_alone_reads_this_sessions_last_verdict_answers_change(lab: Lab) -> None:
    """F4.56: `/stats` with no change reads the change of this session's last verdict
    answer, else the newest."""
    lab.quiet()
    lines = answer(lab.script("/verdict 2", "/stats"))
    assert lab.paths("O33")[-1] == f"/comparisons/{CHANGE_2}"
    holds("\n".join(lines), _stat_rows(lab, CHANGE_2))
    later = answer(lab.script("/stats"))
    assert lab.paths("O33") == [f"/comparisons/{CHANGE_3}"], "another session starts from the newest"
    holds("\n".join(later), _stat_rows(lab, CHANGE_3))


def test_f4_56_with_nothing_measured_stats_prints_the_not_measured_headline(labs: Any) -> None:
    lab = labs(f.world(comparisons=False))
    text = "\n".join(answer(lab.script("/stats")))
    assert NOT_MEASURED in text and " q " not in text and "interval" not in text


# --- F4.41 --------------------------------------------------------------------------------------------


def _unread() -> list[tuple[str, Any, str | None]]:
    """Each world, and the newer tool document the answer names, or `None` where the answer is
    F5's newer-version line (an id of no family the lab reads, the lab's own record)."""
    worlds = []
    for schema, too_new in (("poisson-prove.diff/2", "poisson-prove.diff/2"), ("poisson-prove.diffs/1", None)):
        worlds.append((schema, f.with_newest(d.worse_diff(schema=schema), verdict="worse"), too_new))
    worlds.append(("not_read tool_too_new", f.with_newest(d.worse_diff(), not_read={"reason": "tool_too_new", "found": "poisson-prove.diff/9"}),
                   "poisson-prove.diff/9"))
    worlds.append(("not_read schema", f.with_newest(d.worse_diff(), not_read={"reason": "schema", "found": "acme.diff/1"}), None))
    worlds.append(("poisson.api.comparison/2", f.with_newest(d.worse_diff(), schema="poisson.api.comparison/2"), None))
    return worlds


def _says(text: str, too_new: str | None, command: str) -> None:
    """A newer tool document: the too-new sentence that names the versions, not the line that
    says to upgrade the lab. Any other: F5's newer-version line, and no pin."""
    if too_new is not None:
        assert re.search(words.too_new(too_new), text), (command, text)
        assert f.NEWER_VERSION not in text and "Upgrade poisson-labs" not in text, (command, text)
    else:
        assert f.NEWER_VERSION in text, (command, text)
        assert "a newer poisson-labs may read it" not in text and "pip install" not in text, (command, text)


@pytest.mark.parametrize(("what", "made", "too_new"), _unread(), ids=[what for what, *_ in _unread()])
def test_f4_41_a_document_f5_does_not_read_gives_the_newer_version_line_and_no_verdict_word(labs: Any, what: str, made: Any,
                                                                                            too_new: str | None) -> None:
    """F4.41 (KT9): given a tool document with a schema id or major F5 does not read, `/verdict`
    and `/stats` print no verdict word: for a Prove document of a family the lab reads at a higher
    major (or one the server marks `tool_too_new`), the too-new sentence in place of F5's
    newer-version line; for any other id, F5's newer-version line."""
    lab = labs(made)
    lab.box.tools(prove="0.7.0")  # the sentence names the Prove installed where the chat runs
    lab.quiet()
    for command in ("/verdict", "/stats"):
        text = "\n".join(answer(lab.script(command)))
        _says(text, too_new, command)
        assert f.verdict_words(text) == [] and "How sure" not in text and "refund_request" not in text, command


def test_f4_41_the_servers_sentence_for_a_newer_document_is_printed_as_given(labs: Any) -> None:
    """F4.41 (KT9): when the comparison's `not_read` carries the server's sentence for
    `tool_too_new`, `/verdict` and `/stats` print that sentence, character for character. No Prove
    is installed where the chat runs, and none is needed: the server names the versions."""
    given = ('poisson-prove 9.8.7 printed poisson-prove.diff/9, and this poisson-labs reads poisson-prove.diff/1; '
             'a newer poisson-labs may read it. run: pip install "poisson-prove==1.2.3"')
    lab = labs(f.with_newest(d.worse_diff(), not_read={"reason": "tool_too_new", "found": "poisson-prove.diff/9", "sentence": given}))
    lab.quiet()
    for command in ("/verdict", "/stats"):
        text = "\n".join(answer(lab.script(command)))
        assert given in text, (command, text)
        assert f.NEWER_VERSION not in text and f.verdict_words(text) == [] and "How sure" not in text, (command, text)


@pytest.mark.parametrize(("schema", "too_new"), [("poisson-trace.where/2", True), ("poisson-trace.places/1", False)])
def test_f4_41_a_trace_document_f5_does_not_read(labs: Any, schema: str, too_new: bool) -> None:
    """F4.41: Trace's `where` at a higher major than the lab reads prints the too-new
    sentence; an id of another family, F5's newer-version line. Neither prints a step or a verdict
    word."""
    class Odd(f.backend.Backend):
        def _trace(self, doc: Any) -> Any:
            return doc if doc is None or doc.get("schema") != d.WHERE else {**doc, "schema": schema}

    made = labs()
    made.backend.close()
    made.backend = Odd(f.world())
    (made.home / "service.address").write_text(made.backend.address + "\n", encoding="utf-8")
    (made.home / "service.token").write_text(made.backend.token + "\n", encoding="utf-8")
    made.box.tools(trace="0.5.0")  # the sentence names the Trace installed where the chat runs
    made.quiet()
    text = "\n".join(answer(made.script("/where")))
    _says(text, schema if too_new else None, "/where")
    assert "ended at step" not in text and f.verdict_words(text) == []


# --- F4.58 --------------------------------------------------------------------------------------------


def _same(chat: str, made_chat: Any, made_ref: Any) -> None:
    """Every line of the reference form is the chat's printed line with each reference's name
    put back: the same counts, verdict words, limits and labels, character for character."""
    printed = squeeze(chat)
    for chat_line, ref_line in zip(lines_of(made_chat), lines_of(made_ref), strict=True):
        assert squeeze(chat_line) in printed, chat_line
        assert re.findall(r"\d[\d,.]*", ref_line.replace("scenario 1", "").replace("name 1", "")) == re.findall(r"\d[\d,.]*", chat_line), ref_line
        assert f.verdict_words(ref_line, (*f.PROVE_VERDICTS, "very sure", "fairly sure", "sure")) == f.verdict_words(
            chat_line, (*f.PROVE_VERDICTS, "very sure", "fairly sure", "sure")), ref_line


@pytest.mark.parametrize("change", [CHANGE_3, CHANGE_2])
def test_f4_58_verdicts_word_counts_limit_and_labels_are_the_mcp_tools_characters(lab: Lab, change: str) -> None:
    """F4.58, F6.87: for the same documents, `/verdict`'s verdict word, counts, limit and "How
    sure" labels are the characters of the MCP `verdict` tool's answer, which is F5's reference
    form. (It catches the chat's limit 16.8 where the tool's is 16.9.) The limit is in both where
    nothing moved, and in neither where something did."""
    lab.quiet()
    text = "\n".join(answer(lab.script(f"/verdict {change}")))
    held, check = lab.comparison(change), lab.check(change)
    chat, ref = f.words().verdict(held, check=check), f.words().verdict(held, names=False, check=check)
    assert chat.word == ref.word and re.search(rf"(?m)^{re.escape(ref.word)}\s{{2,}}", text)
    _same(text, chat, ref)
    limit = f.words().limit_sentence(held["prove"]["by_event"]["resolved"]["max_mde_unchanged"])
    stated = 0 if held["verdict"] == "worse" else 1
    assert lines_of(ref).count(limit) == lines_of(chat).count(limit) == text.count(limit) == stated
    for sure in re.findall(r"How sure: [^.]+\.", "\n".join(lines_of(ref))):
        assert sure in text


def test_f4_58_wheres_step_counts_and_figure_are_the_mcp_tools_characters(lab: Lab) -> None:
    """F4.58: `/where`'s step, counts and figure are those of `where_runs_die`'s answer."""
    lab.quiet()
    text = "\n".join(answer(lab.script("/where")))
    doc = lab.get(f"/comparisons/{CHANGE_3}/where", scenario=SCENARIO, timings_of=f.WORTH)
    rows = lab.get(f"/runs/{ARM}/rows", scenario=SCENARIO, step="2")["items"]
    first = sorted((r for r in rows if r["outcome"] != "resolved"), key=lambda r: r["seed"])[0]
    pair = next(p for p in lab.get(f"/comparisons/{CHANGE_3}/rows", scenario=SCENARIO)["items"] if p["seed"] == first["seed"])
    given = {"comparison": lab.comparison(), "chosen": "worse", "worth": {"row": first, "pair": pair}, "scenario": SCENARIO}
    chat, ref = f.words().where(doc, **given), f.words().where(doc, names=False, **given)
    _same(text, chat, ref)
    assert "5 of 8 conversations that did not resolve in scenario 1 ended at step 3, a tool call, name 1." in lines_of(ref)
    assert {one.ref: one.name for one in ref.refs} == {"scenario 1": SCENARIO, "name 1": "issue_refund"}
    assert STEP in squeeze(text)


# --- F4.62 --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("line", ["/where", "/where --hazard-ratio 1.5", f"/where {SCENARIO} --run {ARM}", "/where --change 2"])
def test_f4_62_no_underscore_key_changes_a_byte_where_prints(labs: Any, line: str) -> None:
    """F4.62 (KT13): changing or removing any key that starts with `_` in the Trace documents
    changes no byte `/where` prints."""
    printed = []
    for change in ("intact", "changed", "removed"):
        made = f.world()
        made.underscore = change
        lab = labs(made)
        lab.quiet()
        ran = lab.script(line)
        assert ran.code == 0, ran.said
        printed.append(re.sub(r"http://(?:127\.0\.0\.1|localhost):\d+", "http://HOST", ran.out))
        assert "ended at step" in ran.out
    assert printed[0] == printed[1] == printed[2]
    assert "PCT-UNDERSCORE" not in printed[0] and " 99" not in printed[0]


def test_f4_stage_4_a_slash_line_that_is_no_command_is_still_no_such_command(lab: Lab) -> None:
    """Changed from its first frozen form, which expected `NO_SUCH` for both words, which the
    frozen F4.14 does not allow. The no-command line shows a
    word of 1 to 32 lowercase letters, digits or hyphens, a near-miss of a command among them
    (`/downstreams`, `/exi`), and that rule holds of the three new commands' near-misses too."""
    lines = answer(lab.script("/verdicts", "/wher"))
    assert lines == [no_command("/verdicts"), no_command("/wher")] and lab.asked("O33") == []
    assert NO_SUCH not in lines and said("x") == ["x"]
