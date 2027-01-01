"""The fix plan: a plan request (`POST /systems/{system}/plans`) with `kind: "fix"`. It works out
what one job would run and starts nothing.

In order: the selecting run; the scenarios with a conversation that did not resolve in
it; the baseline; the old commit; whether the working tree would simulate the same scenarios as
the old commit; Prove's dry run of each side; the size of each side, which is Prove's; the
estimate, the two sides' costs added in decimal. The first thing found wrong is why the plan is
not ready, and every sentence it says is one of the fixed ones in `poisson_labs.words._fix`.

The size of change to catch is the person's (`max_mde`), and nothing is put in its place. The
number of conversations is read from Prove's refusal as a field (`replicates_needed`) and from
nowhere else: never from a command's text, and never worked out here.
"""

from __future__ import annotations

import importlib
import io
import os
import re
import shutil
import tarfile
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from poisson_labs import scenario_files
from poisson_labs.runs import _arms as arms
from poisson_labs.runs import _git as git
from poisson_labs.runs import _spec as specs
from poisson_labs.runs import _store as stores
from poisson_labs.server import _caps as caps
from poisson_labs.server import _files as files
from poisson_labs.server import _lab as labs
from poisson_labs.server import _holds as holds
from poisson_labs.server import _runs as runs
from poisson_labs.server import _scoring as scoring
from poisson_labs.server import _tools as tools
from poisson_labs.server import _wire as wire
from poisson_labs.server import engines
from poisson_labs.words import _fix as said

KIND = "fix"
#: The request keys that are a fix plan's alone.
FIELDS = ("failing_from", "base", "old_replicates")
#: The size a person gives: a plain decimal fraction, above 0 and at most 1, written as text.
_FRACTION = re.compile(r"[0-9]+(\.[0-9]+)?")
#: Where each side's sweep file is written, in the job's folder and nowhere else.
SPEC = {"old": "spec-old", "new": "spec"}
ARM = {"kind": "working_tree", "ref": None, "model": None}
SIDES = ("old", "new")
NO_RECORDER = "no_recorder"


# --- the request ----------------------------------------------------------------------------------


def max_mde_of(spec: dict[str, Any]) -> str | None:
    """`max_mde` as it was given, or `None` when it was not. Anything that is not a decimal
    string above 0 and at most 1 is 400 `bad_request`."""
    held = spec.get("max_mde")
    if held is None:
        return None
    if not isinstance(held, str) or _FRACTION.fullmatch(held) is None:
        raise wire.Refuse("bad_request", "max_mde")
    try:
        value = Decimal(held)
    except InvalidOperation as error:
        raise wire.Refuse("bad_request", "max_mde") from error
    if not Decimal(0) < value <= Decimal(1):
        raise wire.Refuse("bad_request", "max_mde")
    return held


def checked(spec: dict[str, Any]) -> None:
    """What a fix plan's request may hold, beyond what every plan's may."""
    if spec.get("arm") is not None:
        # The old side is the old commit and the new side the working tree, both fixed by the kind.
        raise wire.Refuse("bad_request", "wrong_field")
    for key in ("arms", "question", "from_node", "record", "recording"):
        if spec.get(key) is not None:
            raise wire.Refuse("bad_request", "wrong_field")
    for key in ("failing_from", "base"):
        held = spec.get(key)
        if held is not None and not (isinstance(held, str) and held and held.isprintable()):
            raise wire.Refuse("bad_request", "bad_value")
    size = spec.get("old_replicates")
    if size is not None and (isinstance(size, bool) or not isinstance(size, int) or size < 1):
        raise wire.Refuse("bad_request", "bad_value")


def revised(plan: dict[str, Any]) -> dict[str, Any]:
    """A fix plan's own request keys, read back from the plan for a revision
    (`POST /plans/{plan}/revise`)."""
    block = plan.get("fix") if isinstance(plan.get("fix"), dict) else {}
    selecting = block.get("failing_from") if isinstance(block.get("failing_from"), dict) else {}
    old = block.get("old_commit") if isinstance(block.get("old_commit"), dict) else {}
    return {"failing_from": selecting.get("name"), "max_mde": block.get("max_mde"),
            "base": old.get("sha") if old.get("from") == "base" else None, "old_replicates": block.get("old_replicates")}


# --- the selecting run, and what did not resolve in it --------------------------------------------


def did_not_resolve(doc: dict[str, Any]) -> list[str]:
    """The outcomes that mean a conversation did not resolve: each outcome the setup declares
    other than its success outcome, in the file's order. Trace is given one `--event`
    for each."""
    table = doc.get("outcomes") if isinstance(doc.get("outcomes"), dict) else {}
    success = table.get("success")
    held = table.get("failure")
    named = [held] if isinstance(held, str) else [one for one in held if isinstance(one, str)] if isinstance(held, list) else []
    if isinstance(table.get("default"), str):
        named.append(table["default"])
    out: list[str] = []
    for one in named:
        if one and one != success and one not in out:
            out.append(one)
    return out


def occurred(events: list[str], carried: set[str] | None) -> list[str]:
    """Of the outcomes that mean "did not resolve", the ones a conversation of the old run or
    of the new run ended with, in the same order: the `--event` names of Trace's `fix-check`.
    Trace refuses a name neither run carries. When what the runs carry is not known (`None`),
    or when they carry none of the names, every one is named, as before the runs were read:
    `fix-check` takes no command without an event, and Trace says which it does not find."""
    return [event for event in events if carried is not None and event in carried] or list(events)


def selecting_run(lab: labs.Lab, slug: str, key: str) -> tuple[str, dict[str, Any]]:
    """The run a name or an id selects, with the name it was found by: a comparison's selects
    its arm run, a run's that run. Anything else is 404 `not_found`."""
    try:
        found_slug, held = lab.comparison(key)
    except wire.Refuse:
        found_slug, held = slug, None
    if held is not None:
        if found_slug != slug:
            raise wire.Refuse("not_found")
        _, _, record = lab.run(str(held["comparison"]["after"]))
        return str(held["job"]["name"]), record
    found_slug, _, record = lab.run(key)
    if found_slug != slug:
        raise wire.Refuse("not_found")
    return str(record["name"]), record


def unresolved(lab: labs.Lab, folder: Path, run: dict[str, Any], events: list[str]) -> list[str]:
    """The scenarios of a run with one conversation or more whose outcome is one of `events`,
    in the order the run's rows first name them. A conversation with no outcome is not counted:
    it ended for a reason that is not the system's."""
    found: list[str] = []
    for _, served in lab.rows(folder, run):
        scenario = served.get("scenario")
        if isinstance(scenario, str) and served.get("outcome") in events and scenario not in found:
            found.append(scenario)
    return found


def newest_selecting(lab: labs.Lab, slug: str, folder: Path, events: list[str]) -> tuple[str, dict[str, Any]] | None:
    """With `failing_from` left out: the newest comparison with a conversation that did
    not resolve, else the baseline's run. `None` when the system has neither."""
    for held in lab.listed(slug):
        try:
            _, _, record = lab.run(str(held["comparison"]["after"]))
            if unresolved(lab, folder, record, events):
                return str(held["job"]["name"]), record
        except (wire.Refuse, KeyError, TypeError):
            continue
    baseline = lab.baseline_job(slug)
    if baseline is None:
        return None
    try:
        _, _, record = lab.run(str(baseline["runs"][0]["name"]))
    except (wire.Refuse, KeyError, IndexError, TypeError):
        return None
    return str(record["name"]), record


def made_worse(lab: labs.Lab, name: str | None) -> list[str]:
    """The scenarios a change made worse, as its answer names them. None for a run that is no
    change's."""
    from poisson_labs.words._found import found

    try:
        _, held = lab.comparison(str(name))
    except wire.Refuse:
        return []
    prove = lab.verdict_of(held)["prove"]
    return list(dict.fromkeys(one.scenario for one in found(wire.plain(prove)).of("worse"))) if prove is not None else []


def in_setup_order(names: list[str], setup_order: list[str]) -> list[str]:
    return [one for one in setup_order if one in names] + [one for one in names if one not in setup_order]


# --- the old commit, and the same scenarios on both sides -----------------------------------------


def scenario_patterns(folder: Path) -> list[str]:
    """The patterns of every scenario's own files: each `[[scenarios]]` table's `files`, read
    from the setup file as it stands in the system's folder. A setup with the key on no scenario
    declares no scenario file, and nothing else makes a file one."""
    return scenario_files.patterns(specs.read(folder / files.SETUP_NAME) or {})


def _listed(printed: str | None) -> list[str]:
    """The paths git printed with `-z`: one after each NUL, so a name is read whole whatever
    characters it holds."""
    return [os.path.normpath(name).replace(os.sep, "/") for name in (printed or "").split("\x00") if name]


def declared_files(folder: Path, export: Path | None = None) -> list[str]:
    """The setup file and every scenario file there is to compare, as paths from the system's
    folder: each file a scenario's `files` pattern matches among the files git lists for the
    folder (tracked, and untracked but not ignored) and, given the old commit's export, among
    the files that commit holds. A file on one side only is still named: it is a difference."""
    patterns = scenario_patterns(folder)
    held = [files.SETUP_NAME]
    if not patterns:
        return held
    names = set(_listed(git.ask(folder, "ls-files", "-z", "--cached", "--others", "--exclude-standard")))
    if export is not None:
        for top, _, found in os.walk(export):
            names |= {os.path.relpath(os.path.join(top, one), export).replace(os.sep, "/") for one in found}
    held += sorted(name for name in names if name != files.SETUP_NAME and scenario_files.is_scenario_file(patterns, name))
    return held


def at_commit(folder: Path, commit: str, rel: str) -> bytes | None:
    """One file's bytes as `git archive` gives them at a commit: what the old side would run
    on. `None` when the commit holds no such file."""
    try:
        child = git.stream(folder, "archive", "--format=tar", commit, rel)
    except OSError:
        return None
    try:
        assert child.stdout is not None
        data = child.stdout.read()
    finally:
        if child.stdout is not None:
            child.stdout.close()
        try:
            code = child.wait(git.TIMEOUT)
        except Exception:  # noqa: BLE001 - an archive that does not end is ended
            child.kill()
            child.wait()
            code = 1
    if code != 0:
        return None
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
            for member in archive:
                if member.isfile() and member.name == rel:
                    held = archive.extractfile(member)
                    return None if held is None else held.read()
    except (tarfile.TarError, OSError, ValueError):
        return None
    return None


def entry_outside(export: Path) -> bool:
    """Whether the setup's entry point, as a folder of exported code resolves it, is code from
    outside that folder: the module of `[entry] target` (or of `[conversation] turn_target`),
    looked for as the rollout's import would find it, first under each `[entry] pythonpath` and
    then in the folder itself. Outside is a module the folder does not hold, and one it reaches
    through a link to somewhere else. A setup that cannot be read, or names no entry point, is
    not judged here: the run itself refuses it."""
    harness = importlib.import_module("poisson_labs.harness.setup")
    export = Path(export)
    try:
        setup = harness.load_setup(export / files.SETUP_NAME, repo=export)
    except Exception:  # noqa: BLE001 - not this check's to refuse
        return False
    entry, conversation = getattr(setup, "entry", None), getattr(setup, "conversation", None)
    ref = entry.target if entry is not None and entry.kind == "call" and entry.target else \
        conversation.turn_target if conversation is not None else None
    if not isinstance(ref, str) or not ref:
        return False
    module = harness.split_symbol(ref)[0]
    there = os.path.realpath(export)

    def inside(path: Path) -> bool:
        here = os.path.realpath(path)
        return here == there or here.startswith(there + os.sep)

    beside = harness.turn_file(setup) if conversation is not None and ref == conversation.turn_target else None
    if beside is not None:
        return not inside(beside)
    parts = module.split(".")
    for base in harness.search_path(setup, export):
        for found in (Path(base).joinpath(*parts).with_suffix(".py"), Path(base).joinpath(*parts) / "__init__.py"):
            if found.is_file():
                return not inside(found)
    return True


def old_entry_outside(lab: labs.Lab, folder: Path, name: str, commit: str) -> bool:
    """Whether the old commit's own tree fails to hold the setup's entry point, looked at before
    a plan is ready and before anything is spent: the commit is exported beside the plan's own
    files, read, and taken away again. A commit that cannot be exported is not judged here."""
    into = lab.job_folder(name) / "old-check"
    try:
        if not arms.export(folder, commit, into):
            return False
        return entry_outside(arms.code_in(folder, into))
    except OSError:
        return False
    finally:
        shutil.rmtree(into, ignore_errors=True)
        try:
            lab.job_folder(name).rmdir()         # only when nothing else of the plan's is in it
        except OSError:
            pass


def setup_changed(folder: Path, commit: str) -> bool:
    """Whether the working tree differs from the old commit in `poisson.toml` or a scenario
    file: a file some scenario's `files` pattern matches, its path taken from the system's
    folder.

    git names the files that differ, with rename detection off so a renamed file is named by
    its old path and by its new one, and a deleted file by its path. Each is then held to its
    bytes, since a file with a new time and the same bytes is not a change. A new file git does
    not track yet is in no diff: the untracked files git does not ignore are asked for too, and
    one a pattern matches is a scenario file the old commit never had."""
    names = git.ask(folder, "diff", "--name-only", "--no-renames", "-z", commit)
    if names is None:
        return True         # git could not say: the two sides are not known to be the same
    prefix = (git.ask(folder, "rev-parse", "--show-prefix") or "").strip().rstrip("/")
    patterns = scenario_patterns(folder)
    for name in sorted(set(_listed(names))):
        rel = scenario_files.inside(name, prefix)       # git names a file from the checkout's top
        if rel is None or not (rel == files.SETUP_NAME or scenario_files.is_scenario_file(patterns, rel)):
            continue
        try:
            here = (folder / rel).read_bytes()
        except OSError:
            here = None
        if here is None or here != at_commit(folder, commit, rel):
            return True
    if patterns:
        untracked = git.ask(folder, "ls-files", "-z", "--others", "--exclude-standard")
        if untracked is None:
            return True
        if any(scenario_files.is_scenario_file(patterns, rel) for rel in _listed(untracked)):
            return True
    return False


# --- Prove's dry run of one side ------------------------------------------------------------------


@dataclass
class Side:
    """What Prove's dry run gave for one side: its `sweep/1` document and the command it was
    asked with, or why the plan is not ready."""

    replicates: int
    doc: Any = None
    ran: str | None = None
    reason: str | None = None
    sentence: str | None = None
    next: str | None = None
    data: dict[str, Any] = field(default_factory=dict)


def whole_number(value: Any) -> int | None:
    """A count a tool wrote, as a whole number above nothing, or `None`."""
    if isinstance(value, bool):
        return None
    if isinstance(value, wire.Num):
        return int(value) if value.isascii() and value.isdigit() and int(value) > 0 else None
    return value if isinstance(value, int) and value > 0 else None


def words_of(*, dry_run: bool, spec: Path, base_run: str, replicates: int, max_mde: str, name: str | None = None) -> list[str]:
    """Prove's sweep for one side, as its words before `--json` and `--store`: paired with the
    baseline's run, at the side's size, able to see the size the person asked for. No cap is a
    word of it: the gateway holds each side's cap while it runs."""
    lead = ["sweep", "--dry-run"] if dry_run else ["sweep", "--yes"]
    named = ["--name", name] if name is not None else []
    return [*lead, *named, str(spec), "--pair-with", base_run, "--replicates", str(replicates), "--max-mde", max_mde]


def dry_run(lab: labs.Lab, folder: Path, name: str, side: str, *, scenarios: list[str] | None, replicates: int,
            cost: Any, base_run: str, max_mde: str) -> Side:
    """Prove's dry run of one side, on the sweep file its job would run, written under the name
    the job will have and taken away again once Prove has read it. `cost` is what the side
    declares a rollout to cost, its measured figure, or `None` for a side that is not measured.

    When Prove's power gate refuses the side, its size is the refusal's `replicates_needed`
    field and the dry run is asked again at it, once. A refusal that names the earlier run
    is the baseline's being too short. A refusal that carries no field is
    `size_not_worked_out`: the number in a command's text is never read."""
    found = Side(replicates=replicates)
    spec_folder = lab.job_folder(name) / SPEC[side]
    try:
        asked_again = False
        while True:
            spec = specs.write(spec_folder, setup=folder / files.SETUP_NAME, code=folder, scenarios=scenarios,
                               replicates_=found.replicates, cost=cost)
            if spec is None:
                raise wire.Refuse("unavailable", "tool_failed")
            args = tools.prove(folder, *words_of(dry_run=True, spec=spec, base_run=base_run, replicates=found.replicates, max_mde=max_mde))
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
                found.doc, found.ran = doc, runs.shown(args, spec, folder)
                return found
            if ran.code != 1:
                raise wire.Refuse("unavailable", "tool_failed")
            try:
                refusal = wire.loads_exact(ran.out) if ran.out.strip() else None
            except ValueError:
                refusal = None
            if isinstance(refusal, dict) and refusal.get("schema") == runs.SWEEP_SCHEMA:
                sentence = refusal.get("sentence") if isinstance(refusal.get("sentence"), str) else None
                needed = whole_number(refusal.get("replicates_needed"))
                if refusal.get("earlier_run") is not None:
                    found.reason, found.sentence = "baseline_too_small", sentence or said.REASONS["size_not_worked_out"]
                    found.next = said.NEXT_BASELINE if needed is None else said.NEXT_BASELINE_AT.format(replicates=needed)
                    return found
                if needed is not None and not asked_again and needed != found.replicates:
                    found.replicates, asked_again = needed, True
                    continue
                found.reason, found.sentence = "size_not_worked_out", said.REASONS["size_not_worked_out"]
                found.data = {"line": sentence}
                return found
            found.reason, found.sentence = "size_not_worked_out", said.REASONS["size_not_worked_out"]
            found.data = {"line": runs.error_line(ran.err)}
            return found
    finally:
        shutil.rmtree(spec_folder, ignore_errors=True)
        try:
            lab.job_folder(name).rmdir()
        except OSError:
            pass


def rollouts(doc: Any) -> int | None:
    """How many conversations a side's dry run plans, as Prove's document says."""
    plan = doc.get("plan") if isinstance(doc, dict) else None
    return whole_number(plan.get("rollouts")) if isinstance(plan, dict) else None


def side_replicates(doc: Any) -> int | None:
    """The size Prove's dry run planned a side at: its document's `plan.replicates`."""
    plan = doc.get("plan") if isinstance(doc, dict) else None
    return whole_number(plan.get("replicates")) if isinstance(plan, dict) else None


def total_usd(doc: Any) -> Decimal | None:
    cost = doc.get("cost") if isinstance(doc, dict) else None
    held = wire.money(cost.get("total_usd")) if isinstance(cost, dict) else None
    return None if held is None else Decimal(held)


def money(amount: Decimal) -> str | None:
    """An amount worked out in decimal, as a money string of the contract."""
    text = format(amount.normalize(), "f") if amount != 0 else "0"
    return text if wire.MONEY.match(text) else wire.money(text)


# --- the plan -------------------------------------------------------------------------------------


def records(folder: Path) -> tuple[bool, str | None]:
    """Whether the job will record, asked of the recorder at each call: the seam is
    read now, never kept, since a module that lands later only has to set it."""
    recorder = engines.recorder
    if recorder is None:
        return False, NO_RECORDER
    try:
        can, reason = recorder.can_record(folder)
    except Exception:  # noqa: BLE001 - a recorder that cannot answer records nothing
        return False, "cannot_record"
    return (True, None) if can else (False, reason if isinstance(reason, str) and reason else "cannot_record")


def held_back_now(lab: labs.Lab, plan: dict[str, Any], folder: Path) -> dict[str, Any] | None:
    """What holds a stored fix plan back that is this kind's own to look at again: an old commit the
    checkout no longer holds."""
    sha = ((plan.get("fix") or {}).get("old_commit") or {}).get("sha")
    if git.is_checkout(folder) and isinstance(sha, str) and arms.resolve(folder, sha) == sha:
        return None
    return {"reason": "old_commit_unknown", "sentence": said.REASONS["old_commit_unknown"], "next": None, "names": None}


def make_plan(lab: labs.Lab, req: Any, slug: str, folder: Path, spec: dict[str, Any]) -> dict[str, Any]:
    """A plan request with `kind: "fix"`: the plan, written under `<home>/plans/`, and nothing
    started: no Prove sweep that is not a dry run, no Trace run, no job."""
    from poisson_labs.server import _calls as calls

    checked(spec)
    max_mde = max_mde_of(spec)
    if max_mde is None:
        # No size of change is ever put in the place of one nobody gave: no plan is made.
        raise wire.Refuse("bad_request", "missing_field",
                          sentence=f"The request leaves out max_mde. {said.REASONS['no_detectable_change']}")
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
    given = spec.get("scenarios")
    if setup.table is not None and any(s not in setup.scenarios for s in given or []):
        raise wire.Refuse("bad_request", "unknown_scenario")
    events = did_not_resolve(doc)

    # 1. The selecting run: unknown is 404, and no plan is made.
    key = spec.get("failing_from")
    selecting = selecting_run(lab, slug, key) if key is not None else newest_selecting(lab, slug, folder, events)
    selecting_name, selecting_record = selecting if selecting is not None else (None, None)

    try:
        registration = lab.registration(folder)
    except wire.Refuse:
        registration = None
    setup_state = "setup_invalid" if setup.problems(slug) else "setup_unaccepted" if calls.setups.is_unaccepted(setup, registration) else None

    # 2. The scenarios: those of the selecting run with a conversation that did not resolve, or
    #    the subset given. A named one with none is said by name, never in the sentence.
    failing = in_setup_order(unresolved(lab, folder, selecting_record, events), setup.scenarios) if selecting_record is not None else []
    scenarios = in_setup_order(list(given), setup.scenarios) if given is not None else failing
    wrong = [s for s in given or [] if s not in failing]

    # 3. The baseline, and whether the selecting run shares its seeds.
    baseline = lab.baseline_job(slug)
    base = baseline["runs"][0] if baseline is not None and baseline.get("runs") else None
    base_run = str(base["prove_run"]) if base is not None else None
    same_seeds = None
    if base_run is not None and selecting_record is not None:
        store = Path(tools.store_of(folder))
        try:
            mine = stores.salt(store, str(selecting_record["prove"]["run_id"]))
            theirs = stores.salt(store, base_run)
            same_seeds = mine is not None and mine == theirs
        except Exception:  # noqa: BLE001 - a manifest Prove's reader cannot give: the seeds are not known to be the same
            same_seeds = False

    # 4. The old commit: `base`, else the commit the selecting run ran on, clean.
    old_commit: dict[str, Any] | None = None
    ran_on = selecting_record.get("commit") if selecting_record is not None else None
    if spec.get("base") is not None:
        sha = arms.resolve(folder, spec["base"]) if git.is_checkout(folder) else None
        old_commit = None if sha is None else {"sha": sha, "from": "base"}
    elif selecting_record is not None:
        if isinstance(ran_on, dict) and isinstance(ran_on.get("sha"), str) and ran_on.get("dirty") is False:
            sha = arms.resolve(folder, ran_on["sha"]) if git.is_checkout(folder) else None
            old_commit = None if sha is None else {"sha": sha, "from": "selecting_run"}

    can_record, records_reason = records(folder)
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
    if selecting_record is None:
        held_back("no_baseline", next_=said.NEXT_BASELINE)
    elif not failing:
        held_back("none_did_not_resolve")
    elif wrong:
        held_back("not_a_failing_scenario", names=wrong)
    if base is None:
        held_back("no_baseline", next_=said.NEXT_BASELINE)
    if old_commit is None:
        # On a demo system the reason is the demo's own: its planted change is never committed.
        on_demo = runs.demo_of(folder, None) is not None
        edited = spec.get("base") is None and isinstance(ran_on, dict) and ran_on.get("dirty") is True
        if edited and not on_demo:
            # The edit was measured from the folder and its commit holds none of it. The working
            # tree can still be measured against the baseline, which needs no old side.
            held_back("old_commit_unknown", said.never_committed(made_worse(lab, selecting_name)), said.NEXT_COMPARE)
        else:
            held_back("old_commit_unknown", said.REASONS["old_commit_unknown_demo"] if on_demo else None)
    elif setup_changed(folder, old_commit["sha"]):
        held_back("setup_changed")
    elif old_entry_outside(lab, folder, name, old_commit["sha"]):
        held_back("old_side_not_old_code")
    # A change that edits the setup file is said as that before the file's own state:
    # an edited file is also one no person has accepted as it stands.
    if setup_state is not None:
        held_back(setup_state, next_=calls.not_ready_next(setup_state, name))
    elif (asked := calls.hosts_held_back(lab, folder, setup, name)) is not None:
        # Both sides run live: a key would go where no person has agreed it may.
        held_back("hosts_unagreed", asked["sentence"], asked["next"], names=asked["names"], hosts=asked["hosts"])
    elif where == "own_cloud":
        held_back("where_not_here")
    elif (scored := scoring.held_back(lab, folder, baseline)) is not None:
        # The new side is compared with the baseline, so both are scored one way.
        held_back(scored["reason"], scored["sentence"], scored["next"], names=scored["names"])

    # 6 to 9. Each side's measure, Prove's dry run of each side, its size, and the estimate.
    sides: dict[str, Any] | None = None
    ran: list[str] | None = None
    episodes: int | None = None
    estimate: str | None = None
    source: str | None = None
    measure: dict[str, Any] | None = None
    stamp = lab.stamp()
    if sized:
        assert base_run is not None and old_commit is not None
        size = specs.replicates(doc)
        found = runs.look(lab, slug, folder, kind="compare", arm=dict(ARM), record=False, recording=None, scenarios=None,
                          replicates=size, environ=os.environ)
        if found.harness is not None:
            keys = calls.key_report(folder, setup, found.key_names)
        # A file with no cap is refused by the open harness for that alone; the plan has already
        # said `no_cap`, and its sides are sized and measured all the same.
        capless = cap is None and found.reason == "setup_invalid"
        if found.reason is not None and found.reason != "cannot_price" and not capless:
            held_back(found.reason, found.sentence, **found.data)
        else:
            # What each side's finished conversations measure. The old side runs the old commit,
            # so its scenarios are read as that commit holds them; both sides run the setup's models.
            models = runs.side_models(folder)
            finished = runs.Finished(lab, folder)
            measure = {
                "old": runs.measured(lab, slug, folder, scenarios=list(scenarios), made_at=stamp, models=models, finished=finished,
                                     held=runs.digests(folder, commit=old_commit["sha"])),
                "new": runs.measured(lab, slug, folder, scenarios=None, made_at=stamp, models=models, finished=finished)}
            old = dry_run(lab, folder, name, "old", scenarios=list(scenarios), cost=runs.measured_cost(measure["old"]), base_run=base_run,
                          max_mde=max_mde, replicates=spec["old_replicates"] if spec.get("old_replicates") is not None else size)
            new = dry_run(lab, folder, name, "new", scenarios=None, cost=runs.measured_cost(measure["new"]), base_run=base_run,
                          max_mde=max_mde, replicates=size)
            if found.reason is not None:
                held_back(found.reason, found.sentence, **found.data)
            for side in (old, new):
                if side.reason is not None:
                    held_back(side.reason, side.sentence, side.next, **side.data)
            if old.doc is not None and new.doc is not None:
                sides = {"old": old.doc, "new": new.doc}
                ran = [str(old.ran), str(new.ran)]
                counted = [rollouts(old.doc), rollouts(new.doc)]
                episodes = None if None in counted else sum(counted)  # type: ignore[arg-type]
                totals = [total_usd(old.doc), total_usd(new.doc)]
                # Either side not priced: the estimate is not known, and never 0.
                # So is a side with no measured figure: what Prove prints for it is no estimate.
                priced = all(block["usd_per_rollout"] is not None for block in measure.values())
                estimate = None if None in totals or not priced else money(totals[0] + totals[1])  # type: ignore[operator]
                cost = new.doc.get("cost") if isinstance(new.doc.get("cost"), dict) else {}
                source = cost.get("agent_basis") if isinstance(cost.get("agent_basis"), str) and estimate is not None else None
            cannot_read = runs.tool_missing()
            if cannot_read is not None:
                # Without Prove's package no conversation reads as finished: said before not_measured.
                held_back("tool_missing", cannot_read["sentence"], cannot_read["next"], names=cannot_read["names"])
            unmeasured = [one for one in setup.scenarios if any(one in block["unmeasured"] for block in measure.values())]
            if unmeasured:
                # The smoke named is the first unmeasured side's; every unmeasured scenario is named.
                first = next(block for block in measure.values() if block["unmeasured"])
                known = [one for one in setup.scenarios if any(one in [row["scenario"] for row in block["scenarios"]] for block in measure.values())]
                held_back("not_measured", runs.NOT_MEASURED.format(u=len(unmeasured), k=len(known)),
                          runs.measuring_smoke(list(first["unmeasured"])), names=unmeasured)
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
            agents = [models[0]]
            held_under = calls.cap_under_hold(cap, estimate, agents, runs.named_limits(lab, slug, agents, stamp), name,
                                              runs.request_sizes(lab, slug, agents, stamp),
                                              holds.others(lab, slug, [(folder, None)], stamp), rows=runs.price_rows(folder))
            if held_under is not None:
                held_back(held_under.pop("reason"), held_under.pop("sentence"), held_under.pop("next"), **held_under)

    # Every side's basis, and the one line: the side's that holds the costliest measured conversation.
    source, sources = runs.side_sources(sides, measure, estimate)
    record = lab.record("poisson.api.plan/1", wire.new_id("pln", lab.clock()), name, stamp, lab.by(None, req.client))
    try:
        behind = lab.behind(slug, folder)
    except wire.Refuse:
        behind = None
    record.update(
        system=slug, kind=KIND, arm=None, from_node=None, scenarios=scenarios, where=where,
        does={"kind": KIND, "against": base["name"] if base is not None else None},
        calls={"client": setup.get("model", "client"), "model": setup.get("model", "requested")},
        episodes=episodes, estimate_usd=estimate, estimate_source=source, estimate_sources=sources, cap_usd=cap,
        # The new side covers every scenario of the setup: it is what the comparison is made of.
        covers=list(setup.scenarios), leaves_out=[],
        sweep=None if sides is None else sides["new"], keys=keys, ready=not_ready is None, not_ready=not_ready,
        approve_with={"command": f"poisson approve {name}", "url": f"{lab.origin()}/{slug}/runs/{name}"},
        expires_at=labs.expires(stamp), made_by=req.client, replaced_by=None, job=None, ran=ran,
        made_by_name=made_by_name, setup_behind=behind, same_conversations=None,
        sides=sides, measure=measure, **({"says": lines} if (lines := [*held_to, *calls.live_lines(lab, folder, setup, keys)]) else {}),
        fix={"failing_from": None if selecting_record is None else {"name": selecting_name, "run": selecting_record["name"]},
             "scenarios": scenarios, "old_commit": old_commit,
             "baseline": None if base is None else {"name": base["name"], "commit": base.get("commit")},
             "max_mde": max_mde, "same_seeds": same_seeds, "records": can_record, "records_reason": records_reason,
             "old_replicates": spec.get("old_replicates")},
    )
    # Where the cap came from, so a revise drops a cap that was the file's once the file says less.
    lab.plans[name] = {"plan": record, "idempotency_key": req.key, "body_sha256": req.digest, "call": req.call, "cap_from": cap_from}
    lab.save_plan(name)
    if req.key is not None:
        lab.keys[req.key] = {"digest": req.digest, "kind": "plan", "name": name, "made": lab.clock()}
    return record
