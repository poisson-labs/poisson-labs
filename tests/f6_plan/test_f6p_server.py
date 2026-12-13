"""The MCP server with its plan tools: F6.38 to F6.41.

`poisson mcp` runs as a child process, as a coding agent starts it, with a lab home whose
address is the stand-in local server's (`f6p_backend.py`): what the server asks is seen from
outside it.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

import f6p_backend as b
import f6p_support as s
from f6p_support import Lab

pytestmark = pytest.mark.unit

PLAN_NAME = s.PLAN_NAME
EVERY_INPUT = s.EVERY_INPUT


def laid(lab: Lab) -> Lab:
    """A machine with a waiting plan, a running job and a finished comparison."""
    lab.backend.add_plan(n=3)
    lab.backend.add_plan(n=9)
    held = lab.backend.add_comparison(b.comparison(PLAN_NAME))
    lab.backend.add_job(b.job_record(PLAN_NAME, status="done", result=b.result_of(held)), log=["Queued.", "Done."])
    return lab


def every_tool_session(lab: Lab, **how: Any) -> list[str]:
    async def talk(client: Any) -> list[str]:
        listed = [tool.name for tool in (await client.list_tools()).tools]
        for name in [*listed, *s.NEVER_NAMED]:
            for given in [{}, *EVERY_INPUT.get(name, [])]:
                try:
                    await client.call_tool(name, given)
                except Exception:  # a protocol error is an answer too; what matters is what was sent
                    pass
        return listed

    return lab.serve(talk, **how)


# --- F6.38 --------------------------------------------------------------------------------------------


def test_f6_38_exactly_the_eight_tools_that_work_are_listed(lab: Lab) -> None:
    """F6.38: the downstream tool and the four read tools, plus `setup`, `plan` and `job`.
    `history` is not listed, and nothing is listed twice.

    The fix plans list their `fix_check` tool beside them, and the pinned tests their `pin` and
    `pins` tools, so eleven are listed, and still nothing else and nothing twice. The pinned
    tests' `production` tool is not listed while the server reads no production traces."""
    names = [tool["name"] for tool in lab.tools()]
    assert sorted(names) == sorted((*s.TOOLS, "fix_check", "pin", "pins"))
    assert not set(names) & set(s.NOT_LISTED)


def test_f6_38_no_tool_is_named_for_starting_stopping_or_accepting(lab: Lab) -> None:
    """F6.38: no tool is named for starting, stopping or accepting. (It catches a tool named
    `approve` being listed.)"""
    names = {tool["name"] for tool in lab.tools()}
    assert names, "no tool is listed"
    assert not names & set(s.NEVER_NAMED)


@pytest.mark.parametrize("tool", s.NEW)
def test_f6_38_title_and_the_four_hints(lab: Lab, tool: str) -> None:
    """Each new tool's title, and its four hints; `plan`'s and `setup`'s descriptions too, to
    the character."""
    (found,) = [one for one in lab.tools() if one["name"] == tool]
    assert found["title"] == s.TITLES[tool]
    if tool in s.DESCRIPTIONS:
        assert found["description"] == s.DESCRIPTIONS[tool]
    read_only, destructive, idempotent, open_world = s.HINTS[tool]
    assert found["annotations"] == {"readOnlyHint": read_only, "destructiveHint": destructive, "idempotentHint": idempotent,
                                    "openWorldHint": open_world}


def _keys(schema: Any) -> list[str]:
    """Every property name anywhere in a JSON schema."""
    found: list[str] = []
    if isinstance(schema, dict):
        for key, held in schema.items():
            if key in ("properties", "patternProperties") and isinstance(held, dict):
                found += list(held)
            found += _keys(held)
    elif isinstance(schema, list):
        for held in schema:
            found += _keys(held)
    return found


def test_f6_38_no_schema_has_a_key_that_says_yes(lab: Lab) -> None:
    """F6.38: no tool's schema has a key named `yes`, `approve` or `confirm`."""
    for tool in lab.tools():
        for key in _keys(tool["inputSchema"]):
            assert key.lower() not in s.NEVER_KEYS, f"{tool['name']} takes {key}"


@pytest.mark.parametrize("tool", s.NEW)
def test_f6_38_the_input_schema_is_the_specs_table_and_takes_nothing_else(lab: Lab, tool: str) -> None:
    """The published schema names the tool's input keys, takes no key it does not name, and
    names none that would start, stop, approve or accept. (It catches `plan` taking
    `start: true`.) `job` and `setup` take their table's keys and no other. `plan` may name more:
    the fix check and the experiment give it kinds and keys of their own, which
    `tests/f15_fix/` and `tests/f16_experiment/` froze."""
    (found,) = [one for one in lab.tools() if one["name"] == tool]
    schema = found["inputSchema"]
    assert set(s.INPUTS[tool]) <= set(schema["properties"])
    if tool != "plan":
        assert sorted(schema["properties"]) == sorted(s.INPUTS[tool])
    assert schema.get("additionalProperties") is False
    assert schema.get("required", []) == (["kind"] if tool == "plan" else [])
    for key in _keys(schema):
        assert key.lower() not in ("start", "stop", "run", "accept", "approve", "yes", "confirm", "force", "go"), f"{tool} takes {key}"


def test_f6_38_plan_takes_no_start(lab: Lab) -> None:
    """The same mistake, asked and not only read: `start: true` is a key the tool does not
    take, and nothing is sent."""
    made = lab.one("plan", {"kind": "smoke", "start": True})
    assert made.is_error is True and made.doc["result"] == "bad_request"
    assert made.doc["refusal"]["reason"] == "unknown_field"
    assert lab.backend.of("O20", *b.NEVER) == []


def test_f6_38_the_plan_tools_description_says_first_that_it_starts_nothing(lab: Lab) -> None:
    """The description's first sentence says the tool starts nothing and that the person
    approves with the command in `approve_with`. Its words are the build's."""
    (found,) = [one for one in lab.tools() if one["name"] == "plan"]
    first = re.split(r"(?<=[.!?])\s", found["description"].strip(), maxsplit=1)[0]
    assert "approve_with" in first, first
    assert re.search(r"\bstarts? nothing\b", first), first


def test_f6_38_the_job_tools_description_says_how_long_to_wait(lab: Lab) -> None:
    """The description says to wait `poll_after_s` before asking again."""
    (found,) = [one for one in lab.tools() if one["name"] == "job"]
    assert "poll_after_s" in found["description"]


@pytest.mark.parametrize("tool", s.NEW)
def test_f6_38_the_output_schema_names_every_key_as_required(lab: Lab, tool: str) -> None:
    """As for the read tools, every key is present in every result, and the tool's own
    document is an object or null."""
    (found,) = [one for one in lab.tools() if one["name"] == tool]
    schema = found["outputSchema"]
    assert set(schema["required"]) == set(s.KEYS[tool])
    assert schema["properties"]["schema"].get("const") == s.SCHEMAS[tool]
    assert sorted(schema["properties"][tool]["type"]) == ["null", "object"]


# --- F6.39 --------------------------------------------------------------------------------------------


def test_f6_39_the_instructions_string_is_stage_6s_to_the_character(lab: Lab) -> None:
    async def talk(client: Any) -> str | None:
        return client.instructions

    assert lab.serve(talk) == s.INSTRUCTIONS


# --- F6.40 --------------------------------------------------------------------------------------------

#: A piece of each route the tools must never call that no other call's route holds.
ROUTE_PIECES = {
    "O11": "/proposals", "O14": "/accept", "O15": "/skip", "O17": "/send", "O23": "/revise", "O24": "/start", "O28": "/stop",
    "O42": "/imports", "O45": "session/code",
}


def test_f6_40_the_servers_source_holds_none_of_the_routes() -> None:
    """F6.40: a search of the MCP server's modules for each route. O12 and O17 are the
    contract's only `PUT`s, so no `PUT` is built there at all. (It catches a build that starts a
    free smoke plan, and one that revises a plan that is not ready.)"""
    sources = s.mcp_sources()
    assert {p.name for p in sources} >= {"mcp_server.py"}
    found = []
    for source in sources:
        text = source.read_text(encoding="utf-8")
        found += [(source.name, call) for call, piece in ROUTE_PIECES.items() if piece in text]
        found += [(source.name, "a PUT") for _ in re.findall(r"""["']PUT["']|\.put\(""", text)]
    assert found == []


def test_f6_40_a_session_that_calls_every_tool_every_way_sends_none_of_them(lab: Lab) -> None:
    """F6.40: across a session that calls every listed tool with every kind of input, and every
    tool name that would start something, the stand-in server sees none of the ten calls."""
    listed = every_tool_session(laid(lab))
    assert set(s.NEW) <= set(listed), f"the server lists {listed}"
    asked = lab.backend.asked
    assert "O20" in asked and "O26" in asked and "O9" in asked, f"the session did not reach the three tools' calls: {sorted(set(asked), key=str)}"
    never = [f"{seen.method} {seen.path}" for seen in lab.backend.of(*b.NEVER)]
    assert never == [], f"the MCP server sent {never}"
    for seen in lab.backend.requests:
        assert seen.method in ("GET", "POST"), f"{seen.method} {seen.path}"
        assert seen.method == "GET" or (seen.call is not None and seen.call.id in ("O8", "O10", "O20")), f"{seen.method} {seen.path}"
        assert not re.search(r"/(start|stop|revise|accept|skip|approve)$", seen.path), f"{seen.method} {seen.path}"
        assert seen.headers.get("x-poisson-client") == "mcp"


def test_f6_40_a_free_smoke_plan_is_still_only_a_plan(lab: Lab) -> None:
    """It catches the server sending O24 when `kind` is `smoke` and the estimate is $0."""
    lab.backend.plan_spec = {"estimate": "0"}
    made = lab.one("plan", {"kind": "smoke"})
    assert made.doc["result"] == "planned" and made.doc["started"] is False
    assert [seen.call.id for seen in lab.backend.requests if seen.method != "GET"] == ["O20"]


def test_f6_40_a_plan_that_is_not_ready_is_not_revised(lab: Lab) -> None:
    """The tool never revises a plan. A second call makes a second plan."""
    lab.backend.plan_spec = {"not_ready": {"reason": "key_missing", "sentence": "This plan is not ready: the key OPENAI_API_KEY was not found.",
                                           "next": None, "names": ["OPENAI_API_KEY"]}}
    first, second = lab.ask(("plan", {"kind": "baseline"}), ("plan", {"kind": "baseline"}))
    assert first.doc["result"] == second.doc["result"] == "not_ready"
    assert lab.backend.of("O23") == []
    assert len(lab.backend.of("O20")) == 2 and len(lab.backend.plans) == 2
    assert first.doc["lists"]["name"] != second.doc["lists"]["name"]


# --- F6.41, and F6.6 and F6.7 held again with the plan tools --------------------------------------


def test_f6_41_with_everything_but_loopback_made_to_raise_the_three_tools_work(lab: Lab) -> None:
    """F6.41: with connect and name lookup made to raise for every address but loopback, every
    plan tool works, and no connection is tried to any other host."""
    laid(lab)
    made = lab.ask(("plan", {"kind": "baseline"}), ("job", {"job": PLAN_NAME}), ("setup", {}), env={"F6P_LOOPBACK_ONLY": "1"})
    assert [c.doc["result"] for c in made] == ["planned", "done", "set_up"]
    assert lab.net(), "the three tools reach the local server"
    assert all(event["what"] == "connect" and event["to"] in ("127.0.0.1", "::1") for event in lab.net()), lab.net()


def test_f6_41_a_session_of_every_tool_reaches_no_other_host(lab: Lab) -> None:
    """F6.41: no tool opens a connection to any other host, whatever it is asked."""
    every_tool_session(laid(lab), env={"F6P_LOOPBACK_ONLY": "1"})
    away = [event for event in lab.net() if event["what"] != "connect" or event["to"] not in ("127.0.0.1", "::1")]
    assert away == []
    assert lab.backend.requests, "the session reached the local server"


def test_f6_41_an_address_that_is_not_loopback_is_never_called(lab: Lab) -> None:
    """A client for the home address only. An address file that names another machine is
    not a server to plan on: nothing is connected to it, and no plan is made."""
    s.write_home(lab.home, "http://192.0.2.7:7878/api/v1", lab.backend.token)
    made = lab.one("plan", {"kind": "baseline"}, env={"F6P_LOOPBACK_ONLY": "1"})
    assert made.doc["result"] == "unavailable" and made.doc["plan"] is None and made.doc["started"] is False
    assert lab.net() == [], f"an address that is not this machine's was looked up or called: {lab.net()}"
    assert lab.backend.requests == []


def test_f6_41_the_servers_own_code_writes_no_file(lab: Lab) -> None:
    """F6.7, with the plan tools: no file is written by the server's own code, and it starts no
    program while the local server is up."""
    laid(lab)
    before = lab.box.picture()
    home_before = {p.name: p.read_bytes() for p in lab.home.iterdir()}
    every_tool_session(lab)
    assert lab.box.picture() == before
    assert {p.name: p.read_bytes() for p in lab.home.iterdir()} == home_before
    assert lab.box.audit("write") == [] and lab.box.audit("file") == []
    assert lab.box.audit("program") == [] and lab.ups() == []
    assert list(lab.box.tmp.iterdir()) == []


def test_f6_41_nothing_is_kept_between_calls(labs: Any) -> None:
    """F6.7, with the plan tools: still no state between calls. The address and the token are read
    afresh, so a second call goes to the server the lab home names by then."""
    first, second = labs(), labs()
    first.backend.plan_spec = {"n": 3}
    second.backend.plan_spec = {"n": 41}

    async def talk(client: Any) -> list[Any]:
        one = await s.call(client, "plan", {"kind": "baseline"})
        s.write_home(first.home, second.address, second.backend.token)
        two = await s.call(client, "plan", {"kind": "baseline"})
        return [one, two]

    one, two = first.serve(talk)
    assert one.doc["lists"]["name"] == f"{b.SYSTEM}-base-3" and two.doc["lists"]["name"] == f"{b.SYSTEM}-base-41"
    assert len(first.backend.of("O20")) == 1 and len(second.backend.of("O20")) == 1
    assert Path(first.home / "service.address").read_text(encoding="utf-8").strip() == second.address
