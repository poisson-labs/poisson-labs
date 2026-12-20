"""The reader on an Agents SDK app that plays a conversation (F9.43 to F9.49). Lanes U, S and G.

The repo is `f9_desk.py`'s: a made-up courier's support desk, a turn function at the top that runs
the conversation's agent, the agents under a package root whose name is not an identifier, two
guardrail functions carrying the SDK's decorators, and handoffs. Each test changes one thing about
it and says what the reader must then do.

F9.50 and the scenarios' `files` key are not held here: a scenario table may carry `files` or not,
and no test below reads it.
"""

from __future__ import annotations

import re
import socket
from pathlib import Path
from typing import Any

import pytest

import f9_desk as desk
import f9_repos as repos
import f9_support as s

ENDED = {("ended", "goal_met", "resolved"), ("ended", "gave_up", "unresolved"), ("ended", "unknown", "unresolved")}


def laid(tmp_path: Path, **how: Any) -> repos.Repo:
    return desk.desk(tmp_path / desk.SYSTEM, **how)


def read(repo: repos.Repo) -> tuple[dict[str, Any], dict[str, Any]]:
    """The proposal, and the file it would write once accepted with a cap typed."""
    proposal = s.propose(repo.folder)
    return proposal, s.toml(s.accepted_text(proposal))


def found(proposal: dict[str, Any], what: str, block: str = "system") -> list[dict[str, Any]]:
    return [f for f in s.block(proposal, block)["findings"] if f["what"] == what]


def missing(proposal: dict[str, Any], block: str = "system") -> list[dict[str, Any]]:
    return list(s.block(proposal, block)["not_found"])


def entries(proposal: dict[str, Any]) -> list[str]:
    return [f["value"] for f in found(proposal, "entry")]


def said_with_the_route(item: dict[str, Any]) -> bool:
    """A not-found item names what was looked for and the coding-agent route."""
    texts = [v for k, v in item.items() if k != "what" for v in s.all_strings(v)]
    return any(s.ROUTE in t for t in texts) and any(s.ROUTE not in t and len(t.split()) >= 2 for t in texts)


def section(text: str, header: str) -> list[str]:
    """The lines of the first table whose header line starts with `header`, up to the next table."""
    lines = text.splitlines()
    at = next(i for i, line in enumerate(lines) if line.strip().startswith(header))
    out = []
    for line in lines[at + 1:]:
        if s.HEADER.match(line):
            break
        out.append(line)
    return out


def tables(text: str, header: str) -> list[list[str]]:
    """The lines of every table whose header line starts with `header`."""
    lines = text.splitlines()
    out = []
    for at, line in enumerate(lines):
        if line.strip().startswith(header):
            held = []
            for after in lines[at + 1:]:
                if s.HEADER.match(after):
                    break
                held.append(after)
            out.append(held)
    return out


def key_line(lines: list[str], key: str) -> str:
    held = [line for line in lines if re.match(rf"\s*{re.escape(key)}\s*=", line)]
    assert len(held) == 1, f"{key}: {lines}"
    return held[0]


def is_provisional(line: str) -> bool:
    return line.rstrip().endswith(desk.PROVISIONAL)


# ---------------------------------------------------------------- the whole proposal, once

def record_lines(repo: Any, name: str) -> list[str]:
    """Every citation inside one scenario's own record, as `path:line`: from its `[[scenarios]]`
    line to the line before the next record's, or the file's last line."""
    rel = desk.CARDS[name]["file"]
    lines = (repo.folder / rel).read_text(encoding="utf-8").splitlines()
    starts = [n for n, line in enumerate(lines, 1) if line.strip() == "[[scenarios]]"]
    held = next(n for n, line in enumerate(lines, 1) if line.strip() == f'id = "{name}"')
    first = max(n for n in starts if n < held)
    last = min((n - 1 for n in starts if n > held), default=len(lines))
    return [f"{rel}:{n}" for n in range(first, last + 1)]



def test_f9_43_to_f9_48_on_the_whole_desk_the_read_finds_how_it_is_called_its_scenarios_and_its_outcomes(tmp_path: Path) -> None:
    """The whole proposal, on the made-up desk: the three decisions each have a cited finding;
    the entry is the turn function and no other; the client is the Agents SDK's; nothing of how
    it is called is "not found"; the scenarios are in the order of their files; and the system
    can be recorded, citing the conversation's starting agent.

    Each scenario is cited at lines inside its own record in its own file, from the record's
    first line to the line before the next record or the file's end, not at any line of the
    file."""
    repo = laid(tmp_path)
    proposal, file = read(repo)
    assert [b["block"] for b in proposal["blocks"]] == list(s.BLOCKS)
    for name in ("system", "scenarios", "outcomes"):
        one = s.block(proposal, name)
        assert one["findings"], f"{name}: nothing found"
        assert all(s.cite_exists(repo.folder, c) for f in one["findings"] for c in f["cited"]), name
    assert not {"entry", "model"} & {i["what"] for i in missing(proposal)}, missing(proposal)
    assert entries(proposal) == [desk.ENTRY]
    assert found(proposal, "entry")[0]["cited"] == [repo.lines["entry"]]
    assert any(f["value"] == "openai_agents" for f in found(proposal, "client"))
    assert file["model"]["client"] == "openai_agents"
    assert [x["id"] for x in file["scenarios"]] == list(desk.SCENARIOS)
    assert [x["input"] for x in file["scenarios"]] == [desk.CARDS[name]["input"] for name in desk.SCENARIOS]
    assert file["axes"]["scenario"]["values"] == list(desk.SCENARIOS)
    for name, finding in zip(desk.SCENARIOS, found(proposal, "scenario", "scenarios"), strict=True):
        assert finding["value"]["id"] == name
        assert finding["cited"] and all(c in record_lines(repo, name) for c in finding["cited"]), (finding, record_lines(repo, name))
    assert proposal["recordable"]["value"] is True, proposal["recordable"]
    assert repo.lines["starting_agent"] in proposal["recordable"]["cited"], proposal["recordable"]
    assert proposal["read"]["whole"] is True


# ---------------------------------------------------------------- F9.43: a guardrail is never an entry

@pytest.mark.parametrize("guard", ["decorated", "output"])
def test_f9_43_a_function_carrying_the_sdks_guardrail_decorator_is_never_an_entry(tmp_path: Path, guard: str) -> None:
    """F9.43: a module-level function carrying `input_guardrail` or
    `output_guardrail` imported from `agents`, called with a name or bare, is never an entry
    candidate, whatever runner call it holds. The turn function is the one entry."""
    repo = laid(tmp_path, guard=guard, tripwire="output-name" if guard == "output" else "input-name")
    proposal, file = read(repo)
    assert entries(proposal) == [desk.ENTRY], entries(proposal)
    cited = [c for f in found(proposal, "entry") for c in f["cited"]]
    assert repo.lines["first_check"] not in cited and repo.lines["second_check"] not in cited
    assert file["conversation"]["turn_target"] == desk.ENTRY


@pytest.mark.parametrize("guard", ["plain", "local"])
def test_f9_43_the_same_function_without_the_sdks_decorator_is_a_candidate_whatever_its_name(tmp_path: Path, guard: str) -> None:
    """F9.43: the same functions with the same bodies and no decorator, and
    the same functions under decorators of the same names that are the repo's own and not the
    SDK's, are entry candidates, though each is named `..._guardrail`: nothing is told from a
    name. Where no function takes the one argument or the two an entry is called with (here the
    turn function is given a third), that is three candidates, so all are shown and none is
    proposed (F9.9)."""
    repo = laid(tmp_path, guard=guard)
    turn = repo.read(desk.ENTRY_FILE)
    at = turn.index("def reply(") + len("def reply(")
    assert turn[at] != ")", "the turn function takes no argument to add one before"
    repo.write(desk.ENTRY_FILE, turn[:at] + "channel, " + turn[at:])
    proposal, file = read(repo)
    cited = {c for f in found(proposal, "entry") for c in f["cited"]}
    assert {repo.lines["entry"], repo.lines["first_check"], repo.lines["second_check"]} <= cited, entries(proposal)
    named = entries(proposal)
    assert any(v.endswith(":topic_guardrail") for v in named) and any(v.endswith(":tamper_guardrail") for v in named), named
    assert "target" not in file.get("entry", {}) and "turn_target" not in file.get("conversation", {}), "a candidate was picked"


@pytest.mark.parametrize("guard", ["plain", "local"])
def test_f9_43_a_candidate_that_fits_neither_kind_of_entry_is_left_out_beside_one_that_fits(tmp_path: Path, guard: str) -> None:
    """The same functions, with no decorator or the repo's own, each take three arguments: the
    harness calls an entry with one or with two, so none of them can be the entry. Beside the
    turn function, which takes two, they are left out of the choice, and the turn function is
    proposed. They are left out for their arguments, never for their names."""
    repo = laid(tmp_path, guard=guard)
    proposal, file = read(repo)
    assert entries(proposal) == [desk.ENTRY], entries(proposal)
    assert file["conversation"]["turn_target"] == desk.ENTRY


# ---------------------------------------------------------------- F9.44: a package root inside the repo

def test_f9_44_an_import_found_under_one_folder_is_followed_and_that_folder_is_the_pythonpath(tmp_path: Path) -> None:
    """F9.44: `from courier.agents import front_desk` names no
    module from the repo's top and is found under exactly one folder, `svc-backend`. The import is
    followed: the entry's agent and its tools in that folder are found, each cited under the
    folder. The proposal writes `[entry] pythonpath = ["svc-backend"]`, and a finding that names
    the folder cites the import's line and the first line of the module it resolves to."""
    repo = laid(tmp_path)
    proposal, file = read(repo)
    assert entries(proposal) == [desk.ENTRY]
    assert file["entry"]["pythonpath"] == [desk.ROOT], file["entry"]
    tools = {f["value"]: f["cited"] for f in found(proposal, "tool")}
    assert tools.get("find_parcel") == [repo.lines["find_parcel"]], tools
    assert all(c.startswith(f"{desk.ROOT}/") for cites in tools.values() for c in cites), tools
    imports = {repo.lines["import_crew"]: repo.lines["agents_first"], repo.lines["import_context"]: repo.lines["context_first"],
               repo.lines["import_ledger"]: repo.lines["ledger_first"]}
    naming = [f for f in s.block(proposal, "system")["findings"] if f["value"] in (desk.ROOT, [desk.ROOT])]
    assert naming, f"no finding names the folder: {[(f['what'], f['value']) for f in s.block(proposal, 'system')['findings']]}"
    assert any(line in f["cited"] and first in f["cited"] for f in naming for line, first in imports.items()), \
        f"the folder's finding does not cite an import's line and its module's first line: {naming}"


def test_f9_44_an_import_found_under_two_folders_shows_both_and_proposes_neither(tmp_path: Path) -> None:
    """F9.44: the same package under `svc-backend` and under `alt-backend`. Both folders are shown
    in the first block, each named by a finding that cites a line under it, and no `pythonpath` is
    written. The guardrail functions under either folder are still no entries (F9.43)."""
    repo = laid(tmp_path, second_root=True)
    proposal, file = read(repo)
    findings = s.block(proposal, "system")["findings"]
    for folder in (desk.ROOT, desk.SECOND_ROOT):
        naming = [f for f in findings if f["value"] in (folder, [folder])]
        assert naming and any(c.startswith(f"{folder}/") for f in naming for c in f["cited"]), \
            f"{folder} is not shown: {[(f['what'], f['value']) for f in findings]}"
    assert all(s.cite_exists(repo.folder, c) for c in s.citations(findings))
    assert "pythonpath" not in file.get("entry", {}), file.get("entry")
    assert not [v for v in entries(proposal) if v.endswith("_guardrail")], entries(proposal)


def test_f9_44_an_import_that_resolves_from_the_repos_top_writes_no_pythonpath(tmp_path: Path) -> None:
    """F9.44: the same desk with its package at the repo's top. The import resolves from there,
    the entry and its tools are found, and no `pythonpath` is written: the top is always a root
    and is never written. The same holds for the shop's repo, whose entry imports `agent.tools`
    from the top."""
    repo = laid(tmp_path, root=None)
    proposal, file = read(repo)
    assert entries(proposal) == [desk.ENTRY]
    assert sorted(f["value"] for f in found(proposal, "tool")) == sorted(desk.REACHED_TOOLS)
    assert file["entry"]["kind"] == "conversation" and "pythonpath" not in file["entry"], file["entry"]
    shop = repos.chat(tmp_path / "shop" / repos.SYSTEM)
    assert "pythonpath" not in s.toml(s.accepted_text(s.propose(shop.folder)))["entry"]


# ---------------------------------------------------------------- F9.45: the runner on a conversation's agent

@pytest.mark.parametrize("generic", [True, False], ids=["agent-of-a-type", "plain-agent"])
def test_f9_45_a_runner_on_an_attribute_bound_only_to_agents_is_recognised(tmp_path: Path, generic: bool) -> None:
    """F9.45: `Runner.run_sync(desk.agent, ...)`, where the
    entry's module binds `agent` only to an `Agent` (`self.agent = front_desk`, in a class) and to
    a runner result's `last_agent`. The entry is found and cited, with the agents built as
    `Agent[DeskContext](...)` and as `Agent(...)`; its starting agent is cited; and the tools of
    every agent reached through handoffs are listed, each cited where it is defined: handoffs given
    as `handoffs=[...]`, as `handoff(agent=...)`, and at the module's top as `.handoffs = [...]`,
    `.handoffs.append(...)` and `.handoffs.extend([...])`. The tool of an agent no handoff
    reaches is not listed."""
    repo = laid(tmp_path, generic=generic)
    proposal, file = read(repo)
    assert entries(proposal) == [desk.ENTRY]
    assert found(proposal, "entry")[0]["cited"] == [repo.lines["entry"]]
    assert repo.lines["starting_agent"] in s.citations(s.block(proposal, "system")), "the starting agent is not cited"
    tools = {f["value"]: f["cited"] for f in found(proposal, "tool")}
    assert sorted(tools) == sorted(desk.REACHED_TOOLS), sorted(tools)
    assert all(tools[name] == [repo.lines[name]] for name in desk.REACHED_TOOLS), tools
    assert desk.UNREACHED_TOOL not in tools
    agent = file["depends"][file["system"]["name"]]
    assert sorted(agent["tools"]) == sorted(desk.REACHED_TOOLS), agent


def test_f9_45_an_attribute_bound_once_to_something_else_is_not_recognised(tmp_path: Path) -> None:
    """F9.45: the same module, where `agent` is also bound once to a function's result
    (`desk.agent = pick(message)`). The call is not recognised and the entry is "not found",
    naming what was looked for and the coding-agent route, with no value in its place (F9.8)."""
    repo = laid(tmp_path, bound="something-else")
    proposal, file = read(repo)
    assert entries(proposal) == [], entries(proposal)
    item = [i for i in missing(proposal) if i["what"] == "entry"]
    assert len(item) == 1 and said_with_the_route(item[0]), missing(proposal)
    assert "target" not in file.get("entry", {}) and "conversation" not in file, file.get("entry")


# ---------------------------------------------------------------- F9.46: the model of a conversation's agents

@pytest.mark.parametrize("env_form", sorted(desk.ENV_FORMS))
def test_f9_46_a_model_given_as_text_on_a_guardrails_agent_is_shown_and_never_requested(tmp_path: Path, env_form: str) -> None:
    """The desk's agents read their model from `OPENAI_DEFAULT_MODEL`, which the harness sets to
    `[model] requested`, with a text fallback; the two checks' agents name one model as text. The
    requested model is the one the conversation's own agents run, so the proposal requests the
    variable's fallback, citing the variable's line. The checks' model is shown with its line as a
    guardrail's model and is not the requested one: requesting it would run every desk agent on
    the checks' model."""
    repo = laid(tmp_path, env_form=env_form)
    proposal, file = read(repo)
    assert file["model"]["requested"] == desk.FALLBACK, file["model"]
    (model,) = found(proposal, "model")
    assert model["value"] == desk.FALLBACK
    assert repo.lines["variable"] in model["cited"] and repo.lines["check_model"] not in model["cited"], model["cited"]
    (shown,) = found(proposal, "guardrail_model")
    assert shown["value"] == desk.CHECK_MODEL and repo.lines["check_model"] in shown["cited"], shown


def test_f9_46_a_model_given_as_text_on_an_agent_reached_through_a_handoff_is_the_one_requested(tmp_path: Path) -> None:
    """F9.46: the checks' agents read the variable too, and one agent reached through a
    handoff names its model as text. That model is requested."""
    repo = laid(tmp_path, model="handoff-text")
    proposal, file = read(repo)
    assert file["model"]["requested"] == desk.OTHER_MODEL, file["model"]
    (model,) = found(proposal, "model")
    assert repo.lines["handoff_model"] in model["cited"] and repo.lines["variable"] in model["cited"], model["cited"]


@pytest.mark.parametrize("env_form", sorted(desk.ENV_FORMS))
def test_f9_46_with_no_model_given_as_text_the_fallback_is_requested(tmp_path: Path, env_form: str) -> None:
    """F9.46: every agent the conversation runs, the checks' among them, reads the variable.
    The proposal requests the variable's text fallback, citing the variable's line."""
    repo = laid(tmp_path, model="variable-only", env_form=env_form)
    proposal, file = read(repo)
    assert file["model"]["requested"] == desk.FALLBACK, file["model"]
    (model,) = found(proposal, "model")
    assert model["value"] == desk.FALLBACK and repo.lines["variable"] in model["cited"], model


def test_f9_46_two_models_given_as_text_on_the_conversations_agents_are_both_shown_and_neither_is_requested(tmp_path: Path) -> None:
    """Two agents reached through handoffs name two different models as text. Both lines are
    shown in the first block and no model is requested: not one of the two, and not the
    fallback."""
    repo = laid(tmp_path, model="agents-two-texts")
    proposal, file = read(repo)
    assert "requested" not in file.get("model", {}), file.get("model")
    shown = {f["value"]: f["cited"] for f in found(proposal, "model")}
    assert set(shown) == {desk.CHECK_MODEL, desk.OTHER_MODEL}, shown
    assert repo.lines["tracking_model"] in shown[desk.CHECK_MODEL] and repo.lines["handoff_model"] in shown[desk.OTHER_MODEL], shown


def test_f9_46_two_models_given_as_text_on_guardrails_agents_are_both_shown_and_the_fallback_is_requested(tmp_path: Path) -> None:
    """The two checks' agents name two different models as text, and the desk's agents read the
    variable. Both of the checks' lines are shown as guardrails' models; the requested model is
    still the desk agents' own, the variable's fallback."""
    repo = laid(tmp_path, model="two-texts")
    proposal, file = read(repo)
    assert file["model"]["requested"] == desk.FALLBACK, file["model"]
    (model,) = found(proposal, "model")
    assert model["value"] == desk.FALLBACK and repo.lines["variable"] in model["cited"], model
    shown = {f["value"]: f["cited"] for f in found(proposal, "guardrail_model")}
    assert set(shown) == {desk.CHECK_MODEL, desk.OTHER_MODEL}, shown
    assert repo.lines["check_model"] in shown[desk.CHECK_MODEL] and repo.lines["second_model"] in shown[desk.OTHER_MODEL], shown


# ---------------------------------------------------------------- F9.47: a call or a conversation

@pytest.mark.parametrize("params", ["one", "one-annotated"])
def test_f9_47_one_required_positional_parameter_is_a_call_entry(tmp_path: Path, params: str) -> None:
    """F9.47: the entry takes one positional parameter with no default, as the harness
    calls a call target. `[entry] kind = "call"` with `target`, no `[conversation]`, and the
    sweep counts calls."""
    repo = laid(tmp_path, params=params)
    proposal, file = read(repo)
    assert entries(proposal) == [desk.ENTRY]
    assert file["entry"]["kind"] == "call" and file["entry"]["target"] == desk.ENTRY, file["entry"]
    assert "conversation" not in file
    assert file["sweep"]["t_unit"] == "calls", file["sweep"]


@pytest.mark.parametrize("params", ["two", "annotated", "two-and-a-default", "two-and-keyword-only"])
def test_f9_47_two_required_positional_parameters_are_a_conversation_entry(tmp_path: Path, params: str) -> None:
    """F9.47: the entry takes two positional parameters with no default, annotated or not, as
    the harness calls a turn target. `[entry] kind = "conversation"` and no `target`;
    `[conversation]` holds `turn_target`, the entry, and the three provisional keys (`horizon`,
    `simuser_model`, `customer_version`), each marked as not read from the repo; `[sweep] t_unit
    = "turns"` with its horizon equal to `[conversation] horizon`, and `replicates = 1`."""
    repo = laid(tmp_path, params=params)
    proposal, file = read(repo)
    assert entries(proposal) == [desk.ENTRY]
    assert file["entry"]["kind"] == "conversation" and "target" not in file["entry"], file["entry"]
    assert file["conversation"] == {"turn_target": desk.ENTRY, "horizon": 8, "simuser_model": file["model"]["requested"],
                                    "customer_version": 2}, file["conversation"]
    assert file["model"]["requested"] == desk.FALLBACK
    assert file["sweep"]["t_unit"] == "turns" and file["sweep"]["horizon"] == file["conversation"]["horizon"] == 8, file["sweep"]
    assert file["sweep"]["replicates"] == 1
    lines = section(proposal["text"], "[conversation]")
    for key in ("horizon", "simuser_model", "customer_version"):
        assert is_provisional(key_line(lines, key)), key_line(lines, key)
    assert not is_provisional(key_line(lines, "turn_target")), "the turn target is read from the repo"


@pytest.mark.parametrize("params", ["three", "none"])
def test_f9_47_any_other_count_writes_no_kind_and_says_so(tmp_path: Path, params: str) -> None:
    """F9.47: three positional parameters with no default, or none, is neither shape the
    harness calls. No `kind` is written, no `target` and no `[conversation]`, and the first
    block's "not found" names the entry's kind, with the coding-agent route."""
    repo = laid(tmp_path, params=params)
    proposal, file = read(repo)
    assert "kind" not in file.get("entry", {}) and "target" not in file.get("entry", {}), file.get("entry")
    assert "conversation" not in file
    named = [i for i in missing(proposal) if "kind" in i["what"]]
    assert len(named) == 1 and said_with_the_route(named[0]), missing(proposal)


def test_f9_47_with_persona_and_goal_in_the_records_the_written_file_loads_in_the_harness(tmp_path: Path) -> None:
    """F9.47: each scenario's record holds `persona`, `goal`, `facts` and `steps`. They are
    written as the record holds them, and the written file loads in the harness's loader as a
    conversation's setup."""
    repo = laid(tmp_path, cards="full")
    proposal, file = read(repo)
    for name, table in zip(desk.SCENARIOS, file["scenarios"], strict=True):
        held = desk.CARDS[name]
        assert {key: table.get(key) for key in ("id", "input", "persona", "goal", "facts", "steps")} == \
            {"id": name, "input": held["input"], "persona": held["persona"], "goal": held["goal"], "facts": held["facts"],
             "steps": held["steps"]}, table
    assert not [i for i in missing(proposal, "scenarios") if "persona" in " ".join(s.all_strings(i))]
    (repo.folder / "poisson.toml").write_text(s.accepted_text(proposal), encoding="utf-8")
    harness = s.lab("poisson_labs.harness.setup")
    loaded = harness.load_setup(repo.folder / "poisson.toml", repo=repo.folder)
    assert loaded.entry.kind == "conversation" and loaded.conversation.turn_target == desk.ENTRY
    assert [card.persona for card in loaded.scenarios] == [desk.CARDS[name]["persona"] for name in desk.SCENARIOS]


@pytest.mark.parametrize("cards", ["plain", "persona-only"])
def test_f9_47_no_persona_or_goal_is_made_up_and_the_file_still_passes_o10(served, tmp_path: Path, cards: str) -> None:
    """F9.47: the records hold an id and an input alone, or a persona
    and no goal. Neither `persona` nor `goal` is written on any scenario; the scenarios block's
    "not found" names them, with the coding-agent route; and the file passes O10 with no problem,
    as proposed and as accepted."""
    lab = served()
    repo = laid(tmp_path, cards=cards)
    proposal, file = read(repo)
    for table in file["scenarios"]:
        assert not {"persona", "goal"} & set(table), table
    named = [i for i in missing(proposal, "scenarios") if {"persona", "goal"} <= set(re.findall(r"[a-z]+", " ".join(s.all_strings(i))))]
    assert len(named) == 1 and said_with_the_route(named[0]), missing(proposal, "scenarios")
    name = lab.register(repo.folder)["name"]
    assert name == desk.SYSTEM
    for text in (proposal["text"], s.accepted_text(proposal)):
        assert lab.api.post("/setup/check", {"system": name, "text": text}).must_be(200).json["problems"] == []


# ---------------------------------------------------------------- F9.48: what counts as not resolved

@pytest.mark.parametrize("tripwire", sorted(desk.TRIPWIRES))
def test_f9_48_a_caught_tripwire_that_returns_text_is_guardrail_blocked_then_the_provisional_endings(tmp_path: Path, tripwire: str) -> None:
    """F9.48: the turn function catches the SDK's input or output
    tripwire and returns text, a literal or a name bound to one. The outcomes block's finding is
    `guardrail_blocked`, cited at the handler and at the text. Its rule comes first,
    `result_contains` on that text. Then, each marked as not read from the repo: `success =
    "resolved"`; the `ended` rules, `goal_met` resolved, `gave_up` and `unknown` unresolved;
    `failure`, the cited outcome then `unresolved`, `max_turns`, `app_error`; `default =
    "max_turns"`. The refusal is a failure and never the success. The block carries `# confirm`."""
    repo = laid(tmp_path, tripwire=tripwire, guard="output" if tripwire.startswith("output") else "decorated")
    proposal, file = read(repo)
    block = s.block(proposal, "outcomes")
    assert block["confirm"] is True and block["key_lines"][0].rstrip().endswith(s.CONFIRM), block["key_lines"][:1]
    cited_findings = [f for f in block["findings"] if f["value"] == "guardrail_blocked"]
    assert len(cited_findings) == 1 and len(block["findings"]) == 1, block["findings"]
    cited = cited_findings[0]["cited"]
    first, last = (int(repo.lines[k].rpartition(":")[2]) for k in ("handler", "handler_return"))
    assert any(c.startswith(f"{desk.ENTRY_FILE}:") and first <= int(c.rpartition(":")[2]) <= last for c in cited), cited
    assert repo.lines["refusal"] in cited, cited
    assert file["rule"][0] == {"outcome": "guardrail_blocked", "when": "result_contains", "value": desk.REFUSAL}, file["rule"][0]
    assert {(r.get("when"), r.get("value"), r.get("outcome")) for r in file["rule"][1:]} == ENDED and len(file["rule"]) == 4, file["rule"]
    assert file["outcomes"] == {"success": "resolved", "failure": ["guardrail_blocked", "unresolved", "max_turns", "app_error"],
                                "default": "max_turns"}, file["outcomes"]
    outcomes = section(proposal["text"], "[outcomes]")
    for key in ("success", "failure", "default"):
        assert is_provisional(key_line(outcomes, key)), key_line(outcomes, key)
    rules = tables(proposal["text"], "[[rule]]")
    assert len(rules) == 4
    assert not any(is_provisional(line) for line in rules[0]), f"the cited rule is marked as not read from the repo: {rules[0]}"
    for rule in rules[1:]:
        assert any(is_provisional(line) for line in rule), f"an ending rule is not marked as provisional: {rule}"


def test_f9_48_the_conversations_outcomes_load_in_the_harness(tmp_path: Path) -> None:
    """F9.48 with F9.47: the outcomes as written are ones the harness's loader takes: every rule's
    outcome is in the vocabulary, and the default is one of them."""
    repo = laid(tmp_path, cards="full")
    proposal, _ = read(repo)
    (repo.folder / "poisson.toml").write_text(s.accepted_text(proposal), encoding="utf-8")
    loaded = s.lab("poisson_labs.harness.setup").load_setup(repo.folder / "poisson.toml", repo=repo.folder)
    assert loaded.outcomes.success == "resolved" and loaded.outcomes.default == "max_turns"
    assert "guardrail_blocked" in loaded.outcomes.failure


# ---------------------------------------------------------------- F9.49: the proposal names its own repo

def repo_names(value: Any) -> list[Any]:
    """Every `repo` key's value anywhere under the `[depends]` tables."""
    out: list[Any] = []
    if isinstance(value, dict):
        for key, held in value.items():
            if key == "repo":
                out.append(held)
            else:
                out += repo_names(held)
    return out


@pytest.mark.parametrize("kind", ["desk", "chat", "agents", "anthropic"])
def test_f9_49_every_depends_table_names_no_repo_or_the_systems_own_name(tmp_path: Path, kind: str) -> None:
    """F9.49: every `[depends]` table the proposal writes names no repo or the
    system's own name, and the agent's own table names it."""
    repo = laid(tmp_path) if kind == "desk" else repos.BUILDERS[kind](tmp_path / repos.SYSTEM)
    _, file = read(repo)
    name = file["system"]["name"]
    assert file["depends"][name]["repo"] == name, file["depends"][name]
    assert set(repo_names(file["depends"])) == {name}, repo_names(file["depends"])


@pytest.mark.parametrize("kind", ["desk", "agents"])
def test_f9_49_in_a_checkout_holding_only_the_proposal_the_working_tree_ask_is_answered(served, tmp_path: Path, kind: str) -> None:
    """F9.49 (journey B): a checkout that holds only the proposal, accepted
    as written, with no `here` registered and no `poisson mcp install --here`. O19's working-tree
    ask is answered, for a clean tree and after an edit, and is not refused `repo_unknown`.

    The server is `poisson up`'s own process, so the change library that answers is the real one
    (poisson-graph, as DWN1 holds) and not the loader's stand-in."""
    lab = served()
    home = tmp_path / "home-up"
    repo = laid(tmp_path / "up") if kind == "desk" else repos.agents(tmp_path / "up" / repos.SYSTEM)
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        port = one.getsockname()[1]
    env = lab.environ({"POISSON_LAB_HOME": str(home)})
    up = s.poisson("up", "--port", str(port), env=env, cwd=repo.folder)
    try:
        assert up.returncode == 0, up.stdout + up.stderr
        from poisson_contract_tests.wire import Api

        api = Api(f"http://127.0.0.1:{port}/api/v1", (home / "service.token").read_text(encoding="utf-8").strip(),
                  (home / "install").read_text(encoding="utf-8").strip())
        made = api.post("/systems", {"dir": str(repo.folder)})
        assert made.status in (200, 201), made.text
        name = made.json["name"]
        api.call("PUT", f"/systems/{name}/setup", json_body={"text": s.accepted_text(s.propose(repo.folder))}).must_be(200)
        repo.commit("the setup file, as proposed")
        registered = s.registration(repo.folder)
        assert registered is not None and not registered.get("here") and not registered.get("repos"), registered
        for edit in (False, True):
            if edit:
                file = repo.folder / (desk.ENTRY_FILE if kind == "desk" else "agent/app.py")
                file.write_text(file.read_text(encoding="utf-8") + "\n# edited since the last commit\n", encoding="utf-8")
            reply = api.post(f"/systems/{name}/downstream", {"ask": "working_tree"})
            assert reply.status == 200, f"refused ({'after an edit' if edit else 'a clean tree'}): {reply.status} {reply.text[:400]}"
            answer = reply.json["downstream"]
            assert answer.get("error") is None, answer.get("error")
            assert answer["asked"]["ask"] == "working_tree", answer["asked"]
    finally:
        s.poisson("down", env=env, cwd=repo.folder)
