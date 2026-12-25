"""What the tests of `/verdict`, `/where` and `/stats` share, and how those commands change F4's
earlier frozen tests.

**The chat with a local server to read**: `/verdict`, `/where` and `/stats`, free text about a
verdict or where runs die, and `/learn`'s two more items. Three things differ from how the
earlier tests run the chat:

- **The words are F5's own.** The earlier tests stand F5 in with `f4_words.py`; these leave
  `F4_WORDS` unset, so the chat runs on the real `poisson_labs.words` and what it prints is held
  against that module's own lines. The model is still stood in (`f4_model.py`).
- **A local server is there, stood in.** `tests/f6_read/f6r_backend.py`'s `Backend`, the shared
  contract tests' fake backend answering in the built local server's shapes, runs in the test's
  process. The chat finds it as it finds the real one: `service.address` and `service.token`
  in the lab's home, which `POISSON_LAB_HOME` names. The server is up in every test: starting
  it, links with a one-time code and refusals in general are held by other tests.
- **The documents are `tests/f5_words/f5_documents.py`'s**, built by hand from what Prove and
  Trace publish. Neither tool is run.

**What these commands change in the earlier frozen tests.** `SUPERSEDED` below is the list this
file takes out of a run, as `tests/f2_front_door/f2_chat.py` does for F2. It is empty, on
purpose. F4.50 lists the three commands "the moment the local server answers their calls on
this machine", and every earlier frozen test runs in a box with no local server: there the three
are still not listed, `/verdict` is answered with what to start, `/learn` still lists one item
and counts `1 of 1`. So each frozen test still holds of the chat with these commands, and none
is taken out. `CHANGED` names each frozen test whose rule these commands widen, with the test
that holds the wider rule.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse
import urllib.request
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
for folder in ("f6_read", "f5_words"):
    sys.path.insert(0, str(HERE.parent / folder))

import f5_documents as d  # noqa: E402
import f6r_backend as backend  # noqa: E402
from f4_support import LISTED, ONE_LINES, Box, Ran, after_home, said, squeeze  # noqa: E402

# --- what these commands change in the frozen files ----------------------------------------------

#: Frozen tests taken out of a run. None: see the module's note.
SUPERSEDED: dict[str, str] = {}

#: Frozen tests whose rule `/verdict`, `/where` and `/stats` widen. Each still passes where there
#: is no local server; with one, the test beside it holds.
CHANGED: dict[str, str] = {
    # F4.16: the listed commands
    "test_f4_loop.py::test_f4_16_the_listed_commands_at_stage_2_are_exactly_six": "test_f4_50_the_three_commands_join_the_list_with_their_one_lines",
    "test_f4_loop.py::test_f4_16_help_lists_exactly_the_six": "test_f4_50_help_lists_them_once_the_server_answers",
    "test_f4_loop.py::test_f4_16_no_line_of_a_session_names_anything_unlisted": "test_f4_50_no_other_command_joins_the_list",
    "test_f4_loop.py::test_f4_16_nor_in_plain_lines": "test_f4_50_no_other_command_joins_the_list",
    # `/verdict` answered with what to start
    "test_f4_loop.py::test_f4_20_with_no_next_an_empty_line_does_nothing": "test_f4_60_after_a_verdict_in_which_a_scenario_moved_enter_runs_where_echoed_first",
    "test_f4_history.py::test_f4_33_a_transcript_is_one_json_object_a_turn": "test_f4_51_verdict_asks_o32_and_then_o33_of_the_newest_change",
    "test_f4_screen.py::test_f4_13_after_exit_every_answer_is_still_in_the_scrollback": "test_f4_52_an_answered_verdict_prints_f5s_lines_and_its_rows",
    # F4.18 and F4.19: what a model may name
    "test_f4_loop.py::test_f4_18_any_other_choice_prints_the_no_route_line_and_runs_nothing": "test_f4_57_free_text_routed_to_verdict_makes_one_word_call_after_the_fixed_lines",
    "test_f4_loop.py::test_f4_19_a_slash_command_never_makes_a_model_call": "test_f4_57_a_slash_command_still_makes_no_model_call",
    # F4.10's verdict-word clause, which F4.61 holds
    "test_f4_screen.py::test_f4_10_the_only_colours_are_the_cobalt_of_the_bars_and_the_four_meanings": "test_f4_61_a_verdict_word_is_bold_and_nothing_in_the_answer_is_coloured",
    "test_f4_screen.py::test_f4_10_no_number_in_an_answer_is_coloured_bold_or_not": "test_f4_61_no_number_in_a_stage_4_answer_is_coloured",
    # F4.28: `/learn` lists only downstream
    "test_f4_home.py::test_f4_28_learn_lists_only_the_item_whose_command_is_listed": "test_f4_59_learn_lists_three_items",
    "test_f4_home.py::test_f4_28_the_note_prints_before_the_items_first_answer_and_the_progress_line_after": "test_f4_59_each_note_prints_once_before_the_first_answer_of_its_kind",
}

FOUND: set[str] = set()
LOOKED: set[str] = set()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    gone = []
    for item in items:
        _, _, under = item.nodeid.partition("f4_chat/")
        LOOKED.add(under.split("::")[0])
        if under.split("[")[0] in CHANGED:
            FOUND.add(under.split("[")[0])
        if under in SUPERSEDED:
            gone.append(item)
    if gone:
        config.hook.pytest_deselected(items=gone)
        items[:] = [item for item in items if item not in gone]


# --- the fixed text of /verdict, /where and /stats -----------------------------------------------

STAGE_4_LINES: dict[str, str] = {
    "/verdict": "did a change make it worse",
    "/where": "where conversations that did not resolve ended",
    "/stats": "the statistics behind the last verdict",
}
STAGE_4 = tuple(STAGE_4_LINES)
#: The chat's commands outside the first six and these three.
STILL_LATER = ("/plan", "/setup", "/keys", "/login", "/history")
WRONG_WHERE = "that is not a form of /where. type /help for its forms."
NOT_FOUND = backend.NOT_FOUND
LEARNED_1 = "learned 1 of 3 · /learn shows the track"
LEARNED_2 = "learned 2 of 3 · /learn shows the track"
WORDED_VERDICT = "worded by stand-in-4b on this machine · the verdict, counts and limit are Prove's"
WORDED_WHERE = "worded by stand-in-4b on this machine · the counts are Trace's"
NO_NUMBER_NOTE = "the model's sentence was left out: it held a number."
PROVE_VERDICTS = ("worse", "safer", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed")
TRACE_PHRASES = ("different", "no significant difference", "too small to tell")
THE_PHRASE = "The smallest change Prove could catch here"
NEWER_VERSION = "This result was written in a format this version does not read. Upgrade poisson-labs."
SCENARIO = "refund_request"
ARM, BASE = f"{d.SYSTEM}-arm-3", f"{d.SYSTEM}-base-1"
CHANGE_3, CHANGE_2 = f"{d.SYSTEM}-compare-3", f"{d.SYSTEM}-compare-2"
#: The conversation worth opening in the worse comparison: the first by seed of those that ended
#: at step 3 without resolving.
WORTH = f"{d.config_hash(SCENARIO)}:4"


def words() -> Any:
    import importlib

    return importlib.import_module("poisson_labs.words")


def verdict_words(text: str, among: Sequence[str] = PROVE_VERDICTS) -> list[str]:
    low = text.lower()
    return [word for word in among if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", low)]


# --- the world, and the stand-in server ----------------------------------------------------------------


def world(**how: Any) -> backend.World:
    """`f6r_backend.worse_world()`, with the whole-run steps of change #2's side added so that
    `/where --change 2` has something to read."""
    made = backend.worse_world(**how)
    if made.comparisons.get(d.SYSTEM):
        arm_2 = f"{d.SYSTEM}-arm-2"
        made.steps[(arm_2, None)] = [d.step(1, 21), d.step(2, 21, 4), d.step(3, 17), d.step(4, 17, 0, 17)]
        made.names[arm_2] = d.STEP_NAMES
    return made


def with_newest(prove: Mapping[str, Any], **more: Any) -> backend.World:
    """The worse world with its newest change's Prove document replaced."""
    made = world()
    held = made.comparisons[d.SYSTEM][0]
    replaced = d.comparison(prove, name=held["name"], started=held["started"], **more)
    made.comparisons[d.SYSTEM][0] = replaced
    return made


class Lab:
    """A stand-in local server and the lab's home that points at it."""

    def __init__(self, box: Box, made: backend.World | None = None, **how: Any) -> None:
        self.box = box
        self.backend = backend.Backend(made if made is not None else world(), **how)
        self.home = box.root / "lab-home"
        self.home.mkdir(exist_ok=True)
        (self.home / "service.address").write_text(self.backend.address + "\n", encoding="utf-8")
        (self.home / "service.token").write_text(self.backend.token + "\n", encoding="utf-8")
        box.setup()

    @property
    def world(self) -> backend.World:
        return self.backend.world

    def env(self, extra: Mapping[str, str | None] | None = None) -> dict[str, str | None]:
        """The real words module, and the lab's home."""
        return {"F4_WORDS": None, "POISSON_LAB_HOME": str(self.home), **(extra or {})}

    def script(self, *lines: str, **how: Any) -> Ran:
        """Script mode, with the requests of earlier runs forgotten."""
        self.backend.requests.clear()
        how["env"] = self.env(how.get("env"))
        return self.box.script(*lines, **how)

    def terminal(self, **how: Any) -> Any:
        self.backend.requests.clear()
        how["env"] = self.env({"COLORTERM": "truecolor", **(how.get("env") or {})})
        return self.box.terminal(**how)

    def quiet(self) -> None:
        """`/learn off`, so an answer is printed without its note and progress line."""
        self.script("/learn off")

    # what the chat asked

    def asked(self, *ids: str) -> list[str]:
        """The ids of the calls the chat made that are among `ids` (all of them when none is
        given), in order."""
        return [one for one in self.backend.asked if not ids or one in ids]

    def reads(self, *ids: str) -> list[Any]:
        return self.backend.reads(*ids)

    def paths(self, *ids: str) -> list[str]:
        return [urllib.parse.unquote(seen.path) for seen in self.reads(*ids)]

    # the same documents, read by the test

    def get(self, path: str, **query: str) -> Any:
        url = self.backend.address + path + ("?" + urllib.parse.urlencode(query) if query else "")
        request = urllib.request.Request(url, headers={"Authorization": f"Bearer {self.backend.token}", "X-Poisson-Client": "chat",
                                                       "X-Poisson-Contract": "1.1"})
        with urllib.request.urlopen(request, timeout=10) as answer:
            doc = json.loads(answer.read())
        del self.backend.requests[-1]
        return doc

    def comparison(self, name: str = CHANGE_3) -> Any:
        return self.get(f"/comparisons/{name}")

    def check(self, name: str = CHANGE_3) -> Any:
        return self.get(f"/comparisons/{name}/check")

    def close(self) -> None:
        self.backend.close()


@pytest.fixture
def lab(box: Box) -> Any:
    """The worse world behind a stand-in server, in a box the chat has opened on before."""
    made = Lab(box)
    yield made
    made.close()


@pytest.fixture
def labs(box: Box) -> Any:
    """A maker of labs, for a test that needs another world or a server that answers otherwise."""
    made: list[Lab] = []

    def make(world_: backend.World | None = None, **how: Any) -> Lab:
        made.append(Lab(box, world_, **how))
        return made[-1]

    yield make
    for one in made:
        one.close()


# --- reading an answer ---------------------------------------------------------------------------------


def answer(ran: Ran) -> list[str]:
    """What a session said after the home prompt's lines."""
    assert ran.code == 0, ran.said
    return said(after_home(ran.out))


def row(lines: Sequence[str], label: str) -> str | None:
    """The value of the one row with this label (`next`, `open`, `more`, `ran`), or `None`."""
    found = [line for line in lines if re.match(rf"{re.escape(label)}\s{{2,}}\S", line)]
    assert len(found) <= 1, f"{len(found)} rows labelled {label!r}:\n" + "\n".join(lines)
    return re.sub(rf"^{re.escape(label)}\s+", "", found[0]) if found else None


def holds(text: str, lines: Sequence[str]) -> None:
    """Each line is in the text, whole, each after the one before it, whatever the wrapping."""
    whole, at = squeeze(text), 0
    for line in lines:
        found = whole.find(squeeze(line), at)
        assert found >= 0, f"{line!r} is not printed, or not after the lines before it:\n{text}"
        at = found + len(squeeze(line))


def listed_at_stage_4() -> tuple[str, ...]:
    return (*LISTED, *STAGE_4)


def one_lines() -> dict[str, str]:
    return {**ONE_LINES, **STAGE_4_LINES}
