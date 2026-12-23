"""The change page and the Setup page of a demo that `poisson demo` has just run (KD.68, KD.70).

Unlike the rest of this folder, these tests read the dashboard from the lab's own local server:
`poisson demo` is run once at a terminal (the keyless demo folder's `Stage`, with its fixture
demo `fixture/story` under the installed Prove, which keeps the replies' text), and each browser
engine then opens the pages of the server that run left up. The page is held to the server's
answers, to the folder's `git diff` and setup file, and to what the command printed in that
same run. The Setup page is also read on the demo wheel this environment has installed.

Pieces these tests find, beside the folder's list (`README.md`): on the change page
`demo-banner`, `edit` (each changed line `[data-diff="add"|"del"]`), `what-ran`, `what-it-did`
(in it `pair`, with `data-scenario` and `data-seed`; each side `[data-side="before"|"after"]`
holding `reply` and `ended`; `rule-line`; the link `open-conversation`), `where-it-lands`,
`every-conversation`, `next`; on the Setup page `decisions`.
"""

from __future__ import annotations

import re
import subprocess
import sys
import urllib.parse
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import d_support as d

TESTS = Path(__file__).resolve().parents[1]
for folder in (TESTS / "f0_server", TESTS / "f11_runs", TESTS / "keyless_demo"):
    if str(folder) not in sys.path:
        sys.path.append(str(folder))

ORDER = ["demo-banner", "edit", "what-ran", "what-it-did", "where-it-lands", "every-conversation", "next"]


class Ran:
    def __init__(self, tmp: Path, demo: Any) -> None:
        import kd_demo as kd

        self.kd = kd
        self.stage = kd.Stage(tmp, demo, prove="real")
        screen = self.stage.screen("--no-open")
        self.code = screen.end(300)
        self.text = screen.text
        self.shown = screen.shown()

    def ok(self) -> "Ran":
        assert self.code == 0, f"poisson demo ended {self.code}:\n{self.text[-3000:]}"
        return self

    def told(self) -> Any:
        import kd_wheel

        return self.kd.Told(self.stage.demo if self.stage.demo is not None else kd_wheel.real())

    def comparison(self) -> dict:
        system = self.shown.address()[2]
        name = self.stage.items(f"/systems/{self.kd.q(system)}/comparisons")[0]["name"]
        return self.stage.get(f"/comparisons/{self.kd.q(name)}")

    def open(self, browser: Any, route: str, page_id: str) -> Any:
        """A route of the server the run left up, in a fresh browser context given a one-time
        code as `poisson open` gives one."""
        status, made = self.stage.ask("POST", "/session/code")
        assert status == 201, made
        code = urllib.parse.parse_qs(urllib.parse.urlsplit(made["url"]).query)
        context = browser.new_context(viewport={"width": 1440, "height": 900}, locale="en-US", timezone_id="UTC")
        context.set_default_timeout(15_000)
        page = context.new_page()
        page.goto(f"http://localhost:{self.stage.port}{route}?{urllib.parse.urlencode(code, doseq=True)}")
        page.wait_for_selector(f'main[data-page="{page_id}"]:not([data-state="loading"])')
        return page


@pytest.fixture(scope="session")
def story(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Ran]:
    """`poisson demo` run once on the story fixture demo, its server left up."""
    import kd_wheel

    d.must_be_built()
    built = kd_wheel.build(tmp_path_factory.mktemp("story-wheel"), source=kd_wheel.HERE / "fixture" / "story")
    ran = Ran(tmp_path_factory.mktemp("story-page"), built)
    yield ran
    ran.stage.close()


@pytest.fixture(scope="session")
def real(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Ran]:
    """`poisson demo` run once on the real recording: the demo wheel this environment has
    installed, or the one in the folder of wheels (`POISSON_LABS_INDEX`)."""
    import kd_wheel

    d.must_be_built()
    found = kd_wheel.real(tmp_path_factory.mktemp("real-demo"))
    assert found is not None, kd_wheel.NO_REAL_DEMO
    ran = Ran(tmp_path_factory.mktemp("real-page"), None if kd_wheel.real_is_installed() else found)
    yield ran
    ran.stage.close()


def plain(text: str) -> str:
    return " ".join(text.replace("**", "").replace("…", " ").split())


def change_page(ran: Ran, browser: Any) -> Any:
    _, _, system, number = ran.ok().shown.address()
    return ran.open(browser, f"/{system}/changes/{number}", "P2")


# ================================================================ KD.68

def test_kd_68_the_demos_change_page_tells_the_story_in_order(story: Ran, browser: Any) -> None:
    """KD.68: on a demo system the change page holds, each once and from top to bottom: the
    banner, the edit, what ran, what it did, where it lands, every conversation, the next block;
    and the band of details (run, time, cost, started by) comes after every conversation."""
    page = change_page(story, browser)
    tops = []
    for name in ORDER:
        piece = d.part(page, name)
        assert piece.count() == 1, f"the page holds {piece.count()} of {name}"
        tops.append(d.box(piece)["y"])
    assert tops == sorted(tops) and len(set(tops)) == len(tops), dict(zip(ORDER, tops))
    assert d.box(d.part(page, "band").first)["y"] > tops[ORDER.index("every-conversation")], "the details strip is above the conversations"
    following = d.text_of(d.part(page, "next"))
    assert "poisson look" in following and "poisson init" in following and "set this repo up" in following and "/poisson" not in following, following


def test_kd_68_the_banner_and_the_edit_are_the_demos_own(story: Ran, browser: Any) -> None:
    """KD.68: the banner's model and date are the demo manifest's, and it links to Setup and
    names the folder; the edit's added and removed lines are `git diff` in the folder, word for
    word and in order, under the edited file's name, and it says the demo made the edit."""
    page = change_page(story, browser)
    told, system = story.told(), story.shown.address()[2]
    recorded = told.manifest["recorded"]
    banner = d.part(page, "demo-banner")
    said = d.text_of(banner)
    assert recorded["models"]["agent"] in said and recorded["at"][:10] in said and f"./{system}" in said, said
    assert banner.locator(f'a[href$="/{system}/setup"]').count() == 1
    edit = d.part(page, "edit")
    lines = edit.locator("[data-diff]")
    shown = []
    for i in range(lines.count()):
        sign = {"add": "+", "del": "-"}[lines.nth(i).get_attribute("data-diff")]
        shown += [sign, *lines.nth(i).inner_text().lstrip("+-").split()]
    diff = subprocess.run(["git", "-C", str(story.stage.folder()), "diff", "--no-color"], capture_output=True, text=True, timeout=30).stdout
    wanted = []
    for line in diff.splitlines():
        if line[:1] in "+-" and not line.startswith(("+++", "---")):
            wanted += [line[0], *line[1:].split()]
    assert wanted and shown == wanted, (shown, wanted)
    assert told.file in d.text_of(edit) and "made by the demo" in d.text_of(edit), d.text_of(edit)


def test_kd_68_what_ran_and_what_it_did_are_the_servers_and_the_terminals(story: Ran, browser: Any) -> None:
    """KD.68: "what ran" gives the conversations and requests of the comparison; "what it did"
    shows the one pair the rows give (the first request Prove called worse, the first pair that
    ended in the success outcome before and not after), with each side's reply taken from that
    row's text, its outcome, and the line of the rule that decided it. The counts, both quoted
    replies and the rule line the command printed in that run are the page's."""
    kd = story.kd
    page = change_page(story, browser)
    told, stage, comparison = story.told(), story.stage, story.comparison()
    cells = comparison["prove"]["by_event"][told.success]["cells"]
    ran_text = d.text_of(d.part(page, "what-ran"))
    assert str(comparison["tested"]["conversations"]) in d.numbers_in(ran_text) and f"{len(cells)} requests" in ran_text, ran_text
    scenario, pair = kd.picked_pair(stage, comparison, told.success)
    did = d.part(page, "what-it-did")
    shown = d.part(page, "pair", did)
    assert shown.count() == 1 and shown.get_attribute("data-scenario") == scenario and shown.get_attribute("data-seed") == str(pair["seed"]), \
        (shown.get_attribute("data-scenario"), shown.get_attribute("data-seed"), scenario, pair["seed"])
    cell = next(c for c in cells if c["config"]["scenario"] == scenario)
    counts = d.text_of(did)
    assert f"{told.success} {cell['events_a']} of {cell['n_a']} before" in counts and f"{cell['events_b']} of {cell['n_b']} after" in counts, counts
    terminal = story.shown.steps[6]
    for side, label in (("before", "Before"), ("after", "After")):
        on_page = shown.locator(f'[data-side="{side}"]')
        reply = plain(d.part(page, "reply", on_page).inner_text())
        kept = kd.replies(stage.content(comparison["runs"][side]["name"], pair[side]["row"]))
        assert reply and reply in kept, f"the page's {side} reply is not that row's text:\n{reply}\n--\n{kept}"
        assert d.words(d.part(page, "ended", on_page).inner_text()).split()[-1] == pair[side]["outcome"]
        assert plain(kd.quoted_after(terminal, label)) in reply, f"the terminal quoted other words {side} than the page shows"
    rule, line = told.deciding_rule(scenario, pair["after"]["outcome"])
    rule_line = d.text_of(d.part(page, "rule-line", shown))
    assert f"poisson.toml:{line}" in rule_line and rule["value"] in rule_line, rule_line
    assert f"poisson.toml:{line}" in story.shown.flat(6) and f"{cell['events_b']} of {cell['n_b']} after" in story.shown.flat(6)


def test_kd_68_the_pairs_text_is_the_conversation_pages(story: Ran, browser: Any) -> None:
    """KD.68: "Open this conversation" leads to that pair's conversation page, and the reply the
    change page shows after the edit is in the text that page shows."""
    page = change_page(story, browser)
    shown = d.part(page, "pair")
    reply = plain(d.part(page, "reply", shown.locator('[data-side="after"]')).inner_text())
    link = d.part(page, "open-conversation", shown)
    href = link.get_attribute("href") or ""
    assert f":{shown.get_attribute('data-seed')}" in urllib.parse.unquote(href) and "/conversations/" in href, href
    link.click()
    page.wait_for_selector('main[data-page="P8"]:not([data-state="loading"])')
    page.wait_for_selector('[data-piece="transcript"][data-state="text"]')
    said = plain(" ".join(d.part(page, "content").all_inner_texts()))
    assert reply and reply in said, f"the change page's reply is not on the conversation's page:\n{reply}"


def test_kd_68_on_the_real_recording_the_page_and_the_terminal_show_the_same_pair(real: Ran, browser: Any) -> None:
    """KD.68 on the real recording, where each conversation's reply is its own: the words the
    command quoted after the edit are in the reply the page shows, the pair is the one the rows
    give, and the rule line names the same line of the setup file."""
    kd = real.kd
    page = change_page(real, browser)
    told, comparison = real.told(), real.comparison()
    scenario, pair = kd.picked_pair(real.stage, comparison, told.success)
    shown = d.part(page, "pair")
    assert shown.get_attribute("data-scenario") == scenario and shown.get_attribute("data-seed") == str(pair["seed"])
    for side, label in (("before", "Before"), ("after", "After")):
        reply = plain(d.part(page, "reply", shown.locator(f'[data-side="{side}"]')).inner_text())
        assert plain(kd.quoted_after(real.shown.steps[6], label)) in reply, side
    _, line = told.deciding_rule(scenario, pair["after"]["outcome"])
    assert f"poisson.toml:{line}" in d.text_of(d.part(page, "rule-line", shown)) and f"poisson.toml:{line}" in real.shown.flat(6)


# ================================================================ KD.70

def line_of(text: str, pattern: str) -> int:
    return next(i + 1 for i, line in enumerate(text.splitlines()) if re.match(pattern, line.strip()))


def test_kd_70_the_setup_page_shows_a_conversation_entry_and_the_model(story: Ran, browser: Any) -> None:
    """KD.70: for a system whose entry is a conversation, the Setup page shows the turn target,
    its line in `poisson.toml` and the place in the code the setup file cites for the agent; a
    row "The model it calls" with the model, its line and the client; and no row says "not given"
    or "no file and line given" for a key the file holds."""
    system = story.ok().shown.address()[2]
    page = story.open(browser, f"/{system}/setup", "P10")
    told = story.told()
    said = d.text_of(d.part(page, "decisions"))
    target = told.setup["conversation"]["turn_target"]
    place = told.setup["depends"][system]["cited"][0].split(":", 1)[1]
    target_line = line_of(told.setup_text, r"turn_target\s*=")
    assert target in said and f"poisson.toml:{target_line}" in said and place in said, said
    model = told.setup["model"]
    model_line = line_of(told.setup_text, r"requested\s*=")
    assert "The model it calls" in said and model["requested"] in said and f"poisson.toml:{model_line}" in said, said
    assert model["client"] in said
    assert "not given" not in said and "no file and line given" not in said, said


def test_kd_70_on_the_real_recording_the_setup_page_names_the_entry(real: Ran, browser: Any) -> None:
    """KD.70 on the real recording: `poisson_turn:reply`, `poisson.toml:17`, `poisson_turn.py:47`
    and `gpt-5.2`, and no "not given"."""
    system = real.ok().shown.address()[2]
    page = real.open(browser, f"/{system}/setup", "P10")
    said = d.text_of(d.part(page, "decisions"))
    for word in ("poisson_turn:reply", "poisson.toml:17", "poisson_turn.py:47", "gpt-5.2"):
        assert word in said, (word, said)
    assert "not given" not in said, said
