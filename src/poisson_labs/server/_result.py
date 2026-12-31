"""The result record, `poisson.api.result/1`, and its published format: the preview call,
`GET /results/{record}/preview`, and the format call, `GET /results/format`.

The record is built by allowlist: a field leaves only because the format's table names it. It
holds ids, names, the verdict and Prove's own document, counts, costs, times and per-row facts
with no text. It never holds a prompt, an output, a path on the machine, a key, or the name of
the person who started a run. The local server builds it and never sends it anywhere.
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

from poisson_labs import __version__
from poisson_labs.runs import _hunts as hunts

from . import _hunt_rows as of_break
from . import _setup as setups
from . import _tools as tools
from . import _wire as wire
from ._names import Names, hunted, receipt

SCHEMA = "poisson.api.result/1"

#: What a record says of the pull request whose check made it.
PR_KEYS = ("number", "branch", "commit", "base_branch", "base_commit", "url")

#: The format's table: each field, its type, what it is and where it comes from.
FIELDS: tuple[tuple[str, str, str, str], ...] = (
    ("schema", "string", 'always "poisson.api.result/1", and the first key', "the format"),
    ("id", "id", "the record's own id, `res_` and 26 characters, made from the install, the word `res` and the id of the record it describes, so a record sent twice has one id", "the server"),
    ("kind", "word", "`comparison`, `baseline`, `run` or `downstream`", "the record asked for"),
    ("name", "name or null", "the described record's name; null for a downstream answer", "the server"),
    ("install", "id", "the install that made the record; made once at random, not from the machine", "the install file"),
    ("created_at", "time", "when the described record was made", "the record"),
    ("tool_names", "word", "`clear` or `keyed`: which form the tool names in this record are in", "the send setting"),
    ("versions", "object", "`lab`, `prove`, `trace`, `runtime`, `change_library`: each a version or null", "the tools"),
    ("system", "object", "`slug`, `framework`, `commit`, `branch`, `dirty`, `id`, `version`, `parent`, `version_source` (`declared` or `commit`); null for a downstream answer", "the registration and the setup file's `[system]`"),
    ("job", "object or null", "`name`, `kind`, `status`, `stop_reason` (null, `person` or `cap`), `elapsed_s`, `spent_usd`", "the job that made the record"),
    ("pr", "object or null", "`number`, `branch`, `commit`, `base_branch`, `base_commit`, `url`: the pull request whose check made the record. Never its title. Null for a record no pull request's check made", "the job that made the record"),
    ("runs", "list", "one entry for each run the record holds", "Prove's `runs` document"),
    ("runs[].name", "name", "the run's name", "the server"),
    ("runs[].role", "word or null", "`smoke`, `baseline` or `arm`", "the job that made the run"),
    ("runs[].mode", "string", "the run's mode", "the run's rows"),
    ("runs[].model", "name", "the model the run called", "the run's rows"),
    ("runs[].pinned_date", "string", "the date the run's conversations ran on", "the run's rows"),
    ("runs[].agent_version", "string or null", "which agent ran: the agent version's digest, 64 lowercase hexadecimal characters. Null for a run with none", "the job that made the run"),
    ("runs[].started_by", "word or null", "the kind of starter: `person`, `scheduler`, `runner` or `action`. Never a person's name or id. Null for a run the lab did not start", "the run's `started`"),
    ("runs[].hunt", "object", "`stage`: the stage of a Break hunt the run is, `control`, `search`, `shrink`, `confirm`, `reference`, `recheck` or `rate`. Null for any other run. A hunt's run has two keys more, and only a hunt's run has them", "Break"),
    ("runs[].hunt.mix", "object or null", "in a Break hunt's run only: the mix of conditions the hunt draws from, as `id`, which is its digest, and `kind`: `declared` for one the team wrote, `default` for Break's own. Null for a hunt with none. Under `tool_names: keyed` the digest is written in its keyed form, because it is made from the conditions' names", "Break"),
    ("runs[].hunt.target", "name or null", "in a Break hunt's run only: the function Break called, as `module:name`. Null when the run's rows do not all name the same one", "Break"),
    ("runs[].manifest", "object", "`t_unit`, `status`, `poisson_prove_version`, `axis_types`, and `declared`: `outcomes`, `steps` and `gates`, each a list of names", "Prove and the setup file"),
    ("runs[].tally", "object", "counts: `rows`, `with_outcome`, `no_outcome`, `timed_out`, `infra`, `other`", "Prove"),
    ("runs[].capture", "object", "`active`, `reason`, `instrument`, `instrumented`. No captured content", "the runtime"),
    ("runs[].rows", "list", "one entry for each conversation, with no text", "Prove's rows"),
    ("runs[].rows[].row", "id", "the conversation's id, `row_` and 26 characters. Under `tool_names: keyed`, a Break hunt's rows each have an id of the same form made under your own key, and stand in the order of those ids", "the server"),
    ("runs[].rows[].config_hash", "string", "the hash of the conversation's axis values. Under `tool_names: keyed`, a Break hunt's is written in its keyed form, 64 characters, because it is made from the condition's name", "Prove"),
    ("runs[].rows[].config", "map", "the conversation's axis values: its scenario's id, never its input, and each other axis the setup declares, and nothing else. A row of a Break hunt has its case under `scenario`; the condition it ran under is not in it", "Prove"),
    ("runs[].rows[].replicate_index", "whole number", "which repeat of its configuration this is", "Prove"),
    ("runs[].rows[].seed", "whole number or null", "the conversation's seed. Null for a Break hunt's row under `tool_names: keyed`, because it is made from that hash", "Prove's stored row"),
    ("runs[].rows[].outcome", "name or null", "the declared outcome", "the outcome rules"),
    ("runs[].rows[].t", "number or null", "where the conversation ended, in `t_unit`", "Prove"),
    ("runs[].rows[].horizon", "number or null", "the horizon", "Prove"),
    ("runs[].rows[].tools_called", "list of names or null", "the tools called, in order", "the stored spans"),
    ("runs[].rows[].span_kinds", "map or null", "how many spans of each kind", "the stored spans"),
    ("runs[].rows[].rule", "value or null", "the deciding rule's index; null until Prove stores it", "the outcome rules"),
    ("runs[].rows[].error_type", "string or null", "the error's type name only, never its message. Under `tool_names: keyed`, one that does not begin with a capital letter is keyed as a tool's name is", "the stored row"),
    ("runs[].rows[].cost_usd", "money or null", "the conversation's cost; null until Prove stores it", "Prove"),
    ("runs[].rows[].calls", "list or null", "each call as `tool`, `status` (`ok`, `error` or `unknown`) and `duration_bucket`; no exact time", "the runtime"),
    ("runs[].rows[].tokens", "object or null", "`input` and `output` counts", "the gateway"),
    ("runs[].rows[].condition", "object or null", "`name` and `changes`, each `surface`, `tool`, `fault`, `call`, `applied`, `applied_call`. A fault of the team's own is written `own`, and a `call` longer than 128 characters is null; `name` is null then, and under `tool_names: keyed`", "Break"),
    ("runs[].rows[].failure", "object or null", "`kind` and `signals`: `gave_up`, `retry_storm`, `over_budget`, each a count. A verdict that is none of Break's own is written `own`", "Break"),
    ("runs[].rows[].selection", "object or null", "`strategy` and `probability`. A strategy of the team's own is written `own`", "Break"),
    ("runs[].rows[].selection.probability_kind", "word or null", "in a Break hunt's run only: what `probability` is, `each_draw`, `first_draw_no_repeats`, `fixed_order`, `adaptive_step`, `strategy_own` or `not_drawn`. Null where Break does not say", "Break"),
    ("runs[].rows[].mix", "object or null", "in a Break hunt's run only: how often the row's condition is met under the hunt's mix, as `answer` (`in_mix`, `not_in_mix` or `no_mix`), `weight` and `total`. The last two are whole numbers written as text, and null unless the answer is `in_mix`. Null whole where the condition is not written whole, and where Break does not say", "Break"),
    ("runs[].where", "document or null", "Trace's `poisson-trace.where/1` document, whole, with the run's store named by its path inside the system's folder, or by its folder's name alone when it is kept outside: never by a path of the machine. It names each step by the name the system's code gives it, which is a tool's or an agent's name. Null under `tool_names: keyed`, for a run with no captured steps, for a run none of whose conversations ended in a failure, and when Trace gave no document", "Trace"),
    ("runs[].where_not_read", "object or null", "`reason` and `found`, when `where` is null: `no_failures` (no conversation of the run ended in a failure, so Trace was not asked), `not_captured` (the run has failures and no captured steps), `keyed`, `trace_refused` (Trace gave no document), or `tool_too_new` and `schema` (Trace printed a document this server does not read, `found` its id). Null when `where` holds the document", "the server"),
    ("comparison", "object or null", "present for a comparison", "the comparison"),
    ("comparison.arm", "word", "what the comparison changed", "the plan"),
    ("comparison.x", "string or null", "the axis compared", "the comparison"),
    ("comparison.method", "string or null", "the method", "the comparison"),
    ("comparison.prove_version", "string or null", "Prove's version", "the comparison"),
    ("comparison.events", "list or null", "the events compared, by name", "the comparison"),
    ("comparison.arm_detail", "object", "`mode`, `digest`, `ollama`, `commit`, `env_rebuilt`, `recording`, `model`, `ref`, `model_map`", "the plan and the run"),
    ("comparison.prove", "document or null", "Prove's `poisson-prove.diff/1` document, whole. A name in it is written as it is in the rest of the record, and nothing else of it is changed", "`poisson-prove diff --json`"),
    ("comparison.verdict", "word or null", "one of the eight verdict words, read from `prove`", "Prove's document"),
    ("comparison.sentence", "string or null", "Prove's own sentence, as `prove` holds it", "Prove's document"),
    ("comparison.not_read", "object or null", "`reason` and `found`, when Prove's document was not read; and `sentence`, naming the Prove version and the version to pin back to, when it is newer than this lab reads", "the server"),
    ("comparison.stopped", "null or `cap`", "whether the cap stopped the run before a verdict", "the job"),
    ("comparison.trace_compare", "document or null", "Trace's `poisson-trace.compare/1` document, whole, with the store named as in `runs[].where`. Null under `tool_names: keyed`, and when no hazard ratio was asked for; a record asks for none", "Trace"),
    ("comparison.trace_compare_not_read", "object or null", "`reason` and `found`, when `trace_compare` is null: `not_asked` (a record asks Trace for no comparison) or `keyed`. Null when `trace_compare` holds the document", "the server"),
    ("setup", "object", "`schema`; `entry` (`kind`, `input_kind`, `result_kind`); `model` (`client`, `requested`); `capture` (`instrument`); `outcomes` (`success`, `failure`, `default`); `rules` (`outcome`, `when`); `axes`; `sweep` (`t_unit`, `horizon`, `replicates`); `scenario_ids`. Ids only, never inputs, personas or facts", "the setup file"),
    ("receipt", "document or null", "the `poisson.walk_receipt/1` of a downstream answer, whole but for what is taken out of an address in it. For a downstream answer it is the only field beside `schema`, `id`, `kind`, `name`, `install` and `created_at`", "the change library"),
    ("consent", "list", "each `poisson.consent/1` line for the send switch, with these eight keys and no other: `schema`, `install`, `system_ids`, `switch`, `value`, `at`, `format`, `by`. `by` is the name given with the change, 200 characters at most, or null when none was given", "the system's registration"),
)

#: How a name is written, under a heading of its own in the format.
NAMES = (
    "A name is written as its source holds it, with three things taken out. A path of the machine that made the record (its home "
    "folder, the system's folder, the lab's, or any other folder of a computer) is written `[path]`, with the user's name in it. "
    "A control character, an escape sequence and a character that changes the direction of text are each written U+FFFD. "
    "What may be secret in an address is left out, as the next paragraph says. "
    "The names in Prove's and Trace's documents are written the same way. A name that holds none of these is there byte for byte.",
    "An address is anything with `://` in it. It is written without its user name and password, and without `?` or `#` and what follows "
    "them, in every name, in Prove's and Trace's documents and in a downstream answer's `receipt`. Where a password holds a character that "
    "hides which part is the host, only the scheme is written. A secret in an address's path cannot be told from the rest of the path, "
    "and stays. Two names that would be written alike because of this are kept apart: the second has ` (2)` after it, the next ` (3)`, "
    "in the order the record meets them, and a name with nothing left out keeps its own text. The numbers hold within one record only.",
    "Under `tool_names: keyed`, a tool's name is written in its keyed form wherever it stands as a word of its own in another name: "
    "a branch, a scenario's id, an outcome, a model, a version, and those names in Prove's document. The tools are the ones the "
    "record's runs called, asked for or changed, and the ones the setup file names. The system's own name and id, and the names of "
    "runs and records made from them, are never keyed: they say which project the record belongs to.",
)

NEVER = ("prompts, outputs and any text of a trace", "scenario inputs, personas and facts", "a file's contents",
         "any path on the machine", "a pull request's title", "a key, or a key file's path", "the machine's hostname or user",
         "the name or id of the person who started a run: the record says `person` and no more")


def format_markdown() -> str:
    """The published format, as Markdown: every field, its meaning and its source, and what
    never leaves, as `GET /results/format` serves it."""
    lines = [f"# The result record, `{SCHEMA}`", "",
             "What the lab would send to Poisson Cloud for one record, when you are signed in and sending is on. "
             "It is built by allowlist: a field leaves only because this table names it. "
             "The lab's local server builds it and never sends it.", "",
             "Under `tool_names: keyed`, a tool's name is the HMAC-SHA256 of the name under your own key, "
             "and Trace's documents are left out.", "",
             "| Field | Type | What it is | From |", "|---|---|---|---|"]
    lines += [f"| `{name}` | {kind} | {what} | {source} |" for name, kind, what, source in FIELDS]
    lines += ["", "## How a name is written", "", *[line for one in NAMES for line in (one, "")][:-1]]
    lines += ["", "## Never in it", ""] + [f"- {one}" for one in NEVER]
    return "\n".join(lines) + "\n"


def _code(text: str) -> str:
    return re.sub(r"`([^`]+)`", lambda found: f"<code>{found.group(1)}</code>", html.escape(text, quote=False))


def format_html() -> str:
    rows = "\n".join(f"<tr><td><code>{html.escape(name)}</code></td><td>{_code(kind)}</td><td>{_code(what)}</td><td>{_code(source)}</td></tr>"
                     for name, kind, what, source in FIELDS)
    names = "\n".join(f"<p>{_code(one)}</p>" for one in NAMES)
    never = "\n".join(f"<li>{_code(one)}</li>" for one in NEVER)
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            f"<title>The result record, {SCHEMA}</title>\n</head>\n<body>\n"
            f"<h1>The result record, <code>{SCHEMA}</code></h1>\n"
            "<p>What the lab would send to Poisson Cloud for one record, when you are signed in and sending is on. "
            "It is built by allowlist: a field leaves only because this table names it. "
            "The lab's local server builds it and never sends it.</p>\n"
            "<p>Under <code>tool_names: keyed</code>, a tool's name is the HMAC-SHA256 of the name under your own key, "
            "and Trace's documents are left out.</p>\n"
            "<table>\n<thead><tr><th>Field</th><th>Type</th><th>What it is</th><th>From</th></tr></thead>\n"
            f"<tbody>\n{rows}\n</tbody>\n</table>\n<h2>How a name is written</h2>\n{names}\n<h2>Never in it</h2>\n<ul>\n{never}\n</ul>\n</body>\n</html>\n")


# --- building one record --------------------------------------------------------------------------


def started_by(started: Any) -> str | None:
    """The kind of starter and nothing else: a maker word as it stands, `person`
    for anyone else, `None` for a run the lab did not start."""
    if not isinstance(started, dict):
        return None
    maker = (started.get("by") or {}).get("id")
    return maker if maker in ("scheduler", "runner", "action") else "person"


def said_by_rows(stored: list[dict[str, Any]], fact: str) -> str | None:
    """One fact of a run that Prove's list does not hold and the lab's harness writes on every
    row it runs, under `meta.lab`: the value the rows that hold one agree on. `None` where no
    row holds one, and where two rows hold different ones."""
    held = set()
    for row in stored:
        meta = row.get("meta")
        record = meta.get("lab") if isinstance(meta, dict) else None
        value = record.get(fact) if isinstance(record, dict) else None
        if isinstance(value, str) and value:
            held.add(value)
    return held.pop() if len(held) == 1 else None


#: Trace's document a run's `where` holds.
WHERE_SCHEMA = "poisson-trace.where/1"
_SCHEMA_ID = re.compile(r"([a-z][a-z0-9_.-]{0,63})/([0-9]{1,6})")


def unread(document: Any, schema: str) -> tuple[str | None, str | None]:
    """Why a tool's document is not one this server reads, and the id it carries: nothing when
    it is the schema asked for, `tool_too_new` for the same family at a higher number, and
    `schema` for anything else. An id is given only when it is in the form of one."""
    held = document.get("schema") if isinstance(document, dict) else None
    if held == schema:
        return None, None
    said = _SCHEMA_ID.fullmatch(held) if isinstance(held, str) else None
    wanted = _SCHEMA_ID.fullmatch(schema)
    assert wanted is not None
    if said is None:
        return "schema", None
    if said.group(1) == wanted.group(1) and int(said.group(2)) > int(wanted.group(2)):
        return "tool_too_new", held
    return "schema", held


#: The counts a run's tally holds.
TALLY = ("rows", "with_outcome", "no_outcome", "timed_out", "infra", "other")


def tally_part(tally: Any) -> dict[str, Any] | None:
    """Prove's counts of a run: the six the format names, each a number."""
    if not isinstance(tally, dict):
        return None
    return {key: value for key, value in tally.items()
            if key in TALLY and (isinstance(value, wire.Num) or (isinstance(value, int) and not isinstance(value, bool)))}


def config_part(row: dict[str, Any], axes: set[str], names: Names) -> dict[str, Any] | None:
    """A conversation's axis values: the scenario, and each axis the setup declares. A row of a
    Break hunt is on a case, which is its scenario; the condition it ran under is no axis."""
    held = row.get("config")
    if not isinstance(held, dict):
        return None
    if "scenario" not in held and "case" not in axes and "case" in held and hunted(row) is not None:
        held = {"scenario": held["case"], **held}
    return {axis if axis == "scenario" else names.name(axis): names.name(value) if not isinstance(value, list) else None
            for axis, value in held.items() if axis == "scenario" or axis in axes}


def run_part(lab: Any, folder: Path, setup: setups.Setup, run: dict[str, Any], names: Names,
             stored: list[dict[str, Any]] | None = None, version: str | None = None) -> dict[str, Any]:
    """One run of a record. `stored` is its rows when they have been read, and learnt, already, and
    `version` the digest of its agent version."""
    from poisson_labs.runs import _store as stores

    from . import _calls as calls

    entry = run["prove"]
    if stored is None:
        stored = tools.rows(folder, entry["run_id"])
        names.learn(stored)
    # The hash of a hunt's cell is made from its condition's name, and the row's id, its seed and
    # the order Prove's reader gives the rows in are made from the hash. Under keyed names the ids
    # are keyed, the seed is null and the rows are in the order of their keyed ids.
    hidden = names.hunts(stored)
    ids = [(names.row if hidden else str)(lab.row_id(entry["run_id"], row)) for row in stored]
    if hidden:
        ids, stored = map(list, zip(*sorted(zip(ids, stored, strict=True), key=lambda one: one[0]), strict=True))
    declared = (setup.table or {}).get("axes")
    axes = set(declared) if isinstance(declared, dict) else set()
    step_names: list[str] = []
    rows = []
    for row_id, row in zip(ids, stored, strict=True):
        spans = tools.spans_of(row)
        for name in tools.step_names(spans, tools.steps_of(spans) or []):
            if name not in step_names:
                step_names.append(name)
        kinds: dict[str, int] | None = None
        if spans is not None:
            kinds = {}
            for span in spans:
                kind = names.text(str(span.get("kind")))
                kinds[kind] = kinds.get(kind, 0) + 1
        rows.append({
            "row": row_id, "config_hash": names.cell(row.get("config_hash")) if hidden else row.get("config_hash"), "config": config_part(row, axes, names),
            "replicate_index": wire.finite(row.get("replicate_index")), "seed": None if hidden else wire.finite(row.get("seed")),
            "outcome": names.name(row.get("outcome")) if isinstance(row.get("outcome"), str) else None,
            "t": wire.finite(row.get("t")), "horizon": wire.finite(row.get("horizon")),
            "tools_called": None if spans is None else [names.tool(str(s.get("name"))) for s in stores.tool_calls(spans)],
            "span_kinds": kinds, "rule": None, "error_type": names.error(tools.error_type(row.get("error"))), "cost_usd": None,
            "calls": None, "tokens": None, "condition": None, "failure": None, "selection": None,
        })
    # Trace keeps no default for what a failure is, and refuses an event no conversation of the
    # run ended with: the command names the failures the run carries, as the server's own where
    # read does, and a run that carries none is not given to Trace. Why `where` is null is said
    # beside it. Trace's own refusal is not text of this record: it stays in the job's log.
    where = None
    why: str | None = None
    found: str | None = None
    if names.keyed:
        why = "keyed"
    else:
        events = calls.trace_events(folder, stored)
        if not events:
            why = "no_failures"
        elif not run["captured"]["steps"]:
            why = "not_captured"
        else:
            try:
                _, where = tools.document(tools.TRACE, ["where", entry["run_id"], *events, "--json", "--by", "step",
                                                        "--store", tools.trace_store(folder)], folder)
                where = tools.without_store_path(where, folder)
            except wire.Refuse:
                where = None
            if where is None:
                why = "trace_refused"
            else:
                why, found = unread(where, WHERE_SCHEMA)
                where = names.document(where) if why is None else None
    outcomes = [setup.get("outcomes", word) for word in ("success", "failure", "default")]
    return {
        "name": names.own(run["name"]), "role": run["role"], "mode": names.text(said_by_rows(stored, "mode")),
        "model": names.name(said_by_rows(stored, "model")), "pinned_date": names.text(said_by_rows(stored, "pinned_date")), "started_by": started_by(run["started"]),
        "agent_version": version,
        "hunt": {"stage": None},
        "manifest": {"t_unit": names.text(setup.get("sweep", "t_unit")), "status": names.text(entry.get("status")), "poisson_prove_version": None,
                     "axis_types": None,
                     "declared": {"outcomes": [names.name(o) for o in outcomes if isinstance(o, str)],
                                  "steps": [names.tool(name) for name in step_names], "gates": []}},
        "tally": tally_part(entry.get("tally")),
        "capture": {"active": run["captured"]["steps"], "reason": None, "instrument": names.text(setup.get("capture", "instrument")),
                    "instrumented": None},
        "rows": rows, "where": where, "where_not_read": None if why is None else {"reason": why, "found": found},
    }


#: What a hunt's record names as outcomes, whatever the setup file says: a row's is Break's verdict.
HUNT_OUTCOMES = {"success": "ok", "failure": ["failed"], "default": None}


def hunt_row(row_id: str, row: dict[str, Any], facts: dict[str, Any] | None, names: Names) -> dict[str, Any]:
    """One row of a hunt's run. `facts` is what Break says of it (`of_break.facts_of`), or `None`, and then
    each field that Break fills is null."""
    keyed = names.keyed
    said: dict[str, Any] = {
        "row": names.row(row_id) if keyed else row_id, "config_hash": names.cell(row.get("config_hash")) if keyed else row.get("config_hash"),
        "config": None, "replicate_index": wire.finite(row.get("replicate_index")), "seed": None if keyed else wire.finite(row.get("seed")),
        "outcome": row.get("outcome") if row.get("outcome") in hunts.OUTCOMES else None,
        "t": wire.finite(row.get("t")), "horizon": wire.finite(row.get("horizon")),
        "tools_called": None, "span_kinds": None, "rule": None, "error_type": None, "cost_usd": None,
        "calls": None, "tokens": None, "condition": None, "failure": None, "selection": None, "mix": None,
    }
    if facts is None:
        return said
    called, condition = [names.tool(tool) for tool in facts["calls"]], facts["condition"]
    said.update({
        "config": {"scenario": names.name(facts["case"])},
        "tools_called": called,
        # Break keeps neither how a call ended nor how long it took.
        "calls": [{"tool": tool, "status": "unknown", "duration_bucket": "unknown"} for tool in called],
        "condition": {"name": None if keyed else names.name(condition["name"]),
                      "changes": [{**change, "tool": names.tool(change["tool"])} for change in condition["changes"]]},
        "failure": facts["failure"], "selection": facts["selection"], "mix": facts["mix"],
    })
    return said


def hunt_part(lab: Any, setup: setups.Setup, run: dict[str, Any], found: hunts.Found, stored: list[dict[str, Any]],
              records: list[dict[str, Any] | None], mix: dict[str, Any] | None, names: Names) -> dict[str, Any]:
    """One run of a Break hunt, as its record holds it. `records` is Break's record of each row of
    `stored`. Trace is not asked: a hunt captures no steps."""
    rows = [hunt_row(lab.row_id(found.own, row), row, of_break.facts_of(record), names) for row, record in zip(stored, records, strict=True)]
    if names.keyed:
        rows.sort(key=lambda row: row["row"])
        mix = None if mix is None else {**mix, "id": names.cell(mix["id"])}
    return {
        "name": names.own(run["name"]), "role": None, "mode": None, "model": None, "pinned_date": None, "started_by": None,
        "agent_version": hunts.version_of(records)[0],
        # The function says which agent the version is of, as the system's own name does: it is never keyed.
        "hunt": {"stage": found.stage, "target": names.own(hunts.target_of(records)), "mix": mix},
        "manifest": {"t_unit": names.text(found.manifest.get("t_unit")), "status": names.text(found.manifest.get("status")),
                     "poisson_prove_version": None, "axis_types": None,
                     "declared": {"outcomes": list(hunts.OUTCOMES), "steps": [], "gates": []}},
        "tally": tally_part(tools.tally(str(found.store), found.prove_id)),
        "capture": {"active": False, "reason": None, "instrument": names.text(setup.get("capture", "instrument")), "instrumented": None},
        "rows": rows, "where": None, "where_not_read": {"reason": "not_captured", "found": None},
    }


def hunt_read(lab: Any, setup: setups.Setup, found: hunts.Found) -> tuple[list[dict[str, Any]], list[dict[str, Any] | None], dict[str, Any] | None]:
    """The rows of a hunt's run, Break's record of each and the hunt's mix, or the refusal of its record."""
    try:
        hunts.check(found.hunt)
        stored = lab.hunt_rows(found)
        return stored, *of_break.asked(found.hunt, stored, mix=True, keys=setup.key_variables())
    except hunts.NoRecord as no:
        raise (wire.Refuse("not_found") if no.reason is None else wire.Refuse("refused", no.reason)) from None


def setup_part(setup: setups.Setup, names: Names) -> dict[str, Any]:
    rules = setup.table.get("rules") if setup.table is not None else None
    return {
        "schema": None,
        "entry": {word: names.text(setup.get("entry", word)) for word in ("kind", "input_kind", "result_kind")},
        "model": {"client": names.text(setup.get("model", "client")), "requested": names.name(setup.get("model", "requested"))},
        "capture": {"instrument": names.text(setup.get("capture", "instrument"))},
        "outcomes": {word: names.name(setup.get("outcomes", word)) for word in ("success", "failure", "default")},
        "rules": [{"outcome": names.name(rule.get("outcome")), "when": names.rule(rule.get("when"))}
                  for rule in (rules if isinstance(rules, list) else []) if isinstance(rule, dict)],
        "axes": None,
        "sweep": {word: names.text(setup.get("sweep", word)) for word in ("t_unit", "horizon", "replicates")},
        "scenario_ids": names.name(setup.scenarios),
    }


def job_part(job: dict[str, Any] | None, names: Names) -> dict[str, Any] | None:
    if job is None:
        return None
    began, ended = wire.parse_utc(job.get("started_at")), wire.parse_utc(job.get("ended_at"))
    return {"name": names.own(job["name"]), "kind": job.get("kind"), "status": job.get("status"), "stop_reason": job.get("stop_reason"),
            "elapsed_s": int((ended - began).total_seconds()) if began is not None and ended is not None else None,
            "spent_usd": (job.get("progress") or {}).get("spent_usd")}


def pull_request(told: Any) -> dict[str, Any]:
    """The pull request a check names when it starts its job: exactly the six keys, a whole number and
    five texts, each of which may be null but the number. Anything else is refused, so nothing of a
    pull request but these is kept."""
    if not isinstance(told, dict) or set(told) != set(PR_KEYS):
        raise wire.Refuse("bad_request", "bad_value")
    number = told["number"]
    if not isinstance(number, int) or isinstance(number, bool) or number < 1:
        raise wire.Refuse("bad_request", "bad_value")
    if any(not (told[key] is None or (type(told[key]) is str and told[key])) for key in PR_KEYS if key != "number"):
        raise wire.Refuse("bad_request", "bad_value")
    return {key: told[key] for key in PR_KEYS}


def pr_part(job: dict[str, Any] | None, names: Names) -> dict[str, Any] | None:
    """The pull request whose check started the job, by its six keys and nothing else the job
    holds of it; `None` for a job anything else started."""
    started = job.get("started") if job is not None else None
    if not isinstance(started, dict) or started.get("trigger") != "ci" or not isinstance(started.get("pr"), dict):
        return None
    return {key: (names.name if key in ("branch", "base_branch") else names.text)(started["pr"].get(key)) for key in PR_KEYS}


def preview(lab: Any, key: str, system: str | None = None, of_hunt: str | None = None) -> dict[str, Any]:
    """The exact result record that would be sent for one record, and nothing is sent (the
    preview call). The record is a comparison, a run, the baseline's run, or a downstream answer
    by its id. With `system`, a system's name or id, it is one of that system's comparisons or
    runs, built from that system's folder, or it is not found: two systems whose folders hold the
    same runs hold records of one id. A run of a Break hunt is found the same way, in Break's own
    output folder, and its record reads no consent and nothing of whether results are sent. With
    `of_hunt`, a hunt's name, it is a run of that hunt, or it is not found."""
    from . import _versions as versions

    only = lab.system(system)[0] if system is not None else None
    held = lab.answers.get(key) if only is None and of_hunt is None else None
    if held is not None:
        return {"schema": SCHEMA, "id": lab.result_id(key), "kind": "downstream", "name": None,
                "install": lab.install, "created_at": held["created_at"], "receipt": receipt(held["receipt"])}
    try:
        if of_hunt is not None:
            raise wire.Refuse("not_found")       # no comparison is a hunt's
        slug, made = lab.comparison(key, only, every=True)
        folder = lab.folders()[slug]
        runs = {r["name"]: r for r in lab.runs(slug, folder)}
        wanted = [runs.get(made["comparison"][side]) for side in ("before", "after")]
        described = {"id": lab.comparison_id(slug, made), "name": made["job"]["name"], "created_at": made["job"]["created_at"]}
        kind, job, hunt = "comparison", made["job"], None
    except wire.Refuse as refused:
        if refused.error != "not_found":
            raise
        slug, folder, run, hunt = lab.run_or_hunts(key, only, of_hunt)
        wanted, made = [run], None
        described = {"id": run["id"], "name": run["name"], "created_at": run["created_at"]}
        baseline = lab.baseline_job(slug) if hunt is None else None
        kind = "baseline" if baseline is not None and baseline["runs"][0]["name"] == run["name"] else "run"
        known = lab.run_names(slug).get(run["prove"]["run_id"]) if hunt is None else None
        job = known["held"]["job"] if known else None
    setup = lab.setup_of(folder)
    stored_hunt, said_hunt, mix = ([], [], None) if hunt is None else hunt_read(lab, setup, hunt)
    names = Names(setup, lab.home, folder)
    present = [run for run in wanted if run is not None]
    # Every row is read before a name is written, so a tool one run called is known in the other's
    # names and in the setup's.
    rows = [tools.rows(folder, run["prove"]["run_id"]) for run in present] if hunt is None else [stored_hunt]
    for stored in rows:
        names.learn(stored)
    last = present[-1] if present else None
    commit = last["commit"] if last is not None and isinstance(last["commit"], dict) else {}
    version = setup.get("system", "version")
    record: dict[str, Any] = {
        "schema": SCHEMA, "id": lab.result_id(described["id"]), "kind": kind, "name": names.own(described["name"]),
        "install": lab.install, "created_at": described["created_at"], "tool_names": names.word,
        "versions": {"lab": __version__, "prove": tools.installed("poisson-prove"), "trace": tools.installed("poisson-trace"),
                     "runtime": None, "change_library": tools.installed("poisson-graph")},
        "system": {"slug": names.own(slug), "framework": None, "commit": commit.get("sha"), "branch": names.name(commit.get("branch")),
                   "dirty": commit.get("dirty"), "id": names.own(setup.get("system", "id")),
                   "version": names.name(version) if isinstance(version, str) else None,
                   "parent": names.name(setup.get("system", "parent")),
                   "version_source": "declared" if isinstance(version, str) else ("commit" if commit.get("sha") else None)},
        "job": job_part(job, names),
        "pr": pr_part(job, names),
        "runs": [run_part(lab, folder, setup, run, names, stored, versions.digest_of_run(lab, slug, run)) for run, stored in zip(present, rows, strict=True)]
        if hunt is None else [hunt_part(lab, setup, run, hunt, stored_hunt, said_hunt, mix, names)],
        "comparison": None,
        "setup": setup_part(setup, names) if hunt is None else {**setup_part(setup, names), "outcomes": dict(HUNT_OUTCOMES)},
        "receipt": None,
        "consent": [{**line, "system_ids": [names.own(one) for one in line["system_ids"]], "by": names.name(line["by"])}
                    for line in (setups.read_consent(folder) if hunt is None else ())],
    }
    if made is not None:
        said = lab.verdict_of(made)
        arm = made["comparison"].get("arm") or {}
        # Trace's compare is run only at a hazard ratio a person asks for, and it has no default.
        # Nothing asks a record for one, so Trace is not run and the record says `null`.
        compare = None
        record["comparison"] = {
            "arm": names.text(arm.get("kind")), "x": None, "method": None, "prove_version": None, "events": None,
            "arm_detail": {"mode": None, "digest": None, "ollama": None, "commit": commit.get("sha"), "env_rebuilt": None,
                           "recording": None, "model": names.name(arm.get("model")), "ref": names.name(arm.get("ref")), "model_map": None},
            "prove": names.document(said["prove"]), "verdict": said["verdict"], "sentence": names.document(said["sentence"]),
            "not_read": None if said["not_read"] is None else {word: names.text(value) for word, value in said["not_read"].items()},
            "stopped": "cap" if made["job"].get("stop_reason") == "cap" else None,
            "trace_compare": compare,
            "trace_compare_not_read": {"reason": "keyed" if names.keyed else "not_asked", "found": None},
        }
    return names.settle(record)
