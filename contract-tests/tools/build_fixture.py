"""Write the fixture folder of contract 1.1, section 11.

Run from `contract-tests/`:  python tools/build_fixture.py
It rewrites `src/poisson_contract_tests/fixture/` whole. The output is committed;
this script is how it was made and how an amendment remakes it. Every name, number
and sentence in it is made up (contract, head: "the example system is cs-agents").

Standard library only. It runs no tool and makes no call. The change library's own documents
(the map, `declared` and the downstream envelopes) are copied from `tools/upstream/`, which
`tools/build_upstream.py` makes by running poisson-graph on the fixture itself, as this
script wrote it. So when the repo's files, its history, the setup file, the registration or the
capture rows change, run this script, then that one, then this one again; and
`harness/test_real_setup.py` fails while the two disagree.

Trace's `where/1` and `compare/1` documents are copied the same way from `tools/trace/`, which
`tools/build_trace.py` makes by running poisson-trace on the capture rows in a real Prove store.
When the capture rows, the steps or the outcomes change, run this script, then that one, then
this one again; `harness/test_real_trace.py` fails while the two disagree.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src" / "poisson_contract_tests" / "fixture"
NOW = datetime(2026, 11, 16, 12, 0, 0, tzinfo=timezone.utc)
SYSTEM = "cs-agents"
INSTALL = "ins_01jd3k8f2q9x7v5b4n6m8p0r2t"

KEY_ENV = "CS_AGENTS_MODEL_KEY"
NAMES_KEY_ENV = "CS_AGENTS_NAMES_KEY"
ALERT_ENV = "POISSON_CONTRACT_ALERT_URL"
MARK = {
    "key": "PCT-KEY-MARKER-7f3a9c1e5b2d",
    "names_key": "PCT-NAMES-KEY-MARKER-4c8e1a6f",
    "prompt": "PCT-PROMPT-MARKER-2b9d4e7a",
    "output": "PCT-OUTPUT-MARKER-6a1f3c8d",
    "path": "/PCT-PATH-MARKER-9e2c5b7f/home/someone",
    "person": "Pct Planted-Person",
}
WORDS = ["safer", "worse", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed"]
SCENARIOS = ["refund-simple", "refund-partial", "order-status", "address-change"]
SCRIPTED = ["sc-slow", "sc-flaky", "sc-flaky-2", "sc-costly"]
TOOLS = ["lookup_order", "check_policy", "issue_refund", "update_address"]
# No step is named as a tool is (OT87: a step's name leaves in `manifest.declared.steps`, and under `keyed`
# a tool's name must not). Each tool step says which tool it calls.
STEPS = ["greet", "find_order", "policy_check", "refund", "confirm"]
STEP_TOOL = {"find_order": "lookup_order", "policy_check": "check_policy", "refund": "issue_refund"}
assert not set(STEPS) & set(TOOLS)
OUTCOMES = {"success": "resolved", "failure": "wrong_refund", "default": "escalated"}


def utc(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def hex16(*parts: str) -> str:
    return hashlib.sha256("/".join(parts).encode()).hexdigest()[:16]


def put(rel: str, data) -> None:
    path = OUT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, (dict, list)):
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    else:
        path.write_text(data, encoding="utf-8")


# ---------------------------------------------------------------- the repo

#: Each scenario's input: the message `answer` is called on (`[entry] input_kind = "dict"`). Made up.
SCENARIO_INPUTS = {
    "refund-simple": '{ order_id = "7", wants_refund = true }',
    "refund-partial": '{ order_id = "9", wants_refund = true }',
    "order-status": '{ order_id = "7" }',
    "address-change": '{ order_id = "7", new_address = "1 Made-up Street" }',
    "sc-slow": '{ order_id = "11" }',
    "sc-flaky": '{ order_id = "12" }',
    "sc-flaky-2": '{ order_id = "13" }',
    "sc-costly": '{ order_id = "14" }',
}
#: The eight scenarios as the change library reads them, a list of tables each with an `id`, and as
#: the open harness's loader reads them, each with its `input` too.
SCENARIO_TABLES = "\n".join(f'[[scenarios]]\nid = "{s}"\ninput = {SCENARIO_INPUTS[s]}\n' for s in SCENARIOS + SCRIPTED)
#: The scenario axis: exactly the scenarios, in the file's order.
SCENARIO_AXIS = ", ".join(f'"{s}"' for s in SCENARIOS + SCRIPTED)


def poisson_toml(sweep_cap: str = "60.00", system: str = SYSTEM) -> str:
    """The setup file, `poisson.setup/2`, in the one form two readers accept (1.1.7). The change
    library (poisson-graph 0.1.0) reads `[system] name`, one `[depends.<part>]` table for each part
    with the library's own keys, the agent's table named as the system is, and the `[[scenarios]]`
    tables' ids, and nothing else. The open harness's loader reads every other table: `schema`,
    `[cap] usd`, `[entry]`, `[model]`, `[capture]`, `[[hosts]]`, each scenario's `input`,
    `[outcomes]`, `[[rule]]`, `[axes.scenario]` and `[sweep]`; it accepts and ignores `[depends]` and
    `[cloud]`. `sweep_cap` is the setup's cap, `[cap] usd`, as typed. `system` names another system
    for the folder `second/`."""
    return f'''# The setup file of the example system. Every name is made up.
schema = "poisson.setup/2"

[system]
id = "{system}"
name = "{system}"
version = "2026.11"

[entry]
kind = "call"
target = "agent.app:answer"           # agent/app.py:12
input_kind = "dict"
result_kind = "dict"

[model]
client = "openai"
requested = "gpt-4.1"                 # agent/app.py:7

[capture]
instrument = ["openai"]               # agent/app.py:8

[[hosts]]
name = "openai"
url = "https://api.openai.com/v1"
location = "header"
field = "Authorization"
format = "Bearer {{key}}"
env = "{KEY_ENV}"

[outcomes]
success = "resolved"
failure = ["wrong_refund", "escalated"]
default = "escalated"

[[rule]]
outcome = "wrong_refund"
when = "tool_not_called"              # agent/tools.py:21
value = "check_policy"
scenarios = ["refund-simple", "refund-partial"]

[[rule]]
outcome = "resolved"
when = "result_path_equals"           # agent/app.py:30
path = "closed"
value = true

[sweep]
target_id = "{system}"
t_unit = "calls"
horizon = 12
replicates = 3

[cap]
usd = {sweep_cap}

{SCENARIO_TABLES}
[axes.scenario]
type = "categorical"
values = [{SCENARIO_AXIS}]

[depends.{system}]
kind = "agent"
repo = "{system}"
paths = ["agent/app.py"]
version_from = "git"
deploys = "branch"
calls = ["orders-api", "policy-store", "notifier"]
cited = ["{system}:agent/app.py:12"]

[depends.orders-api]
kind = "service"
repo = "{system}"
paths = ["agent/tools.py"]
tools = ["lookup_order", "check_policy", "issue_refund"]
version_from = "git"
deploys = "branch"
cited = ["{system}:agent/tools.py:4"]

[depends.policy-store]
kind = "service"
repo = "{system}"
paths = ["policies/refunds.md"]
version_from = "git"
deploys = "branch"
cited = ["{system}:policies/refunds.md:1"]

[depends.notifier]
kind = "service"
repo = "cs-policies"
version_from = "git"
deploys = "branch"
cited = ["cs-policies:notify/send.py:1"]

[cloud]
send = false
tool_names = "clear"
'''


POISSON_TOML = poisson_toml()

APP_PY = '''"""The example agent. Made up."""

from agent import tools

MODEL = "gpt-4.1"
CLIENT = "openai"


def answer(message):
    """Answer one customer message."""
    order = tools.lookup_order(message)
    if message.wants_refund:
        tools.check_policy(order)
        tools.issue_refund(order)
    if message.new_address:
        tools.update_address(order, message.new_address)
    return reply(order)


def reply(order):
    return {"closed": True, "order": order}
'''

TOOLS_PY = '''"""The example agent's tools. Made up."""


def lookup_order(message):
    return {"id": message.order_id}


def check_policy(order):
    return True


def update_address(order, address):
    order["address"] = address
    return order


def issue_refund(order):
    order["refunded"] = True
    return order
'''

# `setup_pending` scene: the same file with a tool added above `issue_refund` (a change
# that alters the graph, left pending) and so `issue_refund`'s cited line moved (a
# citation-only change, applied without asking).
TOOLS_PY_PENDING = TOOLS_PY.replace(
    "def issue_refund(order):",
    "def escalate(order):\n    order[\"escalated\"] = True\n    return order\n\n\ndef issue_refund(order):",
)

BASELINE_SHA = "3f9a1c7e5b2d4a6c8e0f1b3d5a7c9e2f4b6d8a0c"   # the commit the fixture's runs state; no repo holds it
UPSTREAM = Path(__file__).resolve().parent / "upstream"   # what poisson-graph printed (build_upstream.py)
HERE_REPO = "cs-agents"
PARTS = {  # the setup file's four `[depends]` tables, and the files of this checkout each one's paths hold
    "cs-agents": ["agent/app.py"],          # the agent's own table, named as the system is (the library's rule)
    "orders-api": ["agent/tools.py"],
    "policy-store": ["policies/refunds.md"],
    "notifier": [],                         # declared in the other repo, cs-policies: no file of this checkout
}

COMMITS = [  # (days before NOW, message, files touched)
    (70, "start the agent", ["agent/app.py", "agent/tools.py", "poisson.toml", "policies/refunds.md"]),
    (45, "policy wording", ["policies/refunds.md"]),
    (28, "add address change", ["agent/app.py", "agent/tools.py"]),
    (20, "tighten refund rule", ["agent/tools.py"]),
    (9, "reply closes the order", ["agent/app.py"]),
    (3, "refund policy update", ["policies/refunds.md", "agent/tools.py"]),
]


def registration(setup_text: str) -> dict:
    return {
        "schema": "poisson.lab.registration/1",
        "here": "cs-agents",
        "repos": {"cs-policies": "{repos}/cs-policies"},
        "setup_sha256": hashlib.sha256(setup_text.encode()).hexdigest(),
        "accepted_at": utc(NOW - timedelta(days=2)),
        "written_by": "poisson-labs 0.1.0a1",
    }


def build_repo() -> dict:
    put("repo/poisson.toml", POISSON_TOML)
    put("repo/agent/__init__.py", "")
    put("repo/agent/app.py", APP_PY)
    put("repo/agent/tools.py", TOOLS_PY)
    put("repo/policies/refunds.md", "# Refunds\n\nA refund needs a policy check first. Made up.\n")
    put("repo/dot-env", f"{KEY_ENV}={MARK['key']}\n")  # materialised as repo/.env
    accepted = utc(NOW - timedelta(days=2))
    sha = hashlib.sha256(POISSON_TOML.encode()).hexdigest()
    put("repo/dot-poisson/lab/registration.json", registration(POISSON_TOML))
    put("repo/history.json", {
        "branch": "main",
        "author": {"name": "Fixture Author", "email": "fixture@example.invalid"},
        "commits": [{"at": utc(NOW - timedelta(days=d, hours=3)), "message": m, "files": f} for d, m, f in COMMITS],
    })
    window = NOW - timedelta(days=30)
    # Each declared part as the change library's map prints it: its node's id, repo and paths.
    nodes = {n["name"]: n for n in json.loads((UPSTREAM / "system_map.json").read_text(encoding="utf-8"))["nodes"]
             if n["kind"] != "scenario" and n["repo"] is not None}
    assert set(nodes) == set(PARTS), f"the library's map declares {sorted(nodes)}, the fixture {sorted(PARTS)}"
    parts = {}
    for part, files in PARTS.items():
        node = nodes[part]
        said = {"node": node["id"], "repo": node["repo"], "paths": node["paths"]}
        if node["repo"] != HERE_REPO:
            assert not files
            parts[part] = {**said, "files": [], "commits": None}
            continue
        assert node["paths"] == files, f"{part}: the library's map has the paths {node['paths']}"
        hits = [NOW - timedelta(days=d, hours=3) for d, _, f in COMMITS if set(f) & set(files)]
        recent = [t for t in hits if t >= window]
        parts[part] = {**said, "files": files, "commits": {"count": len(recent), "window_days": 30,
                                                           "last_at": utc(max(recent)) if recent else None}}
    return {"accepted_at": accepted, "setup_sha256": sha, "parts": parts}


# ---------------------------------------------------------------- Prove's documents

# Prove's `poisson-prove.diff/1` as `diff --json` prints it (Prove's `docs/artifact-format.md` and
# `docs/commands/diff.md`, as `tests/f5_words/f5_documents.py` writes it): the top level in Prove's order,
# each `by_event` panel's nineteen keys and each cell's forty-seven, the cells in Prove's order (ascending
# `config_hash`), the scenario the one axis of `config`. Since 1.2.2; until then the fixture's
# documents were a layout of their own (`rows_a`, `max_mde`, no `n_higher`, `max_mde_unchanged`,
# `events_a`, `n_a`, cell `verdict` or `q`), so the lab's words layer found nothing to word.
DIFF_EVENTS = ("resolved", "wrong_refund", "escalated")
EVENT_KIND = {"resolved": "success", "wrong_refund": "failure", "escalated": "failure"}
KINDLESS = ("higher", "lower", "mixed")          # Prove's words for an event with no declared kind
N = 3                                            # each side's conversations of a scenario: the rows' replicates
# The cells of the panel a comparison's word is about (`resolved`), for each word: scenario -> (cell word,
# events before, events after). Every other cell is unchanged, at one event a side.
MOVES = {
    "safer": {"refund-simple": ("safer", 1, 3)},
    "worse": {"refund-simple": ("worse", 3, 0), "refund-partial": ("worse", 3, 1)},
    "trade": {"refund-simple": ("worse", 3, 0), "order-status": ("safer", 1, 3)},
    "higher": {"refund-simple": ("higher", 1, 3)},
    "lower": {"refund-simple": ("lower", 3, 0)},
    "mixed": {"refund-simple": ("higher", 1, 3), "order-status": ("lower", 3, 0)},
}
LIMITS = [0.5, 0.5625, 0.625, None]              # each scenario's smallest catchable change, unchanged; the last has no room to rise


def prove_cell(scenario: str, verdict: str, before: int, after: int, mde, q: float, p: float) -> dict:
    """One cell, Prove's forty-seven keys in Prove's order. `before` and `after` are the events of
    `N` conversations a side."""
    rate_a, rate_b = round(before / N, 6), round(after / N, 6)
    rise, fall, rise_note = (mde, mde, None) if mde is not None else (None, 0.333333, "no room")
    direction = "unchanged" if verdict == "unchanged" else ("higher" if rate_b > rate_a else "lower")
    return {
        "config_hash": hex16("cell", scenario), "config": {"scenario": scenario},
        "n_a": N, "n_b": N, "events_a": before, "events_b": after, "rate_a": rate_a, "rate_b": rate_b,
        "delta": round(rate_b - rate_a, 6), "stat": 2.0 if verdict != "unchanged" else 0.0, "p": p, "q": q,
        "verdict": verdict, "mde": mde, "direction": direction, "direction_note": None, "pairs": N,
        "n01": max(after - before, 0), "n10": max(before - after, 0), "mde_note": None if mde is not None else rise_note,
        "q_holm": min(1.0, round(q * 2, 6)), "holm": verdict != "unchanged",
        "mde_rise": rise, "mde_fall": fall, "mde_rise_note": rise_note, "mde_fall_note": None,
        "mde_test": "mcnemar", "mde_basis": "test", "mde_level": 0.0125, "mde_family": 4, "mde_power": 0.8,
        "mde_anchor": "observed baseline", "mde_hr": None, "p_min": 0.25, "flaggable": True, "mde_moves_with": None,
        "mde_rise_verdict": rise, "mde_fall_verdict": fall, "competing_shift": None,
        "ci_lo": round(rate_b - rate_a - 0.4, 6), "ci_hi": round(rate_b - rate_a + 0.4, 6), "ci_level": 0.9875, "ci_method": "tango",
        "share_a": {"value": rate_a, "lo": 0.0, "hi": 1.0, "level": 0.95, "method": "wilson"}, "share_a_differs": False,
        "share_b": {"value": rate_b, "lo": 0.0, "hi": 1.0, "level": 0.95, "method": "wilson"}, "share_b_differs": False,
    }


def prove_panel(event: str, cells: list, kind) -> dict:
    """`by_event.<event>`: Prove's nineteen keys, the counts counted from the cells as Prove counts
    them; a kindless event has `null` for the kinded counts."""
    cells = sorted(cells, key=lambda c: c["config_hash"])
    words = [c["verdict"] for c in cells]
    higher = sum(1 for c in cells if c["verdict"] != "unchanged" and c["rate_b"] > c["rate_a"])
    lower = sum(1 for c in cells if c["verdict"] != "unchanged" and c["rate_b"] < c["rate_a"])
    held = [c["mde"] for c in cells if c["verdict"] == "unchanged" and c["mde"] is not None]
    widest = max(held, default=None)
    return {
        "event": event, "n_safer": None if kind is None else words.count("safer"),
        "n_worse": None if kind is None else words.count("worse"), "n_unchanged": words.count("unchanged"),
        "max_mde": max((c["mde"] for c in cells if c["mde"] is not None), default=None),
        "max_mde_unchanged": widest,
        "max_mde_unchanged_cell": next((c["config_hash"] for c in cells if c["verdict"] == "unchanged" and c["mde"] == widest), None),
        "cause_specific": False, "kind": kind, "n_higher": higher, "n_lower": lower,
        "n_holm_higher": higher, "n_holm_lower": lower,
        "n_holm_safer": None if kind is None else words.count("safer"),
        "n_holm_worse": None if kind is None else words.count("worse"),
        "n_unflaggable": 0, "together_needed": None, "replicates_for_lone_flag": None, "cells": cells,
    }


def diff(n: int, verdict: str, schema: str = "poisson-prove.diff/1") -> dict:
    sentence = {
        "safer": "The change made wrong_refund less likely in 1 of 4 scenarios and no more likely in any.",
        "worse": "The change made wrong_refund more likely in 2 of 4 scenarios.",
        "trade": "The change made wrong_refund less likely in 1 scenario and escalated more likely in 1.",
        "no significant change": "No scenario moved by more than this comparison could catch.",
        "too small to tell": "This comparison had too few conversations to tell.",
        "higher": "resolved was higher in 1 of 4 scenarios.",
        "lower": "resolved was lower in 1 of 4 scenarios.",
        "mixed": "Scenarios moved in both directions.",
    }.get(verdict, "The change was better in 3 of 4 scenarios.")
    kindless = verdict in KINDLESS
    widen = 0.3 if verdict == "too small to tell" else 0.0
    panels = {}
    for event in DIFF_EVENTS:
        moves = MOVES.get(verdict, {}) if event == "resolved" else {}
        cells = []
        for i, scenario in enumerate(SCENARIOS):
            word, before, after = moves.get(scenario, ("unchanged", 1, 1))
            mde = None if LIMITS[i] is None else round(LIMITS[i] + widen + n / 1000, 6)
            moved = word != "unchanged"
            cells.append(prove_cell(scenario, word, before, after, 0.5 if moved else mde, 0.03 if moved else 0.62, 0.008 if moved else 0.41))
        panels[event] = prove_panel(event, cells, None if kindless else EVENT_KIND[event])
    moved = sum(1 for c in panels["resolved"]["cells"] if c["verdict"] != "unchanged")
    return {
        "schema": schema, "verdict": verdict, "sentence": f"{sentence} (comparison {n})",
        "method": "mcnemar_bh", "method_chosen": "default", "seed_identity_match": True, "unpaired_analysis": False,
        "q": 0.05, "t_unit": "tool_calls", "horizon": 12.0,
        "n_tests": sum(len(p["cells"]) for p in panels.values()), "n_not_comparable": 0,
        "dropped_a": 0, "dropped_b": 0, "truncated": 0, "inferred": False, "non_event": None,
        "events": list(DIFF_EVENTS), "by_event": panels, "trades": [], "coverage": [], "intervals": [],
        "interval_level": 0.9875, "interval_rule": "benjamini-yekutieli", "threshold": 0.2, "threshold_source": "recorded",
        "comparison_verdict": verdict, "flag_rule": "benjamini-hochberg", "verdict_rule": "holm",
        "peeking": [], "errors_differ": [], "headline": f"resolved: {moved} of {len(SCENARIOS)} scenarios moved", "next": [],
    }


#: Prove 0.5.0's words for a method, in a check's sentence (poisson_prove/core/_ops.py, METHOD_WORDS).
METHOD_WORDS = {"mcnemar_bh": "paired test on shared seeds", "fisher_bh": "two separate samples", "logrank_bh": "time to the event"}


def check_of(doc: dict, fail_on: str) -> dict:
    """Prove 0.5.0's `check/1` for a comparison, made from its `diff/1` as Prove makes it
    (`poisson_prove/core/_ops.py`, `check`; `diff.py`, `MultiDiffResult.check`), 1.2.3: the gate's
    head (`schema`, `verdict` `passed` or `failed`, `sentence`, `passed`, `fail_on`), then the
    comparison's own body, less what only `diff` prints (`omnibus`, `tree`), with a `next` of its
    own. The gate fails on a condition counted (`holm`) whose direction `fail_on` names: under
    `worse` a cell judged worse, under `higher` a rate that rose. Checked key for key against
    real poisson-prove 0.5.0's `check --json` on the fixture's own rows."""
    parts, failing = [], []
    for event in doc["events"]:
        panel = doc["by_event"][event]
        (up, n_up), (down, n_down) = (("higher", panel["n_higher"]), ("lower", panel["n_lower"])) if panel["kind"] is None \
            else (("worse", panel["n_worse"]), ("safer", panel["n_safer"]))
        parts.append(f"{event}: {int(n_up or 0):,} {up}, {int(n_down or 0):,} {down} in {len(panel['cells']):,} conditions")
    for event in doc["events"]:
        for cell in doc["by_event"][event]["cells"]:
            if cell["direction"] == "unchanged" or not cell.get("holm", True):
                continue
            if (fail_on == "worse" and cell["verdict"] == "worse") or fail_on in ("any", cell["direction"]):
                condition = " · ".join(f"{key} {value}" for key, value in cell["config"].items())
                if condition not in failing:
                    failing.append(condition)
    tail = f"; failed in {', '.join(failing)}" if failing else ""
    passed = not failing
    body = {k: v for k, v in doc.items() if k not in ("schema", "verdict", "sentence", "omnibus", "tree", "next")}
    return {"schema": "poisson-prove.check/1", "verdict": "passed" if passed else "failed",
            "sentence": f"{'; '.join(parts)}; fail on {fail_on}{tail} ({METHOD_WORDS[doc['method']]})",
            "passed": passed, "fail_on": fail_on, **body, "next": []}


def build_prove() -> dict:
    runs, comparisons = [], []
    base_at = NOW - timedelta(days=14)
    commit = {"sha": BASELINE_SHA, "branch": "main", "dirty": False}

    def run_entry(number, name, at, episodes):
        """One entry of `runs/1`, Prove 0.5.0's eleven keys in Prove's order. Prove lists a run's rows and
        says nothing of what they captured, what the run cost or which model it called: the capture is
        the rows' own spans, and the manifest's `captured` and `cost_usd` are the fixture's."""
        return {"number": number, "run_id": "prove-run-" + name.removeprefix(SYSTEM + "-"), "run_name": name,
                "status": "complete", "backend": "local", "target_id": SYSTEM, "t_unit": "tool_calls",
                "rows": episodes, "no_outcome": 0, "created_at": utc(at), "poisson_prove_version": "0.5.0"}

    entries = [(f"{SYSTEM}-smoke-1", "smoke", base_at - timedelta(hours=2), 2, 0.04, False),
               (f"{SYSTEM}-base-1", "baseline", base_at, 12, 0.48, True)]
    roles = {9: "worse", 10: "schema_2", 11: "bad_word", 12: "model_swap"}
    for n in range(1, 13):
        at = NOW - timedelta(days=13 - n, hours=1)
        entries.append((f"{SYSTEM}-arm-{n}", "arm", at, 12, 0.48 + n / 100, n == 12))
        if n == 9:
            verdict = "worse"
        elif n == 11:
            verdict = "better"  # outside the eight (OT38)
        else:
            verdict = [w for w in WORDS if w != "worse"][(n - 1) % 7]
        doc = diff(n, verdict, "poisson-prove.diff/2" if n == 10 else "poisson-prove.diff/1")
        put(f"prove/comparisons/{SYSTEM}-compare-{n}/diff.json", doc)
        # Since 1.2.3, Prove 0.5.0's own check/1, made from
        # the comparison's diff as Prove makes it. An event with no kind cannot be gated on
        # `worse` (Prove refuses, and offers `--fail-on higher`), so those comparisons gate on `higher`.
        kindless = any(doc["by_event"][event]["kind"] is None for event in doc["events"])
        put(f"prove/comparisons/{SYSTEM}-compare-{n}/check.json", check_of(doc, "higher" if kindless else "worse"))
        arm = {"kind": "model", "ref": None, "model": "gpt-4.1-mini"} if n == 12 else {"kind": "working_tree", "ref": None, "model": None}
        comparisons.append({
            "name": f"{SYSTEM}-compare-{n}", "tool_id": f"prove-diff-{n}", "created_at": utc(at + timedelta(minutes=20)),
            "role": roles.get(n), "before": f"{SYSTEM}-base-1", "after": f"{SYSTEM}-arm-{n}",
            "label": f"change {n}", "files": ["agent/tools.py"] if n % 2 else ["agent/app.py"], "arm": arm,
            "diff": f"prove/comparisons/{SYSTEM}-compare-{n}/diff.json",
            "check": f"prove/comparisons/{SYSTEM}-compare-{n}/check.json",
            "schema": doc["schema"], "verdict": verdict, "sentence": doc["sentence"],
            "read": n not in (10, 11),
            # A Prove `diff` of the family a backend reads, at a higher major: `tool_too_new`.
            "not_read": {"reason": "tool_too_new", "found": "poisson-prove.diff/2"} if n == 10
            else {"reason": "verdict_word", "found": "better"} if n == 11 else None,
        })
    # Prove numbers its runs from the newest, 1 first.
    prove_runs = {"schema": "poisson-prove.runs/1", "verdict": "ok", "sentence": f"{len(entries)} runs in store", "store": "store",
                  "runs": [run_entry(len(entries) - i, e[0], e[2], e[3]) for i, e in enumerate(entries)], "next": []}
    put("prove/runs.json", prove_runs)
    # Prove's `sweep/1` as `sweep --json` prints it (1.2.8): a plan (`--dry-run`) and the baseline's finished
    # sweep. The size is `plan.rollouts`, the price `cost.total_usd`; a finished sweep of 0.6.0 carries the
    # run's own rates under `baseline.by_event.<event>.cells`.
    family = len(SCENARIOS) * len(DIFF_EVENTS)
    level = 0.05 / family
    design = lambda test: {"mde": 0.5, "base_rate": 0.333333, "direction": "rise", "test": test, "level": level, "family": family,
                           "conditions": len(SCENARIOS), "events": len(DIFF_EVENTS), "q": 0.05, "power": 0.8, "flaggable": True}
    plan = {"rollouts": 12, "cells": len(SCENARIOS), "replicates": N, "backend": "local", "target": "poisson_labs.harness:rollout",
            "cost": "$0.48 (prove.toml declares $0.04 a rollout; this machine adds nothing)",
            "lines": ["target  poisson_labs.harness:rollout (imports, takes cfg and seed)",
                      "outcomes  failures: wrong_refund, escalated; successes: resolved",
                      f"Sweep: 1 axis \u00b7 {len(SCENARIOS)} cells \u00b7 N={N} \u2192 12 rollouts",
                      f"Backend: local \u00b7 target: {SYSTEM} \u00b7 t_unit: tool_calls",
                      "Cost: $0.48 (prove.toml declares $0.04 a rollout; this machine adds nothing)"]}
    # Prove's `cost` object (`poisson_prove._cost.document`): a plan's estimate is its `total_usd`. `cap_usd` is
    # the `compare` plan's.
    cost = {"compute_usd": 0.0, "agent_usd_per_rollout": 0.04, "agent_usd": 0.48, "agent_basis": "spec", "total_usd": 0.48}
    put("prove/sweep.json", {
        "schema": "poisson-prove.sweep/1", "verdict": "plan",
        "sentence": f"12 rollouts of {SYSTEM}: {len(SCENARIOS)} cells x {N} replicates on local, $0.48",
        "run_id": "prove-run-plan", "run_name": f"{SYSTEM} plan", "plan": plan, "cost": {**cost, "cap_usd": 5.0},
        "design_mde": design("fisher"), "design_paired": design("mcnemar"), "next": []})
    # The baseline's own rows, counted as `build_rows` writes them: conversation k of the run ends at step k mod the steps.
    ends = [(k + 1) % len(STEPS) for k in range(len(SCENARIOS) * N)]
    said = [OUTCOMES["success"] if end == len(STEPS) - 1 else (OUTCOMES["failure"] if end == 3 else OUTCOMES["default"]) for end in ends]
    by_name = {name: said.count(name) for name in sorted(DIFF_EVENTS)}
    events_of = lambda event, i: said[i * N:(i + 1) * N].count(event)
    base_cells = lambda event: sorted(({
        "config_hash": hex16("cell", s), "config": {"scenario": s}, "n": N, "n_events": events_of(event, i),
        "rate": round(events_of(event, i) / N, 6), "mde_rise": LIMITS[i], "mde_fall": LIMITS[i] if LIMITS[i] is not None else 0.333333,
        "mde_rise_note": None if LIMITS[i] is not None else "no room", "mde_fall_note": None}
        for i, s in enumerate(SCENARIOS)), key=lambda c: c["config_hash"])
    put("prove/baseline.json", {
        "schema": "poisson-prove.sweep/1", "verdict": "done",
        "sentence": f'12 rollouts in run "{SYSTEM}-base-1" (complete) in 1.5 s',
        "run_id": "prove-run-base-1", "run_name": f"{SYSTEM}-base-1", "plan": plan, "cost": {**cost, "cap_usd": None},
        "run_salt": hex16("salt", "base-1"), "target_file": "agent/app.py",
        "design_mde": design("fisher"), "design_paired": design("mcnemar"),
        "status": "complete", "rows": 12, "with_outcome": 12, "no_outcome": 0, "timed_out": 0, "wall_time_s": 1.5, "stopped_by": None,
        "outcomes": {"by_name": by_name, "successes": by_name["resolved"], "failures": by_name["wrong_refund"] + by_name["escalated"]},
        "baseline": {"events": list(DIFF_EVENTS), "horizon": 12.0, "test": "mcnemar", "q": 0.05, "power": 0.8, "family": family,
                     "level": level,
                     "by_event": {event: {"kind": EVENT_KIND[event], "cells": base_cells(event)} for event in DIFF_EVENTS}},
        "next": [f"poisson-prove sweep --pair-with {SYSTEM}-base-1"]})
    for name, role, at, episodes, cost, captured in entries:
        runs.append({"name": name, "role": role, "tool_id": "prove-run-" + name.removeprefix(SYSTEM + "-"),
                     "created_at": utc(at), "episodes": episodes, "cost_usd": f"{Decimal(str(cost)):.2f}",
                     "captured": captured, "commit": commit, "started": None,
                     "rows": f"capture/{name}/rows.json" if role != "smoke" else None,
                     "where": f"trace/where/{name}.json" if captured else None})
    return {"runs": runs, "comparisons": comparisons,
            "baseline": {"name": f"{SYSTEM}-base-1", "document": "prove/baseline.json", "commit": commit,
                         "comparisons": [c["name"] for c in comparisons]},
            "documents": {"runs": "prove/runs.json", "sweep": "prove/sweep.json"}}


# ---------------------------------------------------------------- rows, spans, content, Trace

# Trace's `where/1` and `compare/1` are the real tool's own (since 1.2.5): `tools/build_trace.py` writes
# the captured runs into a real Prove store and keeps what `poisson-trace` prints under `tools/trace/`, and
# this script copies each document, adding only the planted underscore keys after Trace's own keys. Nothing
# may read an underscore key (KT13, OT82); every other key and value is as printed. A run's `timings` in the
# named form, with each conversation's `parents`, is still worked out here from the fixture's own rows (1.2.2):
# a step is a leaf span, in start order, counted from 1.
TRACE_EVENTS = ("escalated", "wrong_refund")
TRACE_MADE = Path(__file__).resolve().parent / "trace"
MS_NS = 1_000_000


def _leaves(row: dict) -> list:
    parents = {s["parent"] for s in row["spans"] if s["parent"] is not None}
    return sorted((s for s in row["spans"] if s["id"] not in parents), key=lambda s: (s["start_ms"], s["id"]))


def trace_printed(rel: str) -> dict:
    """One document `tools/build_trace.py` kept, as the real tool printed it."""
    doc = json.loads((TRACE_MADE / rel).read_text(encoding="utf-8"))
    assert not [k for k in doc if k.startswith("_")], f"{rel}: Trace printed an underscore key of its own"
    return doc


def trace_where(run: str) -> dict:
    doc = trace_printed(f"where/{run}.json")
    return {**doc, "_timed_out": 1, "_half_step": 2.5, "_last_step": 4, "_reached": [s["reached"] for s in doc["steps"]],
            "_how": "kaplan-meier"}


def trace_item(row: dict) -> dict:
    """One conversation of `timings`: its seven keys, each step's seven and each parent's five."""
    steps = _leaves(row)
    ids = {s["id"] for s in steps}
    parents = sorted((s for s in row["spans"] if s["id"] not in ids), key=lambda s: (s["start_ms"], s["id"]))
    died = row["outcome"] in TRACE_EVENTS
    return {
        "config_hash": hex16("cell", row["scenario"]), "seed": row["seed"], "replicate_index": row["replicate"],
        "end": "died" if died else "ended", "cause": steps[-1]["name"] if died else None,
        "steps": [{"step": i + 1, "offset_ns": s["start_ms"] * MS_NS, "duration_ns": s["duration_ms"] * MS_NS, "kind": s["kind"],
                   "label": s["name"], "span_id": s["id"], "parent_id": s["parent"]} for i, s in enumerate(steps)],
        "parents": [{"span_id": s["id"], "parent_id": s["parent"], "kind": s["kind"], "offset_ns": s["start_ms"] * MS_NS,
                     "duration_ns": s["duration_ms"] * MS_NS} for s in parents],
    }


def trace_timings(rows: list) -> dict:
    """The run's `timings` in the named form, every conversation asked (`--timings-of` each
    `HASH:REPLICATE`), in Trace's order."""
    items = sorted((trace_item(r) for r in rows), key=lambda i: (i["config_hash"], i["replicate_index"]))
    return {"most_steps": None, "conversations": len(rows), "listed": len(items), "no_end": 0, "parents_no_end": 0, "no_tree": 0,
            "asked": [{"config_hash": i["config_hash"], "replicate_index": i["replicate_index"]} for i in items],
            "not_listed": [], "items": items}


def trace_compare(comparison: str) -> dict:
    return {**trace_printed(f"compare/{comparison}.json"), "_how": "log-rank", "_p": 0.21}


def build_rows() -> dict:
    out = {}
    plan = {  # run -> (captured, seeds per scenario)
        f"{SYSTEM}-base-1": (True, {s: [101, 102, 103] for s in SCENARIOS}),
        f"{SYSTEM}-arm-12": (True, {**{s: [101, 102, 103] for s in SCENARIOS}, "order-status": [101, 102, 104]}),
        # Every other arm has rows and no capture, so a result record of any comparison has rows on both sides (FT96).
        **{f"{SYSTEM}-arm-{n}": (False, {s: [101, 102, 103] for s in SCENARIOS}) for n in range(1, 12)},
    }
    for run, (captured, seeds) in plan.items():
        rows, counts = [], {s: {"reached": 0, "ended_here": 0} for s in STEPS}
        k = 0
        for sc in SCENARIOS:
            for rep, seed in enumerate(seeds[sc]):
                k += 1
                arm = run.endswith("arm-12")
                end = (k + (2 if arm else 0)) % len(STEPS)
                outcome = OUTCOMES["success"] if end == len(STEPS) - 1 else (OUTCOMES["failure"] if end == 3 else OUTCOMES["default"])
                error = "TimeoutError" if end == 1 else None
                called = [STEP_TOOL[s] for s in STEPS[: end + 1] if s in STEP_TOOL]
                row = {"tool_id": f"ep-{run.removeprefix(SYSTEM + '-')}-{k:02d}", "scenario": sc, "replicate": rep,
                       "seed": seed, "outcome": outcome, "ended_at": STEPS[end], "tools_called": called,
                       "rule": 0 if outcome == OUTCOMES["failure"] else 1 if outcome == OUTCOMES["success"] else None,
                       "error_type": error, "cost_usd": f"0.0{4 + (k % 3)}"}
                if captured:
                    row["steps"] = [{"name": s, "kind": "tool" if s in STEP_TOOL else "llm"} for s in STEPS[: end + 1]]
                    spans, t = [{"id": f"s{k}-0", "parent": None, "kind": "agent", "name": "answer", "start_ms": 0,
                                 "duration_ms": 400 * (end + 1) + 20, "status": "error" if error else "ok", "error_type": error}], 10
                    for i, s in enumerate(STEPS[: end + 1]):
                        last = i == end
                        spans.append({"id": f"s{k}-{i + 1}", "parent": f"s{k}-0", "kind": "tool" if s in STEP_TOOL else "llm",
                                      "name": s, "start_ms": t, "duration_ms": 350 + 7 * i,
                                      "status": "error" if (last and error) else "ok",
                                      "error_type": error if last else None})
                        t += 400
                    row["spans"] = spans
                    row["content"] = {"prompts": [f"{MARK['prompt']} customer asks about {sc} seed {seed}"],
                                      "outputs": [f"{MARK['output']} agent answers {sc} seed {seed} " + "x" * 300,
                                                  f"{MARK['output']} file at {MARK['path']}/notes.txt"],
                                      "error_message": f"{MARK['output']} upstream timed out" if error else None}
                    for i, s in enumerate(STEPS[: end + 1]):
                        counts[s]["reached"] += 1
                    counts[STEPS[end]]["ended_here"] += 1
                else:
                    row["steps"] = None
                    row["spans"] = None
                    row["content"] = None
                rows.append(row)
        put(f"capture/{run}/rows.json", {"run": run, "captured": captured, "rows": rows})
        out[run] = {"captured": captured, "rows": len(rows),
                    "steps": [{"step": i, "name": s, **counts[s]} for i, s in enumerate(STEPS)] if captured else None}
        if captured:
            put(f"trace/where/{run}.json", trace_where(run))
            put(f"trace/timings/{run}.json", trace_timings(rows))
    put(f"trace/compare/{SYSTEM}-compare-12.json", trace_compare(f"{SYSTEM}-compare-12"))
    return out


# ---------------------------------------------------------------- the map and downstream

def build_upstream(parts: dict) -> dict:
    """The change library's own documents for this fixture, copied as `tools/build_upstream.py`
    kept them: the map and `declared` as printed inside an envelope, and each envelope as
    `to_json` printed it, byte for byte. Nothing here is made up, and nothing is reshaped."""
    for name in ("system_map.json", "declared.json"):
        put(f"upstream/{name}", (UPSTREAM / name).read_text(encoding="utf-8"))
    requests = json.loads((UPSTREAM / "requests.json").read_text(encoding="utf-8"))
    # The working-tree question is asked from the baseline's commit. The fixture's
    # runs state a commit no repo holds, so the envelope was printed for a commit the fixture's
    # own repo does hold (its tip five days before the clock); the request keeps the baseline's.
    requests["working_tree"]["since"] = BASELINE_SHA
    cases = []
    for case in ("node", "node_kind", "files", "files_unmatched", "working_tree", "pull_request"):
        put(f"upstream/downstream/{case}.json", (UPSTREAM / "downstream" / f"{case}.json").read_text(encoding="utf-8"))
        cases.append({"case": case, "request": requests[case], "envelope": f"upstream/downstream/{case}.json"})
    refusals = [
        {"case": "partial_clone", "scene": "partial_clone", "request": {"ask": "pull_request", "base": "main", "head": "HEAD", "repo": "cs-agents"}, "reason": "partial_clone"},
        {"case": "layer_not_own", "scene": "layer_not_own", "request": {"ask": "node", "node": "orders-api"}, "reason": "folder_not_own"},
        {"case": "unknown_checkout", "scene": "unknown_checkout", "request": {"ask": "working_tree"}, "reason": "repo_unknown"},
    ]
    return {"map": "upstream/system_map.json", "declared": "upstream/declared.json", "cases": cases, "refusals": refusals}


# ---------------------------------------------------------------- money

BASE_CAPS = {"tenant": "100.00", "sweep_cap": "60.00", "triggers": {"ci": "5.00", "cron": "5.00", "change": "10.00"}}
PLANTED = {  # gateway runs a runner test registers; their lines are in the ledger before they exist
    "ca-ref-whole": {"usd": ["0.40", "0.45", "0.35"], "episodes": 8},
    "ca-spoiled": {"usd": ["0.50", "0.30"], "episodes": 8},
    "ca-lost": {"usd": ["0.40"], "episodes": 4},
    "ca-unended": {"usd": ["0.10", "0.20"], "episodes": 4},
}


def caps_toml(c: dict) -> str:
    out = "# The caps of the fixture's one tenant and one project. Money strings.\n"
    if c.get("tenant"):
        out += f'[tenant]\nusd = "{c["tenant"]}"\n\n'
    if c.get("sweep_cap"):
        out += f'[setup]\nsweep_cap_usd = "{c["sweep_cap"]}"\n\n'
    for k, v in c.get("triggers", {}).items():
        out += f'[projects.{SYSTEM}.triggers.{k}]\nusd = "{v}"\nsince = "{utc(NOW.replace(day=1, hour=0, minute=0))}"\n\n'
    return out


def ledger_lines(extra=()) -> list:
    lines = []

    def line(at, run, trigger, usd, project=SYSTEM):
        lines.append({"ts": utc(at), "project": project, "trigger": trigger, "run": run, "cost_usd": usd})

    for i in range(10):
        line(NOW - timedelta(days=10 - i, hours=2), f"gw-manual-{i + 1}", "manual", "2.00")
    line(NOW - timedelta(days=6), "gw-ci-1", "ci", "0.75")
    line(NOW - timedelta(days=5), "gw-ci-2", "ci", "0.75")
    line(NOW - timedelta(days=4), "gw-cron-1", "cron", "1.25")
    line(NOW - timedelta(days=3), "gw-cron-2", "cron", "1.00")
    # Before this month: in no spend and no total. It is large enough that a backend that counts every
    # line is left less under the tenant than under the change trigger, and so answers FT18 otherwise.
    line(NOW - timedelta(days=20), "gw-cron-old", "cron", "25.00")
    line(NOW - timedelta(days=2), "gw-other-1", "cron", "3.33", "other-project")  # another project's
    line(NOW - timedelta(days=1), None, "manual", "0.11")                    # a line with no run
    for run, spec in PLANTED.items():
        for j, usd in enumerate(spec["usd"]):
            line(NOW - timedelta(hours=5 - j), run, "change", usd)
    for at, run, trigger, usd in extra:
        line(at, run, trigger, usd)
    return lines


def write_ledger(rel: str, extra=()) -> None:
    put(rel, "".join(json.dumps(l) + "\n" for l in ledger_lines(extra)))


def build_money() -> dict:
    put("caps.toml", caps_toml(BASE_CAPS))
    write_ledger("ledger.jsonl")
    put("prices.toml", '# The price table. Money strings per million tokens.\nversion = "2026-11-01"\n\n'
        '[[rows]]\nname = "gpt-4.1"\nprovider = "openai"\ninput_usd = "2.00"\noutput_usd = "8.00"\n\n'
        '[[rows]]\nname = "gpt-4.1-mini"\nprovider = "openai"\ninput_usd = "0.40"\noutput_usd = "1.60"\n')
    scenes = {}

    def scene(name, about, caps=None, extra=None, flags=None, more_files=()):
        files, committed = list(more_files), []
        if caps is not None:
            put(f"scenes/{name}/caps.toml", caps_toml(caps))
            files.append("caps.toml")
            if caps.get("sweep_cap") != BASE_CAPS["sweep_cap"]:
                # "The setup's cap" is one cap: the setup file says the same as caps.toml, the
                # registration holds that file's digest, and the file is committed as it stands.
                text = poisson_toml(caps["sweep_cap"])
                put(f"scenes/{name}/repo/poisson.toml", text)
                put(f"scenes/{name}/repo/dot-poisson/lab/registration.json", registration(text))
                files += ["repo/poisson.toml", "repo/dot-poisson/lab/registration.json"]
                committed.append("repo/poisson.toml")
        if extra is not None:
            write_ledger(f"scenes/{name}/ledger.jsonl", extra)
            files.append("ledger.jsonl")
        scenes[name] = {"about": about, "files": files, "committed": committed, "flags": flags or {}, "caps": caps or BASE_CAPS,
                        "ledger": f"scenes/{name}/ledger.jsonl" if extra is not None else "ledger.jsonl"}

    def with_(**changes):
        c = json.loads(json.dumps(BASE_CAPS))
        for k, v in changes.items():
            if k in ("tenant", "sweep_cap"):
                c[k] = v
            elif v is None:
                c["triggers"].pop(k, None)
            else:
                c["triggers"][k] = v
        return c

    scene("no_change_cap", "the change trigger has no cap (FT16, FT20)", with_(change=None))
    scene("tenant_smaller", "what is left under the tenant is the smaller (FT18)", with_(sweep_cap="35.00"))
    scene("bound_cap", "an arm's ceiling is bound by the setup's cap (FT23)", with_(sweep_cap="30.50"))
    scene("bound_trigger_cap", "an arm's ceiling is bound by what is left of the change cap (FT23)", with_(change="0.75"))
    scene("nothing_left", "the change cap is used up once `ca-unended` is registered (FT27)", with_(change="0.30"))
    scene("no_cron_cap", "the cron trigger has no cap (FT51)", with_(cron=None))
    scene("cron_over_cap", "nothing is left of the cron cap (FT53)", with_(cron="2.25"))
    refused = {"ts": utc(NOW - timedelta(days=1, hours=4)), "project": SYSTEM, "trigger": "ci",
               "pr": {"number": 9, "repo": "cs-agents"}, "refused": "trigger_cap",
               "sentence": "Pull request 9 was not checked: its estimate of $1.20 is more than the $0.00 left of this month's pull-request cap.",
               "estimate_usd": "1.20", "remaining_usd": "0.00", "cap_usd": "1.50"}
    put("scenes/ci_refused/audits/ci.jsonl", json.dumps(refused) + "\n")
    scene("ci_refused", "nothing is left of the ci cap, and the ci audit holds one check the cap refused, planted in "
          "`audits/ci.jsonl` (FT61)", with_(ci="1.50"), more_files=["audits/ci.jsonl"], flags={"audit": {"ci": [refused]}})
    scene("lease_lapse", "a ledger line for `ca-quiet` twelve hours after the clock's start (FT32)",
          extra=[(NOW + timedelta(hours=12), "ca-quiet", "change", "0.05")])
    return {"caps": "caps.toml", "ledger": "ledger.jsonl", "prices": "prices.toml", "base_caps": BASE_CAPS,
            "planted": {k: {"usd": v["usd"], "episodes": v["episodes"]} for k, v in PLANTED.items()}
            | {"ca-quiet": {"usd": ["0.05"], "episodes": 4, "scene": "lease_lapse", "at": utc(NOW + timedelta(hours=12))}},
            "month": {"from": utc(NOW.replace(day=1, hour=0, minute=0, second=0)),
                      "until": utc((NOW.replace(day=1, hour=0, minute=0, second=0) + timedelta(days=32)).replace(day=1)),
                      "about": "Spend and the ledger's whole total count the lines timed in this calendar month, in UTC."},
            "lease_hours": 12, "quiet_minutes": 30, "scenes": scenes}


# ---------------------------------------------------------------- the script for $0 runs

def build_script() -> dict:
    put("script/upstream.json", {
        "about": "How the loader's $0 stand-in for the model behaves, per scenario. No key, no model call. A scenario with "
                 "`through_gateway` sends each conversation's one call through the backend's own gateway, where the backend has one, "
                 "to the loader's stand-in provider, which answers at the scenario's `cost_usd` and calls no model (1.2.2). Only a "
                 "sweep whose every scenario is so marked does this: a sweep of the setup's whole list runs as before.",
        "default": {"outcome": "resolved", "cost_usd": "0.04", "delay_ms": 0, "failure": None},
        "scenarios": {
            "sc-slow": {"outcome": "resolved", "cost_usd": "0.04", "delay_ms": 1500, "failure": None,
                        "about": "each conversation takes 1.5 seconds, so a job can be stopped part way (OT32)"},
            "sc-flaky": {"outcome": "resolved", "cost_usd": "0.04", "delay_ms": 0,
                         "failure": {"every": 3, "kinds": ["rate_limit", "network"]},
                         "about": "every third conversation fails for a reason that is not the agent's, by turns a rate limit and a network "
                                  "failure, counted over the job's conversations in the order they start; a failed one is not tried again (OT34)"},
            "sc-flaky-2": {"outcome": "resolved", "cost_usd": "0.04", "delay_ms": 0,
                           "failure": {"every": 3, "kinds": ["rate_limit", "network"]},
                           "about": "as sc-flaky, so the `flaky` plan runs enough conversations for two failures (OT34)"},
            "sc-costly": {"outcome": "resolved", "cost_usd": "0.50", "delay_ms": 0, "failure": None, "through_gateway": True,
                          "about": "each conversation costs far more than its estimate, so a run reaches its cap (OT31, OT110); its "
                                   "call passes the backend's gateway, which holds the cap and stops the run (1.2.2)"},
        },
        "per_scenario_outcomes": {"refund-partial": ["resolved", "wrong_refund", "resolved"],
                                  "order-status": ["resolved", "resolved", "escalated"]}})
    put("script/wording.json", {
        "about": "What the loader's stand-in wording model says under each wording scene (OT70, OT71).",
        "faithful": "copies the tool's sentence, changing no number, bound or verdict word",
        "unfaithful": {"appends": " That is a 97.5% improvement and clearly safer."},
        "adds_number": {"appends": " That is a 97.5% improvement."},
        "adds_word": {"appends": " That is clearly safer."}})
    plans = {
        "compare": {"kind": "compare", "scenarios": ["refund-simple", "order-status"], "where": "this_machine", "cap_usd": "5.00"},
        "baseline": {"kind": "baseline", "scenarios": ["refund-simple"], "where": "this_machine", "cap_usd": "5.00"},
        "smoke": {"kind": "smoke", "where": "this_machine", "cap_usd": "1.00"},
        "model_swap": {"kind": "compare", "arm": {"kind": "model", "model": "gpt-4.1-mini"}, "scenarios": ["refund-simple"],
                       "where": "this_machine", "cap_usd": "5.00"},
        "over_cap": {"kind": "compare", "scenarios": SCENARIOS, "where": "this_machine", "cap_usd": "0.000001"},
        "reaches_cap": {"kind": "compare", "scenarios": ["sc-costly"], "where": "this_machine", "cap_usd": "1.00"},
        "slow": {"kind": "compare", "scenarios": ["sc-slow"], "where": "this_machine", "cap_usd": "5.00"},
        "flaky": {"kind": "compare", "scenarios": ["sc-flaky", "sc-flaky-2"], "where": "this_machine", "cap_usd": "5.00"},
        "hosted": {"kind": "compare", "scenarios": ["refund-simple"], "where": "hosted", "cap_usd": "5.00"},
        "cheapest": {"kind": "compare", "scenarios": ["refund-simple"], "where": "cheapest", "cap_usd": "5.00"},
        "onboard": {"kind": "onboard", "where": "this_machine", "cap_usd": "1.00"},
    }
    return {"upstream": "script/upstream.json", "wording": "script/wording.json", "plans": plans}


# ---------------------------------------------------------------- scenes that change the repo or the process

def repo_scenes() -> dict:
    put("scenes/setup_pending/repo/agent/tools.py", TOOLS_PY_PENDING)
    put("scenes/setup_pending/repo/agent/app.py", APP_PY.replace(
        "    return reply(order)", "    if message.angry:\n        tools.escalate(order)\n    return reply(order)"))
    # The key is not set anywhere, and its value is in a file the backend reads, in a line that is a comment:
    # so "never its value" has a value to look for (OT26).
    put("scenes/no_key/repo/dot-env", f"# no key here\n# {KEY_ENV}={MARK['key']}\n")
    put("scenes/layer_not_own/repo/dot-poisson/upstream/someone-elses.txt", "not the run layer's own file\n")
    put("scenes/unknown_checkout/repo/dot-poisson/lab/registration.json", {
        "schema": "poisson.lab.registration/1", "here": None, "repos": {},
        "setup_sha256": None, "accepted_at": None, "written_by": "poisson-labs 0.1.0a1"})
    plain = lambda about, files=(), **flags: {"about": about, "files": list(files), "flags": flags}
    return {
        "base": plain("the fixture as it stands"),
        "setup_pending": plain("the repo changed since the setup was accepted: two pending changes that alter the graph "
                               "(a tool added in agent/tools.py, a call to it added in agent/app.py) and one "
                               "citation-only change (a cited line moved) (OT56, OT57, OT58)",
                               ["repo/agent/tools.py", "repo/agent/app.py"], pending=2, applied=1, moved={"file": "agent/tools.py", "from": 21, "to": 26}),
        "no_key": plain("the model key is set nowhere: not in a variable, not in the keychain stand-in or the key file, and "
                        "in `.env` only inside a commented-out line, so a plan is not ready (OT26)", ["repo/dot-env"], key=False),
        "not_git": plain("the system's folder is not a git checkout (OT79)", git=False),
        "partial_clone": plain("the system's folder is a partial clone (OT64)", partial_clone=True),
        "layer_not_own": plain("the run layer's folder holds a file that is not the layer's (OT64)",
                               ["repo/dot-poisson/upstream/someone-elses.txt"]),
        "unknown_checkout": plain("the registration does not say which declared repo the checkout is (OT64)",
                                  ["repo/dot-poisson/lab/registration.json"]),
        "wording_faithful": plain("a stand-in wording model that copies the tool's sentence (OT70)", wording="faithful"),
        "wording_unfaithful": plain("a stand-in wording model that adds a number and a verdict word (OT70)", wording="unfaithful"),
        "wording_adds_number": plain("a stand-in wording model that adds a number alone (OT70)", wording="adds_number"),
        "wording_adds_word": plain("a stand-in wording model that adds a verdict word alone (OT70)", wording="adds_word"),
    }


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    repo = build_repo()
    prove = build_prove()
    rows = build_rows()
    upstream = build_upstream(repo["parts"])
    money = build_money()
    script = build_script()
    scenes = repo_scenes()
    for name, s in money.pop("scenes").items():
        scenes[name] = s
    put("install", INSTALL + "\n")
    # A second folder that is not yet a system, for O8, and a result file for O42.
    # The agent's table is named as its system is, and its parts are in its own repo: the library's rule.
    put("second/poisson.toml", poisson_toml(system="cs-returns"))
    put("second/agent/app.py", APP_PY)
    put("second/agent/tools.py", TOOLS_PY)
    import zipfile
    with zipfile.ZipFile(OUT / "result.zip", "w"):
        pass
    put("fixture.json", {
        "schema": "poisson.contract_fixture/1",
        "contract": "1.1",
        "clock": {"now": utc(NOW)},
        "install": INSTALL,
        "system": {"name": SYSTEM, "folder": "repo", "setup": "repo/poisson.toml",
                   "registration": "repo/.poisson/lab/registration.json", "here": "cs-agents",
                   "accepted_at": repo["accepted_at"], "setup_sha256": repo["setup_sha256"],
                   "scenarios": SCENARIOS + SCRIPTED, "tools": TOOLS, "steps": STEPS, "outcomes": OUTCOMES,
                   "parts": repo["parts"]},
        "second": {"folder": "second", "name": "cs-returns"},
        "result_file": "result.zip",
        "project": {"name": SYSTEM, "type": "agent"},
        "environ": {"key": KEY_ENV, "names_key": NAMES_KEY_ENV, "alerts": ALERT_ENV},
        "markers": MARK,
        "planted": {"key": [f"environ:{KEY_ENV}", "repo/.env", "keychain stand-in", "the key file under the scratch home"],
                    "names_key": [f"environ:{NAMES_KEY_ENV}"],
                    "prompt": ["capture/*/rows.json content.prompts"],
                    "output": ["capture/*/rows.json content.outputs, content.error_message"],
                    "path": ["capture/*/rows.json content.outputs"]},
        "prove": prove,
        "rows": rows,
        "trace": {"compare": {f"{SYSTEM}-compare-12": f"trace/compare/{SYSTEM}-compare-12.json"},
                  "timings": {r: f"trace/timings/{r}.json" for r in (f"{SYSTEM}-base-1", f"{SYSTEM}-arm-12")},
                  "public_keys": ["median_step", "at", "causes", "curve", "events", "clock", "run", "verdict", "sentence", "cannot_say",
                                  "steps", "timings", "parents"]},
        "upstream": upstream,
        "audits": {"about": "A scene may plant audit rows a backend files as found: `audits/<trigger>.jsonl`, one row a line.",
                   "scenes": {"ci_refused": {"ci": "audits/ci.jsonl"}}},
        "money": money,
        "script": script,
        "scenes": scenes,
    })
    n = sum(1 for p in OUT.rglob("*") if p.is_file())
    print(f"wrote {n} files under {OUT}")


if __name__ == "__main__":
    main()
