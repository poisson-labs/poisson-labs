"""A change's page shows that change, whatever the folder holds now.

The demo's edit is undone and measured again, as a person checking a fix does. The first change
keeps its edit, word for word. The second says there was no edit, does not say the demo made one,
says which request is back and what it was, takes its headline from the lab's own sentence, and
asks nothing that is not so. A change that kept no edit says that in one sentence, and never
shows the folder's edit in its place.

Held on the real recording, and on a system that is no demo (the stand-in).

Pieces these tests find, beside the folder's list (`README.md`): in `edit`, `no-file`; in
`what-it-did`, `headline`, `back` (with `data-scenario`) and `proves-words`; in `next`, `ask`;
`funnel-lead` in the funnel's sheet.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import d_support as d
import test_d_demo_story as told
from d_support import Dash, Standin
from test_d_demo_story import Ran
from test_d_proves_documents import alter_prove

from poisson_labs import words

DIFF = r"/comparisons/[^/]+/diff"
NOT_KEPT = "This edit was not kept with its comparison, so its lines cannot be shown. The folder may hold another edit now."


# ================================================================ the real recording, with its edit undone and measured again

def finished(ran: Ran, plan: dict) -> dict:
    status, job = ran.stage.ask("POST", f"/plans/{ran.kd.q(plan['name'])}/start", {"by": "A Person"})
    if status == 400:
        status, job = ran.stage.ask("POST", f"/plans/{ran.kd.q(plan['name'])}/start", {})
    assert status == 202, job
    until = time.monotonic() + 120
    while (held := ran.stage.get(f"/jobs/{ran.kd.q(job['name'])}"))["status"] not in ("done", "failed", "stopped"):
        assert time.monotonic() < until, held
        time.sleep(0.3)
    assert held["status"] == "done", held
    return held


@pytest.fixture(scope="module")
def checked(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Ran, str]]:
    """`poisson demo` run once, then its edit undone and the four requests measured again. Gives
    the run and the edit's own changed lines, read from the folder before it was undone."""
    import kd_wheel

    d.must_be_built()
    found = kd_wheel.real(tmp_path_factory.mktemp("checked-demo"))
    assert found is not None, kd_wheel.NO_REAL_DEMO
    # The page of where conversations ended asks Trace: the server is started with it in reach,
    # whether or not the environment these tests run in has its own commands on PATH.
    trace = Path(sys.executable).parent / "poisson-trace"
    assert trace.is_file(), "poisson-trace is not installed beside this Python"
    reach = tmp_path_factory.mktemp("trace-in-reach")
    (reach / trace.name).symlink_to(trace)
    with pytest.MonkeyPatch.context() as environ:
        environ.setenv("PATH", os.environ["PATH"] + os.pathsep + str(reach))
        ran = Ran(tmp_path_factory.mktemp("checked-page"), None if kd_wheel.real_is_installed() else found).ok()
    folder = str(ran.stage.folder())
    edit = subprocess.run(["git", "-C", folder, "diff"], capture_output=True, text=True, timeout=30, check=True).stdout
    subprocess.run(["git", "-C", folder, "checkout", "--", "."], capture_output=True, timeout=30, check=True)
    system = ran.shown.address()[2]
    status, plan = ran.stage.ask("POST", f"/systems/{ran.kd.q(system)}/plans", {"kind": "compare", "where": "this_machine", "all": True})
    assert status == 201 and plan["ready"], plan
    finished(ran, plan)
    yield ran, "\n".join(line for line in edit.splitlines() if line[:1] in "+-" and not line.startswith(("+++", "---")))
    ran.stage.close()


def change(checked: tuple[Ran, str], browser: Any, n: int) -> Any:
    ran, _ = checked
    return ran.open(browser, f"/{ran.shown.address()[2]}/changes/{n}", "P2")


def test_the_first_change_still_shows_its_own_edit(checked: tuple[Ran, str], browser: Any) -> None:
    edit = d.part(change(checked, browser, 1), "edit")
    lines = edit.locator("[data-diff]")
    shown = [{"add": "+", "del": "-"}[line.get_attribute("data-diff")] + " ".join(line.inner_text().lstrip("+-").split()) for line in lines.all()]
    assert shown and shown == [line[0] + " ".join(line[1:].split()) for line in checked[1].splitlines()], shown
    assert "made by the demo" in d.text_of(edit)


def test_the_second_change_says_there_was_no_edit_and_the_demo_made_none(checked: tuple[Ran, str], browser: Any) -> None:
    edit = d.part(change(checked, browser, 2), "edit")
    said = d.text_of(edit)
    assert "made by the demo" not in said and edit.locator("[data-diff]").count() == 0, said
    assert "Nothing was edited: this change ran the code as the baseline did" in said, said


def test_the_second_change_says_the_request_is_back(checked: tuple[Ran, str], browser: Any) -> None:
    """The request the edit broke is named, with this change's count and the first one's, each
    as Prove counted it. No other request is called back."""
    ran, _ = checked
    page = change(checked, browser, 2)
    system, success = ran.shown.address()[2], ran.told().success
    cells = {n: {c["config"]["scenario"]: c for c in ran.stage.get(f"/comparisons/{system}-compare-{n}")["prove"]["by_event"][success]["cells"]} for n in (1, 2)}
    worse = [scenario for scenario, cell in cells[1].items() if cell["verdict"] == "worse"]
    back = d.part(page, "back")
    assert [one.get_attribute("data-scenario") for one in back.all()] == worse and len(worse) == 1
    said, now, then = d.text_of(back.first), cells[2][worse[0]], cells[1][worse[0]]
    assert f"is back: {success} {now['events_b']} of {now['n_b']}" in said and f"It was {then['events_b']} of {then['n_b']} in change #1" in said, said


def test_the_demos_own_fix_is_said_to_be_back_and_nothing_less(checked: tuple[Ran, str], browser: Any) -> None:
    """The demo's run is not too small by the setting it keeps, and Prove marks nothing in it: the
    request its edit broke is back, on the page and in the lines the chat and the terminal print."""
    ran, _ = checked
    system = ran.shown.address()[2]
    first, second = (ran.stage.get(f"/comparisons/{system}-compare-{n}") for n in (1, 2))
    back = "on_time_complaint is back: resolved 31 of 31, as many as the baseline. It was 0 of 31 in change #1."
    assert second["verdict"] == "no significant change"
    assert words.change(second, earlier=[first]).lines[0].text == back
    assert d.words(d.part(change(checked, browser, 2), "back").inner_text()) == back


def test_the_second_changes_headline_is_the_labs_sentence(checked: tuple[Ran, str], browser: Any) -> None:
    ran, _ = checked
    page = change(checked, browser, 2)
    raw = d.words(ran.stage.get(f"/comparisons/{ran.shown.address()[2]}-compare-2")["sentence"])
    assert d.text_of(d.part(page, "headline")) == "4 scenarios showed no significant change"
    assert raw not in d.text_of(d.part(page, "what-it-did"))
    d.part(page, "how-sure").click()                        # Prove's own words are one click away
    assert raw in d.text_of(d.part(page, "what-it-did"))


def test_each_changes_next_question_is_one_its_result_can_answer(checked: tuple[Ran, str], browser: Any) -> None:
    assert d.text_of(d.part(change(checked, browser, 1), "ask")) == "Why did change 1 get worse, and which tool call did it?"
    asked = d.text_of(d.part(change(checked, browser, 2), "ask"))
    assert "get worse" not in asked and "change 2" in asked, asked


def test_a_fix_is_offered_where_there_is_one_to_check(checked: tuple[Ran, str], browser: Any) -> None:
    """The change that made a request worse offers to undo its edit and measure again. The one
    made with the edit undone has nothing to undo, and does not."""
    offered = [d.part(change(checked, browser, n), "next").locator("[data-next]").evaluate_all("ls => ls.map(l => l.dataset.next)") for n in (1, 2)]
    assert offered == [["agent", "fix"], ["agent"]]


def test_see_where_it_fails_brings_what_it_opened_into_view(checked: tuple[Ran, str], browser: Any) -> None:
    """The click lands on the request's own row, with what it opened under it, and that starts
    with how the conversations ended and the call that made them end so."""
    ran, _ = checked
    page = change(checked, browser, 1)
    link = d.part(page, "where-it-fails")
    link.click()
    page.wait_for_function("() => window.scrollY > 0")
    lead = d.part(page, "funnel-lead")
    lead.wait_for(timeout=90_000)                             # Trace is asked, once
    scenario = next(p for p in d.part(page, "every-conversation").locator("tr[data-row]").all() if p.locator('[aria-expanded="true"]').count())
    tall = page.evaluate("() => window.innerHeight")
    for piece in (scenario, lead):
        held = d.box(piece)
        assert 0 <= held["y"] + 1 and held["y"] + held["h"] <= tall, (held, tall)
    sheet = d.text_of(d.part(page, "funnel-sheet"))
    said = d.text_of(lead)
    assert sheet.startswith(said.split(".")[0]), sheet[:300]
    rule = next(r for r in ran.stage.get(f"/systems/{ran.shown.address()[2]}/setup")["parsed"]["outcomes"]["rules"] if r["outcome"] == "forbidden_action")
    assert "31 of 31 conversations did not end resolved" in said and rule["value"] in said and f"poisson.toml:{rule['line']}" in said, said


# ================================================================ a system that is no demo

def test_an_edit_that_was_not_kept_is_said_in_one_sentence(dash: Dash, standin: Standin) -> None:
    standin.alter("GET", DIFF, lambda body, seen: body.update(files=[{"path": "agent/tools.py", "text": None}]))
    page = dash.open(d.change_route(d.WORSE), ready="P2")
    edit = d.part(page, "edit")
    assert "agent/tools.py" in d.text_of(edit) and d.text_of(edit).count(NOT_KEPT) == 1 and edit.locator("[data-diff]").count() == 0
    page.get_by_role("tab", name="Code").click()
    page.wait_for_function("words => document.querySelector('[data-piece=\"every-conversation\"]').textContent.includes(words)", arg=NOT_KEPT)
    assert "made by the demo" not in d.main_text(page)


def clean_runs(standin: Standin, name: str, **before: Any) -> None:
    def change_it(record: dict) -> None:
        if record.get("runs"):
            record["files"] = []
            record["arm"] = {"kind": "working_tree", "ref": None, "model": None}
            record["runs"]["before"]["commit"] = {"sha": "a" * 40, "branch": "main", "dirty": False, **before}
            record["runs"]["after"]["commit"] = {"sha": "a" * 40, "branch": "main", "dirty": False}
    d.everywhere(standin, name, change_it)
    standin.alter("GET", DIFF, lambda body, seen: body.update(files=[]))


@pytest.mark.parametrize("dirty", [False, True])
def test_a_change_with_no_edit_says_what_it_ran(dash: Dash, standin: Standin, dirty: bool) -> None:
    clean_runs(standin, d.NO_CHANGE, dirty=dirty)
    said = d.text_of(d.part(dash.open(d.change_route(d.NO_CHANGE), ready="P2"), "no-file"))
    if dirty:
        assert "with no edit" in said and "The baseline ran it with uncommitted edits" in said, said
    else:
        assert said == "Nothing was edited: this change ran the code as the baseline did, at commit aaaaaaa.", said


def test_the_headline_is_the_labs_and_proves_sentence_is_quoted_as_proves(dash: Dash, standin: Standin) -> None:
    page = dash.open(d.change_route(d.NO_CHANGE), ready="P2")
    lines, raw = d.wording(standin, d.NO_CHANGE)["lines"], d.words(d.comparison(standin, d.NO_CHANGE)["sentence"])
    assert d.text_of(d.part(page, "headline")).rstrip(".") == d.words(lines[0]).rstrip(".")
    assert d.text_of(d.part(page, "proves-words")) == f"In Prove’s words: {raw}"


def fixed(standin: Standin, name: str, count: int) -> tuple[str, dict]:
    """Have a later change than `d.WORSE`, measured against the same baseline, hold no worse
    request, and its count of the one that change broke be `count`, and have the server answer its
    lines as it words these two changes. Gives the request, and the cell of the earlier change."""
    earlier = d.comparison(standin, d.WORSE)
    cell = next(c for c in earlier["prove"]["by_event"]["resolved"]["cells"] if c["verdict"] == "worse")
    base = earlier["runs"]["before"]

    def change_it(record: dict) -> None:
        if record.get("runs") and record.get("prove"):
            record["runs"]["before"] = d.clone(base)
            for held in record["prove"]["by_event"].values():
                for one in held["cells"]:
                    one.update(verdict="unchanged", holm=False)
            record["prove"]["by_event"]["resolved"]["cells"] = [
                {**d.clone(cell), "verdict": "unchanged", "holm": False, "events_b": count, "events_a": cell["events_a"]}]
        if "verdict" in record:
            record["verdict"] = "no significant change"

    d.everywhere(standin, name, change_it)
    answer = words.change(d.comparison(standin, name), earlier=[earlier], whole=True)
    d.set_wording(standin, name, lines=[line.text for line in answer.lines])
    return cell["config"]["scenario"], cell


@pytest.mark.parametrize("short", [0, 1])
def test_a_request_an_earlier_change_broke_is_said_to_be_back_only_when_it_is(dash: Dash, standin: Standin, short: int) -> None:
    """As many as the baseline: back. One fewer: not worse here, with both counts, and not "back"."""
    baseline = next(c for c in d.comparison(standin, d.WORSE)["prove"]["by_event"]["resolved"]["cells"] if c["verdict"] == "worse")["events_a"]
    scenario, cell = fixed(standin, d.SWAP, baseline - short)
    page = dash.open(d.change_route(d.SWAP), ready="P2")
    back = d.part(page, "back")
    assert back.count() == 1 and back.get_attribute("data-scenario") == scenario
    said = d.text_of(back)
    assert ("is back" in said) == (short == 0) and f"It was {cell['events_b']} of {cell['n_b']} in change #9" in said, said
    if short:
        assert f"is not worse here: resolved {baseline - 1} of {cell['n_b']}, against the baseline's {baseline}." in said, said


def test_a_change_with_no_worse_one_before_it_says_nothing_is_back(dash: Dash, standin: Standin) -> None:
    page = dash.open(d.change_route(d.NO_CHANGE), ready="P2")
    assert d.part(page, "back").count() == 0
