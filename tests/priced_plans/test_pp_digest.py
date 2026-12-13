"""PP.6: the scenario digest a line carries, and what moves it.

A line measures a scenario only while the scenario is still the one it ran: its own table, how
the customer is driven (`[conversation]`) and the bytes of the files it declares. The rest of
the setup, and code outside a scenario's files, do not move it.
"""

from __future__ import annotations

from typing import Any

import pytest

import f11_system as system
import pp_support as pp

WITH_FILES = [{"id": pp.A, "input": system.INPUTS[pp.A], "files": ["policies/*.md"]}, {"id": pp.B, "input": system.INPUTS[pp.B]}]
SHOPPERS = [{"id": pp.A, "input": "Hello", "persona": "A shopper.", "goal": "Help."},
            {"id": pp.C, "input": "Hi there", "persona": "A shopper.", "goal": "Help."}]


def digests(world: Any, job: str) -> dict[str, str]:
    return {line["scenario"]: line["scenario_sha256"] for line in pp.lines(world, job)}


def measured_then(world: Any, ids: tuple[str, ...]) -> dict[str, str]:
    job = pp.smoke(world, *ids)
    assert world.planned(kind="baseline")["ready"] is True
    return digests(world, job["name"])


def test_pp_6_a_change_to_a_scenarios_table_moves_its_digest_only(pair: Any) -> None:
    """PP.6: with one scenario's table changed, that scenario's digest changes and its earlier
    line measures nothing; the other scenario's digest and measure stand."""
    first = measured_then(pair, (pp.A, pp.B))
    pair.relay(scenarios=[{"id": pp.A, "input": system.INPUTS[pp.A] + "; ask And then?"}, *pp.scenarios(pp.B)])
    pp.is_not_measured(pair.planned(kind="baseline"), [pp.A])
    second = digests(pair, pp.smoke(pair, pp.A, pp.B)["name"])
    assert second[pp.A] != first[pp.A] and second[pp.B] == first[pp.B]
    assert pair.planned(kind="baseline")["ready"] is True


def test_pp_6_a_change_to_the_conversation_table_moves_every_digest(worlds: Any) -> None:
    """PP.6: the `[conversation]` table is part of every scenario's digest."""
    world = worlds(system_options={**pp.CONVERSATION, "scenarios": SHOPPERS})
    first = measured_then(world, (pp.A, pp.C))
    world.relay(conversation={**pp.CONVERSATION["conversation"], "customer_version": 2})
    pp.is_not_measured(world.planned(kind="baseline"), [pp.A, pp.C])
    second = digests(world, pp.smoke(world, pp.A, pp.C)["name"])
    assert second[pp.A] != first[pp.A] and second[pp.C] != first[pp.C]


def test_pp_6_the_bytes_of_a_scenarios_own_files_move_its_digest(worlds: Any) -> None:
    """PP.6: a change to the bytes of a file a scenario's `files` patterns match changes that
    scenario's digest, and no other's."""
    world = worlds(system_options={"scenarios": WITH_FILES})
    first = measured_then(world, (pp.A, pp.B))
    (world.folder / "policies" / "refunds.md").write_text("Refunds within 60 days. Made up.\n", encoding="utf-8")
    world.commit("the policy changed")
    pp.is_not_measured(world.planned(kind="baseline"), [pp.A])
    second = digests(world, pp.smoke(world, pp.A, pp.B)["name"])
    assert second[pp.A] != first[pp.A] and second[pp.B] == first[pp.B]


@pytest.mark.parametrize("what", ("cap", "hosts", "rule", "sweep", "code", "another file"))
def test_pp_6_the_rest_of_the_setup_and_other_code_do_not_move_it(worlds: Any, what: str) -> None:
    """PP.6: the digest does not change, and the measure stands, when `[cap]`, `[[hosts]]`,
    `[[rule]]` or `[sweep]` change, or a code file outside the scenario's files changes."""
    world = worlds(system_options={"scenarios": WITH_FILES})
    first = measured_then(world, (pp.A, pp.B))
    if what == "cap":
        world.relay(cap=7.5)
    elif what == "hosts":
        world.relay(credential="body")
    elif what == "rule":
        world.relay(rules=[*system.default_rules(), {"outcome": "escalated", "when": "result_contains", "value": "a manager"}])
    elif what == "sweep":
        world.relay(replicates=3, horizon=9)
    elif what == "code":
        app = world.folder / "agent" / "app.py"
        app.write_text(app.read_text(encoding="utf-8") + "\n# a change to the agent's code\n", encoding="utf-8")
        world.commit("the agent changed")
    else:
        (world.folder / "notes.md").write_text("Other notes.\n", encoding="utf-8")
        (world.folder / "agent" / "tools.py").write_text('"""Tools, changed."""\n\n\ndef lookup_order(order):\n    return {"order": order, "v": 2}\n', encoding="utf-8")
        world.commit("files no scenario declares changed")
    plan = world.planned(kind="baseline")
    assert plan["ready"] is True and plan["measure"]["unmeasured"] == [], plan["not_ready"]
    assert digests(world, pp.smoke(world, pp.A, pp.B)["name"]) == first


def test_pp_6_a_file_git_ignores_moves_nothing(worlds: Any) -> None:
    """PP.6: a scenario's files are the ones git lists for the folder. A file git ignores is not
    one of them, though a pattern matches its path: writing it and changing it leave the digest
    and the measure as they were. A file not yet tracked and not ignored is one of them."""
    world = worlds(system_options={"scenarios": WITH_FILES})
    ignore = world.folder / ".gitignore"
    ignore.write_text(ignore.read_text(encoding="utf-8") + "policies/draft.md\n", encoding="utf-8")
    world.commit("a draft is ignored")
    first = measured_then(world, (pp.A, pp.B))
    for text in ("A draft nobody reads.\n", "The draft, changed.\n"):
        (world.folder / "policies" / "draft.md").write_text(text, encoding="utf-8")
        plan = world.planned(kind="baseline")
        assert plan["ready"] is True and plan["measure"]["unmeasured"] == [], plan["not_ready"]
    assert digests(world, pp.smoke(world, pp.A, pp.B)["name"]) == first
    (world.folder / "policies" / "returns.md").write_text("Returns within 30 days. Made up.\n", encoding="utf-8")
    pp.is_not_measured(world.planned(kind="baseline"), [pp.A])
