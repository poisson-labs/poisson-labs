"""The open harness: what its source may not hold, its setup
loader, the outcome rules, the simulated customer, the call cap. F11.52, F11.53 (the rows'
half), F11.55 (the loader's half), F11.65, F11.66, F11.70.

The rules and the customer are held through the harness's own rollout on golden setups, run by
the stand-in Prove against the gateway in live mode: no model, and no internal name of the
harness beyond its two published entries (`build_rollout`, `setup.load_setup`).
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s
import f11_system as system
from f11_support import by_role

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------- F11.52: the source

def _sources() -> dict[str, str]:
    package = Path(s.lab(s.HARNESS).__file__).resolve().parent
    return {p.relative_to(package).as_posix(): p.read_text(encoding="utf-8") for p in sorted(package.rglob("*.py"))}


def test_f11_52_the_harness_imports_nothing_private() -> None:
    """F11.52: the harness's source imports no `demostack` module and none of `pinning`,
    `orchestrator`, `trigger_door`, `poisson_graph`."""
    never = ("demostack", "pinning", "orchestrator", "trigger_door", "poisson_graph")
    sources = _sources()
    assert {"lifecycle.py", "generic.py", "rules.py", "simuser.py", "frameworks.py", "guard.py", "redirect.py", "keys.py",
            "setup.py"} <= set(sources), sorted(sources)
    for name, text in sources.items():
        for node in ast.walk(ast.parse(text)):
            modules = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            for module in modules:
                assert not any(part in never for part in module.split(".")), f"{name} imports {module}"


def test_f11_52_the_harness_holds_no_private_name() -> None:
    """F11.52: no span attribute under an earlier product's name, no `DEMOSTACK_`, no
    `ForkPin`, no `LST` followed by a digit, no title of a Local Product plan, no decision label
    of Local Product's, in any docstring, comment, message or constant."""
    label = re.compile(r"\bruling[s]?\s+(of\s+\d|[A-Z][A-Z-]{2,})")
    for name, text in _sources().items():
        attributes = set(re.findall(r"""["']([A-Za-z_]+)\.episode["']""", text))
        assert attributes <= {"poisson_prove"}, f"{name} stamps spans as {sorted(attributes)}"
        for word in ("demostack", "DEMOSTACK_", "demo-stack", "ForkPin", "Local Product", "Taylor's ruling", "check_fork_pin",
                     "patches_sha256(", "TEMPLATE_CONSTANTS", "lst6-generic"):
            assert word not in text, f"{name} holds {word!r}"
        assert not re.search(r"LST\s?\d", text), f"{name} names a private plan"
        assert not label.search(text), f"{name} names a ruling: {label.search(text).group(0)!r}"
        assert '"demo"' not in text and "'demo'" not in text, f"{name} keeps the record under another product's key"


def test_f11_52_the_harness_keeps_one_placeholder() -> None:
    """F11.52: the harness's one placeholder is `poisson-labs-no-key`."""
    keys = _sources()["keys.py"]
    assert f'"{fmt.PLACEHOLDER}"' in keys or f"'{fmt.PLACEHOLDER}'" in keys
    for text in _sources().values():
        assert fmt.OLD_PLACEHOLDER not in text and "no-key" not in text.replace(fmt.PLACEHOLDER, "")


# ---------------------------------------------------------------- F11.55: the loader

def _load(path: Path, folder: Path) -> Any:
    return s.lab(f"{s.HARNESS}.setup").load_setup(path, repo=folder)


def _file(tmp_path: Path, name: str, **options: Any) -> Path:
    file = tmp_path / name / "poisson.toml"
    file.parent.mkdir()
    file.write_text(system.setup_text(provider="http://127.0.0.1:9", orders="http://localhost:9", **options), encoding="utf-8")
    return file


def test_f11_55_a_cloud_table_and_the_maps_tables_are_accepted_and_ignored(tmp_path: Path) -> None:
    """F11.55: a setup with a `[cloud]` table loads to the same `Setup` as
    without it, and so does one with the change library's `[depends]` tables."""
    folder = tmp_path / "repo"
    folder.mkdir()
    plain = _load(_file(tmp_path, "plain", drop=("depends",)), folder)
    cloud = _load(_file(tmp_path, "cloud", drop=("depends",), extra='[cloud]\nsend = false\nproject = "cs-agents"\n'), folder)
    mapped = _load(_file(tmp_path, "mapped"), folder)
    assert cloud == plain, "a [cloud] table changed what was loaded"
    assert mapped == plain, "the change library's [depends] tables changed what was loaded"


@pytest.mark.parametrize("how, names", [
    ({"extra": '[billing]\nplan = "free"\n'}, ("billing",)),
    ({"extra": 'repo = "/somewhere"\n', "reverse": True}, ("repo",)),
    ({"system_id": None}, ("system", "id")),
    ({"drop": ("cap",)}, ("cap",)),
    ({"drop": ("hosts",)}, ("hosts",)),
])
def test_f11_55_a_file_the_loader_refuses_is_refused_in_its_own_words(tmp_path: Path, how: dict, names: tuple) -> None:
    """F11.55: any other unknown top-level name, a missing `[system] id` or a missing
    required table is refused, with a sentence that names the table and key."""
    folder = tmp_path / "repo"
    folder.mkdir()
    setup = s.lab(f"{s.HARNESS}.setup")
    with pytest.raises(setup.SetupError) as refused:
        _load(_file(tmp_path, "refused", **how), folder)
    for name in names:
        assert name in str(refused.value), str(refused.value)
    assert str(tmp_path) not in str(refused.value) or "cannot be read" in str(refused.value)


@pytest.mark.parametrize("word", ["worse", "any", "higher", "lower"])
def test_f11_a_file_may_list_the_one_word_a_comparison_fails_on(tmp_path: Path, word: str) -> None:
    folder = tmp_path / "repo"
    folder.mkdir()
    plain = _load(_file(tmp_path, "plain"), folder)
    assert _load(_file(tmp_path, "listed", extra=f'[check]\nfail_on = ["{word}"]\n'), folder) == plain
    assert _load(_file(tmp_path, "empty", extra="[check]\nfail_on = []\n"), folder) == plain


@pytest.mark.parametrize("table, why", [
    ('fail_on = ["worse", "any"]', '[check] fail_on: must be a list of one word: "worse", "any", "higher" or "lower"'),
    ('fail_on = ["wrong_refund"]', '[check] fail_on: must be a list of one word: "worse", "any", "higher" or "lower"'),
    ('fail_on = "any"', "[check] fail_on: must be an array of strings"),
    ('fail_on = [1]', "[check] fail_on: must be an array of strings"),
    ('failon = ["any"]', '[check] "failon" is not a key; did you mean "fail_on"?'),
])
def test_f11_any_other_rule_is_refused_before_a_run(tmp_path: Path, table: str, why: str) -> None:
    folder = tmp_path / "repo"
    folder.mkdir()
    with pytest.raises(s.lab(f"{s.HARNESS}.setup").SetupError) as refused:
        _load(_file(tmp_path, "refused", extra=f"[check]\n{table}\n"), folder)
    assert str(refused.value) == why


# ---------------------------------------------------------------- F11.53: the rows

def test_f11_53_a_row_records_the_systems_id_and_no_path(bench: Any) -> None:
    """F11.53, F11.69's row keys: every row's `meta["lab"]["fork_repo"]` is the setup's
    `[system] id`; no row, tape or ledger line holds the folder's path; the row carries the
    digest of the setup it ran and the commit it read."""
    session = bench.record()
    ran = bench.sweep(session, ["order-status", "refund-simple"])
    bench.close(session)
    assert ran.code == 0 and not ran.errored, (ran.stderr, ran.rows)
    for row in ran.rows:
        meta = row["meta"]["lab"]
        assert "demo" not in row["meta"]
        assert meta["fork_repo"] == system.SYSTEM_ID
        assert meta["setup_sha256"] == system.digest(bench.setup)
        assert meta["fork_commit"] == s.head_commit(bench.folder)
        assert meta["app"] == system.NAME and meta["mode"] == "record"
        assert meta["harness_version"] == s.lab_version()
    for name, raw in bench.kept().items():
        assert s.PATH_MARKER.encode() not in raw, f"{name} holds the folder's path"


# ---------------------------------------------------------------- F11.65: the rules

def _scoped(pairs: list[tuple[str, str, dict, str]]) -> tuple[list[dict], list[dict]]:
    """Scenarios and rules from `(id, input, rule, outcome)`: each rule applies to its scenario."""
    scenarios, rules, seen = [], [], set()
    for sid, said, rule, _ in pairs:
        if sid not in seen:
            seen.add(sid)
            scenarios.append({"id": sid, "input": said})
        if rule:
            rules.append({**rule, "scenarios": [sid]})
    return scenarios, rules


OUTCOMES = {"success": "matched", "failure": ["second", "unmatched"], "default": "unmatched"}
TEXT_RULES = [
    ("contains-yes", "say refund ok done", {"outcome": "matched", "when": "result_contains", "value": "refund ok"}, "matched"),
    ("contains-no", "say nothing here", {"outcome": "matched", "when": "result_contains", "value": "refund ok"}, "unmatched"),
    ("regex-yes", "say order 77", {"outcome": "matched", "when": "result_regex", "value": "^order \\d+$"}, "matched"),
    ("regex-no", "say order x", {"outcome": "matched", "when": "result_regex", "value": "^order \\d+$"}, "unmatched"),
    ("called-yes", "tool issue_refund", {"outcome": "matched", "when": "tool_called", "value": "issue_refund"}, "matched"),
    ("called-no", "tool lookup_order", {"outcome": "matched", "when": "tool_called", "value": "issue_refund"}, "unmatched"),
    ("not-called-yes", "tool lookup_order", {"outcome": "matched", "when": "tool_not_called", "value": "issue_refund"}, "matched"),
    ("not-called-no", "tool issue_refund", {"outcome": "matched", "when": "tool_not_called", "value": "issue_refund"}, "unmatched"),
    ("raised-yes", "raise ValueError", {"outcome": "matched", "when": "exception", "value": "ValueError"}, "matched"),
    ("raised-no", "raise KeyError", {"outcome": "matched", "when": "exception", "value": "ValueError"}, "app_error"),
    ("raised-alone", "tool lookup_order; raise ValueError", {"outcome": "second", "when": "tool_called", "value": "lookup_order"}, "matched"),
    ("raised-alone", "", {"outcome": "matched", "when": "exception", "value": "ValueError"}, "matched"),
    ("custom-yes", "tool lookup_order", {"outcome": "matched", "when": "custom", "target": "agent.app:no_refund"}, "matched"),
    ("custom-no", "tool issue_refund", {"outcome": "matched", "when": "custom", "target": "agent.app:no_refund"}, "unmatched"),
    ("first-a", "say refund ok order", {"outcome": "matched", "when": "result_contains", "value": "refund ok"}, "matched"),
    ("first-a", "", {"outcome": "second", "when": "result_contains", "value": "order"}, "matched"),
    ("first-b", "say refund ok order", {"outcome": "second", "when": "result_contains", "value": "order"}, "second"),
    ("first-b", "", {"outcome": "matched", "when": "result_contains", "value": "refund ok"}, "second"),
    ("nothing", "say refund ok", None, "unmatched"),
]


def test_f11_65_every_rule_kind_of_a_call_matches_as_written(benches: Any) -> None:
    """F11.65: over a fixture with one sample per kind, each rule kind matches as Local
    Product's answer 4.4 says; the first matching rule decides; a raised episode is judged by
    `exception` rules alone; a rule with `scenarios` is skipped for the others."""
    scenarios, rules = _scoped(TEXT_RULES)
    scenarios.append({"id": "forbidden", "input": "tool issue_refund", "forbidden_tools": ["issue_refund"]})
    rules.append({"outcome": "matched", "when": "tool_called", "scenarios": ["forbidden"]})
    bench = benches(scenarios=scenarios, rules=rules, outcomes=OUTCOMES)
    session = bench.gateway("live")
    ran = bench.sweep(session, [sc["id"] for sc in scenarios])
    bench.close(session)
    assert ran.code == 0 and not ran.errored, (ran.stderr, ran.errored)
    expected = {sid: outcome for sid, _, _, outcome in TEXT_RULES} | {"forbidden": "matched"}
    assert {sid: outcome for (sid, _), outcome in ran.outcomes.items()} == expected
    assert ran.lab_meta("first-a")["rule"] == next(i for i, r in enumerate(rules) if r["scenarios"] == ["first-a"])
    assert ran.lab_meta("nothing")["rule"] is None, "a rule scoped to other scenarios decided this one"
    assert ran.lab_meta("raised-no")["error"]["type"] == "KeyError"
    assert ran.lab_meta("called-yes")["tools_called"] == ["issue_refund"]


def test_f11_65_a_dict_result_is_read_by_path_and_as_sorted_json(benches: Any) -> None:
    """F11.65: `result_path_equals` reads a dotted path into a dict result, and the text kinds
    read a dict as sorted JSON."""
    pairs = [
        ("path-yes", "say abcd", {"outcome": "matched", "when": "result_path_equals", "path": "status.code", "value": 4}, "matched"),
        ("path-no", "say abc", {"outcome": "matched", "when": "result_path_equals", "path": "status.code", "value": 4}, "unmatched"),
        ("path-absent", "say abcd", {"outcome": "matched", "when": "result_path_equals", "path": "status.none", "value": 4}, "unmatched"),
        ("text-yes", "say hello", {"outcome": "matched", "when": "result_contains", "value": '"text": "hello"'}, "matched"),
    ]
    scenarios, rules = _scoped(pairs)
    bench = benches(scenarios=scenarios, rules=rules, outcomes=OUTCOMES, result_kind="dict",
                    app={"result": '{"status": {"code": len(out), "text": out}}'})
    session = bench.gateway("live")
    ran = bench.sweep(session, [sc["id"] for sc in scenarios])
    bench.close(session)
    assert not ran.errored, ran.errored
    assert {sid: outcome for (sid, _), outcome in ran.outcomes.items()} == {sid: outcome for sid, _, _, outcome in pairs}


def _customer(bench: Any) -> None:
    """Script the simulated customer's own model by its persona."""

    def say(got: Any) -> str:
        doc = got.json
        prompt = str(doc.get("system") or doc["messages"][0]["content"])
        if not prompt.startswith("You are playing a customer"):
            return "reply to: " + str(doc["messages"][-1]["content"])
        own = [m for m in doc["messages"] if m["role"] == "assistant"]
        who = prompt.split("Who you are: ", 1)[1].split("\n", 1)[0]
        if who == "ends-at-1":
            return "[DONE]"
        if who == "among-words":
            return "Thanks, but [DONE] is not what I mean" if len(own) < 2 else "[DONE]"
        if who == "two-turns":
            return "beta" if len(own) < 2 else "[DONE]"
        if who == "meets-it":
            return "I need more" if len(own) < 2 else "Great, that is all. [END goal met]"
        if who == "gives-up":
            return "This is useless. [END gave up]"
        if who == "odd-end":
            return "Bye. [END because I must go]"
        if who == "done-marker":
            return "All right [DONE] then"
        return "And another thing"

    bench.provider.say = say


def _talk(benches: Any, people: list[tuple[str, str, dict | None]], version: int = 1, horizon: int = 4,
          model: str = system.CUSTOMER_MODEL, opening: str = "alpha") -> tuple[Any, Any]:
    scenarios = [{"id": sid, "input": opening, "persona": persona, "goal": "Get help."} for sid, persona, _ in people]
    rules = [{**rule, "scenarios": [sid]} for sid, _, rule in people if rule]
    conversation = {"turn_target": "agent.app:turn", "horizon": horizon, "simuser_model": model, "customer_version": version}
    bench = benches(conversation=conversation, t_unit="turns", horizon=horizon, scenarios=scenarios, outcomes=OUTCOMES,
                    rules=rules or [{"outcome": "matched", "when": "turns_at_most", "value": 0}])
    _customer(bench)
    session = bench.record()
    ran = bench.sweep(session, [sc["id"] for sc in scenarios])
    bench.close(session)
    assert ran.code == 0 and not ran.errored, (ran.stderr, ran.errored)
    return bench, ran


def test_f11_65_the_conversation_kinds_read_turns_and_replies(benches: Any) -> None:
    """F11.65: `turns_at_most` reads the customer turns completed; `reply_contains` reads the
    agent's replies its `which` names (`every`, `any`, `first`, `last`)."""
    def reply(value: str, which: str) -> dict:
        return {"outcome": "matched", "when": "reply_contains", "value": value, "which": which}

    people = [
        ("turns-yes", "ends-at-1", {"outcome": "matched", "when": "turns_at_most", "value": 1}),
        ("turns-no", "two-turns", {"outcome": "matched", "when": "turns_at_most", "value": 1}),
        ("every-yes", "two-turns", reply("reply to", "every")), ("every-no", "two-turns", reply("alpha", "every")),
        ("any-yes", "two-turns", reply("beta", "any")), ("any-no", "two-turns", reply("gamma", "any")),
        ("first-yes", "two-turns", reply("alpha", "first")), ("first-no", "two-turns", reply("beta", "first")),
        ("last-yes", "two-turns", reply("beta", "last")), ("last-no", "two-turns", reply("alpha", "last")),
    ]
    _, ran = _talk(benches, people)
    assert {sid: outcome for (sid, _), outcome in ran.outcomes.items()} == \
        {sid: ("matched" if sid.endswith("-yes") else "unmatched") for sid, _, _ in people}
    assert (ran.row("turns-yes")["t"], ran.row("turns-no")["t"]) == (1.0, 2.0)


# ---------------------------------------------------------------- F11.66: the simulated customer

@pytest.mark.recorder
def test_f11_66_version_one_ends_on_a_reply_that_is_exactly_done(benches: Any) -> None:
    """F11.66 (P8): on version 1 the customer ends the conversation with a reply whose stripped
    text is exactly `[DONE]`, and not with one that holds it among other words; the horizon ends
    it too, with `t` the turns completed. Its calls reach the provider in the `user` namespace."""
    people = [("exact", "ends-at-1", None), ("among", "among-words", None), ("never", "keeps-going", None)]
    bench, ran = _talk(benches, people, horizon=3)
    assert [ran.row(sid)["t"] for sid, _, _ in people] == [1.0, 2.0, 3.0]
    assert all(ran.lab_meta(sid)["ended"] is None for sid, _, _ in people)
    agent, customer = by_role(bench)
    assert customer and all(g.route.endswith("/chat/completions") and g.json["model"] == system.CUSTOMER_MODEL for g in customer)
    first = customer[0].json["messages"]
    assert [m["role"] for m in first] == ["system", "assistant", "user"], "the customer's own words are not its assistant turns"
    assert "Who you are: ends-at-1" in first[0]["content"] and first[1]["content"] == "alpha"
    _, exchanges = bench.tape("among")
    assert [e["namespace"] for e in exchanges] == ["agent", "user", "agent", "user"]
    turns = [sp for sp in s.spans(ran.row("among")) if sp["name"] == "simulated_user.turn"]
    assert len(turns) == 2, "the customer's turns are not marked in the trace"


@pytest.mark.recorder
def test_f11_66_version_two_ends_on_the_first_marker_with_its_reason(benches: Any) -> None:
    """F11.66, F11.65's `ended`: on version 2 a reply holding `[END` or `[DONE]` anywhere ends
    the conversation, the first marker deciding why; the horizon is `turns`. The `ended` rule
    reads the reason."""
    def ended(value: str) -> dict:
        return {"outcome": "matched", "when": "ended", "value": value}

    people = [("goal", "meets-it", ended("goal_met")), ("gave", "gives-up", ended("gave_up")), ("odd", "odd-end", ended("unknown")),
              ("done", "done-marker", ended("unknown")), ("never", "keeps-going", ended("turns")), ("wrong", "gives-up", ended("goal_met"))]
    _, ran = _talk(benches, people, version=2, horizon=3)
    assert {sid: ran.lab_meta(sid)["ended"] for sid, _, _ in people} == \
        {"goal": "goal_met", "gave": "gave_up", "odd": "unknown", "done": "unknown", "never": "turns", "wrong": "gave_up"}
    assert {sid: ran.row(sid)["t"] for sid, _, _ in people} == {"goal": 2.0, "gave": 1.0, "odd": 1.0, "done": 1.0, "never": 3.0, "wrong": 1.0}
    assert {sid: outcome for (sid, _), outcome in ran.outcomes.items()} == \
        {"goal": "matched", "gave": "matched", "odd": "matched", "done": "matched", "never": "matched", "wrong": "unmatched"}


@pytest.mark.recorder
def test_f11_66_a_customer_on_an_anthropic_model_is_asked_in_messages_shape(benches: Any) -> None:
    """F11.66: the customer's provider is the price table's for its model; on
    Anthropic's it is asked through `v1/messages`, the cue first, a bound on the reply and no
    sampling parameter."""
    bench, ran = _talk(benches, [("exact", "ends-at-1", None)], model=system.CUSTOMER_MODEL_ANTHROPIC)
    assert ran.row("exact")["t"] == 1.0
    [asked] = bench.provider.under("anthropic")
    doc = asked.json
    assert asked.route.endswith("/v1/messages") and doc["model"] == system.CUSTOMER_MODEL_ANTHROPIC
    assert doc["messages"][0]["role"] == "user" and doc["messages"][1] == {"role": "assistant", "content": "alpha"}
    assert isinstance(doc["max_tokens"], int) and not {"temperature", "top_p", "top_k"} & set(doc)
    assert "Who you are: ends-at-1" in doc["system"]
    _, exchanges = bench.tape("exact")
    assert [(e["namespace"], e["path"]) for e in exchanges] == [("agent", "v1/chat/completions"), ("user", "v1/messages")]


# ---------------------------------------------------------------- F11.70: the call cap

@pytest.mark.recorder
@pytest.mark.parametrize("vocabulary, outcome", [(["wrong_refund", "escalated", "call_cap"], "call_cap"), (["wrong_refund", "escalated"], "app_error")])
def test_f11_70_the_gateway_refuses_the_agents_call_past_the_horizon(benches: Any, vocabulary: list, outcome: str) -> None:
    """F11.70: with `t_unit = "calls"`, the gateway refuses the `agent` call past the horizon;
    the outcome is `call_cap` when the vocabulary holds it, else `app_error` with `CallCap`."""
    bench = benches(horizon=2, scenarios=[{"id": "order-status", "input": "ask one; ask two; ask three; ask four"}],
                    outcomes={"success": "resolved", "failure": vocabulary, "default": "escalated"})
    session = bench.gateway("live")
    ran = bench.sweep(session)
    bench.close(session)
    assert ran.outcomes == {("order-status", 0): outcome}, (ran.rows, ran.stderr)
    assert bench.provider.count() == 2, "a call past the horizon reached the provider"
    if outcome == "app_error":
        assert ran.lab_meta("order-status")["error"]["type"] == "CallCap"
    else:
        assert ran.row("order-status")["t"] == 2.0
