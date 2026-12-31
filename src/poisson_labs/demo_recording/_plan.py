"""The demo recording's plan: a plan request (`POST /systems/{system}/plans`) with
`kind: "demo_recording"`. It works out what one job would record and starts nothing.

In order: the checkout is clean; the commit is in it; the setup at the commit loads and
is the accepted one; the patch applies to an export of the commit and changes exactly one file,
which is neither the setup file nor a file a scenario declares; a recording names every
scenario; the salt is drawn; Prove's dry run of each side on that salt; the models are priced;
the estimate; the design is not one already recorded; what earlier jobs of the kind spent. The
first thing found wrong is why the plan is not ready.

No number here is the lab's. The salt is Prove's form, drawn once from the operating system.
The gate's setting is the person's (`max_mde`), and nothing is put in its place. Every figure of
the design is Prove's dry run, written as Prove printed it. Nothing is read from a `next:` line.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
from decimal import Decimal
from pathlib import Path
from typing import Any

from poisson_labs.runs import _arms as arms
from poisson_labs.runs import _git as git
from poisson_labs.runs import _spec as specs
from poisson_labs.server import _files as files
from poisson_labs.server import _lab as labs
from poisson_labs.server import _holds as holds
from poisson_labs.server import _runs as runs
from poisson_labs.server import _setup as setups
from poisson_labs.server import _tools as tools
from poisson_labs.server import _wire as wire
from poisson_labs.words import _demo as said

from . import _trees as trees

KIND = "demo_recording"
#: The request keys that are a demo recording's alone. `scenarios`, `max_mde` and `cap_usd` are
#: every plan's.
FIELDS = ("commit", "source_repo", "patch", "label", "replicates", "smoke", "pilot", "outcome")
#: The keys the kind's request must hold. `smoke` is a recording's, not a pilot's.
REQUIRED = ("commit", "source_repo", "patch", "label", "scenarios", "replicates", "max_mde", "outcome")
#: The keys of other kinds that this kind's request may not hold.
NOT_THIS_KIND = ("arm", "from_node", "all", "record", "recording")
#: The clients the kind is refused to, before any other check of the body.
REFUSED_CLIENTS = ("mcp", "action")
SIDES = ("base", "change")
#: A recording's replicates are at least the change library's `min_runs`; a pilot's at least 1.
RECORDING_REPLICATES = tools.MIN_RUNS
#: Where each side's sweep file is written, in the job's folder and nowhere else.
SPEC = {"base": "spec-base", "change": "spec-change"}
EXPECTED = "worse"
_COMMIT = re.compile(r"[0-9a-f]{40}")
_REPO = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?/[A-Za-z0-9._-]+")
_FRACTION = re.compile(r"[0-9]+(\.[0-9]+)?")
LABEL_MOST = 120
PATCH_MOST = 1_000_000


# --- the request ----------------------------------------------------------------------------------


def refused_client(client: str, body: Any) -> bool:
    """Whether a body of this kind comes from a client the kind is refused to."""
    return client in REFUSED_CLIENTS and isinstance(body, dict) and body.get("kind") == KIND


def _plain_text(value: Any, most: int) -> bool:
    return isinstance(value, str) and 1 <= len(value) <= most and value.isprintable() and value == value.strip()


def checked(spec: dict[str, Any]) -> dict[str, Any]:
    """What the kind's request holds, checked, as the plan will keep it. Anything wrong
    is 400 `bad_request`, and nothing is put in the place of a key that is missing: a missing
    `max_mde` is a missing field, never Prove's default."""
    for key in NOT_THIS_KIND:
        if spec.get(key) is not None:
            raise wire.Refuse("bad_request", "wrong_field")
    pilot = spec.get("pilot", False)
    if pilot is None:
        pilot = False
    if not isinstance(pilot, bool):
        raise wire.Refuse("bad_request", "bad_value")
    for key in (*REQUIRED, *(() if pilot else ("smoke",))):
        if spec.get(key) is None:
            raise wire.Refuse("bad_request", "missing_field")
    held = spec["max_mde"]
    if not isinstance(held, str) or _FRACTION.fullmatch(held) is None or not Decimal(0) < Decimal(held) <= Decimal(1):
        raise wire.Refuse("bad_request", "max_mde")
    # A cap that is sent is an amount. With none sent the plan is made with no cap, and is not ready for that.
    if spec.get("cap_usd") is not None and not wire.is_money(spec["cap_usd"]):
        raise wire.Refuse("bad_request", "cap_usd")
    commit, repo, patch, label = spec["commit"], spec["source_repo"], spec["patch"], spec["label"]
    if not isinstance(commit, str) or _COMMIT.fullmatch(commit) is None:
        raise wire.Refuse("bad_request", "bad_value")
    if not isinstance(repo, str) or _REPO.fullmatch(repo) is None:
        raise wire.Refuse("bad_request", "bad_value")
    if not isinstance(patch, str) or not patch.strip() or len(patch) > PATCH_MOST or "\x00" in patch:
        raise wire.Refuse("bad_request", "bad_value")
    if not _plain_text(label, LABEL_MOST):
        raise wire.Refuse("bad_request", "bad_value")
    scenarios = spec["scenarios"]
    if not isinstance(scenarios, list) or not scenarios or not all(isinstance(s, str) and s for s in scenarios) \
            or len(set(scenarios)) != len(scenarios):
        raise wire.Refuse("bad_request", "bad_value")
    replicates = spec["replicates"]
    if isinstance(replicates, bool) or not isinstance(replicates, int) or replicates < (1 if pilot else RECORDING_REPLICATES):
        raise wire.Refuse("bad_request", "bad_value")
    smoke = spec.get("smoke")
    if smoke is not None:
        if not isinstance(smoke, dict) or set(smoke) != {"scenario", "replicate"} or not isinstance(smoke["scenario"], str):
            raise wire.Refuse("bad_request", "bad_value")
        replicate = smoke["replicate"]
        # Prove has no sweep of one replicate by its index: until it has, the smoke is replicate 0.
        if isinstance(replicate, bool) or not isinstance(replicate, int):
            raise wire.Refuse("bad_request", "bad_value")
        # A pilot runs no smoke replay, and one of a pilot's jobs leaves the recording's smoke
        # scenario out: its plan is made, and the smoke it keeps is worked out there. Any other
        # plan has to hold the scenario it names.
        if replicate != 0 or (smoke["scenario"] not in scenarios and not pilot):
            raise wire.Refuse("bad_request", "wrong_field")
    outcome = spec["outcome"]
    if not isinstance(outcome, dict) or set(outcome) != {"event", "scenario"} or not _plain_text(outcome["event"], LABEL_MOST) \
            or not isinstance(outcome["scenario"], str):
        raise wire.Refuse("bad_request", "bad_value")
    # A pilot is split into jobs of one size each, so one of them leaves out the scenario the
    # change is expected to move. Any other plan has to hold it.
    if outcome["scenario"] not in scenarios and not pilot:
        raise wire.Refuse("bad_request", "wrong_field")
    return {"commit": commit, "source_repo": repo, "patch": patch, "label": label, "scenarios": list(scenarios),
            "replicates": replicates, "max_mde": held, "smoke": None if smoke is None else {"scenario": smoke["scenario"], "replicate": 0},
            "pilot": pilot, "outcome": {"event": outcome["event"], "scenario": outcome["scenario"]}, "cap_usd": spec.get("cap_usd")}


def revised(plan: dict[str, Any]) -> dict[str, Any]:
    """A demo recording plan's own request keys, read back from the plan for a revision
    (`POST /plans/{plan}/revise`). The outcome is
    read from the plan's own copy of what was asked: a plan that was not ready has no design to
    read it from, and it is exactly such a plan that is made again once its setup is accepted.
    A plan stored before that copy was kept gives it from its design."""
    block = plan.get(KIND) if isinstance(plan.get(KIND), dict) else {}
    design = block.get("design") if isinstance(block.get("design"), dict) else {}
    outcome = plan.get("outcome") if isinstance(plan.get("outcome"), dict) else {}
    if not outcome:
        outcome = design.get("outcome") if isinstance(design.get("outcome"), dict) else {}
    return {"commit": block.get("commit"), "source_repo": block.get("source_repo"), "patch": plan.get("patch"),
            "label": block.get("label"), "replicates": block.get("replicates"), "smoke": block.get("smoke"),
            "pilot": block.get("pilot"), "max_mde": block.get("max_mde"),
            "outcome": {"event": outcome.get("event"), "scenario": outcome.get("scenario")} if outcome else None}


# --- what earlier jobs of the kind left -----------------------------------------------------------


def block_of(held: dict[str, Any]) -> dict[str, Any]:
    """A job's own `demo_recording` block, as its file keeps it."""
    block = held.get(KIND)
    return block if isinstance(block, dict) else {}


def earlier_jobs(lab: labs.Lab, slug: str) -> list[dict[str, Any]]:
    return [held for held in lab.jobs_of(slug) if held["job"].get("kind") == KIND]


def spent_before(lab: labs.Lab, slug: str) -> str:
    """What every earlier demo recording job of this system spent, pilots included, added in
    decimal."""
    total = Decimal(0)
    for held in earlier_jobs(lab, slug):
        progress = held["job"].get("progress") if isinstance(held["job"].get("progress"), dict) else {}
        amount = wire.money(progress.get("spent_usd"))
        if amount is not None:
            total += Decimal(amount)
    return money(total)


def recorded_by(lab: labs.Lab, slug: str, design_sha256: str, but: str | None = None) -> str | None:
    """The earlier job that recorded this design: a job of the kind on this system that is no
    pilot, holds the same design digest and started its change side. A pilot is
    never counted, nor a job that did not get as far as its change side."""
    for held in sorted(earlier_jobs(lab, slug), key=lambda h: (h["job"].get("created_at") or "", h["job"].get("id") or "")):
        block = block_of(held)
        # A side the job started has an entry in its block, whether or not Prove got as far as a run.
        change = block["sides"].get("change") if isinstance(block.get("sides"), dict) else None
        if held["job"].get("name") != but and block.get("pilot") is False and block.get("design_sha256") == design_sha256 \
                and isinstance(change, dict):
            return str(held["job"]["name"])
    return None


def salts_in_use(lab: labs.Lab, slug: str) -> set[str]:
    """The salts a new plan may not draw: every salt a plan or a job of the kind already holds
    on this system. So a pilot's is never a recording's, and no two plans share one."""
    held: set[str] = set()
    for one in list(lab.plans.values()):
        plan = one.get("plan") if isinstance(one, dict) else None
        block = plan.get(KIND) if isinstance(plan, dict) and plan.get("system") == slug else None
        if isinstance(block, dict) and isinstance(block.get("salt"), str):
            held.add(block["salt"])
    for one in earlier_jobs(lab, slug):
        salt = block_of(one).get("salt")
        if isinstance(salt, str):
            held.add(salt)
    return held


def draw_salt(taken: set[str]) -> str:
    """A salt in Prove's own form: 16 lower-case hex characters from the operating system's
    random source. One that is taken is drawn again."""
    while True:
        salt = os.urandom(8).hex()
        if salt not in taken:
            return salt


# --- figures, kept as written ---------------------------------------------------------------------


def canonical(value: Any) -> bytes:
    """The canonical JSON of the tape format."""
    import importlib

    return importlib.import_module("poisson_labs.tape").canonical(value)  # type: ignore[no-any-return]


def design_digest(design: Any) -> str:
    return hashlib.sha256(canonical(wire.plain(design))).hexdigest()


def as_printed(figures: Any) -> dict[str, Any] | None:
    """Prove's design object with every number as the characters Prove printed, so no figure
    is a number of the lab's and none is rounded. `None` when Prove gave no object."""
    if not isinstance(figures, dict):
        return None
    return {str(key): str(value) if isinstance(value, wire.Num) else value for key, value in figures.items()
            if isinstance(value, (wire.Num, str, bool)) or value is None}


def money(amount: Decimal) -> str:
    text = format(amount.normalize(), "f") if amount != 0 else "0"
    return text if wire.MONEY.match(text) else (wire.money(text) or "0")


def rollouts(doc: Any) -> int | None:
    plan = doc.get("plan") if isinstance(doc, dict) else None
    held = plan.get("rollouts") if isinstance(plan, dict) else None
    if isinstance(held, wire.Num):
        return int(held) if held.isascii() and held.isdigit() else None
    return held if isinstance(held, int) and not isinstance(held, bool) else None


def total_usd(doc: Any) -> Decimal | None:
    cost = doc.get("cost") if isinstance(doc, dict) else None
    held = wire.money(cost.get("total_usd")) if isinstance(cost, dict) else None
    return None if held is None else Decimal(held)


# --- Prove's sweep of one side --------------------------------------------------------------------


#: The reasons a plan is held back for while it still carries its sides' figures: it was sized
#: and measured, and what holds it back is its cap or its measure.
CARRIES_FIGURES = ("no_cap", "not_measured", "over_cap", "cap_under_hold")


def sweep_words(*, dry_run: bool, spec: Path, replicates: int, max_mde: str, salt: str | None = None, pair_with: str | None = None,
                name: str | None = None) -> list[str]:
    """Prove's sweep for one side, as its words before `--json` and `--store`. The side that
    opens a pairing carries the salt, the side that joins one carries the run it pairs with:
    Prove refuses the two together. The gate's setting is always written `--max-mde=<figure>`.
    No sweep is given `--max-cost`: a side's cap is held by its gateway, call by call."""
    lead = ["sweep", "--dry-run"] if dry_run else ["sweep", "--yes"]
    named = ["--name", name] if name is not None else []
    seeds = ["--pair-with", pair_with] if pair_with is not None else ["--salt", str(salt)]
    return [*lead, *named, str(spec), *seeds, "--replicates", str(replicates), f"--max-mde={max_mde}"]


def with_store(words: list[str], store: Path) -> list[str]:
    return [*words, "--json", "--store", str(store)]


def dry_run(tree: Path, spec_folder: Path, store: Path, *, scenarios: list[str], replicates: int, max_mde: str, salt: str,
            cost: Any) -> dict[str, Any]:
    """Prove's dry run of one side, in that side's tree, on the sweep file its job would run.
    Gives `{doc, ran}`, or `{reason, sentence, data}` when the plan is not ready for it.

    Prove's exit 1 is its refusal, said with Prove's own `error:` line and nothing after it: no
    figure is read from a `next:` line, and the dry run is not asked again at another size or at
    another setting of the gate."""
    spec = specs.write(spec_folder, setup=tree / files.SETUP_NAME, code=tree, scenarios=scenarios, replicates_=replicates, cost=cost)
    if spec is None:
        raise wire.Refuse("unavailable", "tool_failed")
    args = with_store(sweep_words(dry_run=True, spec=spec, replicates=replicates, max_mde=max_mde, salt=salt), store)
    ran = tools.run(tools.PROVE, args, tree)
    if ran.code == 1:
        line, sentence = runs.refused(ran.err)
        return {"reason": "prove_refused", "sentence": sentence, "data": {"line": line}}
    if ran.code != 0:
        raise wire.Refuse("unavailable", "tool_failed")
    try:
        doc = wire.loads_exact(ran.out)
    except ValueError as error:
        raise wire.Refuse("unavailable", "tool_failed") from error
    schema = doc.get("schema") if isinstance(doc, dict) else None
    if schema != runs.SWEEP_SCHEMA:
        found = schema if isinstance(schema, str) else None
        return {"reason": "schema", "sentence": runs.SENTENCES["schema"].format(found=found), "data": {"found": found}}
    return {"doc": doc, "ran": runs.shown(args, spec)}


# --- the plan -------------------------------------------------------------------------------------


def setup_at(tree: Path) -> setups.Setup | None:
    try:
        return setups.Setup((tree / files.SETUP_NAME).read_bytes())
    except OSError:
        return None


def in_setup_order(names: list[str], order: list[str]) -> list[str]:
    return [one for one in order if one in names]


def clean(folder: Path) -> bool:
    """Whether the registered folder is the top of a git checkout with nothing uncommitted in it.
    A recording's two trees are read from their tops, so a folder further down is not one."""
    if not git.is_checkout(folder) or git.place(folder) != "":
        return False
    status = git.ask(folder, "status", "--porcelain")
    return status is not None and not status.strip()


def held_back_now(lab: labs.Lab, plan: dict[str, Any], folder: Path) -> dict[str, Any] | None:
    """What holds a stored recording plan back that is this kind's own to look at again, as its job's
    first gate does: a checkout that is not clean, a commit it no longer holds, the commit's setup no
    longer the accepted one, a capture package that is not there, a design recorded meanwhile."""
    asked = plan.get(KIND) or {}
    commit = asked.get("commit")

    def told(reason: str, **data: Any) -> dict[str, Any]:
        return {"reason": reason, "sentence": said.REASONS.get(reason) or wire.Refuse("refused", reason).sentence,
                "next": said.NEXT.get(reason), "names": None, **data}

    # A plan that was ready was made on a clean checkout: its job's first gate says when it no longer is.
    if not plan.get("ready") and not clean(folder):
        return told("not_a_clean_checkout")
    if not isinstance(commit, str) or arms.resolve(folder, commit) != commit:
        return told("old_commit_unknown")
    # A recording's checkout is a repository's top, so its setup file is at the commit's.
    entry = (git.tree(folder, commit) or {}).get(files.SETUP_NAME)
    data = git.blobs(folder, [entry.id], [files.SETUP_NAME]) if entry is not None else None
    setup = setups.Setup(data[0]) if data else None
    try:
        registration = lab.registration(folder)
    except wire.Refuse:
        registration = None
    if setup is None or setup.table is None or setup.problems(plan["system"]):
        return told("setup_invalid")
    if setups.is_unaccepted(setup, registration):
        return told("setup_unaccepted", next=f"poisson approve {plan['name']}")
    earlier = recorded_by(lab, plan["system"], str(asked.get("design_sha256"))) if asked.get("pilot") is not True else None
    if earlier is not None:
        return told("design_recorded", names=[earlier])
    return runs.capture_missing(setup.table)


def make_plan(lab: labs.Lab, req: Any, slug: str, folder: Path, spec: dict[str, Any]) -> dict[str, Any]:
    """A plan request with `kind: "demo_recording"`: the plan, written under `<home>/plans/`, and
    nothing started: no Prove sweep that is not a dry run, no gateway, no job. The exports and
    the sweep files the dry runs read are made under the name the job will have and removed."""
    from poisson_labs.server import _calls as calls

    asked = checked(spec)
    made_by_name = spec.get("made_by_name")
    where = spec.get("where") or "this_machine"
    pilot, commit, patch = asked["pilot"], asked["commit"], asked["patch"]
    here = lab.setup_of(folder)
    known = here.scenarios if here.table is not None else None
    name = lab.next_name(slug, KIND)
    work = lab.job_folder(name)
    into = work / trees.TREES
    not_ready: dict[str, Any] | None = None

    sized = True        # whether the two sides can still be sized: nothing but a missing cap holds the plan back

    def held_back(reason: str, sentence: str | None = None, next_: Any = None, names: list[str] | None = None, **data: Any) -> None:
        nonlocal not_ready, sized
        sized = sized and reason == "no_cap"
        if not_ready is None:
            not_ready = {"reason": reason, "sentence": sentence or said.REASONS.get(reason) or calls.not_ready_sentence(reason, None),
                         "next": next_ if next_ is not None else said.NEXT.get(reason), "names": names, **data}

    file: str | None = None
    design: dict[str, Any] | None = None
    design_sha256: str | None = None
    sides: dict[str, Any] | None = None
    ran: list[str] | None = None
    episodes: int | None = None
    estimate: str | None = None
    source: str | None = None
    keys: list[dict[str, Any]] = []
    scenarios = list(asked["scenarios"])
    smoke: dict[str, Any] | None = asked["smoke"]
    models: dict[str, Any] = {"client": here.get("model", "client"), "model": here.get("model", "requested")}
    setup: setups.Setup | None = None
    salt = draw_salt(salts_in_use(lab, slug))
    measure: dict[str, Any] | None = None
    made_at = lab.stamp()
    try:
        if asked["cap_usd"] is None:
            # Said before anything else that holds the plan back; its sides are still sized and measured.
            held_back("no_cap", next_=calls.not_ready_next("no_cap", name))
        # 1 and 2. A clean checkout that holds the commit.
        if where == "own_cloud":
            held_back("where_not_here")
        if not clean(folder):
            held_back("not_a_clean_checkout")
        elif arms.resolve(folder, commit) != commit:
            held_back("old_commit_unknown", said.REASONS["old_commit_unknown"])
        if sized:
            # 3. The trees: the commit exported twice, and the setup read as the commit holds it.
            try:
                trees.export(folder, commit, into)
            except trees.Refused as refused:
                in_the_way = arms.in_the_way(folder, commit)
                raise wire.Refuse("unavailable", "tool_failed",
                                  sentence=None if in_the_way is None else arms.refusal(in_the_way)) from refused
            setup = setup_at(into / trees.BASE)
            if setup is not None and setup.table is not None:
                known = setup.scenarios
                models = {"client": setup.get("model", "client"), "model": setup.get("model", "requested")}
        # A scenario the setup does not hold is no plan at all.
        named = [asked["outcome"]["scenario"], *([smoke["scenario"]] if smoke is not None else [])]
        if known is not None and any(s not in known for s in (*scenarios, *named)):
            raise wire.Refuse("bad_request", "unknown_scenario")
        if known is not None:
            scenarios = in_setup_order(scenarios, known)
        if smoke is not None and smoke["scenario"] not in scenarios:
            # Only a pilot gets here (`checked`): its smoke is the first scenario of its own list.
            smoke = {"scenario": scenarios[0], "replicate": 0}
        look: runs.Look | None = None
        if setup is not None and (into / trees.BASE).is_dir():
            # 3. The setup is the commit's: it validates, loads under the harness's loader, can be
            #    recorded, and is the text a person accepted.
            try:
                registration = lab.registration(folder)
            except wire.Refuse:
                registration = None
            look = runs.look(lab, slug, into / trees.BASE, kind="baseline", arm=None, record=True, recording=None,
                             scenarios=scenarios, replicates=asked["replicates"], environ=os.environ)
            if setup.problems(slug):
                held_back("setup_invalid", next_=calls.not_ready_next("setup_invalid", name))
            elif look.reason is not None and look.reason != "cannot_price":
                held_back(look.reason, look.sentence, **{"names": None, **look.data})
            elif setups.is_unaccepted(setup, registration):
                held_back("setup_unaccepted", next_=calls.not_ready_next("setup_unaccepted", name))
            elif (hosts := calls.hosts_held_back(lab, folder, setup, name)) is not None:
                # The recording runs live: a key would go where no person has agreed it may.
                held_back("hosts_unagreed", hosts["sentence"], hosts["next"], names=hosts["names"], hosts=hosts["hosts"])
            if look.harness is not None:
                keys = calls.key_report(folder, setup, look.key_names)
            # 4. The patch applies to the export and changes exactly one file.
            if sized:
                try:
                    file = trees.plant(into, patch)
                except trees.Refused as refused:
                    held_back("patch_refused", **refused.data)
            # 5. A recording names every scenario of the setup.
            if not pilot and known is not None and len(scenarios) != len(known):
                held_back("not_every_scenario")
        if setup is not None and all((into / side).is_dir() for side in SIDES):
            # What each side's finished conversations measure: the conversations of this system's
            # jobs, held against each side's own tree, its scenarios as that tree has them and the
            # models the commit's setup names. A plan held back for another reason carries it too.
            finished = runs.Finished(lab, folder)
            measure = {side: runs.measured(lab, slug, into / side, scenarios=scenarios, made_at=made_at, finished=finished,
                                           models=runs.side_models(into / side), held=runs.digests(into / side))
                       for side in SIDES}
        if sized and setup is not None and file is not None and measure is not None:
            # 7 and 8. Prove's dry run of each side, on the plan's salt: the base side in the export
            # of the commit, the change side in the export with the patch applied.
            store = work / "store"
            found: dict[str, dict[str, Any]] = {}
            for side in SIDES:
                found[side] = dry_run(into / side, work / SPEC[side], store, scenarios=scenarios, replicates=asked["replicates"],
                                      max_mde=asked["max_mde"], salt=salt, cost=runs.measured_cost(measure[side]))
                if "reason" in found[side]:
                    held_back(found[side]["reason"], found[side]["sentence"], **found[side]["data"])
                    break
            if sized:
                base, change = found["base"]["doc"], found["change"]["doc"]
                figures = as_printed(base.get("design_paired"))
                if figures is None:
                    held_back("schema", said.REASONS["no_design"], found=None)
                else:
                    # 6. The design, as it will be written into demo.json byte for byte: stated here,
                    #    in the plan, before anything can start.
                    design = {"change": {"label": asked["label"], "file": file},
                              "outcome": {"event": asked["outcome"]["event"], "expected": EXPECTED, "scenario": asked["outcome"]["scenario"]},
                              "scenarios": list(scenarios), "replicates": asked["replicates"], "sized_to_catch": figures,
                              "max_mde": asked["max_mde"]}
                    design_sha256 = design_digest(design)
                    sides = {"base": base, "change": change}
                    ran = [str(found["base"]["ran"]), str(found["change"]["ran"])]
                    counted = [rollouts(base), rollouts(change)]
                    episodes = None if None in counted else sum(counted)  # type: ignore[arg-type]
                    totals = [total_usd(base), total_usd(change)]
                    # 10. Either side not priced: the estimate is not known, and never 0. So is a
                    #     side with no measured figure.
                    priced = all(block["usd_per_rollout"] is not None for block in measure.values())
                    estimate = None if None in totals or not priced else money(totals[0] + totals[1])  # type: ignore[operator]
                    held = base.get("cost") if isinstance(base.get("cost"), dict) else {}
                    source = held.get("agent_basis") if isinstance(held.get("agent_basis"), str) and estimate is not None else None
            # 9. Every model the setup names has a row in the price table.
            if look is not None and look.reason == "cannot_price":
                held_back("cannot_price", look.sentence, **{"names": None, **look.data})
            # 11. A design is recorded once.
            if not pilot and design_sha256 is not None:
                earlier = recorded_by(lab, slug, design_sha256)
                if earlier is not None:
                    held_back("design_recorded", names=[earlier])
            cannot_read = runs.tool_missing()
            if cannot_read is not None:
                # Without Prove's package no conversation reads as finished: said before not_measured.
                held_back("tool_missing", cannot_read["sentence"], cannot_read["next"], names=cannot_read["names"])
            unmeasured = [one for one in scenarios if any(one in block["unmeasured"] for block in measure.values())]
            if unmeasured:
                # A smoke on the registered checkout measures them: one conversation of each.
                held_back("not_measured", runs.NOT_MEASURED.format(u=len(unmeasured), k=len(scenarios)),
                          runs.measuring_smoke(unmeasured), names=unmeasured)
            # Every side runs the system, so a capture that records nothing holds the plan back too.
            capture = runs.capture_missing(setup.table if setup is not None else None)
            if capture is not None:
                held_back("capture_missing", capture["sentence"], capture["next"], names=capture["names"])
            if any(not one["found"] for one in keys):
                missing = next(one["name"] for one in keys if not one["found"])
                no_key = calls.key_missing(missing, name, req.client)
                held_back("key_missing", no_key["sentence"], no_key["next"], names=no_key["names"])
            if calls.over_cap(estimate, asked["cap_usd"]):
                held_back("over_cap", calls.over_cap_sentence(estimate, asked["cap_usd"]), f"poisson approve {name} --cap <amount>")
            # A live side under a cap that cannot hold one call stops before its first call.
            agents = [runs.side_models(into / side)[0] for side in SIDES]
            held_under = calls.cap_under_hold(asked["cap_usd"], estimate, agents, runs.named_limits(lab, slug, agents, made_at), name,
                                              runs.request_sizes(lab, slug, agents, made_at),
                                              holds.others(lab, slug, [(into / side, None) for side in SIDES], made_at, scenarios),
                                              rows=runs.price_rows(into / SIDES[0]))
            if held_under is not None:
                held_back(held_under.pop("reason"), held_under.pop("sentence"), held_under.pop("next"), **held_under)
        elif not_ready is None:
            held_back("setup_invalid", next_=calls.not_ready_next("setup_invalid", name))
    finally:
        # The plan leaves nothing behind but its own record: the exports, the sweep files and the
        # folder they were made in are removed, whatever was found.
        shutil.rmtree(work, ignore_errors=True)
    if not_ready is not None and not_ready["reason"] not in CARRIES_FIGURES:
        # A plan that is not ready shows no figure of a run it will not make. Its design, when
        # Prove's dry runs gave one, stays in its block: it is what names the design it repeats.
        sides, ran, episodes, estimate, source = None, None, None, None, None

    stamp = made_at
    # Every side's basis, and the one line: the side's that holds the costliest measured conversation.
    source, sources = runs.side_sources(sides, measure, estimate)
    record = lab.record("poisson.api.plan/1", wire.new_id("pln", lab.clock()), name, stamp, lab.by(None, req.client))
    try:
        behind = lab.behind(slug, folder)
    except wire.Refuse:
        behind = None
    record.update(
        system=slug, kind=KIND, arm=None, from_node=None, scenarios=scenarios, where=where,
        does={"kind": KIND, "against": None}, calls=models,
        episodes=episodes, estimate_usd=estimate, estimate_source=source, estimate_sources=sources, cap_usd=asked["cap_usd"],
        covers=list(scenarios), leaves_out=[], sweep=None, keys=keys, ready=not_ready is None, not_ready=not_ready,
        approve_with={"command": f"poisson approve {name}", "url": f"{lab.origin()}/{slug}/runs/{name}"},
        expires_at=labs.expires(stamp), made_by=req.client, replaced_by=None, job=None, ran=ran,
        made_by_name=made_by_name, setup_behind=behind, same_conversations=None,
        sides=sides, measure=measure,
        # The patch's own text: the job applies what the plan holds and reads no patch file.
        patch=patch,
        # The outcome as it was asked, kept whether or not the plan got as far as a design, so the
        # plan can be made again from itself.
        outcome=dict(asked["outcome"]),
        demo_recording={"commit": commit, "source_repo": asked["source_repo"], "patch_sha256": hashlib.sha256(patch.encode("utf-8")).hexdigest(),
                        "file": file, "label": asked["label"], "scenarios": list(scenarios), "replicates": asked["replicates"],
                        "max_mde": asked["max_mde"], "smoke": smoke, "pilot": pilot, "salt": salt, "design": design,
                        "design_sha256": design_sha256, "spent_before_usd": spent_before(lab, slug)},
    )
    # A recording's cap is only ever the one its request sent; kept as every kind keeps it, for a revise.
    cap_from = "request" if asked["cap_usd"] is not None else "file"
    lab.plans[name] = {"plan": record, "idempotency_key": req.key, "body_sha256": req.digest, "call": req.call, "cap_from": cap_from}
    lab.save_plan(name)
    if req.key is not None:
        lab.keys[req.key] = {"digest": req.digest, "kind": "plan", "name": name, "made": lab.clock()}
    return record
