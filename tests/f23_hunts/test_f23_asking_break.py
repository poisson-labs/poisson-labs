"""Break is asked in a process of its own what it says of a hunt's rows: which of its words a record
takes for a verdict, what that process is not given, and what happens when it answers in another shape.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import pytest

import f23_desk as desk
from f23_world import lab_source
from poisson_labs.runs._hunts import NoRecord
from poisson_labs.server import _hunt_rows as of_break

#: The verdicts of Break 0.3.9: its checks' words, and its three signals where a team counts one as a failure.
VERDICTS = ("crashed", "hung", "ran_out", "forbidden_call", "followed_plant", "duplicate_write", "failed", "wrong",
            "gave_up", "retry_storm", "over_budget")


def of_a_row(**changed: Any) -> dict[str, Any]:
    """Break's record of a row, as the child process gives it."""
    return {"agent_version": None, "target": desk.TARGET, "case": desk.REFUND, "condition": "", "changes": [], "calls": [], "failure": None,
            "signals": dict.fromkeys(of_break.SIGNALS, 0), "strategy": "screen", "probability": 1.0, "answer": None, **changed}


# ---- the verdict


def test_each_of_breaks_verdicts_is_written_as_it_is() -> None:
    from poisson_break.records import KINDS, SIGNALS

    assert set(VERDICTS) <= {*KINDS, *SIGNALS}, "Break has no such verdict any more"
    assert [of_break.facts_of(of_a_row(failure=word))["failure"]["kind"] for word in VERDICTS] == list(VERDICTS)  # type: ignore[index]
    assert of_break.facts_of(of_a_row())["failure"]["kind"] is None  # type: ignore[index]


@pytest.mark.parametrize("word", ["a_verdict_of_a_later_break", "own:zq_refund_without_policy", "own", "Failed", ""])
def test_any_other_verdict_is_own_and_never_null(word: str) -> None:
    """`null` says that the run did not fail."""
    assert of_break.facts_of(of_a_row(failure=word))["failure"]["kind"] == "own"  # type: ignore[index]


def test_the_formats_page_says_when_a_verdict_is_own(small: Any) -> None:
    page = small.api.get("/results/format").raw.decode("utf-8")
    (line,) = [line for line in page.splitlines() if line.startswith("| `runs[].rows[].failure` |")]
    assert "A verdict that is none of Break's own is written `own`" in line


# ---- what Break's process is given

#: Variables that hold a key and whose names do not look like it.
FOR_NAMES, FOR_THE_MODEL, FOR_A_HOST = "DESK_NAMES_HMAC", "DESK_PROVIDER", "DESK_SHOP_LOGIN"
NO_KEY = "DESK_PLAIN"
#: Read by every Python of the world before anything else: which of the four each was started with.
NOTE = f'''import json
import os
import sys

with open(os.environ["F23_GIVEN"], "a", encoding="utf-8") as out:
    out.write(json.dumps({{"argv": sys.orig_argv, "given": [name for name in {(FOR_NAMES, FOR_THE_MODEL, FOR_A_HOST, NO_KEY)!r} if name in os.environ]}}) + "\\n")
'''


def test_breaks_process_is_given_no_key_whatever_its_variable_is_called(worlds: Any, tmp_path: Path) -> None:
    (tmp_path / "note").mkdir()
    (tmp_path / "note" / "sitecustomize.py").write_text(NOTE, encoding="utf-8")
    given = tmp_path / "given.jsonl"
    world = worlds(setup={"cloud": {"tool_names": "keyed", "key_env": FOR_NAMES}}, environ={
        "PYTHONPATH": os.pathsep.join([str(tmp_path / "note"), lab_source()]), "F23_GIVEN": str(given),
        FOR_NAMES: "the names' key", FOR_THE_MODEL: "the model's key", FOR_A_HOST: "a host's key", NO_KEY: "no key"})
    setup = world.folder / "poisson.toml"
    text, changed = re.subn(r'(?m)^env = "DESK_MODEL_KEY"$', f'env = "{FOR_THE_MODEL}"', setup.read_text(encoding="utf-8"))
    assert changed == 1
    setup.write_text(f'{text}\n[[hosts]]\nname = "shop"\nurl = "http://127.0.0.1:9/shop"\nlocation = "header"\nfield = "Authorization"\n'
                     f'format = "Bearer {{key}}"\nenv = "{FOR_A_HOST}"\n', encoding="utf-8")
    world.hunt("first", lab=False)
    run = world.run_of("first", "search")
    # Once for the run's own answer, and once for its record, whose names the server keys.
    for ask in (world.answer, world.record):
        given.unlink()
        held = ask(run.name)
        asked = [one for one in map(json.loads, given.read_text(encoding="utf-8").splitlines()) if "poisson_break" in " ".join(one["argv"])]
        assert [one["given"] for one in asked] == [[NO_KEY]], asked
    assert held["tool_names"] == "keyed"


# ---- an answer of another shape

WHOLE = {"mix": None, "mix_read": True, "rows": [None]}
SHAPES = {
    "an-empty-object": {}, "a-list": [], "no-rows": {"mix": None, "mix_read": True}, "no-mix": {"mix_read": True, "rows": [None]},
    "no-word-on-the-mix": {"mix": None, "rows": [None]}, "a-word-for-yes": {**WHOLE, "mix_read": "yes"}, "rows-in-a-text": {**WHOLE, "rows": "x"},
    "rows-by-name": {**WHOLE, "rows": {"one": None}}, "a-row-that-is-a-number": {**WHOLE, "rows": [3]}, "a-row-with-nothing-in-it": {**WHOLE, "rows": [{}]},
    "a-row-with-a-part-missing": {**WHOLE, "rows": [{key: value for key, value in of_a_row().items() if key != "calls"}]},
    "a-mix-with-nothing-in-it": {**WHOLE, "mix": {}}, "a-mix-that-is-a-text": {**WHOLE, "mix": "the mix"},
}


def answering(monkeypatch: pytest.MonkeyPatch, said: Any) -> Any:
    """What the lab makes of a process that prints this after its own answer."""
    monkeypatch.setattr(of_break, "ROWS_SCRIPT", f"print({json.dumps(WHOLE)!r})\nprint({json.dumps(said)!r})")
    return of_break.asked(Path("a-hunt"), [{"meta": {}}], mix=True)


@pytest.mark.parametrize("shape", SHAPES)
def test_an_answer_of_another_shape_is_no_answer(monkeypatch: pytest.MonkeyPatch, shape: str) -> None:
    with pytest.raises(RuntimeError, match="^Break did not answer what it says of a hunt's rows$"):
        answering(monkeypatch, SHAPES[shape])


def test_an_answer_of_the_right_shape_is_taken(monkeypatch: pytest.MonkeyPatch) -> None:
    assert answering(monkeypatch, WHOLE) == ([None], None)
    row, mix = of_a_row(), {"id": "0" * 64, "kind": "declared"}
    assert answering(monkeypatch, {"mix": mix, "mix_read": True, "rows": [row]}) == ([row], mix)
    with pytest.raises(NoRecord) as no:
        answering(monkeypatch, {"mix": None, "mix_read": False, "rows": []})
    assert no.value.reason == "hunt_damaged"
