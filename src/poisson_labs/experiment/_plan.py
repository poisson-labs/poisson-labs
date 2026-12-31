"""The experiment plan: a plan request (`POST /systems/{system}/plans`) with
`kind: "experiment"`. It works out what one job would run and starts nothing.

In order: the two sides; the scenarios (those named, those that reach a part or whose reach is
not known in the change library's answer, or every one); Prove's dry run of side `a` at the setup's replicates and the size the
person asked to see; side `b`'s dry run at side `a`'s replicates, named outright; each side's
measured cost, on its own model; the estimate, the two sides' costs added in decimal. The first
thing found wrong is why the plan is not ready.

The size of change to see is the person's (`max_mde`), and nothing is put in its place. The
number of conversations is read from Prove's refusal as a field (`replicates_needed`) and from
nowhere else: never from a command's text, and never worked out here. The question is kept as
it was typed and nothing is read out of it.

No baseline is read, and no command of the plan pairs with a stored run: side `b` is paired
with side `a`'s run when the job runs.
"""

from __future__ import annotations

import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

from poisson_labs.downstream import not_seen_of
from poisson_labs.fix import _plan as sizing
from poisson_labs.runs import _spec as specs
from poisson_labs.server import _caps as caps
from poisson_labs.server import _files as files
from poisson_labs.server import _lab as labs
from poisson_labs.server import _holds as holds
from poisson_labs.server import _runs as runs
from poisson_labs.server import _setup as setups
from poisson_labs.server import _tools as tools
from poisson_labs.server import _wire as wire
from poisson_labs.words import _experiment as said
from poisson_labs.words import _plan as plan_words
from poisson_labs.words._clean import slot

KIND = "experiment"
#: The request keys that are an experiment plan's alone.
FIELDS = ("arms", "max_mde", "question")
SIDES = ("a", "b")
#: The kinds of arm a side may be. A replayed run is no side: it calls no model.
ARMS = ("working_tree", "ref", "model", "local")
WORKING_TREE = {"kind": "working_tree", "ref": None, "model": None}
QUESTION_MOST = 500
PART_MOST = 200
#: Where each side's sweep file is written, in the job's folder and nowhere else.
SPEC = {"a": "spec-a", "b": "spec-b"}
NO_MAX_MDE = "The request leaves out max_mde, the smallest change the experiment must be able to see."
ON_THE_DEMO = ("The demo's recorded replies cover its own two versions. To run an experiment, set a key for the system's model "
               "and run it live.")
NOT_SEEN = "not_seen"


# --- the request ----------------------------------------------------------------------------------


def arm_of(given: Any) -> dict[str, Any]:
    """One side's arm as the plan carries it: `{kind, ref, model}`. A replayed run is refused as
    a side, an unknown kind as an unknown arm."""
    if not isinstance(given, dict):
        raise wire.Refuse("bad_request", "unknown_arm")
    # `commit` is the plan's own to work out: one sent back from an older plan is not read.
    if any(key not in ("kind", "ref", "model", "commit") for key in given):
        raise wire.Refuse("unknown_field")
    kind = given.get("kind", "working_tree")
    if kind == "replay":
        raise wire.Refuse("bad_request", "arm_not_for_experiment", sentence=said.REASONS["arm_not_for_experiment"])
    if kind not in ARMS:
        raise wire.Refuse("bad_request", "unknown_arm")
    arm = {"kind": kind, "ref": given.get("ref"), "model": given.get("model")}
    if any(arm[key] is not None and not isinstance(arm[key], str) for key in ("ref", "model")):
        raise wire.Refuse("bad_request", "bad_value")
    if kind == "ref" and not arm["ref"]:
        raise wire.Refuse("bad_request", "missing_field")
    if kind in ("model", "local") and not arm["model"]:
        raise wire.Refuse("bad_request", "missing_field")
    return arm


def arms_of(spec: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The two sides. Side `a` left out is the working tree; side `b` is always given. Two arms
    that are equal key for key are nothing to compare."""
    given = spec.get("arms")
    if given is None:
        raise wire.Refuse("bad_request", "missing_field")
    if not isinstance(given, dict):
        raise wire.Refuse("bad_request", "bad_value")
    if any(key not in SIDES for key in given):
        raise wire.Refuse("unknown_field")
    a = dict(WORKING_TREE) if given.get("a") is None else arm_of(given["a"])
    if given.get("b") is None:
        raise wire.Refuse("bad_request", "missing_field")
    b = arm_of(given["b"])
    if a == b:
        raise wire.Refuse("bad_request", "same_arms", sentence=said.REASONS["same_arms"])
    return {"a": a, "b": b}


def question_of(spec: dict[str, Any]) -> str | None:
    """The question as it was typed, at most 500 characters. Nothing in it is read."""
    held = spec.get("question")
    if held is None:
        return None
    if not isinstance(held, str) or len(held) > QUESTION_MOST:
        raise wire.Refuse("bad_request", "bad_value")
    return held


def checked(spec: dict[str, Any]) -> tuple[list[str] | None, str | None]:
    """The scenarios named and the part named, of which a request holds one at most."""
    scenarios, part = spec.get("scenarios"), spec.get("from_node")
    if scenarios is not None and part is not None:
        raise wire.Refuse("bad_request", "wrong_field")
    if scenarios is not None and (not isinstance(scenarios, list) or not scenarios or not all(isinstance(s, str) for s in scenarios)):
        raise wire.Refuse("bad_request", "bad_value")
    if part is not None and not (isinstance(part, str) and 1 <= len(part) <= PART_MOST and part.isprintable()):
        raise wire.Refuse("bad_request", "bad_value")
    return (None if scenarios is None else list(dict.fromkeys(scenarios))), part


# --- which scenarios reach a part -------------------------------------------------------------------


def reach(lab: labs.Lab, folder: Path, setup: setups.Setup, part: str) -> tuple[dict[str, str], dict[str, Any] | None]:
    """Each scenario's outcome in the change library's own answer for one part, its walk's word
    for the scenario, whatever the map's edges say; and what recorded runs did not show
    (`not_seen_of`). A refusal of the library's is the request's."""
    dwn1, _ = tools.library()
    try:
        registration = lab.registration(folder)
    except wire.Refuse:
        registration = None
    call = tools.downstream_call(folder, registration, dwn1.AskNode(name=part, change_kind=None), lab.core_changed_at(folder, setup))
    try:
        envelope = json.loads(dwn1.to_json(tools.ask_downstream(call)))
    except ValueError as error:
        raise wire.Refuse("unavailable", "tool_failed") from error
    walk = envelope.get("walk") if isinstance(envelope, dict) else None
    rows = walk.get("scenarios") if isinstance(walk, dict) else None
    if not isinstance(rows, list):
        raise wire.Refuse("unavailable", "tool_failed")
    outcomes = {str(row["scenario"]): str(row["outcome"]) for row in rows
                if isinstance(row, dict) and isinstance(row.get("scenario"), str) and isinstance(row.get("outcome"), str)}
    return outcomes, not_seen_of(envelope)


# --- Prove's dry run of one side --------------------------------------------------------------------


def sizing_folder(lab: labs.Lab, slug: str) -> Path:
    """Where a plan's two sweep files are written for Prove to read. It is one place for a
    system, not the plan's own: what Prove is asked is then the same whatever the plan's name
    is, and a plan nobody starts leaves no job's folder behind. The files are kept, so what
    Prove was last asked can be read, and the system's next plan writes over them. Plans are
    made one at a time."""
    return lab.home / "plans" / ".sizing" / slug


def words_of(*, dry_run: bool, spec: Path, replicates: int, max_mde: str, name: str | None = None, pair_with: str | None = None) -> list[str]:
    """Prove's sweep for one side, as its words before `--json` and `--store`: at the plan's
    replicates, named outright, able to see the size the person asked for. Side `b`'s run is
    paired with side `a`'s. No cap is a word of it: the gateway holds each side's cap."""
    lead = ["sweep", "--dry-run"] if dry_run else ["sweep", "--yes"]
    named = ["--name", name] if name is not None else []
    paired = ["--pair-with", pair_with] if pair_with is not None else []
    return [*lead, *named, str(spec), *paired, "--replicates", str(replicates), f"--max-mde={max_mde}"]


def dry_run(lab: labs.Lab, slug: str, folder: Path, side: str, *, scenarios: list[str], replicates: int, cost: Any, max_mde: str,
            resize: bool) -> sizing.Side:
    """Prove's dry run of one side, on the sweep file its job would run. `cost` is what the side declares a rollout to cost, its measured figure,
    or `None` for a side that is not measured.

    When Prove's power gate refuses side `a`, its size is the refusal's `replicates_needed`
    field and the dry run is asked again at it, once. A refusal that carries no such field is
    `size_not_worked_out`: the number in a command's text is never read. Side `b` is asked at
    side `a`'s size and never resized."""
    found = sizing.Side(replicates=replicates)
    spec_folder = sizing_folder(lab, slug) / SPEC[side]
    asked_again = False
    while True:
        spec = specs.write(spec_folder, setup=folder / files.SETUP_NAME, code=folder, scenarios=scenarios,
                           replicates_=found.replicates, cost=cost)
        if spec is None:
            raise wire.Refuse("unavailable", "tool_failed")
        args = tools.prove(folder, *words_of(dry_run=True, spec=spec, replicates=found.replicates, max_mde=max_mde))
        ran = tools.run(tools.PROVE, args, folder)
        if ran.code == 0:
            try:
                doc = wire.loads_exact(ran.out)
            except ValueError as error:
                raise wire.Refuse("unavailable", "tool_failed") from error
            schema = doc.get("schema") if isinstance(doc, dict) else None
            if schema != runs.SWEEP_SCHEMA:
                held = schema if isinstance(schema, str) else None
                found.reason, found.sentence, found.data = "schema", runs.SENTENCES["schema"].format(found=held), {"found": held}
                return found
            found.doc, found.ran = doc, runs.shown(args, spec)
            return found
        if ran.code != 1:
            raise wire.Refuse("unavailable", "tool_failed")
        try:
            refusal = wire.loads_exact(ran.out) if ran.out.strip() else None
        except ValueError:
            refusal = None
        found.reason, found.sentence = "size_not_worked_out", said.REASONS["size_not_worked_out"]
        if isinstance(refusal, dict) and refusal.get("schema") == runs.SWEEP_SCHEMA:
            needed = sizing.whole_number(refusal.get("replicates_needed"))
            if resize and needed is not None and not asked_again and needed != found.replicates:
                found.replicates, asked_again = needed, True
                found.reason = found.sentence = None
                continue
            found.data = {"line": refusal.get("sentence") if isinstance(refusal.get("sentence"), str) else None}
            return found
        found.data = {"line": runs.error_line(ran.err)}
        return found


# --- the plan -------------------------------------------------------------------------------------


def make_plan(lab: labs.Lab, req: Any, slug: str, folder: Path, spec: dict[str, Any]) -> dict[str, Any]:
    """A plan request with `kind: "experiment"`: the plan, written under `<home>/plans/`, and
    nothing started: no Prove sweep that is not a dry run, and no job."""
    from poisson_labs.server import _calls as calls

    given, part = checked(spec)
    arms = arms_of(spec)
    question = question_of(spec)
    max_mde = sizing.max_mde_of(spec)
    if max_mde is None:
        # No size of change is ever put in the place of one nobody gave: no plan is made.
        raise wire.Refuse("bad_request", "missing_field", sentence=NO_MAX_MDE)
    made_by_name = spec.get("made_by_name")
    where = spec.get("where") or "this_machine"
    setup = lab.setup_of(folder)
    doc = specs.read(folder / files.SETUP_NAME) or {}
    # The cap as sent, else the file's. A cap that is sent and is no amount is refused; with none
    # sent and none in the file the plan is made with no cap, and is not ready for that.
    # A coding agent's is held to the file's.
    cap = setup.cap_usd if spec.get("cap_usd") is None else spec["cap_usd"]
    if cap is not None and not wire.is_money(cap):
        raise wire.Refuse("bad_request", "cap_usd")
    cap, cap_from, held_to = caps.settle(req.client, spec.get("cap_usd"), setup.cap_usd)
    if setup.table is not None and any(s not in setup.scenarios for s in given or []):
        raise wire.Refuse("bad_request", "unknown_scenario")

    # The scenarios: those named, those that reach the part or whose reach is not known, or every one.
    outcomes: dict[str, str] | None = None
    not_seen: dict[str, Any] | None = None
    if given is not None:
        scenarios = sizing.in_setup_order(given, setup.scenarios)
    elif part is not None:
        outcomes, not_seen = reach(lab, folder, setup, part)
        scenarios = [one for one in setup.scenarios if outcomes.get(one) != NOT_SEEN]
    else:
        scenarios = list(setup.scenarios)

    try:
        registration = lab.registration(folder)
    except wire.Refuse:
        registration = None
    setup_state = "setup_invalid" if setup.problems(slug) else "setup_unaccepted" if calls.setups.is_unaccepted(setup, registration) else None

    name = lab.next_name(slug, KIND)
    keys = calls.key_report(folder, setup)
    not_ready: dict[str, Any] | None = None
    # Whether the two sides can still be sized: nothing but a missing cap holds the plan back. A
    # setup file that names no cap is unaccepted for that alone, so on a plan with no cap that
    # reason does not stop the sizing either.
    sized = True

    def held_back(reason: str, sentence: str | None = None, next_: Any = None, names: list[str] | None = None, **data: Any) -> None:
        nonlocal not_ready, sized
        sized = sized and (reason in ("no_cap", "hosts_unagreed") or (reason == "setup_unaccepted" and cap is None))
        if not_ready is None:
            not_ready = {"reason": reason, "sentence": sentence or said.REASONS.get(reason) or calls.not_ready_sentence(reason, None),
                         "next": next_, "names": names, **data}

    if cap is None:
        # Said before anything else that holds the plan back; its sides are still sized and measured.
        held_back("no_cap", next_=calls.not_ready_next("no_cap", name))
    if not scenarios:
        held_back("no_scenario_reaches", None if part is None or not_seen is None else plan_words.no_scenario_reaches(not_seen, slot(part)))
    if runs.demo_of(folder, "working_tree") is not None:
        # A demo system runs on its recorded replies, which hold its own two versions and no other side.
        held_back("no_recording", ON_THE_DEMO)
    if setup_state is not None:
        held_back(setup_state, next_=calls.not_ready_next(setup_state, name))
    elif (asked := calls.hosts_held_back(lab, folder, setup, name)) is not None:
        # Every side runs live: a key would go where no person has agreed it may.
        held_back("hosts_unagreed", asked["sentence"], asked["next"], names=asked["names"], hosts=asked["hosts"])
    elif where == "own_cloud":
        held_back("where_not_here")

    sides: dict[str, Any] | None = None
    ran: str | None = None
    episodes: int | None = None
    estimate: str | None = None
    source: str | None = None
    measure: dict[str, Any] | None = None
    replicates: int | None = None
    commits: dict[str, Any] = {"a": None, "b": None}
    stamp = lab.stamp()
    if sized:
        size = specs.replicates(doc)
        looks = {side: runs.look(lab, slug, folder, kind="compare", arm=dict(arms[side]), record=False, recording=None,
                                 scenarios=list(scenarios), replicates=size, environ=os.environ) for side in SIDES}
        if any(found.harness is not None for found in looks.values()):
            keys = calls.key_report(folder, setup, list(dict.fromkeys(key for found in looks.values() for key in found.key_names)))
        for side in SIDES:
            commits[side] = (looks[side].arm or {}).get("commit") if arms[side]["kind"] == "ref" else None
        # A file with no cap is refused by the open harness for that alone; the plan has already
        # said `no_cap`, and its sides are sized and measured all the same.
        refused = next((found for found in looks.values() if found.reason is not None
                        and not (cap is None and found.reason == "setup_invalid")), None)
        if refused is not None and refused.reason != "cannot_price":
            held_back(refused.reason, refused.sentence, **refused.data)
        else:
            # What each side's finished conversations measure, on that side's own model. A side
            # that runs a commit has its scenarios read as that commit holds them.
            finished = runs.Finished(lab, folder)
            measure = {side: runs.measured(lab, slug, folder, scenarios=list(scenarios), made_at=stamp,
                                           models=runs.side_models(folder, arms[side]), finished=finished,
                                           held=runs.digests(folder, commit=commits[side]) if isinstance(commits[side], str) else None)
                       for side in SIDES}
            a = dry_run(lab, slug, folder, "a", scenarios=list(scenarios), replicates=size, cost=runs.measured_cost(measure["a"]),
                        max_mde=max_mde, resize=True)
            b = None
            if a.doc is not None:
                # Side `b` runs at side `a`'s size, asked for by number.
                b = dry_run(lab, slug, folder, "b", scenarios=list(scenarios), replicates=sizing.side_replicates(a.doc) or a.replicates,
                            cost=runs.measured_cost(measure["b"]), max_mde=max_mde, resize=False)
            if refused is not None:
                held_back(refused.reason, refused.sentence, **refused.data)
            for side_ in (a, b):
                if side_ is not None and side_.reason is not None:
                    held_back(side_.reason, side_.sentence, side_.next, **side_.data)
            if a.doc is not None and b is not None and b.doc is not None:
                sides = {"a": a.doc, "b": b.doc}
                replicates = sizing.side_replicates(a.doc) or a.replicates
                # Side `b` is paired with side `a`'s run, which does not exist until the job runs.
                ran = f"{a.ran} · {b.ran} --pair-with <side a>"
                counted = [sizing.rollouts(a.doc), sizing.rollouts(b.doc)]
                episodes = None if None in counted else sum(counted)  # type: ignore[arg-type]
                totals = [sizing.total_usd(a.doc), sizing.total_usd(b.doc)]
                # Either side not priced: the estimate is not known, and never 0. So is a side
                # with no measured figure: what Prove prints for it is no estimate.
                priced = all(block["usd_per_rollout"] is not None for block in measure.values())
                estimate = None if None in totals or not priced else sizing.money(totals[0] + totals[1])  # type: ignore[operator]
                cost = a.doc.get("cost") if isinstance(a.doc.get("cost"), dict) else {}
                source = cost.get("agent_basis") if isinstance(cost.get("agent_basis"), str) and estimate is not None else None
            cannot_read = runs.tool_missing()
            if cannot_read is not None:
                # Without Prove's package no conversation reads as finished: said before not_measured.
                held_back("tool_missing", cannot_read["sentence"], cannot_read["next"], names=cannot_read["names"])
            unmeasured = [one for one in setup.scenarios if any(one in block["unmeasured"] for block in measure.values())]
            if unmeasured:
                # The smoke named is the first unmeasured side's, on that side's own model; every
                # unmeasured scenario of both sides is named.
                first = next(side for side in SIDES if measure[side]["unmeasured"])
                known = [one for one in setup.scenarios if any(one in [row["scenario"] for row in block["scenarios"]] for block in measure.values())]
                held_back("not_measured", runs.NOT_MEASURED.format(u=len(unmeasured), k=len(known)),
                          runs.measuring_smoke(list(measure[first]["unmeasured"]), arms[first]), names=unmeasured)
            # Every side runs the system, so a capture that records nothing holds the plan back too.
            capture = runs.capture_missing(setup.table)
            if capture is not None:
                held_back("capture_missing", capture["sentence"], capture["next"], names=capture["names"])
            if any(not one["found"] for one in keys):
                missing = next(one["name"] for one in keys if not one["found"])
                no_key = calls.key_missing(missing, name, req.client)
                held_back("key_missing", no_key["sentence"], no_key["next"], names=no_key["names"])
            if calls.over_cap(estimate, cap):
                held_back("over_cap", calls.over_cap_sentence(estimate, cap), f"poisson approve {name} --cap <amount>")
            # A live side under a cap that cannot hold one call stops before its first call.
            agents = [runs.side_models(folder, arms[side])[0] for side in SIDES if arms[side]["kind"] != "local"]
            held_under = calls.cap_under_hold(cap, estimate, agents, runs.named_limits(lab, slug, agents, stamp), name,
                                              runs.request_sizes(lab, slug, agents, stamp),
                                              holds.others(lab, slug, [(folder, arms[side]) for side in SIDES], stamp, scenarios),
                                              rows=runs.price_rows(folder))
            if held_under is not None:
                held_back(held_under.pop("reason"), held_under.pop("sentence"), held_under.pop("next"), **held_under)

    # Every side's basis, and the one line: the side's that holds the costliest measured conversation.
    source, sources = runs.side_sources(sides, measure, estimate)
    record = lab.record("poisson.api.plan/1", wire.new_id("pln", lab.clock()), name, stamp, lab.by(None, req.client))
    try:
        behind = lab.behind(slug, folder)
    except wire.Refuse:
        behind = None
    swapped = next((arms[side]["model"] for side in ("b", "a") if arms[side]["kind"] in ("model", "local")), None)
    record.update(
        system=slug, kind=KIND, arm=None, from_node=part, scenarios=given, where=where,
        # An experiment is measured against no baseline.
        does={"kind": KIND, "against": None},
        calls={"client": setup.get("model", "client"), "model": swapped or setup.get("model", "requested")},
        episodes=episodes, estimate_usd=estimate, estimate_source=source, estimate_sources=sources, cap_usd=cap,
        covers=list(scenarios),
        leaves_out=[{"scenario": s, "outcome": None if outcomes is None else outcomes.get(s)} for s in setup.scenarios if s not in scenarios],
        sweep=None if sides is None else sides["a"], keys=keys, ready=not_ready is None, not_ready=not_ready,
        approve_with={"command": f"poisson approve {name}", "url": f"{lab.origin()}/{slug}/runs/{name}"},
        expires_at=labs.expires(stamp), made_by=req.client, replaced_by=None, job=None, ran=ran,
        made_by_name=made_by_name, setup_behind=behind, same_conversations=None,
        sides=sides, measure=measure,
        **({"says": lines} if (lines := [*held_to, *calls.live_lines(lab, folder, setup, keys, [arms[side] for side in SIDES])]) else {}),
        not_seen=not_seen,
        experiment={"arms": arms, "scenarios": list(scenarios), "max_mde": max_mde, "question": question, "replicates": replicates,
                    "commits": commits},
    )
    # Where the cap came from, so a revise drops a cap that was the file's once the file says less.
    lab.plans[name] = {"plan": record, "idempotency_key": req.key, "body_sha256": req.digest, "call": req.call, "cap_from": cap_from}
    lab.save_plan(name)
    if req.key is not None:
        lab.keys[req.key] = {"digest": req.digest, "kind": "plan", "name": name, "made": lab.clock()}
    return record


def left(cap: Decimal, spent: Decimal) -> str | None:
    """What is left of a cap once a side has spent, as a money string; `None` with nothing left."""
    return sizing.money(cap - spent) if cap > spent else None
