"""F6.16 to F6.20: the answer sized for a context window.

The documents are DWN1's own, made by poisson-graph from declarations of growing size. The
exact boundary is found by lengthening the downstream layer's `ran` line, which the server passes
on unchanged, one byte at a time.

The size is the larger of the text block's bytes
and the structured content's bytes as the server sent it, and both are trimmed alike. DWN1's own
documents are larger as text, so the tests marked "when the structured content is the larger"
hand over a DWN1 text with numbers that take more bytes when written again.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from f6_support import (
    KEPT,
    LIMIT,
    LISTS,
    NODE,
    RAN,
    TRIMMED_KEYS,
    Box,
    Call,
    answered,
    declaration,
    members,
    text_id,
)

WHOLE = {**NODE, "brief": False}
BRIEF = {**NODE, "brief": True}
#: A name that is two bytes longer than it is characters, so a size counted in characters, or
#: on a document written again, is not the size of the text block.
ODD_LISTS = json.loads(json.dumps(LISTS))
ODD_LISTS["reaches"]["items"] = [{"node": "café-☕-tool", "kind": "tool"}]


def _form(made: Call) -> str:
    trimmed = made.doc["trimmed"]
    return "whole" if trimmed is None else trimmed["form"]


def _three(box: Box, services: int, *, agent_tools: int = 1, node: str = "service-1",
           pad: int = 0) -> dict[str, Call]:
    """The same answer asked three ways: `brief` left out, true and false."""
    box.setup()
    envelope_file = box.envelope(declaration(services=services, agent_tools=agent_tools), node=node)
    box.script(answered(envelope_file, lists=ODD_LISTS, ran=RAN + " " + "x" * pad))
    left_out, brief, whole = box.ask_sent(NODE, BRIEF, WHOLE)
    return {"left_out": left_out, "brief": brief, "whole": whole}


def _padded(box: Box, envelope_file: Any, pad: int) -> dict[str, Call]:
    box.script(answered(envelope_file, lists=ODD_LISTS, ran=RAN + " " + "x" * pad))
    left_out, whole = box.ask_sent(NODE, WHOLE)
    return {"left_out": left_out, "whole": whole}


def _wide(box: Box, services: int, numbers: int) -> Path:
    """A DWN1 text whose structured content is the larger of the two. `asked`, which no form
    loses, gains numbers written as `1e15`: four bytes in DWN1's text, which the text block
    carries as it is, and eighteen as a value written again in the structured content."""
    real = box.envelope(declaration(services=services)).read_text(encoding="utf-8")
    wide = real.replace('"min_runs": 30', '"min_runs": 30, "f6_wide": [' + ", ".join(["1e15"] * numbers) + "]", 1)
    assert wide != real and json.loads(wide)["asked"]["f6_wide"] == [1e15] * numbers
    wide_file = box.harness / "wide.json"
    wide_file.write_text(wide, encoding="utf-8")
    return wide_file


# --- F6.16 ----------------------------------------------------------------------------------------


def test_f6_16_on_declarations_of_growing_size_each_form_is_reached(box: Box) -> None:
    reached = {}
    # (services, tools in the agent's own process, the part asked about)
    for services, agent_tools, node in ((2, 1, "service-1"), (20, 1, "service-1"), (20, 400, "gpt-4.1-mini")):
        made = _three(box, services, agent_tools=agent_tools, node=node)
        whole_bytes = made["whole"].measured
        form = _form(made["left_out"])
        reached[form] = whole_bytes
        if whole_bytes <= LIMIT:
            assert form == "whole"
            assert made["left_out"].text == made["whole"].text
            assert made["left_out"].sent == made["whole"].sent
        else:
            assert form in ("no_map", "brief")
            if form == "no_map":
                assert made["left_out"].measured <= LIMIT
            else:
                assert made["left_out"].text == made["brief"].text
                assert made["left_out"].sent == made["brief"].sent
    assert set(reached) == {"whole", "no_map", "brief"}
    assert reached["whole"] <= LIMIT < reached["no_map"] < reached["brief"]


def test_f6_16_the_whole_form_at_exactly_the_limit_and_the_no_map_form_one_byte_over(box: Box) -> None:
    box.setup()
    envelope_file = box.envelope(declaration(services=10))
    first = _padded(box, envelope_file, 0)["whole"]
    start = first.size
    assert first.structured_size < start, "DWN1's own document is no longer the larger as text"
    assert start < LIMIT, "the 10-service document is already over the limit"
    pad = LIMIT - start

    at = _padded(box, envelope_file, pad)
    assert at["whole"].size == at["whole"].measured == LIMIT
    assert _form(at["left_out"]) == "whole"
    assert at["left_out"].text == at["whole"].text

    over = _padded(box, envelope_file, pad + 1)
    assert over["whole"].size == over["whole"].measured == LIMIT + 1
    assert _form(over["left_out"]) == "no_map"
    assert over["left_out"].measured <= LIMIT


def test_f6_16_the_no_map_form_at_exactly_the_limit_and_the_brief_form_one_byte_over(box: Box) -> None:
    box.setup()
    envelope_file = box.envelope(declaration(services=20))
    first = _padded(box, envelope_file, 0)
    assert _form(first["left_out"]) == "no_map", "the 20-service document is not trimmed to no_map"
    assert first["left_out"].structured_size < first["left_out"].size
    pad = LIMIT - first["left_out"].size
    assert pad > 0 and len(str(first["whole"].size)) == len(str(first["whole"].size + pad + 1))

    at = _padded(box, envelope_file, pad)
    assert _form(at["left_out"]) == "no_map"
    assert at["left_out"].size == at["left_out"].measured == LIMIT

    over = _padded(box, envelope_file, pad + 1)
    assert _form(over["left_out"]) == "brief"
    assert over["left_out"].doc["trimmed"]["whole_bytes"] == over["whole"].measured == over["whole"].size


def test_f6_16_when_the_structured_content_is_the_larger_the_whole_form_ends_at_its_size(box: Box) -> None:
    """Sizing by the text block alone would keep the whole form here: the text block is within
    the limit and the structured content is one byte over."""
    box.setup()
    wide_file = _wide(box, 10, 300)
    first = _padded(box, wide_file, 0)["whole"]
    assert first.size < first.structured_size < LIMIT, "the wide document is not larger as sent"
    pad = LIMIT - first.structured_size

    at = _padded(box, wide_file, pad)
    assert at["whole"].structured_size == at["whole"].measured == LIMIT
    assert _form(at["left_out"]) == "whole"
    assert at["left_out"].text == at["whole"].text and at["left_out"].sent == at["whole"].sent

    over = _padded(box, wide_file, pad + 1)
    assert over["whole"].structured_size == LIMIT + 1
    assert over["whole"].size <= LIMIT
    assert _form(over["left_out"]) == "no_map"
    assert over["left_out"].measured <= LIMIT
    assert over["left_out"].doc["trimmed"]["whole_bytes"] == LIMIT + 1
    for held in (over["left_out"].doc["downstream"], over["left_out"].structured["downstream"]):
        assert "map" not in held and "walk" in held


def test_f6_16_when_the_structured_content_is_the_larger_the_no_map_form_ends_at_its_size(box: Box) -> None:
    box.setup()
    wide_file = _wide(box, 20, 600)
    first = _padded(box, wide_file, 0)
    assert _form(first["left_out"]) == "no_map", "the wide 20-service document is not trimmed to no_map"
    assert first["left_out"].size < first["left_out"].structured_size
    pad = LIMIT - first["left_out"].structured_size
    assert pad > 0 and len(str(first["whole"].measured)) == len(str(first["whole"].measured + pad + 1))

    at = _padded(box, wide_file, pad)
    assert _form(at["left_out"]) == "no_map"
    assert at["left_out"].structured_size == at["left_out"].measured == LIMIT

    over = _padded(box, wide_file, pad + 1)
    assert at["left_out"].size + 1 <= LIMIT, "the no-map text block is over the limit too"
    assert _form(over["left_out"]) == "brief"
    assert over["left_out"].doc["trimmed"]["whole_bytes"] == over["whole"].structured_size
    for held in (over["left_out"].doc["downstream"], over["left_out"].structured["downstream"]):
        assert "map" not in held and "walk" not in held


def test_f6_16_the_brief_form_is_given_even_when_it_is_over_the_limit_itself(box: Box) -> None:
    box.setup()
    envelope_file = box.envelope(declaration(services=20))
    made = _padded(box, envelope_file, 2 * LIMIT)
    assert _form(made["left_out"]) == "brief"
    assert made["left_out"].size > LIMIT
    assert made["left_out"].doc["ran"].endswith("x" * (2 * LIMIT))


# --- F6.17 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("services", [2, 20, 60])
def test_f6_17_brief_true_is_the_brief_form_whatever_the_size(box: Box, services: int) -> None:
    made = _three(box, services)
    assert _form(made["brief"]) == "brief"
    assert set(made["brief"].doc["downstream"]) == set(KEPT)


@pytest.mark.parametrize("services", [2, 20, 60])
def test_f6_17_brief_false_is_the_whole_document_whatever_the_size(box: Box, services: int) -> None:
    made = _three(box, services)
    assert made["whole"].doc["trimmed"] is None
    assert tuple(made["whole"].doc["downstream"]) == (*KEPT, "walk", "map")
    if services == 60:
        assert made["whole"].size > 2 * LIMIT


# --- F6.18 ----------------------------------------------------------------------------------------


def test_f6_18_every_form_keeps_dwn1s_seven_members_with_dwn1s_bytes(box: Box) -> None:
    import poisson_graph.map as system_map
    import poisson_graph.downstream as upstream

    made = _three(box, 20)
    envelope = (box.harness / "envelope.json").read_text(encoding="utf-8")
    original = members(envelope)
    read_back = upstream.from_json(envelope)
    assert {_form(m) for m in made.values()} == {"whole", "no_map", "brief"}
    for name, result in made.items():
        held_text = members(result.text)["downstream"].text(result.text)
        held = members(held_text)
        assert tuple(held)[: len(KEPT)] == KEPT, name
        for key in KEPT:
            assert held[key].text(held_text) == original[key].text(envelope), (name, key)
        # A trimmed document keeps the whole document's id.
        assert json.loads(held["id"].text(held_text)) == text_id(envelope), name
        # The receipt is poisson-graph's own for this walk and map, and its id is its text's.
        receipt = held["receipt"].text(held_text)
        assert receipt == read_back.receipt, name
        assert receipt == system_map.receipt(read_back.walk, m=read_back.map), name
        assert json.loads(receipt)["id"] == text_id(receipt), name


def test_f6_18_asked_and_counts_are_never_trimmed(box: Box) -> None:
    made = _three(box, 60)
    whole = made["whole"].doc["downstream"]
    for name in ("left_out", "brief"):
        held = made[name].doc["downstream"]
        assert "map" not in held, name
        for key in KEPT:
            assert held[key] == whole[key], (name, key)


@pytest.mark.parametrize("wide", [False, True], ids=["larger_as_text", "larger_as_sent"])
def test_f6_18_the_structured_content_keeps_asked_counts_and_the_receipt_in_every_form(
    box: Box, wide: bool
) -> None:
    """What the text block keeps, the structured content keeps: the model may be shown only one
    of the two."""
    import poisson_graph.downstream as upstream

    box.setup()
    envelope_file = _wide(box, 20, 600) if wide else box.envelope(declaration(services=20))
    envelope = envelope_file.read_text(encoding="utf-8")
    box.script(answered(envelope_file, lists=ODD_LISTS))
    left_out, brief, whole = box.ask_sent(NODE, BRIEF, WHOLE)
    made = {"whole": whole, "left_out": left_out, "brief": brief}
    assert [_form(made[name]) for name in made] == ["whole", "no_map", "brief"]
    original = json.loads(envelope)
    # The receipt poisson-graph reads back from DWN1's own document, before it was widened.
    plain = box.envelope(declaration(services=20), name="plain.json").read_text(encoding="utf-8")
    receipt_text = upstream.from_json(plain).receipt
    receipt = json.loads(receipt_text)
    for name, result in made.items():
        held = result.structured["downstream"]
        assert tuple(held)[: len(KEPT)] == KEPT, name
        for key in KEPT:
            assert held[key] == original[key], (name, key)
        assert held["receipt"] == receipt and held["receipt"]["id"] == text_id(receipt_text), name
        # As the server sent it, not only as a client parsed it.
        sent = members(members(result.sent)["downstream"].text(result.sent))
        assert tuple(sent)[: len(KEPT)] == KEPT, name
        assert tuple(sent)[len(KEPT) :] == {"whole": ("walk", "map"), "left_out": ("walk",), "brief": ()}[name]
        assert tuple(held) == tuple(result.doc["downstream"]) == tuple(sent), name


# --- F6.19 ----------------------------------------------------------------------------------------


def test_f6_19_trimmed_is_null_for_the_whole_form(box: Box) -> None:
    made = _three(box, 2)
    assert made["left_out"].doc["trimmed"] is None
    assert made["whole"].doc["trimmed"] is None


@pytest.mark.parametrize(
    ("services", "agent_tools", "node", "asked", "form", "left_out"),
    [
        (20, 1, "service-1", "left_out", "no_map", ["map"]),
        (20, 400, "gpt-4.1-mini", "left_out", "brief", ["map", "walk"]),
        (2, 1, "service-1", "brief", "brief", ["map", "walk"]),
        (60, 1, "service-1", "brief", "brief", ["map", "walk"]),
    ],
)
def test_f6_19_trimmed_says_what_was_left_out_and_how_big_the_whole_is(
    box: Box, services: int, agent_tools: int, node: str, asked: str, form: str, left_out: list[str]
) -> None:
    made = _three(box, services, agent_tools=agent_tools, node=node)
    trimmed = made[asked].doc["trimmed"]
    assert tuple(trimmed) == TRIMMED_KEYS
    assert trimmed == {
        "form": form,
        "left_out": left_out,
        "whole_bytes": made["whole"].measured,
        "ask_again": {"brief": False},
    }
    assert made[asked].structured["trimmed"] == trimmed
    assert tuple(members(members(made[asked].sent)["trimmed"].text(made[asked].sent))) == TRIMMED_KEYS
    for held in (made[asked].doc["downstream"], made[asked].structured["downstream"]):
        assert all(key not in held for key in left_out)
        assert ("walk" in held) == (form == "no_map")


@pytest.mark.parametrize(("asked", "form"), [("left_out", "no_map"), ("brief", "brief")])
def test_f6_19_whole_bytes_is_the_larger_of_the_whole_forms_two_sizes(box: Box, asked: str, form: str) -> None:
    """With the structured content the larger, `whole_bytes` is its size and not the text
    block's."""
    box.setup()
    box.script(answered(_wide(box, 20, 600), lists=ODD_LISTS))
    left_out, brief, whole = box.ask_sent(NODE, BRIEF, WHOLE)
    made = {"left_out": left_out, "brief": brief}[asked]
    assert whole.size < whole.structured_size
    for trimmed in (made.doc["trimmed"], made.structured["trimmed"]):
        assert trimmed["form"] == form
        assert trimmed["whole_bytes"] == whole.structured_size == whole.measured


# --- F6.20 ----------------------------------------------------------------------------------------


def test_f6_20_lists_answer_and_ran_are_the_same_in_all_three_forms(box: Box) -> None:
    made = _three(box, 20)
    assert [_form(made[name]) for name in ("whole", "left_out", "brief")] == ["whole", "no_map", "brief"]
    text = {name: members(result.text) for name, result in made.items()}
    for key in ("lists", "answer", "ran", "untrusted", "worded_by", "result", "refusal"):
        written = {text[name][key].text(made[name].text) for name in made}
        assert len(written) == 1, key
    assert made["whole"].doc["lists"] == ODD_LISTS


def test_f6_20_a_list_keeps_its_left_out_count_in_the_brief_form(box: Box) -> None:
    made = _three(box, 20)
    assert made["brief"].doc["lists"]["reaches"]["left_out"] == 7

