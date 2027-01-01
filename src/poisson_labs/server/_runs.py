"""Local runs, as the server plans them: what a plan must find before it is ready, and
the job's own Prove spec for the dry run.

A plan is looked at in a fixed order, and the first thing found wrong is why it is not ready:
the open harness's loader refusing the setup file (after the server's own problems and its
not-accepted check, which the caller makes first), a metric rule's adapter, a system whose model
clients would not pass the lab's gateway (for every plan) or that cannot be recorded (for a plan
that records or replays), the arm's own conditions (`ref`, `local`, `replay`), and a model the price table
does not hold. Nothing here starts a job, calls a model, or writes in the person's folder.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import shutil
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from . import _files as files
from . import _tools as tools
from . import _wire as wire
from . import engines

ARMS = ("working_tree", "model", "ref", "local", "replay")
ADAPTERS = ("deepeval", "ragas")
SIDE = "new"
SWEEP_SCHEMA = "poisson-prove.sweep/1"
CHECK_SCHEMA = "poisson-prove.check/1"
RUNS_SCHEMA = "poisson-prove.runs/1"

UNTRACKED_LINE = "This runs the files git holds at that commit. Files git does not track are not in it."
REPLAY_LINE = "It replays recorded replies: no key is used and no model is called."
RECORDS_LINE = "It makes the run and records it, so it can be replayed at $0."
FIX_LINE = "Let this client read its address from the environment."

SENTENCES = {
    "unknown_ref": "The ref {name} names no commit in this checkout.",
    "not_a_checkout": "This system's folder is not a git checkout, so there is no commit to run.",
    "local_model_missing": "The model server on this machine does not hold {name}. To pull it: {command}",
    "no_recording": "{count} of this plan's conversations have no recording to replay.",
    "no_recording_named": "This plan names no recording to replay: {count} of its conversations have none.",
    "cannot_record": "This system cannot be recorded or replayed: a model client is built on a fixed address ({cite}). " + FIX_LINE,
    "cannot_record_unread": "This system cannot be recorded or replayed: its model clients could not be read. " + FIX_LINE,
    "unset_address": ("A model client takes its address from something a run does not set ({cite}), so its calls would not pass "
                      "the lab's gateway. Let it read {variable}, or give it no address."),
    "cannot_price": ("The price table (version {table}) holds no price for {name}, so a run could not be held to its cap. "
                     "Name another model."),
    # The same of the model `[model] requested` names, the one model the setup file can give a price for.
    "cannot_price_requested": ("The price table (version {table}) holds no price for {name}, so a run could not be held to its cap. "
                               "Name another model, or give its price under [model.price] in poisson.toml."),
    # A setup file whose price for that model is 0: nothing would count against the cap.
    "cannot_price_zero": ("The price table (version {table}) holds no price for {name}, and poisson.toml gives its {kinds} price as 0, "
                          "so a run could not be held to its cap. Name another model, or give its price under [model.price] in poisson.toml."),
    "setup_invalid": "poisson.toml does not run as it stands: {why}",
    "no_host": "poisson.toml does not run as it stands: it has no [[hosts]] row for {name}, the provider of the model {model}.",
    "bad_adapter": "poisson.toml does not run as it stands: a metric rule names the adapter {name}, and the lab has deepeval and ragas.",
    "metric_adapter_missing": "A metric rule needs {name}, which is not installed. Install it with: pip install 'poisson-labs[{name}]'",
    "schema": "Prove printed a document this version of the lab does not know ({found}). A newer version of the lab is needed.",
    "prove_refused": "Prove refused this plan. Its error line: {line}",
    "prove_refused_no_line": "Prove refused this plan. {line}",
}


@dataclass
class Look:
    """What a plan found: why it is not ready (or `None`), the data that reason names, the
    plan's fixed lines, the arm as the plan carries it, and what its job will need."""

    reason: str | None = None
    sentence: str | None = None
    data: dict[str, Any] = field(default_factory=dict)
    says: list[str] = field(default_factory=list)
    arm: dict[str, Any] | None = None
    key_names: list[str] = field(default_factory=list)
    harness: Any = None                 # the setup as the open harness loads it, or None
    replay: bool = False
    tapes: Path | None = None           # the recording's side folder, for a replay
    local: str | None = None            # the local server's address, for a `local` arm

    def refuse(self, reason: str, sentence: str, **data: Any) -> None:
        if self.reason is None:
            self.reason, self.sentence, self.data = reason, sentence, data


def not_ready(look_: Look) -> dict[str, Any]:
    """A plan's `not_ready`: `{reason, sentence, next}` and, each in a key of its own, the data
    the reason names."""
    return {"reason": look_.reason, "sentence": look_.sentence, "next": None, **look_.data}


def lab_version() -> str:
    return str(importlib.import_module("poisson_labs").__version__)


def model_table(folder: Path) -> Any:
    """The setup file's `[model]` as the harness's loader reads it, or `None` for one that does
    not load. The rest of the file is not looked at: a file with no cap yet has its price."""
    from poisson_labs.runs import _spec as specs

    try:
        return importlib.import_module("poisson_labs.harness.setup")._model(specs.read(folder / files.SETUP_NAME) or {})
    except (OSError, ValueError, TypeError):
        return None


def price_rows(folder: Path) -> list[dict[str, Any]]:
    """The rows this system's calls are priced at: the table's, and its setup file's own price
    for the model it requests where the table has none. The gateway of its run reads the same."""
    return importlib.import_module("poisson_labs.tape._prices").rows_for(model_table(folder))  # type: ignore[no-any-return]


def cannot_price(folder: Path, model: str) -> str:
    """The sentence of a plan held back for a model with no price: what to do about it, which for
    the model `[model] requested` names is also to give its price in the setup file."""
    spec = model_table(folder)
    if spec is None or spec.requested != model:
        return SENTENCES["cannot_price"].format(name=model, table=lab_version())
    zero = importlib.import_module("poisson_labs.tape._prices").zero_prices(spec.price) if spec.price is not None else []
    return SENTENCES["cannot_price_zero" if zero else "cannot_price_requested"].format(name=model, table=lab_version(), kinds=" and ".join(zero))


#: What a live plan says when a model it calls is priced from the setup file: the price, the day it
#: was read, and what the file gives no price for. Its start is fixed, for the surfaces that give it
#: a row of its own.
FILE_PRICE_START = "The price of the system's model is poisson.toml's, "
FILE_PRICE_LINE = (FILE_PRICE_START + "{read}: {input} a million input tokens, {cached} cached, and {output} a million output tokens. "
                   "Cache writes and very long prompts are counted at the highest rate the lab's price table has for {provider}.")


def file_price_line(folder: Path, arms: Any = (None,)) -> str | None:
    """That line for a plan whose sides run on these arms, or `None` when none of their models is
    priced from the setup file. Each price is the one a token is counted at, as the gateway asks for it."""
    own = next((row for row in price_rows(folder) if row.get("from_file") is True), None)
    if own is None:
        return None
    called: set[str | None] = set()
    for arm in arms:
        agent, user, judges = side_models(folder, arm)
        local = isinstance(arm, dict) and arm.get("kind") == "local"
        called.update([None if local else agent, user, *judges])
    if own["model"] not in called:
        return None
    from poisson_labs.model import _api as api

    prices = importlib.import_module("poisson_labs.tape._prices")
    counted = prices.rates(own, 0)
    if counted is None:
        return None

    def dollars(kind: str) -> str:
        text = prices.money(counted[kind])
        whole, _, part = text.partition(".")
        return f"${whole}.{part.ljust(2, '0')}" if part else f"${whole}"

    return FILE_PRICE_LINE.format(read=f"read {own['as_of']}" if own["as_of"] else "with no date given", input=dollars("input"),
                                  cached=dollars("cache_read"), output=dollars("output"), provider=api.NAMES.get(own["provider"], own["provider"]))


def priced(model: str, rows: list[dict[str, Any]]) -> bool:
    """Whether one of these price rows is this model's."""
    return any(row.get("model") == model for row in rows)


def client_provider(client: str) -> str:
    """The model host a model client talks to: its framework row's provider, else the client's
    own name (a client that is no framework is named for its host)."""
    from . import _setup as setups     # the one lookup, shared with the setup file's own key variable

    return setups.client_provider(client)


def provider_of(model: str) -> str:
    """The provider a model is asked at: its row's in the price table, else Anthropic for a
    `claude-` model and OpenAI for any other."""
    for row in importlib.import_module("poisson_labs.model").prices():
        if row.get("model") == model and isinstance(row.get("provider"), str):
            return str(row["provider"])
    return "anthropic" if model.startswith("claude-") else "openai"


def _plain(text: str, folder: Path) -> str:
    """A loader's sentence with no path of this machine in it."""
    for path in {str(folder), str(folder.resolve())}:
        text = text.replace(path + "/", "").replace(path, "the system's folder")
    return " ".join(text.split())[:400]


def load_harness(folder: Path) -> tuple[Any, str | None]:
    """The setup as the open harness's loader reads it, or the loader's own sentence refusing
    it. Nothing of the system's code is imported to do it."""
    setup = importlib.import_module("poisson_labs.harness.setup")
    try:
        return setup.load_setup(folder / files.SETUP_NAME, repo=folder), None
    except setup.SetupError as refused:
        return None, _plain(str(refused), folder)
    except (OSError, ValueError) as refused:
        return None, _plain(str(refused) or type(refused).__name__, folder)


def recordable_cite(folder: Path) -> str | None:
    """Where the recorder found a model client whose address a run does not give it:
    `<path>:<line>`, the path from the system's folder, or `None` when it names none."""
    cited = getattr(engines.recorder, "cited", None)
    try:
        one = cited(folder) if callable(cited) else None
    except Exception:  # noqa: BLE001 - a read that cannot be made cites nothing
        return None
    return one if isinstance(one, str) and one and not one.startswith(("/", "~")) else None


def cannot_record(folder: Path, *, recorded: bool) -> tuple[str, dict[str, Any]] | None:
    """Why a plan on this folder is held back as `cannot_record`: its sentence, and the keys its
    `not_ready` carries beside it (`cite`, the line, and `why`, the word), or `None`.

    Every plan, live or replayed, recorded or not: a model client that does not take its
    address from the variable a run sets would call wherever its code says, and on this
    machine nothing would stop it, so its calls would pass no gateway and nothing would hold
    them to the cap. The lab's own read of the folder says so, whatever recorder is at the
    seam. A plan that records or replays (`recorded`) also asks the recorder at the seam."""
    held = importlib.import_module("poisson_labs.tape").unrecordable(folder)
    if held is not None:
        cite = held["cite"] if isinstance(held["cite"], str) and not held["cite"].startswith(("/", "~")) else None
        if held["why"] == "unset_address" and cite and held["variable"]:
            sentence = SENTENCES["unset_address"].format(cite=cite, variable=held["variable"])
        else:
            sentence = SENTENCES["cannot_record"].format(cite=cite) if cite else SENTENCES["cannot_record_unread"]
        return sentence, {"cite": cite, "why": held["why"]}
    if recorded:
        recorder = engines.recorder
        try:
            can, _ = recorder.can_record(folder) if recorder is not None else (False, "no_recorder")
        except Exception:  # noqa: BLE001 - a recorder that cannot answer records nothing
            can = False
        if not can:
            cite = recordable_cite(folder)
            return (SENTENCES["cannot_record"].format(cite=cite) if cite else SENTENCES["cannot_record_unread"]), {"cite": cite}
    return None


def conversations(doc: dict[str, Any], scenarios: list[str] | None, replicates: int) -> int:
    """How many conversations a plan's sweep makes: its scenarios, times every other axis's
    values, times its replicates."""
    from poisson_labs.runs import _spec as specs

    cells = len(specs.scenario_ids(doc) if scenarios is None else scenarios)
    axes = doc.get("axes") if isinstance(doc.get("axes"), dict) else {}
    for name, axis in axes.items():
        if name != "scenario" and isinstance(axis, dict) and isinstance(axis.get("values"), list):
            cells *= max(1, len(axis["values"]))
    return cells * replicates


def uncovered(tapes: Path | None, doc: dict[str, Any], scenarios: list[str] | None, replicates: int,
              paired: list[tuple[str, int, str]] | None = None) -> int:
    """How many of a plan's conversations have no tape in a recording's side folder.

    A replay finds a conversation's tape by its cell and its seed, the file's own name
    (`<config_hash>-<seed>.jsonl.gz`), and by nothing else. So a tape is counted once, under the
    cell and seed its header names, and only when it is the file a replay would open for them:
    a file of another name serves no conversation, whatever scenario its header names.

    `paired` is the conversations the plan's run is paired with, each `(config_hash, seed,
    scenario)`: a comparison runs the baseline's own cells and seeds. Each of those of a planned
    scenario needs the tape of its name. For a scenario `paired` holds nothing of, and with no
    pairing at all, a cell's conversations are counted against the tapes of its scenario: a
    conversation is a cell and a replicate, and each tape serves one."""
    from poisson_labs.runs import _spec as specs

    wanted = specs.scenario_ids(doc) if scenarios is None else list(scenarios)
    others = 1
    axes = doc.get("axes") if isinstance(doc.get("axes"), dict) else {}
    for name, axis in axes.items():
        if name != "scenario" and isinstance(axis, dict) and isinstance(axis.get("values"), list):
            others *= max(1, len(axis["values"]))
    served: set[tuple[str, int]] = set()
    held: dict[str, int] = {}
    if tapes is not None and tapes.is_dir():
        tape = importlib.import_module("poisson_labs.tape")
        fmt = importlib.import_module("poisson_labs.tape._format")
        for path in sorted(tapes.glob("*.jsonl.gz")):
            try:
                header, _ = tape.read_tape(path)
            except Exception:  # noqa: BLE001 - a tape that cannot be read serves nothing
                continue
            cell, seed = (header.get("config_hash"), header.get("seed")) if isinstance(header, dict) else (None, None)
            if not isinstance(cell, str) or isinstance(seed, bool) or not isinstance(seed, int) or path.name != fmt.tape_name(cell, seed):
                continue                       # not the file a replay opens for the conversation it names
            served.add((cell, seed))
            scenario = header.get("scenario")
            if isinstance(scenario, str):
                held[scenario] = held.get(scenario, 0) + 1
    missing = 0
    for scenario in wanted:
        pairs = {(cell, seed) for cell, seed, of in paired or [] if of == scenario}
        if pairs:
            missing += sum(1 for pair in pairs if pair not in served)
        else:
            missing += max(0, replicates * others - held.get(scenario, 0))
    return missing


def paired_conversations(folder: Path, baseline: dict[str, Any] | None) -> list[tuple[str, int, str]] | None:
    """The conversations a comparison is paired with: the cell, seed and scenario of each row
    of the baseline's run, read through Prove's reader. `None` with no baseline, and when a row
    cannot be read that way: then nothing is known of the seeds the run will open."""
    from poisson_labs.runs import _store as stores

    run_id = (baseline.get("runs") or [{}])[0].get("prove_run") if isinstance(baseline, dict) else None
    if not isinstance(run_id, str):
        return None
    out: list[tuple[str, int, str]] = []
    try:
        for row in stores.rows(Path(tools.store_of(folder)), run_id):
            cell, seed, scenario = row.get("config_hash"), row.get("seed"), stores.scenario_of(row)
            if scenario is None:
                continue
            if not isinstance(cell, str) or isinstance(seed, bool) or not hasattr(seed, "__index__"):
                return None
            out.append((cell, int(seed), scenario))
    except Exception:  # noqa: BLE001 - Prove not importable, or a run its reader cannot read
        return None
    return out


def demo_of(folder: Path, arm_kind: Any, *, live: bool = False) -> Any:
    """The installed demo a folder is a system of, for a run of the folder's own tree; `None`
    for any other folder, for an arm that runs other code or another model, and for a run that
    is made live (`live`): a demo folder's tree that is the person's own edit, with its keys
    found (`live_edit`), or a job whose plan was made that way (`planned_live`)."""
    if live or arm_kind not in (None, "working_tree"):
        return None
    return importlib.import_module("poisson_labs.demo").of(folder)


#: What a comparison made live on a demo system says of the baseline it pairs with.
DEMO_BASELINE_LINE = "The baseline it is compared with ran on the demo's recorded replies."


def live_keys(harness: Any) -> list[str]:
    """The key variables a live run of a setup's own tree needs: the `env` of the host row of
    its agent's client, of its simulated customer's model and of each judge's model."""
    rows = list(getattr(harness, "hosts", ()) or ())
    providers = [client_provider(harness.model.client)]
    if harness.conversation is not None:
        providers.append(provider_of(harness.conversation.simuser_model))
    providers += [provider_of(rule.model) for rule in harness.rules if rule.when == "metric" and rule.model]
    return list(dict.fromkeys(row.env for provider in providers for row in rows if row.name == provider))


def live_edit(folder: Path, arm_kind: Any, key_found: Any) -> bool:
    """Whether a run of a demo folder's own tree is made live: the tree is neither of the
    demo's two versions, so no recorded reply was made for it, and every key a live run of it
    needs is found on this machine (`key_found(name)`). Only where each key is gets looked at;
    no key's value is read. False for a folder that is not a demo's, for the demo's own two
    versions, for a setup that does not load, and while a key is not found."""
    if arm_kind not in (None, "working_tree"):
        return False
    demos = importlib.import_module("poisson_labs.demo")
    demo = demos.of(folder)
    if demo is None or demos.side_of(folder, demo) is not None:
        return False
    harness, _ = load_harness(folder)
    if harness is None:
        return False
    try:
        names = live_keys(harness)
        return bool(names) and all(key_found(name) for name in names)
    except Exception:  # noqa: BLE001 - a setup whose keys cannot be worked out stays on the demo's rules
        return False


def planned_live(plan: Any) -> bool:
    """Whether a plan's run was planned to call its models: its lines do not say it replays
    recorded replies. A job follows its plan, so a plan made on recorded replies never runs
    live, whatever its folder holds when the job starts."""
    says = plan.get("says") if isinstance(plan, dict) else None
    return isinstance(says, list) and REPLAY_LINE not in says


def planned_replay(plan: Any) -> bool:
    """Whether a plan said it replays recorded replies: no key is used and no model is called."""
    says = plan.get("says") if isinstance(plan, dict) else None
    return isinstance(says, list) and REPLAY_LINE in says


def lost_recording(plan: dict[str, Any], folder: Path, arm_kind: Any = None) -> str | None:
    """Why a job cannot run its plan, when the plan said it replays recorded replies, names no
    job's recording, and the folder is no longer a system of the installed demo as the job
    starts. It is asked before a key is looked for: such a job fails, and never runs live."""
    if not planned_replay(plan) or arm_kind == "replay" or isinstance(plan.get("recording"), str) or demo_of(folder, arm_kind) is not None:
        return None
    count = plan.get("episodes")
    said = SENTENCES["no_recording"].format(count=count if count is not None else 1)
    demos = importlib.import_module("poisson_labs.demo")
    return f"{said} {demos.WAS_THE_DEMO}" if demos.other_version(folder) is not None else said


#: Prove's power gate for a smoke. A smoke runs one conversation of each scenario to measure what
#: a conversation costs and is never read for a change; at that size no condition can be flagged,
#: and Prove refuses such a design unless the gate is set to let it through.
SMOKE_GATE = "--max-mde=1"


def demo_words(demo: Any, kind: str) -> list[str]:
    """What a demo system's sweep adds to Prove's command: the salt the baseline's side was
    recorded on, for a run that pairs with none, and the power gate's setting the recording ran
    under when its design states one. The one conversation at setup is let through whatever
    its size."""
    words: list[str] = []
    salt = demo.salt() if kind != "compare" else None
    if salt is not None:
        words += ["--salt", salt]
    gate = demo.max_mde
    if gate is not None:
        words.append(SMOKE_GATE if kind == "smoke" else f"--max-mde={gate}")
    return words


def run_words(demo: Any, kind: str) -> list[str]:
    """What a plan's sweep, and its dry run, add to Prove's command after the spec: a demo
    system's own words, and for a smoke on any system the gate that lets it through."""
    words = demo_words(demo, kind) if demo is not None else []
    if kind == "smoke" and SMOKE_GATE not in words:
        words.append(SMOKE_GATE)
    return words


def look(lab: Any, slug: str, folder: Path, *, kind: str, arm: dict[str, Any] | None, record: bool, recording: str | None,
         scenarios: list[str] | None, replicates: int, environ: Any, live: bool = False, baseline: dict[str, Any] | None = None) -> Look:
    """Look at everything a plan's run needs that can be seen before it starts. `live` is for a
    demo folder whose own edited tree is run live (`live_edit`). `baseline` is the one a stored
    comparison is paired with; a new one is paired with the newest."""
    from poisson_labs.runs import _arms as arms
    from poisson_labs.runs import _git as git
    from poisson_labs.runs import _spec as specs

    found = Look(arm=None if arm is None else dict(arm))
    arm_kind = arm["kind"] if arm is not None else None
    # A demo system's own tree is run on the demo's recorded replies, whatever the kind of run.
    demo = demo_of(folder, arm_kind, live=live)
    found.replay = arm_kind == "replay" or demo is not None
    doc = specs.read(folder / files.SETUP_NAME) or {}

    harness, refused = load_harness(folder)
    found.harness = harness
    if harness is None:
        found.refuse("setup_invalid", SENTENCES["setup_invalid"].format(why=refused), names=[])
    models: list[tuple[str, str]] = []            # (namespace, model) of every model call the run prices
    if harness is not None:
        rows = {row.name for row in harness.hosts}
        agent_model = arm["model"] if arm_kind in ("model", "local") and arm.get("model") else harness.model.requested
        if arm_kind != "local" and not found.replay:
            models.append(("agent", agent_model))
            # The agent's key is its provider's row's: a framework's row is named for the host its
            # client talks to (the OpenAI Agents SDK talks to `openai`), not for the framework.
            # A model arm runs its own model, whose key is that model's provider's.
            provider = provider_of(agent_model) if arm_kind == "model" else client_provider(harness.model.client)
            if arm_kind == "model" and provider not in rows:
                found.refuse("setup_invalid", SENTENCES["no_host"].format(name=provider, model=agent_model), names=[provider])
            found.key_names += [row.env for row in harness.hosts if row.name == provider]
        if harness.conversation is not None and not found.replay:
            models.append(("user", harness.conversation.simuser_model))
        for rule in harness.rules:
            if rule.when != "metric":
                continue
            if rule.adapter not in ADAPTERS:
                found.refuse("setup_invalid", SENTENCES["bad_adapter"].format(name=rule.adapter), names=[rule.adapter])
            elif importlib.util.find_spec(str(rule.adapter)) is None:
                found.refuse("metric_adapter_missing", SENTENCES["metric_adapter_missing"].format(name=rule.adapter), names=[rule.adapter])
            if rule.model and not found.replay:
                models.append(("judge", rule.model))
        for namespace, model in models:
            if namespace == "agent":
                continue
            provider = provider_of(model)
            if provider not in rows:
                found.refuse("setup_invalid", SENTENCES["no_host"].format(name=provider, model=model), names=[provider])
            else:
                found.key_names += [row.env for row in harness.hosts if row.name == provider]
    found.key_names = list(dict.fromkeys(found.key_names))

    unrecorded = cannot_record(folder, recorded=record or found.replay)
    if unrecorded is not None:
        found.refuse("cannot_record", unrecorded[0], **unrecorded[1])

    if arm_kind == "ref":
        found.says.append(UNTRACKED_LINE)
        ref = arm.get("ref") or ""
        if not git.is_checkout(folder):
            found.refuse("not_a_checkout", SENTENCES["not_a_checkout"])
        else:
            commit = arms.resolve(folder, ref)
            found.arm["commit"] = commit
            if commit is None:
                found.refuse("unknown_ref", SENTENCES["unknown_ref"].format(name=ref), names=[ref])
    elif arm_kind == "local":
        tape = importlib.import_module("poisson_labs.tape")
        model = arm.get("model") or ""
        command = f"ollama pull {model}"
        listed = tape.local_models(environ)
        if not model or listed is None or model not in listed:
            found.refuse("local_model_missing", SENTENCES["local_model_missing"].format(name=model, command=command),
                         names=[model], command=command)
        else:
            found.local = tape.local_address(environ)
    elif arm_kind == "replay":
        found.says.append(REPLAY_LINE)
        found.key_names = []
        held = lab.jobs.get(recording) if isinstance(recording, str) else None
        if held is not None and held["job"].get("system") == slug:
            found.tapes = lab.job_folder(recording) / "tapes" / SIDE
        # A comparison's run opens the baseline's own cells and seeds: each needs its tape.
        paired = paired_conversations(folder, baseline or lab.baseline_job(slug)) if kind == "compare" else None
        missing = uncovered(found.tapes, doc, scenarios, replicates, paired)
        if found.tapes is None:
            found.refuse("no_recording", SENTENCES["no_recording_named"].format(count=missing), count=missing)
        elif missing:
            found.refuse("no_recording", SENTENCES["no_recording"].format(count=missing), count=missing)

    if demo is not None:
        demos = importlib.import_module("poisson_labs.demo")
        found.says.append(REPLAY_LINE)
        found.key_names = []
        side = demos.side_of(folder, demo)
        if side is None:
            found.refuse("no_recording", demos.EDITED)
        else:
            found.tapes = demo.tapes(side)
            try:
                naming = importlib.import_module("poisson_prove.store").config_hash
            except Exception:  # noqa: BLE001 - without Prove here the tapes' own headers are read
                naming = None
            missing = demos.uncovered(demo, side, doc, scenarios, replicates, naming)
            if missing:
                found.refuse("no_recording", demos.EDITED, count=missing)

    priced_at = price_rows(folder)
    for _, model in models:
        if not priced(model, priced_at):
            found.refuse("cannot_price", cannot_price(folder, model),
                         names=[model], table=lab_version())
            break
    if record and not found.replay:
        found.says.append(RECORDS_LINE)
    return found


# --- the job's own spec, and Prove's dry run on it ------------------------------------------------


def spec_folder(lab: Any, name: str) -> Path:
    return lab.job_folder(name) / "spec"


#: An outcome that is not a finished conversation's: the agent's own code raised.
APP_ERROR = "app_error"


def side_models(folder: Path, arm: dict[str, Any] | None = None) -> tuple[str | None, str | None, list[str]]:
    """The three models one side of a plan runs on, read from the setup file as it stands: the
    agent's (the arm's own for a `model` or `local` arm, else `[model] requested`), the simulated
    customer's (`None` for a system with no `[conversation]`) and the judges', each `[[rule]]`
    of `when = "metric"` that names a model, each once and sorted."""
    from poisson_labs.runs import _spec as specs

    doc = specs.read(folder / files.SETUP_NAME) or {}

    def table(name: str) -> dict[str, Any]:
        held = doc.get(name)
        return held if isinstance(held, dict) else {}

    arm_kind = arm.get("kind") if isinstance(arm, dict) else None
    agent = arm.get("model") if isinstance(arm, dict) and arm_kind in ("model", "local") and arm.get("model") else table("model").get("requested")
    user = table("conversation").get("simuser_model") if isinstance(doc.get("conversation"), dict) else None
    rules = doc.get("rule") if isinstance(doc.get("rule"), list) else []
    judges = sorted({str(rule["model"]) for rule in rules if isinstance(rule, dict) and rule.get("when") == "metric" and rule.get("model")})
    return (None if agent is None else str(agent)), (None if user is None else str(user)), judges


def digests(folder: Path, setup: Path | None = None, commit: str | None = None) -> dict[str, str]:
    """Each scenario's digest for the setup a side runs on: the setup file as it stands (or the
    one given), with the scenario files of the folder as git lists them, or those a commit
    holds when the side runs an exported commit."""
    from poisson_labs.runs import _digest as digest
    from poisson_labs.runs import _spec as specs

    doc = specs.read(setup if setup is not None else folder / files.SETUP_NAME)
    try:
        return digest.of_commit(doc, folder, commit) if commit is not None else digest.of_folder(doc, folder)
    except Exception:  # noqa: BLE001 - a setup whose scenarios cannot be read measures nothing
        return {}


class Finished:
    """Whether a conversation's line is one of a conversation that ran: its side's run holds
    the row with the line's `config_hash` and `seed`, read through Prove's own reader, whatever
    the row's outcome: a conversation that ended on the agent's error, or with no outcome, spent
    what it spent. One that was cut off, by its line or for an older line by its row, cost less
    than it would have, and is not one (`runs._store.ends_so`). The side's run is the one the job's record names for that side. For a job
    whose run is recorded, a row that is not there, and a run that cannot be read, measure
    nothing. A job still running, and one that ended with no run recorded, is read by its lines
    alone. A job that keeps a store of its own in its folder (a demo recording) is read from
    there. Each run is read once."""

    def __init__(self, lab: Any, folder: Path) -> None:
        self.lab = lab
        self.store = Path(tools.store_of(folder))
        self.folder = folder
        self.read: dict[tuple[str, str], dict[tuple[Any, Any], Any] | None] = {}

    def run_of(self, job: str, side: Any) -> str | None:
        held = self.lab.jobs.get(job)
        made = [run for run in (held.get("runs") or []) if isinstance(run, dict) and isinstance(run.get("prove_run"), str)] if held else []
        if len(made) == 1:
            return str(made[0]["prove_run"])
        named = [run for run in made if side in (run.get("side"), run.get("role"))]
        if len(named) == 1:
            return str(named[0]["prove_run"])
        # A job that keeps its sides in a block of its own (a demo recording) names each side's run there.
        for block in (held or {}).values():
            sides = block.get("sides") if isinstance(block, dict) else None
            one = sides.get(side) if isinstance(sides, dict) and isinstance(side, str) else None
            if isinstance(one, dict) and isinstance(one.get("run"), str):
                return str(one["run"])
        return None

    def cuts(self, job: str, run: str) -> dict[tuple[Any, Any], Any] | None:
        own = Path(self.lab.home) / "jobs" / job / "store"
        store = own if (own / run).is_dir() else self.store
        at = (str(store), run)
        if at not in self.read:
            from poisson_labs.runs import _store as stores

            try:
                found = {}
                for row in stores.rows(store, run):
                    seed = row.get("seed")
                    found[(row.get("config_hash"), int(seed) if isinstance(seed, (int, float)) and seed == seed else seed)] = stores.cut_off(row)
                self.read[at] = found
            except Exception:  # noqa: BLE001 - Prove not importable, or a run its reader cannot read
                self.read[at] = None
        return self.read[at]

    def ends_so(self, cut: Any) -> bool:
        from poisson_labs.runs import _spec as specs
        from poisson_labs.runs import _store as stores

        return stores.ends_so(cut, specs.read(self.folder / files.SETUP_NAME))

    def __call__(self, job: str, line: Any) -> bool:
        from poisson_labs.runs import _store as stores

        record = self.lab.jobs.get(job)
        running = isinstance(record, dict) and (record.get("job") or {}).get("status") == "running"
        recorded = [run for run in ((record or {}).get("runs") or []) if isinstance(run, dict) and isinstance(run.get("prove_run"), str)]
        run = self.run_of(job, line.get("side"))
        held = self.cuts(job, run) if run is not None else None
        key = (line.get("config_hash"), line.get("seed"))
        said = (held or {}).get(key)
        cut = line.get("cut") or (said if stores.bears_out(line, said) else None)
        if cut is not None and not self.ends_so(cut):
            return False
        if held is not None and key in held:
            return True
        # A job still running has written the line before Prove has kept the row, and a job the
        # server stopped or crashed under never recorded its run: the line is all there is of
        # the conversation, and what it spent counts.
        return running or (run is None and not recorded and record is not None)


def measured(lab: Any, slug: str, folder: Path, *, scenarios: list[str] | None, made_at: str, models: tuple[str | None, str | None, list[str]],
             held: dict[str, str] | None = None, finished: Finished | None = None) -> dict[str, Any]:
    """One side's measure block: its scenarios (those named, in the setup's order, else every
    one), each measured or not by the finished conversations of this system's jobs, of every
    kind and every end, read from their `conversations.jsonl` lines alone and priced at the
    table, and the setup file's own price, as they are now. `held` gives the digests when the side runs another setup than the
    folder's. It never fails a plan: a job folder that cannot be read gives no line."""
    from poisson_labs.runs import _spec as specs

    tape = importlib.import_module("poisson_labs.tape")
    doc = specs.read(folder / files.SETUP_NAME) or {}
    known = specs.scenario_ids(doc)
    wanted = known if scenarios is None else [one for one in known if one in scenarios] + [one for one in scenarios if one not in known]
    jobs = [(str(one["job"]["name"]), lab.job_folder(one["job"]["name"]))
            for one in sorted(lab.jobs_of(slug), key=lambda h: (h["job"].get("created_at") or "", h["job"].get("id") or ""))]
    agent, user, judges = models
    return tape.measure(jobs, wanted, digests=digests(folder) if held is None else held, agent_model=agent, user_model=user,  # type: ignore[no-any-return]
                        judge_model=judges, made_at=made_at, finished=finished or Finished(lab, folder),
                        rows=price_rows(folder))


def unpriced(lab: Any, slug: str, folder: Path, *, scenarios: list[str], made_at: str, models: tuple[str | None, str | None, list[str]],
             held: dict[str, str] | None = None) -> list[str]:
    """The models this side's conversations of the scenarios given called that neither the price
    table nor the setup file prices: an agent may call a model its setup does not declare."""
    prices = importlib.import_module("poisson_labs.tape._prices")
    jobs = [(str(one["job"]["name"]), lab.job_folder(one["job"]["name"]))
            for one in sorted(lab.jobs_of(slug), key=lambda h: (h["job"].get("created_at") or "", h["job"].get("id") or ""))]
    agent, user, judges = models
    try:
        return prices.unpriced(jobs, scenarios, digests=digests(folder) if held is None else held, agent_model=agent,  # type: ignore[no-any-return]
                               user_model=user, judge_model=judges, made_at=made_at, rows=price_rows(folder))
    except Exception:  # noqa: BLE001 - a job folder that cannot be read names no model
        return []


def named_limits(lab: Any, slug: str, models: Any, made_at: str) -> dict[str, int]:
    """For each agent model given, the output limit this system's finished conversations show
    its agent's calls to name (`tape._prices.named_limit`); a model with none known is left out."""
    prices = importlib.import_module("poisson_labs.tape._prices")
    jobs = [(str(one["job"]["name"]), lab.job_folder(one["job"]["name"])) for one in lab.jobs_of(slug)]
    found: dict[str, int] = {}
    for model in dict.fromkeys(one for one in models if isinstance(one, str) and one):
        try:
            limit = prices.named_limit(jobs, agent_model=model, made_at=made_at)
        except Exception:  # noqa: BLE001 - a job folder that cannot be read shows no limit
            limit = None
        if limit is not None:
            found[model] = limit
    return found


def request_sizes(lab: Any, slug: str, models: Any, made_at: str) -> dict[str, int]:
    """For each agent model given, the most input tokens this system's finished conversations
    show one of its agent's calls was held at (`tape._prices.largest_request`); a model with
    none known is left out."""
    prices = importlib.import_module("poisson_labs.tape._prices")
    jobs = [(str(one["job"]["name"]), lab.job_folder(one["job"]["name"])) for one in lab.jobs_of(slug)]
    found: dict[str, int] = {}
    for model in dict.fromkeys(one for one in models if isinstance(one, str) and one):
        try:
            size = prices.largest_request(jobs, agent_model=model, made_at=made_at)
        except Exception:  # noqa: BLE001 - a job folder that cannot be read shows no request
            size = None
        if size is not None:
            found[model] = size
    return found


#: What a baseline's plan says when the working tree holds edits no commit has: the baseline
#: would include them, and a comparison made after it would not show them as a change.
UNCOMMITTED_START = "It runs your working tree, which has uncommitted changes in "
UNCOMMITTED_LINE = (UNCOMMITTED_START + "{files}: {names}. They become part of the baseline, so a comparison made later will not "
                    "show them as a change. To take the baseline on the last commit, set them aside, then plan again.")
#: How many changed files the line names before it counts the rest.
UNCOMMITTED_NAMED = 8
#: What a comparison's plan says when the working tree still holds the uncommitted edits its
#: baseline ran with, and nothing else.
SAME_CODE_START = "The baseline ran this same code: "
SAME_CODE = (SAME_CODE_START + "it was taken with the uncommitted changes that are still in the working tree, and nothing has "
             "changed since. This comparison would run the same code twice and show no change for them. To measure those "
             "changes, set them aside, take the baseline again on the last commit, bring them back, then plan the comparison.")


#: The `[sweep] replicates` that `poisson init` writes: a place for the number, and no size anybody
#: chose. A baseline is then planned at the one Prove asks for.
PLACEHOLDER_SIZE = 1
#: What the plan says of that size. Its start is fixed, for the surfaces that give it a row of its own.
SIZED_END = " conversations for each scenario, the number Prove asks for to see a change of "


def sized_line(replicates: int, sweep: Any) -> str | None:
    """What a baseline's plan says of a size Prove gave: the number, and the change it is for, which
    is what Prove's own document says this design can see. `None` where it says none."""
    from poisson_labs import words

    design = sweep.get("design_mde") if isinstance(sweep, dict) else None
    sees = wire.plain(design.get("mde")) if isinstance(design, dict) else None
    if isinstance(sees, bool) or not isinstance(sees, (int, float)) or sees <= 0:
        return None
    return f"{words.fmt('count', replicates)}{SIZED_END}{words.points_up(sees).removesuffix('.0')} points"


def uncommitted_line(changed: str | None) -> str | None:
    """The baseline plan's line for a working tree with uncommitted edits, naming the files
    (the first eight, then how many more), or `None` for a tree with none or one git cannot
    read. A name is shown with its printable characters only."""
    paths = [one for one in (changed or "").splitlines() if one]
    if not paths:
        return None
    shown = ["".join(ch for ch in one if ch.isprintable()) for one in paths[:UNCOMMITTED_NAMED]]
    more = len(paths) - len(shown)
    names = ", ".join(shown) + (f" and {more} more" if more else "")
    return UNCOMMITTED_LINE.format(files="1 file" if len(paths) == 1 else f"{len(paths)} files", names=names)


#: The line of a plan whose run calls a host of the agent's own.
CAP_LINE = "The cap counts model calls; your agent's own tool hosts are not counted."
#: What a plan says when the setup names key-shaped variables its agent needs.
AGENT_ENV_LINE = "The agent's processes are given {names} from this machine's environment."
#: What a plan says of a key it found in the system's `.env`: the file and the line, never the value.
ENV_FILE_LINE = "{name} is read from .env, line {line}."


def measured_cost(block: Any) -> Any:
    """What a measured side declares to Prove as a rollout's cost: its costliest finished
    conversation's figure, with the line that says where it came from. A measured nothing is
    declared as `0`. `None` for a side that is not measured, which declares no cost."""
    from poisson_labs.runs import _spec as specs

    tape = importlib.import_module("poisson_labs.tape")
    if not isinstance(block, dict) or block.get("usd_per_rollout") is None:
        return None
    return specs.Cost(Decimal(str(block["usd_per_rollout"])), tape.basis(block))


#: What a plan says when a side's scenarios have no finished conversation to price it from.
NOT_MEASURED = ("Not priced: {u} of its {k} scenarios have no measured conversation on these models. "
                "A smoke of {u} conversations measures them first.")


#: What a plan says when Prove's package cannot be read here, so no conversation can be measured.
TOOL_MISSING = "Prove cannot be read where the lab runs, so no finished conversation can be measured."


def tool_missing() -> dict[str, Any] | None:
    """The not-ready answer of a live plan made while `poisson_prove` cannot be imported: a
    measure reads each finished conversation's outcome through it, so without it nothing reads
    as measured and a smoke would not help. `next` installs Prove at the lab's floor in the
    form of the installer that made this environment. `None` when Prove can be imported."""
    try:
        importlib.import_module("poisson_prove")
        return None
    except Exception:  # noqa: BLE001 - any failure to import is a Prove that cannot be read
        pass
    own = importlib.import_module("poisson_labs._tools")
    try:
        floor = own.lab_requirements().floors.get("poisson-prove")
    except Exception:  # noqa: BLE001 - no floor read names the package alone
        floor = None
    command = own.Commands().one(f'"poisson-prove>={floor}"' if floor else "poisson-prove")
    return {"reason": "tool_missing", "sentence": TOOL_MISSING, "next": command, "names": ["poisson-prove"]}


#: What a plan says when an instrumentor the setup's `[capture] instrument` names is not
#: installed where the job's sweep runs: the run would be paid for and record no agent step.
CAPTURE_MISSING = ("The capture package for [capture] instrument in poisson.toml is not installed here, "
                   "so the run would record no step of the agent.")


def capture_missing(doc: Any) -> dict[str, Any] | None:
    """The not-ready answer of a plan whose setup names an instrumentor no installed
    distribution provides here: the missing names as data, and one command, in the form of the
    installer that made this environment, that installs the packages providing them (`None`
    when nothing to install is named anywhere). `None` when every instrumentor is installed."""
    instrument, packages = importlib.import_module("poisson_labs.server._jobs").capture_of(doc)
    missing, install = importlib.import_module("poisson_labs.harness.frameworks").missing_capture(instrument, packages)
    if not missing:
        return None
    command = importlib.import_module("poisson_labs._tools").Commands().with_packages(install) if install else None
    return {"reason": "capture_missing", "sentence": CAPTURE_MISSING, "next": command, "names": missing}


def measuring_smoke(unmeasured: list[str], arm: dict[str, Any] | None = None) -> dict[str, Any]:
    """The plan request that measures a side: a smoke of its unmeasured scenarios, one
    conversation each, on the side's own agent model when its arm names one."""
    body: dict[str, Any] = {"kind": "smoke", "scenarios": list(unmeasured)}
    if isinstance(arm, dict) and arm.get("kind") in ("model", "local"):
        body["arm"] = {"kind": arm["kind"], "model": arm.get("model")}
    return body


def write_spec(lab: Any, name: str, *, setup: Path, code: Path, scenarios: list[str] | None, replicates: int, cost: Any) -> Path | None:
    from poisson_labs.runs import _spec as specs

    return specs.write(spec_folder(lab, name), setup=setup, code=code, scenarios=scenarios, replicates_=replicates, cost=cost)


def remove_spec(lab: Any, name: str) -> None:
    """Take a plan's spec away again once its dry run is read: the job writes its own when it
    starts, and a plan nobody starts leaves no job's folder behind."""
    folder = lab.job_folder(name)
    shutil.rmtree(folder / "spec", ignore_errors=True)
    try:
        folder.rmdir()
    except OSError:
        pass


#: The flags with which a sweep reads a run already in the store.
READS_A_RUN = ("--pair-with", "--resume")


def shown(args: list[str], spec: Path, folder: Path | None = None) -> str:
    """A plan's dry run of Prove as a person would type it, without the spec's path: the spec
    is the plan's own and is not kept once the plan is read, so the line is the record of that
    dry run, and it spends nothing. Where the dry run reads a run in the store (it pairs with one
    or resumes one) and the system's folder is given, it names that store with `--store`, as
    the folder sees it; otherwise the store is left out."""
    kept = [arg for arg in args if arg != str(spec)]
    reads = any(arg in READS_A_RUN or arg.startswith(tuple(f"{flag}=" for flag in READS_A_RUN)) for arg in kept)
    return tools.shown(tools.PROVE, kept, folder if reads else None)


@dataclass
class Dry:
    sweep: Any = None
    ran: str | None = None
    reason: str | None = None
    sentence: str | None = None
    data: dict[str, Any] = field(default_factory=dict)
    #: The conversations a scenario that Prove's refusal says would do, when it says.
    needed: int | None = None


def last_line(err: str) -> str | None:
    """The last line a tool wrote to standard error, without its `error:` lead. It is kept as
    a sentence's end and never read for meaning."""
    lines = [line.strip() for line in err.splitlines() if line.strip()]
    if not lines:
        return None
    last = lines[-1][:400]
    return last.removeprefix("error: ") if last.isprintable() else None


def error_line(err: str) -> str | None:
    """Prove's sentence for a refusal: the last line it wrote to standard error that starts
    `error:`, without that lead. It is kept as written and never read for meaning."""
    lines = [line.strip() for line in err.splitlines() if line.strip().startswith("error:")]
    if not lines:
        return None
    held = lines[-1][:400].removeprefix("error:").strip()
    return held if held.isprintable() and held else None


#: What stands for Prove's line when it refused and wrote no `error:` line.
NO_REASON = "Prove gave no reason."


def refused(err: str) -> tuple[str, str]:
    """A refused plan's line and its sentence: Prove's `error:` line, said as its error line;
    with none written, the fixed line that says so."""
    line = error_line(err)
    if line is None:
        return NO_REASON, SENTENCES["prove_refused_no_line"].format(line=NO_REASON)
    return line, SENTENCES["prove_refused"].format(line=line)


def size_needed(out: str) -> int | None:
    """The replicates Prove's refusal says would pass its power gate: the number of its `--json`
    document, `replicates_needed`, never one in a command's text. `None` when it holds none."""
    try:
        told = json.loads(out)
    except ValueError:
        return None
    needed = told.get("replicates_needed") if isinstance(told, dict) and told.get("schema") == SWEEP_SCHEMA else None
    return needed if isinstance(needed, int) and not isinstance(needed, bool) and needed > 0 else None


def dry_run(folder: Path, spec: Path, pairing: list[str]) -> Dry:
    """Prove's `sweep/1` for a plan, from a dry run of the job's own spec, asked once.

    It is never asked under the cap: no command of Prove's carries one, since the gateway holds
    the cap while a job runs, and the plan itself compares the estimate with the cap.

    Prove's exit 1 is its refusal: the plan is not ready, with Prove's own `error:` line, never
    the `next:` step after it. Where the refusal says how many replicates would do, the plan's next
    step is a baseline at that size: a comparison runs at its baseline's, so there it is the same
    command. Any other failure is 503 `tool_failed`. A document whose schema
    this version does not know is not read: the plan is not ready, and shows no figure of it."""
    plain = tools.prove(folder, "sweep", "--dry-run", str(spec), *pairing)
    ran = tools.run(tools.PROVE, plain, folder)
    if ran.code == 1:
        # Prove's own sentence for its refusal is its `error:` line: the plan's sentence quotes it,
        # and it is kept in a key of its own so a surface that must say it verbatim can.
        line, sentence = refused(ran.err)
        needed = size_needed(ran.out)
        step = {} if needed is None else {"next": f"/plan baseline --replicates {needed}"}
        return Dry(reason="prove_refused", sentence=sentence, data={"line": line, **step}, needed=needed)
    if ran.code != 0:
        raise wire.Refuse("unavailable", "tool_failed")
    try:
        sweep = wire.loads_exact(ran.out)
    except ValueError as error:
        raise wire.Refuse("unavailable", "tool_failed") from error
    schema = sweep.get("schema") if isinstance(sweep, dict) else None
    if schema != SWEEP_SCHEMA:
        found = schema if isinstance(schema, str) else None
        reason, said = tools.unread(schema, SWEEP_SCHEMA)
        return Dry(reason=reason, sentence=said or SENTENCES["schema"].format(found=found), data={"found": found})
    return Dry(sweep=sweep, ran=shown(plain, spec, folder))


def manifest_date(tapes: Path | None) -> str | None:
    """The date a recording's side served, from its manifest."""
    if tapes is None:
        return None
    try:
        doc = json.loads((tapes / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    held = doc.get("pinned_date") if isinstance(doc, dict) else None
    return held if isinstance(held, str) and held else None


def side_sources(sides: Any, measure: Any, estimate: Any) -> tuple[str | None, list[str | None] | None]:
    """Where a plan of two or more sides took its price from: the one line (`estimate_source`)
    and every side's (`estimate_sources`), in the order of the plan's sides.

    Each side's line is the basis Prove printed back for that side's dry run. The one line is
    the side's that holds the costliest measured conversation, the side the plan's `measured`
    row is of; sides that cost the same give the first. A plan with no estimate gives neither."""
    if estimate is None or not isinstance(sides, dict) or not sides:
        return None, None

    def basis(document: Any) -> str | None:
        cost = document.get("cost") if isinstance(document, dict) else None
        held = cost.get("agent_basis") if isinstance(cost, dict) else None
        return held if isinstance(held, str) else None

    def costliest(side: str) -> Decimal:
        block = measure.get(side) if isinstance(measure, dict) else None
        line = block.get("costliest") if isinstance(block, dict) else None
        try:
            figure = Decimal(str(line.get("cost_usd"))) if isinstance(line, dict) else Decimal(-1)
        except ArithmeticError:
            return Decimal(-1)
        return figure if figure.is_finite() else Decimal(-1)

    names = list(sides)
    each = [basis(sides[side]) for side in names]
    best = names[0]
    for side in names[1:]:
        if costliest(side) > costliest(best):
            best = side
    return each[names.index(best)], each
