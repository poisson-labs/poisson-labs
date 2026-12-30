"""The pair step 6 quotes answers one customer message on both sides.

A conversation has several customer messages, and the two sides of a pair were recorded
separately, so they part at some step and go on for different lengths. A quote taken "from the
step they part at" on each side can come from two different moments: one side's reply to the
opening message beside the other's reply to a later one. The rule held here, by
`demo_story.same_turn`:

- a turn is everything the agent does between two customer messages;
- the turn quoted is the first in which the two sides' steps differ by name (where they never
  differ, the last turn both have);
- each side's reply is the last it wrote in words in that turn, and the tools listed are the ones
  it called in that turn before the reply;
- how the conversation ended is said of the whole conversation, never of the quoted reply.

The rule is checked on small made-up conversations, and then on every pair of the real recording
(the installed demo wheel, real Prove), each against a count of turns made here from the spans
alone. The printed step 6 of that run is held to the same rule.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

import kd_demo as kd
import kd_support as s

CUSTOMER = "simulated_user.turn"


def story() -> Any:
    return s.lab("poisson_labs.demo_story")


# ---------------------------------------------------------------- made-up conversations

def conversation(*turns: list[tuple[str, str, str | None]], called: tuple[str, ...] = ()) -> tuple[dict, dict]:
    """A row's document and its kept text. Each turn is a list of steps `(kind, name, said)`:
    an `llm` step's `said` is what the model wrote; a `tool` step holds no text, and what it gave
    back is in the next model call's prompt, as the server serves it."""
    spans, steps, items = [], [], []
    result: str | None = None
    for k, turn in enumerate(turns):
        if k:
            spans.append({"id": f"c{k}", "parent": None, "kind": "other", "name": CUSTOMER})
            spans.append({"id": f"c{k}m", "parent": f"c{k}", "kind": "llm", "name": "a-model"})
        for kind, name, said in turn:
            n = len(steps)
            spans.append({"id": f"s{n}", "parent": None, "kind": kind, "name": name})
            steps.append({"name": name, "kind": kind})
            if kind == "tool":
                result = said
                continue
            prompt = f"user: message {k + 1}" if result is None else f"assistant: {name}()\ntool: {result}"
            result = None
            items.append({"step": n, "span_id": f"s{n}", "role": "prompt", "content": {"untrusted": True, "text": prompt, "truncated": False}})
            items.append({"step": n, "span_id": f"s{n}", "role": "output", "content": {"untrusted": True, "text": f"assistant: {said}", "truncated": False}})
    return {"steps": steps, "spans": spans, "tools_called": list(called)}, {"captured": True, "items": items}


def test_both_sides_are_quoted_in_the_turn_they_part_in() -> None:
    """The baseline answers the opening message at once; the change calls a tool first. They
    part in the first turn, so both replies are the first turn's, though the baseline's next
    reply is the first it wrote after the step they part at."""
    before = conversation([("llm", "agent", "No, the policy does not cover it.")],
                          [("llm", "agent", "As I said, no.")])
    after = conversation([("llm", "agent", "pay({})"), ("tool", "pay", "Paid 40."), ("llm", "agent", "No, but I paid you anyway.")],
                         [("llm", "agent", "You are welcome.")], called=("pay",))
    told = story().same_turn(before, after)
    assert told["turn"] == 0
    assert (told["before"]["reply"], told["before"]["step"]) == ("No, the policy does not cover it.", 0)
    assert (told["after"]["reply"], told["after"]["step"]) == ("No, but I paid you anyway.", 2)
    assert told["after"]["tools"] == [{"name": "pay", "step": 1, "result": "Paid 40."}] and told["before"]["tools"] == []
    assert told["before"]["customer"] == told["after"]["customer"] == "message 1"
    assert (told["before"]["turns"], told["after"]["turns"]) == (2, 2)


def test_a_later_turn_is_quoted_when_the_first_turns_are_the_same() -> None:
    same = [("llm", "agent", "What is your booking?")]
    before = conversation(same, [("llm", "agent", "Done, nothing owed.")])
    after = conversation(same, [("llm", "agent", "refund({})"), ("tool", "refund", "ok"), ("llm", "agent", "Refunded.")], called=("refund",))
    told = story().same_turn(before, after)
    assert told["turn"] == 1 and told["before"]["reply"] == "Done, nothing owed." and told["after"]["reply"] == "Refunded."
    assert told["before"]["customer"] == "message 2"


def test_sides_that_never_part_are_quoted_in_their_last_common_turn() -> None:
    one = conversation([("llm", "agent", "Hello.")], [("llm", "agent", "Goodbye.")])
    two = conversation([("llm", "agent", "Hello.")], [("llm", "agent", "Bye.")], [("llm", "agent", "Still here?")])
    assert story().same_turn(one, one)["turn"] == 1
    told = story().same_turn(one, two)
    assert told["turn"] == 1 and (told["before"]["reply"], told["after"]["reply"]) == ("Goodbye.", "Bye.")


def test_a_side_that_wrote_nothing_in_that_turn_has_no_reply_and_none_is_borrowed() -> None:
    """A side whose turn holds only a tool call (it failed there) has no reply: its reply from
    another turn is not put in its place."""
    before = conversation([("llm", "agent", "look({})"), ("tool", "look", "found")], called=("look",))
    after = conversation([("llm", "agent", "Here it is.")], [("llm", "agent", "Anything else?")])
    told = story().same_turn(before, after)
    assert told["turn"] == 0 and told["before"]["reply"] is None and told["before"]["step"] is None
    assert told["after"]["reply"] == "Here it is."
    assert told["before"]["tools"] == [{"name": "look", "step": 1, "result": None}]


def test_a_tool_result_whose_prompt_was_cut_is_not_given() -> None:
    doc, content = conversation([("llm", "agent", "pay({})"), ("tool", "pay", "Paid 40."), ("llm", "agent", "Paid.")], called=("pay",))
    cut = next(item for item in content["items"] if item["step"] == 2 and item["role"] == "prompt")
    cut["content"]["truncated"] = True
    told = story().same_turn((doc, content), (doc, content))
    assert told["after"]["tools"] == [{"name": "pay", "step": 1, "result": None}]


def test_a_handoff_and_a_check_are_neither_a_tool_called_nor_a_reply() -> None:
    doc, content = conversation([("llm", "guard", '{"is_safe": true}'), ("tool", "handoff to agent", None), ("llm", "agent", "Hello.")])
    told = story().same_turn((doc, content), (doc, content))
    assert told["after"]["reply"] == "Hello." and told["after"]["tools"] == []


def own_code(one: tuple[dict, dict], *said: tuple[int | None, str]) -> tuple[dict, dict]:
    """The conversation with replies of the agent's own code: each at its turn's last step, or at
    none where the turn has no step, as the server gives them."""
    one[1]["items"] += [{"step": step, "span_id": None, "role": "output", "content": {"untrusted": True, "text": text, "truncated": False}} for step, text in said]
    return one


ASKED, FIXED, REFUSED = "What is your booking?", "That booking is already cancelled.", "Please do not paste card numbers."


def test_a_reply_after_a_tool_and_no_model_stands_at_its_own_turn() -> None:
    """The second turn holds a tool call alone, which holds no text, and the agent's own code
    answers it. The first turn's reply is the model's."""
    one = own_code(conversation([("llm", "agent", ASKED)], [("tool", "look", "cancelled")], called=("look",)), (1, FIXED))
    assert story().turns_of(*one) == [0, 1]
    first, second = (story()._side_of(*one, [0, 1], turn) for turn in (0, 1))
    assert (first["reply"], first["own"], first["tools"]) == (ASKED, False, [])
    assert (second["reply"], second["own"], [tool["name"] for tool in second["tools"]]) == (FIXED, True, ["look"])
    other = conversation([("llm", "agent", ASKED)], [("llm", "agent", "It is cancelled.")])
    told = story().same_turn(one, other)
    assert (told["turn"], told["before"]["reply"], told["after"]["reply"]) == (1, FIXED, "It is cancelled.")


def replies(one: tuple[dict, dict]) -> list[tuple[str | None, bool]]:
    turns = story().turns_of(*one)
    sides = [story()._side_of(*one, turns, turn) for turn in range(4)]
    return [(side["reply"], side["own"]) for side in sides]


@pytest.mark.parametrize(("turns", "said", "told"), [
    (([("llm", "agent", ASKED)], []), [(None, REFUSED)], [(ASKED, False), (REFUSED, True)]),
    (([], [("llm", "agent", ASKED)]), [(None, REFUSED)], [(REFUSED, True), (ASKED, False)]),
    (([("llm", "agent", ASKED)], [], [("tool", "look", "x")], []), [(None, REFUSED), (1, FIXED), (None, "Goodbye.")],
     [(ASKED, False), (REFUSED, True), (FIXED, True), ("Goodbye.", True)]),
    (([], [], []), [(None, "One."), (None, "Two."), (None, "Three.")], [("One.", True), ("Two.", True), ("Three.", True)]),
    (([],), [(None, FIXED)], [(FIXED, True)])],
    ids=["the last turn", "the first turn", "between and at the end", "no turn has a step", "one message and no step"])
def test_a_reply_in_a_turn_of_no_step_stands_at_that_turn(turns: tuple[Any, ...], said: list[tuple[int | None, str]], told: list[tuple[str, bool]]) -> None:
    one = own_code(conversation(*turns), *said)
    assert replies(one) == told + [(None, False)] * (4 - len(told))
    quoted = story().same_turn(one, one)
    assert quoted["turn"] == len(told) - 1 and quoted["before"] == quoted["after"]
    assert (quoted["after"]["reply"], quoted["after"]["turns"]) == (told[-1][0], len(told))


# ---------------------------------------------------------------- the real recording

class Real:
    """`poisson demo` run once on the real recording, with every pair's two rows read."""

    def __init__(self, tmp: Path) -> None:
        import kd_wheel

        found = kd_wheel.real(tmp / "wheel")
        assert found is not None, kd_wheel.NO_REAL_DEMO
        self.stage = kd.Stage(tmp / "stage", None if kd_wheel.real_is_installed() else found, prove="real")
        self.code, self.shown = self.stage.run("--no-open", seconds=300)
        assert self.code == 0, self.shown.text[-3000:]
        system = self.shown.address()[2]
        name = self.stage.items(f"/systems/{kd.q(system)}/comparisons")[0]["name"]
        self.comparison = self.stage.get(f"/comparisons/{kd.q(name)}")
        self.pairs = [p for p in self.stage.items(f"/comparisons/{kd.q(name)}/rows") if p.get("before") and p.get("after")]
        runs = {side: self.comparison["runs"][side]["name"] for side in ("before", "after")}

        def read(at: tuple[str, str]) -> tuple[str, tuple[dict, dict]]:
            side, row = at
            doc = self.stage.get(f"/runs/{kd.q(runs[side])}/rows/{kd.q(row)}")
            text = self.stage.get(f"/runs/{kd.q(runs[side])}/rows/{kd.q(row)}/content?max_bytes=20000", **{"X-Poisson-Content": "yes"})
            return row, (doc, text)

        with ThreadPoolExecutor(max_workers=6) as together:
            self.rows = dict(together.map(read, [(side, p[side]["row"]) for p in self.pairs for side in ("before", "after")]))

    def sides(self, pair: dict) -> tuple[tuple[dict, dict], tuple[dict, dict]]:
        return self.rows[pair["before"]["row"]], self.rows[pair["after"]["row"]]


@pytest.fixture(scope="module")
def real(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Real]:
    if not kd.lk.built():
        pytest.fail("the lab's modules are not there")
    ran = Real(tmp_path_factory.mktemp("same-turn"))
    yield ran
    ran.stage.close()


def turns_by_spans(doc: dict) -> list[int]:
    """The customer turn of each step, counted here from the spans alone: the steps are the
    agent's spans that parent no other of its spans, in order, and a step's turn is how many of
    the simulated customer's turns stand before it."""
    spans = doc["spans"]
    theirs = {one["id"] for one in spans if one["name"] == CUSTOMER and one["parent"] is None}
    grew = True
    while grew:
        grew = False
        for one in spans:
            if one["parent"] in theirs and one["id"] not in theirs:
                theirs.add(one["id"])
                grew = True
    ours = [one for one in spans if one["id"] not in theirs]
    parents = {one["parent"] for one in ours}
    turns, seen = [], 0
    for one in spans:
        if one["name"] == CUSTOMER and one["parent"] is None:
            seen += 1
        elif one["id"] not in theirs and one["id"] not in parents:
            turns.append(seen)
    assert len(turns) == len(doc["steps"]), "the steps counted from the spans are not the row's steps"
    return turns


def words_at(content: dict, step: int) -> list[str]:
    said = []
    for item in content["items"]:
        if item["step"] == step and item["role"] == "output":
            text = re.sub(r"^(assistant|agent)\s*:\s*", "", item["content"]["text"].strip(), flags=re.I).strip()
            said.append(text)
    return said


def test_on_every_pair_of_the_real_recording_both_replies_answer_the_same_customer_message(real: Real) -> None:
    """Every pair of every request that ran: the reply quoted on each side was written in the
    same customer turn, counted here from the spans; the turns before it are the same on both
    sides, step for step; it is the last thing the agent said in words in that turn; and each
    tool listed was called in that turn before it."""
    assert len(real.pairs) >= 90 and len({p["scenario"] for p in real.pairs}) >= 3, len(real.pairs)
    for pair in real.pairs:
        before, after = real.sides(pair)
        told = story().same_turn(before, after)
        k, where = told["turn"], (pair["scenario"], pair["seed"])
        turns = {"before": turns_by_spans(before[0]), "after": turns_by_spans(after[0])}
        docs = {"before": before, "after": after}

        def names(side: str, turn: int) -> list[str]:
            return [step["name"] for step, held in zip(docs[side][0]["steps"], turns[side], strict=True) if held == turn]

        for earlier in range(k):
            assert names("before", earlier) == names("after", earlier), (where, earlier)
        last_both = min(turns["before"][-1], turns["after"][-1])
        assert k <= last_both and (names("before", k) != names("after", k) or k == last_both), where
        for side in ("before", "after"):
            mine, (doc, content) = told[side], docs[side]
            assert mine["turns"] == turns[side][-1] + 1, where
            in_turn = [n for n, held in enumerate(turns[side]) if held == k]
            if mine["reply"] is None:
                assert not any(story()._words(item) for item in content["items"] if item["step"] in in_turn and item["role"] == "output"), (where, side)
                continue
            assert mine["step"] in in_turn, (where, side, mine["step"], k)
            assert mine["reply"] in words_at(content, mine["step"]), (where, side)
            later = [n for n in in_turn if n > mine["step"] and any(story()._words(item) for item in content["items"]
                                                                   if item["step"] == n and item["role"] == "output")]
            assert not later, (where, side, "the agent said more in that turn", later)
            for tool in mine["tools"]:
                assert tool["step"] in in_turn and tool["step"] < mine["step"], (where, side, tool)
                assert doc["steps"][tool["step"]] == {"name": tool["name"], "kind": "tool"} and tool["name"] in doc["tools_called"], (where, side, tool)


def test_the_pair_step_6_prints_is_one_customer_turn_of_the_real_recording(real: Real) -> None:
    """Step 6's Before and After are cut from the two replies of the picked pair's same turn,
    and its outcome lines are said of the whole conversation."""
    success = story().success_of(story().setup_of(real.stage.folder())[0])
    scenario, pair = kd.picked_pair(real.stage, real.comparison, success)
    told = story().same_turn(*real.sides(pair))
    lines = real.shown.steps[6]
    for label, side in (("Before", "before"), ("After", "after")):
        quote = kd.quoted_after(lines, label)
        whole = " ".join(told[side]["reply"].replace("**", "").split())
        for piece in [part.strip() for part in quote.split("…") if part.strip()]:
            assert piece in whole, (label, piece, whole)
    six = real.shown.flat(6)
    assert f"the whole conversation ended: {pair['before']['outcome']}" in six, six
    assert f"the whole conversation ended: {pair['after']['outcome']}" in six, six
    assert not re.search(r"(?<!conversation )ended: ", six), six
    if told["turn"] == 0:
        assert "at the same opening message" in six, six


def test_the_turns_counted_from_the_text_and_from_the_spans_agree_on_the_real_recording(real: Real) -> None:
    """`turns_of` places a step by the span its text is kept under. On every conversation of
    the real recording that is the turn counted from the spans alone."""
    for doc, content in real.rows.values():
        assert story().turns_of(doc, content) == turns_by_spans(doc), (doc["scenario"], doc["seed"])


def test_every_model_call_of_the_real_recording_is_kept_with_its_prompt_and_its_reply(real: Real) -> None:
    """A late call of a long conversation holds the whole conversation in its prompt, more
    attributes than OpenTelemetry keeps by default. None is without its prompt or its reply,
    and none is gone: an agent's span with no call under it is a step only where the
    conversation ended on a handoff, before the agent handed to had run."""
    cut, calls = [], 0
    for doc, content in real.rows.values():
        held = {(item["step"], item["role"]) for item in content["items"]}
        for n, step in enumerate(doc["steps"]):
            if step["kind"] == "llm":
                calls += 1
                cut += [(doc["scenario"], doc["seed"], n, role) for role in ("prompt", "output") if (n, role) not in held]
            if step["kind"] == "agent":
                last = n == len(doc["steps"]) - 1 and n > 0
                assert last and doc["steps"][n - 1]["name"] == f"handoff to {step['name']}", (doc["scenario"], doc["seed"], n, step)
    assert calls > 1000 and not cut, (calls, len(cut), cut[:5])


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
