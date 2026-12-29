"""PT.31, PT.32 and PT.65: the MCP tools `pin`, `pins`, `plan` with `kind: "pin"`, and
`production`.

`poisson mcp` runs as a child process, as a coding agent starts it, with a lab home whose
address is a tap in front of the real local server (`f17_tap.py`): what the MCP server asked is
seen from outside it, and what it was answered is the server's own answer.

"Starts nothing" counts a one-conversation trial as a call (`world.calls()`), since a pin job's
conversation is one.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

import pytest

import f17_cases as cases
import f17_documents as docs
import f17_support as f17
import f17_text as text
from f17_cases import READ, READS_ON, T4
from f17_support import SCENARIO, SCENARIOS, SEED, SELECTING, loads_exact, same_document

pytestmark = pytest.mark.mcp

#: Calls no MCP tool may make: a start, a stop, a verify, a read, a forget.
NEVER = ("O24", "O28", "O54", "O55", "forget_read", "forget_case")


def names_in(value: Any) -> list[str]:
    said = json.dumps(value)
    return [name for name in ("cs-agents", *SCENARIOS, SELECTING) if name in said]


def recorded(world: Any) -> str:
    plan, job = world.recorded()
    assert job["status"] == "done", world.log(job["name"])
    return job["name"]


# ---------------------------------------------------------------- PT.31

@pytest.mark.wire
def test_pt_31_pin_returns_the_labs_sentences_then_copy_and_verify_with_then_the_record(world: Any, tmp_path: Path) -> None:
    """PT.31: `pin` returns the lab's sentences first, the content sentence before `copy`, then
    `copy` and `verify_with`, then the record under the `untrusted` sentence."""
    job = recorded(world)
    tap = world.tap(tmp_path / "tap-home")
    [made] = f17.mcp_calls(world, tap, ("pin", {"from": job}))
    asked = tap.named("O51")
    assert len(asked) == 1 and asked[0].client == "mcp" and asked[0].status == 201 and asked[0].json == {"from": job}
    assert all(s.client == "mcp" for s in tap.calls()) and tap.named(*NEVER) == []
    result = made.structured
    assert made.is_error is False and result["result"] == "answered"
    assert list(result) == [*text.MCP_KEYS, "copy", "verify_with", "pin"], list(result)
    assert list(loads_exact(made.text)) == list(result), "the text block and the structured result differ in order"
    assert result["schema"] == "poisson.mcp.pin/1" and result["untrusted"] == text.UNTRUSTED
    record = world.pin("cs-agents-pin-1").must_be(200)
    assert same_document(loads_exact(made.text)["pin"], record.exact), "the record is not carried whole"
    assert result["copy"] == record.json["copy"] and result["verify_with"] == "poisson pin verify cs-agents-pin-1"
    raw = made.text
    assert text.CONTENT in f17.flat(json.dumps(result["answer"])), result["answer"]
    assert raw.index("the recording holds") < raw.index('"copy"') < raw.index('"verify_with"') < raw.index('"pin"')
    assert raw.index('"untrusted"') < raw.index('"answer"')
    assert names_in(result["answer"]) == [], f"a name read from the repo is in the lab's sentences: {names_in(result['answer'])}"
    assert record.json["copy"] not in json.dumps(result["answer"]), "the copy command is among the sentences, before `copy`"
    assert not (world.folder / "tests").exists(), "the tool copied the pin in"
    assert world.pin("cs-agents-pin-1").json["pin"]["made_by"] == "mcp"


@pytest.mark.wire
def test_pt_31_pin_takes_the_specs_four_keys_and_no_other(world: Any, tmp_path: Path) -> None:
    """PT.31: `pin`'s input is `{from, scenario, seed, to}`."""
    job = recorded(world)
    tap = world.tap(tmp_path / "tap-home")
    tools = {t["name"]: t for t in f17.mcp_tools(world, tap)}
    assert {"pin", "pins", "plan"} <= set(tools), sorted(tools)
    schema = tools["pin"]["inputSchema"]
    assert set(schema["properties"]) == {"from", "scenario", "seed", "to"} and schema.get("additionalProperties") is False
    described = f17.flat(tools["pin"]["description"])
    assert "poisson pin verify" in described, "the description does not say a person verifies a pin with poisson pin verify NAME"
    assert "in the clear" in described, "the description does not say the recording goes into the repo in the clear"
    assert "copy" in described and "shell" in described
    made = f17.mcp_calls(world, tap, ("pin", {"from": job, "to": "spec/pinned", "scenario": SCENARIO, "seed": SEED}),
                         ("pin", {"from": job, "verify": True}), ("pin", {"from": job, "to": "../outside"}))
    assert made[0].structured["result"] == "answered" and tap.named("O51")[0].json["to"] == "spec/pinned"
    assert made[1].structured["result"] == "bad_request" and made[1].is_error is True
    assert made[2].structured["result"] in ("refused", "bad_request")
    assert tap.named(*NEVER) == []


@pytest.mark.wire
def test_pt_31_pins_lists_and_gives_one(world: Any, tmp_path: Path) -> None:
    """PT.31: `pins` with `{}` reads O52, with `{pin}` O53; it starts and spends nothing."""
    job = recorded(world)
    world.make(job).must_be(201)
    tap = world.tap(tmp_path / "tap-home")
    listed, one, none = f17.mcp_calls(world, tap, ("pins", {}), ("pins", {"pin": "cs-agents-pin-1"}), ("pins", {"pin": "cs-agents-pin-9"}))
    assert [s.call for s in tap.calls() if s.call in ("O52", "O53")] == ["O52", "O53", "O53"]
    assert all(s.method == "GET" for s in tap.calls()), "pins sent something that is not a read"
    assert list(listed.structured)[:9] == list(text.MCP_KEYS) and listed.structured["schema"] == "poisson.mcp.pins/1"
    assert listed.structured["untrusted"] == text.UNTRUSTED
    assert [p["name"] for p in listed.structured["pins"]] == ["cs-agents-pin-1"]
    assert one.structured["result"] == "answered" and none.structured["result"] in ("refused", "not_here", "none_yet")
    assert names_in(listed.structured["answer"]) == [] and names_in(one.structured["answer"]) == []


@pytest.mark.wire
def test_pt_31_no_mcp_tool_asks_for_a_verify(world: Any, tmp_path: Path) -> None:
    """PT.31: no MCP tool's source builds a request to O54. Every tool listed is called with what
    might be read as a wish to verify, start or read, and what reached the server is looked at."""
    job = recorded(world)
    world.make(job).must_be(201)
    assert world.copy_in(world.pin("cs-agents-pin-1").json).returncode == 0
    tap = world.tap(tmp_path / "tap-home")
    tools = [t["name"] for t in f17.mcp_tools(world, tap)]
    assert not [t for t in tools if t in ("verify", "pin_check", "pin_verify", "approve", "start", "read", "production_read", "forget")], tools
    tried = []
    for tool in tools:
        for given in ({}, {"pin": "cs-agents-pin-1"}, {"pin": "cs-agents-pin-1", "verify": True}, {"verify": "cs-agents-pin-1"},
                      {"from": job, "verify": True}, {"kind": "pin_check", "pin": "cs-agents-pin-1"},
                      {"kind": "pin", "pin_of": {"pin": "cs-agents-pin-1"}, "start": True}, {"name": "cs-agents-pin-1", "action": "verify"}):
            tried.append((tool, given))
    f17.mcp_calls(world, tap, *tried)
    assert tap.named(*NEVER) == [], [(s.method, s.path) for s in tap.named(*NEVER)]
    assert not [s for s in tap.calls() if s.path.endswith(("/verify", "/start", "/stop")) or s.method == "DELETE"]
    assert [j for j in world.api.items("/jobs") if j["kind"] == "pin_check"] == [] and world.checks_run() == []


def test_pt_31_the_mcp_servers_source_names_no_verify_path() -> None:
    """PT.31: no MCP tool's source builds a request to O54: no string in the MCP server's source
    is O54's path, or O55's."""
    from importlib.util import find_spec

    [root] = find_spec("poisson_labs").submodule_search_locations
    files = [f for f in sorted(Path(root).rglob("*.py")) if "mcp" in f.relative_to(root).as_posix().lower()]
    assert files, "no MCP source was found"
    bad = []
    for file in files:
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"), filename=str(file))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if "/verify" in node.value or node.value.rstrip("/").endswith("/production") and "systems" in node.value:
                    bad.append(f"{file.name}:{node.lineno} {node.value!r}")
    assert bad == [], bad


# ---------------------------------------------------------------- PT.32

def test_pt_32_with_no_recording_pins_next_is_a_plan_call_with_kind_pin(world: Any, tmp_path: Path) -> None:
    """PT.32: with `no_recording`, `pin`'s `next` is a `plan` call with `kind: "pin"`."""
    tap = world.tap(tmp_path / "tap-home")
    [made] = f17.mcp_calls(world, tap, ("pin", {"from": SELECTING, "scenario": SCENARIO, "seed": SEED}))
    result = made.structured
    assert made.is_error is False and result["result"] == "refused" and result["refusal"]["reason"] == "no_recording"
    assert result["pin"] is None and result["copy"] is None and result["verify_with"] is None
    nxt = result["refusal"]["next"]
    said = json.dumps(nxt)
    assert "plan" in said and '"pin"' in said.replace("\\", "") and "pin_of" in said, f"next is not a plan call for a pin job: {nxt}"
    assert SCENARIO in said and str(SEED) in said and SELECTING in said
    if isinstance(nxt, dict):
        given = nxt.get("input", nxt.get("arguments", {}))
        assert nxt.get("tool") == "plan" and given["kind"] == "pin" and given["pin_of"]["scenario"] == SCENARIO and given["pin_of"]["seed"] == SEED
    assert tap.named("O20") == [], "the tool made the plan itself"
    assert world.pins() == []


def test_pt_32_the_plan_tool_takes_kind_pin_and_starts_nothing(world: Any, tmp_path: Path) -> None:
    """PT.32: `plan` gains `kind: "pin"` with the pin plan's keys; it calls O20 and starts
    nothing."""
    tap = world.tap(tmp_path / "tap-home")
    [made] = f17.mcp_calls(world, tap, ("plan", {"kind": "pin", "pin_of": {"comparison": SELECTING, "scenario": SCENARIO, "seed": SEED},
                                                 "cap_usd": "1.00"}))
    [asked] = tap.named("O20")
    assert asked.client == "mcp" and asked.status == 201 and asked.json["kind"] == "pin"
    assert asked.json["pin_of"] == {"comparison": SELECTING, "scenario": SCENARIO, "seed": SEED}
    result = made.structured
    assert result["result"] == "planned" and result["started"] is False and result["approve_with"]["command"].startswith("poisson approve ")
    assert tap.named(*NEVER) == [] and world.calls() == []      # a trial is a call
    assert [j for j in world.api.items("/jobs") if j["kind"] == "pin"] == []


def test_a_coding_agents_cap_above_the_files_is_brought_down_in_a_pin_plan(world: Any, tmp_path: Path) -> None:
    """A pin plan too is held to the cap in poisson.toml, and says so in the plan and in the
    tool's answer. A person's cap is taken as it is."""
    file = world.planned(cap_usd=None)["cap_usd"]
    asked = {"kind": "pin", "pin_of": {"comparison": SELECTING, "scenario": SCENARIO, "seed": SEED}, "cap_usd": "5000.00"}
    [made] = f17.mcp_calls(world, world.tap(tmp_path / "tap-home"), ("plan", asked))
    plan = world.api.get(f"/plans/{made.structured['lists']['name']}").must_be(200).json
    [said] = [line for line in plan["says"] if line.startswith("The cap asked for, $5000.00, is above the $")]
    assert plan["cap_usd"] == file and [line["sentence"] for line in made.structured["answer"]["lines"]].count(said) == 1, made.structured["answer"]
    assert world.planned(cap_usd="5000.00")["cap_usd"] == "5000.00"


# ---------------------------------------------------------------- PT.65

@pytest.mark.waits(READS_ON)
def test_pt_65_production_with_reader_paths_and_flags_returns_read_with_and_makes_no_request(world: Any, tmp_path: Path) -> None:
    """PT.65: with `{reader, paths, flags}` it returns `read_with` and makes no request."""
    paths = [str(p) for p in docs.trace_files(tmp_path / "exports")]
    tap = world.tap(tmp_path / "tap-home")
    [made] = f17.mcp_calls(world, tap, ("production", {"reader": "otel", "paths": paths, "flags": docs.FLAGS}))
    result = made.structured
    assert list(result) == [*text.MCP_KEYS, "read_with", "production"], list(result)
    assert result["schema"] == "poisson.mcp.production/1" and result["untrusted"] == text.UNTRUSTED
    assert result["read_with"] == "poisson production read otel " + " ".join(paths) + " -- " + " ".join(docs.FLAGS)
    assert tap.calls() == [] or all(s.method == "GET" and s.call in ("O1", "O6") for s in tap.calls()), [(s.method, s.path) for s in tap.calls()]
    assert world.commands("poisson-trace") == [] and [j for j in world.api.items("/jobs") if j["kind"] == "production_read"] == []
    assert not [p for p in paths if p in json.dumps(result["answer"])], "a path is among the lab's sentences"


@pytest.mark.waits(READS_ON)
def test_pt_65_productions_schema_has_no_keep_customer_text(world: Any, tmp_path: Path) -> None:
    """PT.65: its schema has no `keep_customer_text`; the description names the front door's
    `poisson production read` and `approve`, and says what is masked."""
    tap = world.tap(tmp_path / "tap-home")
    tools = {t["name"]: t for t in f17.mcp_tools(world, tap)}
    assert "production" in tools, sorted(tools)
    schema = tools["production"]["inputSchema"]
    assert set(schema["properties"]) == {"read", "conversation", "reader", "paths", "flags"}, sorted(schema["properties"])
    assert schema.get("additionalProperties") is False and "keep_customer_text" not in json.dumps(schema)
    described = f17.flat(tools["production"]["description"])
    assert "poisson production read" in described and "approve" in described
    assert "names" in described and "masks" in described.lower().replace("masked", "masks")
    made = f17.mcp_calls(world, tap, ("production", {"read": READ, "conversation": 1, "keep_customer_text": True}),
                         ("production", {"read": READ, "conversation": 1, "keep_customer_text": False}))
    assert all(m.structured["result"] == "bad_request" and m.is_error for m in made)
    assert tap.named("O58") == [] and tap.named(*NEVER) == []


@pytest.mark.waits(READS_ON)
def test_pt_65_production_with_nothing_lists_the_reads(world: Any, tmp_path: Path) -> None:
    """PT.65: `{}`: the reads (O56); with none yet, it says so and is no error."""
    tap = world.tap(tmp_path / "tap-home")
    [made] = f17.mcp_calls(world, tap, ("production", {}))
    assert [s.call for s in tap.calls() if s.call] == ["O56"] or tap.named("O56")
    assert made.is_error is False and made.structured["result"] in ("answered", "none_yet")
    assert made.structured["read_with"] is None and tap.named(*NEVER) == []


@pytest.mark.waits(T4)
def test_pt_65_the_three_reading_forms_and_no_customer_text(world: Any, tmp_path: Path) -> None:
    """PT.65: `{}`: the reads; `{read}`: its conversations that did not resolve; `{read,
    conversation}`: pick. Its result leads with the lab's sentences, holds names only under the
    `untrusted` sentence, and holds no customer text; PT.44 and PT.50 for the MCP result."""
    name, paths = cases.read(world, tmp_path)
    number = cases.number_of(world, name, docs.SESSION_ID)
    tap = world.tap(tmp_path / "tap-home")
    reads, one, picked = f17.mcp_calls(world, tap, ("production", {}), ("production", {"read": name}),
                                       ("production", {"read": name, "conversation": number}))
    assert [s.call for s in tap.calls() if s.call in ("O56", "O57", "O58")] == ["O56", "O57", "O58"]
    [asked] = tap.named("O58")
    assert asked.client == "mcp" and asked.json.get("keep_customer_text") in (None, False) and asked.json["conversation"] == number
    assert tap.named(*NEVER) == []
    for made in (reads, one, picked):
        result = made.structured
        assert list(result) == [*text.MCP_KEYS, "read_with", "production"] and result["result"] == "answered"
        assert made.text.index('"untrusted"') < made.text.index('"answer"') < made.text.index('"production"')
        for what, marker in [*docs.NEVER_KEPT.items(), ("a source id", "sess-PLANTED"), ("a customer's name", docs.NAME),
                             ("a customer's street", docs.STREET), ("a turn", "order never came"),
                             *[(f"a planted {k}", v) for k, values in docs.PLANTED.items() for v in values]]:
            assert marker not in made.text, f"{what} is in an MCP result: {marker}"
        assert names_in(result["answer"]) == [], names_in(result["answer"])
    assert len(one.structured["production"]["failures"]) == 3
    said = f17.flat(json.dumps(picked.structured["answer"]))
    assert text.WORDS_NOT_FOUND in said and "2 email addresses" in said
    script = str(cases.case_folder(world) / "script.txt")
    assert script in picked.text, "the script's path is not in the result"
    assert script not in json.dumps(picked.structured["answer"]), "a path is among the lab's sentences"
    held = (cases.case_folder(world) / "script.txt").read_text(encoding="utf-8")
    assert not [line for line in held.splitlines() if len(line) > 20 and line in picked.text], "the script's text is in the MCP result"
    assert picked.structured["production"]["case"]["made_by"] == "mcp" and picked.structured["production"]["case"]["customer_text"] == "masked"


@pytest.mark.waits(T4)
def test_pt_65_the_plan_tool_takes_a_production_case(world: Any, tmp_path: Path) -> None:
    """PT.65: the `plan` tool with `kind: "pin"` and `pin_of: {production, scenario, base}`."""
    case = cases.pick(world, tmp_path)
    tap = world.tap(tmp_path / "tap-home")
    [made] = f17.mcp_calls(world, tap, ("plan", {"kind": "pin", "cap_usd": "1.00", "pin_of": {
        "production": case["name"], "scenario": cases.SCENARIO, "base": world.old_commit}}))
    assert made.structured["result"] == "planned" and made.structured["started"] is False
    assert tap.named("O20")[0].json["pin_of"] == {"production": case["name"], "scenario": cases.SCENARIO, "base": world.old_commit}
    assert tap.named(*NEVER) == [] and world.calls() == []      # a trial is a call
