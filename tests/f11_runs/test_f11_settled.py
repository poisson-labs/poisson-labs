"""Runs behaviour the other files of this folder do not hold: `tapes.json`, one pinned date
handed to every side, one `--event` per declared failure, a `local` arm's calls off the ledger,
Anthropic's cache writes billed, the older schema named nowhere, and a forked child's own token
(F11.68).

Each test names the invariant it holds. Of the build's surface these tests use only `gateway`'s
keywords and the session's `spent_usd` and `pinned_date`; the loose holds of the other files are
left as they are.
"""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from typing import Any, Mapping

import pytest

import f11_format as fmt
import f11_support as s
import f11_system as system
from f11_hosts import ANTHROPIC_USAGE, LocalServer

ONE = ["order-status"]
SIX_PLACES = Decimal("0.000001")
LOCAL_MODEL = "llama3.2:latest"
#: A system whose simulated customer is on Anthropic's model, so that a `user` call is priced
#: from Anthropic's usage (as F11.59's own test lays it out).
ON_ANTHROPIC = {"conversation": {"turn_target": "agent.app:turn", "horizon": 2, "simuser_model": system.CUSTOMER_MODEL_ANTHROPIC},
                "t_unit": "turns", "horizon": 2,
                "scenarios": [{"id": "order-status", "input": "Where is my order?", "persona": "A shopper.", "goal": "Find it."}]}


def _gateway(bench: Any, mode: str, *, side: str = "new", **keywords: Any) -> Any:
    """One side's gateway through the build's own entry, with the given keywords. The bench
    closes it at the end whatever happens."""
    session = s.lab(s.TAPE).gateway(mode=mode, folder=bench.job, side=side, environ=bench.environ(), **keywords)
    bench._sessions.append(session)
    return session


def _billed(row: Mapping[str, Any], usage: Mapping[str, Any]) -> Decimal:
    """Every input token at the input price, Anthropic's
    cache reads and cache writes among them, plus output at the output price, per million, and
    money finer than six places rounded up to six."""
    if "prompt_tokens" in usage:
        billed_in = int(usage["prompt_tokens"])
        out = int(usage.get("completion_tokens") or 0)
    else:
        billed_in = int(usage["input_tokens"]) + int(usage.get("cache_read_input_tokens") or 0) + int(usage.get("cache_creation_input_tokens") or 0)
        out = int(usage.get("output_tokens") or 0)
    raw = (Decimal(billed_in) * Decimal(str(row["input_usd_per_mtok"])) + Decimal(out) * Decimal(str(row["output_usd_per_mtok"]))) / Decimal(1_000_000)
    return raw.quantize(SIX_PLACES, rounding=ROUND_CEILING)


# ---------------------------------------------------------------- F11.62: `tapes.json`

#: The fixture system's scenarios, and one whose conversation calls a host no `[[hosts]]` row
#: names: its row errors, so its tape is removed when the job seals.
ESCAPING = [*({"id": sid, "input": system.INPUTS[sid]} for sid in system.SCENARIOS), {"id": "sc-escape", "input": "escape; ask Hello"}]


@pytest.mark.server
def test_f11_62_a_recording_job_keeps_tapes_json_of_its_sealed_tapes(worlds: Any) -> None:
    """F11.62: a job that records keeps
    `<home>/jobs/<job>/tapes.json`, `poisson.lab.tapes/1`, `{schema, tapes}`, one entry per tape
    of every side, `{side, file, sha256, bytes, scenario, config_hash, seed, run}`, written when
    the job seals and after it: `sha256` and `bytes` are the sealed tape's own, a tape removed at
    sealing has none, `scenario`, `config_hash` and `seed` are its header's, `run` the side's Prove
    run id, and no path is named but the file's name."""
    world = worlds(system_options={"scenarios": ESCAPING})
    picked = ["order-status", "refund-partial", "sc-escape"]
    world.baseline(scenarios=picked)
    _, job = world.compare(scenarios=picked, record=True)
    assert job["status"] == "done", world.log(job["name"])
    folder = world.job_folder(job["name"])
    raw = (folder / "tapes.json").read_bytes()
    doc = json.loads(raw)
    assert set(doc) == {"schema", "tapes"}, sorted(doc)
    assert doc["schema"] == "poisson.lab.tapes/1"
    runs = {"new": world.prove_runs(job["name"])[-1]}
    expected = []
    for side in sorted(p for p in (folder / "tapes").iterdir() if p.is_dir()):
        for tape in fmt.tapes_in(side):
            header, _ = fmt.read_tape(tape)
            assert header["outcome"] is not None and header["fingerprint"] is not None, "a tape was listed before it was sealed"
            expected.append({"side": side.name, "file": tape.name, "sha256": fmt.sha256(tape), "bytes": tape.stat().st_size,
                             "scenario": header["scenario"], "config_hash": header["config_hash"], "seed": header["seed"],
                             "run": runs[side.name]})
    by = lambda entry: (entry["side"], entry["file"])  # noqa: E731
    assert sorted(doc["tapes"], key=by) == sorted(expected, key=by)
    assert len(expected) == 4 and {e["scenario"] for e in expected} == {"order-status", "refund-partial"}, \
        "a conversation that did not end is listed, or one that did is not"
    manifest = json.loads((folder / "tapes" / "new" / "manifest.json").read_text(encoding="utf-8"))
    assert {(e["file"], e["sha256"], e["bytes"]) for e in doc["tapes"]} == {(t["file"], t["sha256"], t["bytes"]) for t in manifest["tapes"]}
    for entry in doc["tapes"]:
        assert "/" not in entry["file"] and "\\" not in entry["file"] and isinstance(entry["seed"], int)
    for path in (world.folder, world.home, folder):
        assert str(path).encode() not in raw and str(Path(path).resolve()).encode() not in raw, "tapes.json names a path"


# ---------------------------------------------------------------- F11.58: one pinned date for a job

@pytest.mark.recorder
@pytest.mark.parametrize("mode", ("live", "record"))
def test_f11_58_every_side_of_a_job_opens_on_the_one_date_it_is_handed(bench: Any, mode: str) -> None:
    """F11.58: the job works out the pinned date once and hands it to every
    side's gateway as `pinned_date`; each side opens every conversation on that date, whatever
    today is, and `session.pinned_date` is the date it served. A replay handed its recording's
    date opens on it too. The setup here has no `[pin] date`, and the date handed is not today."""
    handed = "2026-02-27"
    today = datetime.datetime.now(datetime.timezone.utc).date()
    assert datetime.date.fromisoformat(handed) not in (today, today - datetime.timedelta(days=1), today + datetime.timedelta(days=1))
    sides = {side: _gateway(bench, mode, side=side, cap_usd="5", pinned_date=handed) for side in ("old", "new")}
    for side, session in sides.items():
        for seed in (1, 2):
            wire = s.Wire(session)
            opened = wire.open(seed=seed)
            assert opened.status == 200, opened.body
            assert opened.json["pinned_date"] == handed, (side, opened.json["pinned_date"])
            assert wire.chat("agent", "hello").status == 200
            assert wire.close().status == 200
        assert str(session.pinned_date) == handed, (side, session.pinned_date)
    for session in sides.values():
        bench.close(session)
    if mode == "record":
        header, _ = bench.tape("order-status")
        replay = _gateway(bench, "replay", pinned_date=handed)
        wire = s.Wire(replay)
        opened = wire.open(seed=header["seed"], config_hash=header["config_hash"])
        assert opened.status == 200 and opened.json["mode"] == "replay", opened.body
        assert opened.json["pinned_date"] == handed and str(replay.pinned_date) == handed
        assert wire.chat("agent", "hello").status == 200 and wire.close().status == 200
        bench.close(replay)


@pytest.mark.server
def test_f11_58_a_recording_jobs_manifest_holds_the_date_its_side_served(worlds: Any) -> None:
    """F11.58: with a `[pin] date` in the setup, a recording job's side
    serves that date, and the side's `manifest.json` records it (`session.pinned_date` is what
    the manifest records)."""
    world = worlds(system_options={"pin": {"date": "2026-02-27"}})
    world.baseline(scenarios=ONE)
    _, job = world.compare(scenarios=ONE, record=True)
    assert job["status"] == "done", world.log(job["name"])
    manifest = json.loads((world.job_folder(job["name"]) / "tapes" / "new" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["pinned_date"] == "2026-02-27"


# ---------------------------------------------------------------- F11.5's gate: `check --event`

def _events(argv: list[str]) -> list[str]:
    out = []
    for at, word in enumerate(argv):
        if word == "--event" and at + 1 < len(argv):
            out.append(argv[at + 1])
        elif word.startswith("--event="):
            out.append(word.split("=", 1)[1])
    return out


#: One scenario that ends `wrong_refund` and one that ends `escalated`, the default; neither asks a model.
TWO_FAILURES = [{"id": "order-status", "input": "tool issue_refund"}, {"id": "address-change", "input": "say hello"}]


@pytest.mark.server
@pytest.mark.parametrize("failures", (["wrong_refund", "escalated"], ["escalated", "wrong_refund"]))
def test_f11_5_a_compare_jobs_check_passes_one_event_per_declared_failure(worlds: Any, failures: list[str]) -> None:
    """F11.5's gate: a compare job's `check` passes one `--event` for each name of the job spec's
    `[declare] failures` that a conversation of either run ended with, in the setup's order; none of
    those is left outside the gate, none is passed twice. `[declare] failures` is the setup's
    `[outcomes] failure` list in its order and then `app_error`.

    Real Prove 0.5.0's `check` refuses an event that appears in neither run, so the job names only
    the failures at least one of its two runs carries. Here one scenario ends `wrong_refund` and one
    `escalated`, no conversation ends `app_error`, and `check` is asked about the first two alone,
    in the setup's order. The job spec's `[declare] failures` still holds every declared failure."""
    both = ["order-status", "address-change"]
    world = worlds(system_options={"outcomes": {"success": "resolved", "failure": failures, "default": "escalated"},
                                   "scenarios": TWO_FAILURES})
    world.baseline(scenarios=both)
    _, job = world.compare(scenarios=both)
    assert job["status"] == "done", world.log(job["name"])
    [check] = world.commands("check")
    assert _events(check) == failures, check
    assert world.spec(job["name"])["declare"]["failures"] == [*failures, "app_error"]
    assert (world.job_folder(job["name"]) / "check.json").is_file()


# ---------------------------------------------------------------- F11.59: a `local` arm's calls

@pytest.mark.recorder
@pytest.mark.parametrize("mode", ("live", "record"))
def test_f11_59_a_local_arms_agent_calls_spend_nothing_and_are_no_ledger_lines(benches: Any, mode: str) -> None:
    """F11.59: a `local` arm's `agent` calls reach the local
    server on loopback, carry no key, spend nothing and are not ledger lines; the price table has
    no row for the local model and none is asked for (no `cannot_price`); on a tape each has
    `cost_usd` `"0"`. The customer's calls still go to their provider and are priced, ledgered
    and tallied as in any run."""
    bench = benches(**ON_ANTHROPIC)
    assert s.price_row(LOCAL_MODEL) is None
    user_cost = _billed(s.price_row(system.CUSTOMER_MODEL_ANTHROPIC), ANTHROPIC_USAGE)
    local = LocalServer(LOCAL_MODEL)
    faults: list[Any] = []
    capped: list[Any] = []
    try:
        session = _gateway(bench, mode, cap_usd=str(user_cost * 2), model=LOCAL_MODEL, local=local.url(),
                           on_cap=lambda *a: capped.append(a), on_fault=lambda *a: faults.append(a))
        wire = s.Wire(session)
        assert wire.open().status == 200
        for n in range(3):
            said = wire.chat("agent", f"a question for the local model {n}")
            assert said.status == 200, said.body
        assert Decimal(str(session.spent_usd)) == 0, "a local arm's call was counted as spend"
        assert wire.messages("user", "a customer's turn").status == 200
        report = wire.close().json
        bench.close(session)
    finally:
        local.close()
    asked = [g for g in local.got if g.method == "POST"]
    assert len(asked) == 3 and {g.json["model"] for g in asked} == {LOCAL_MODEL}
    for got in asked:
        for key in bench.keys.values():
            assert key.encode() not in got.everything(), "a key of the person's went to the local server"
    assert [g.route for g in bench.provider.got] == ["/anthropic/v1/messages"], "an agent call reached the provider"
    lines = bench.ledger()
    assert [(line["namespace"], line["model"]) for line in lines] == [("user", system.CUSTOMER_MODEL_ANTHROPIC)], lines
    assert Decimal(lines[0]["cost_usd"]) == user_cost
    assert Decimal(str(session.spent_usd)) == user_cost == Decimal(report["cost_usd"])
    assert faults == [] and capped == []
    if mode == "record":
        [tape] = bench.tapes()
        _, exchanges = fmt.read_tape(tape)
        agent = [e for e in exchanges if e["namespace"] == "agent"]
        assert len(agent) == 3 and [e["cost_usd"] for e in agent] == ["0", "0", "0"]
        [user] = [e for e in exchanges if e["namespace"] == "user"]
        assert Decimal(user["cost_usd"]) == user_cost


# ---------------------------------------------------------------- F11.59: Anthropic's cache writes

#: An agent call whose price is finer than six places: 3 x $0.40 + 1 x $1.60 per million is
#: $0.0000028, billed as "0.000003"; rounded down it would be "0.000002".
TINY = {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4}
#: The first reply does not split its cache writes, so they were written at the 5-minute rate; the
#: second splits its 5,000 written tokens into 1,000 for five minutes and 4,000 for an hour.
WRITES = ({"input_tokens": 1000, "output_tokens": 200, "cache_read_input_tokens": 300, "cache_creation_input_tokens": 700},
          {"input_tokens": 10, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 5000,
           "cache_creation": {"ephemeral_5m_input_tokens": 1000, "ephemeral_1h_input_tokens": 4000}})


def _written(usage: dict) -> tuple[int, int]:
    """The 5-minute and 1-hour cache writes of a reply; one that does not split them wrote for five minutes."""
    split = usage.get("cache_creation")
    if isinstance(split, dict):
        return int(split.get("ephemeral_5m_input_tokens") or 0), int(split.get("ephemeral_1h_input_tokens") or 0)
    return int(usage.get("cache_creation_input_tokens") or 0), 0


def _anthropic(usages: Any) -> Any:
    waiting = [dict(u) for u in usages]

    def give(got: Any) -> dict:
        if got.route.endswith("/messages"):
            return dict(waiting.pop(0)) if waiting else dict(usages[-1])
        return dict(TINY)
    return give


@pytest.mark.recorder
@pytest.mark.parametrize("mode", ("live", "record"))
def test_f11_59_anthropics_cache_writes_are_billed_at_the_rows_cache_write_price(benches: Any, mode: str) -> None:
    """F11.59, F11.50: Anthropic's cache writes are billed at the row's
    `cache_write_5m_usd_per_mtok` or `cache_write_1h_usd_per_mtok` as the reply's `cache_creation`
    splits them (five minutes when it does not split them; the input rate when the row has no such
    rate), its `cache_read_input_tokens` at the row's `cache_read_usd_per_mtok` (likewise), and
    `input_tokens` at the input rate; money finer than six places rounded up to six places (held on
    an agent call of $0.0000028); the ledger's `input_tokens` and `cached_input_tokens` stay as the
    provider reports them; the tally and the close report are the sum; and the cap counts them, so a
    cap a call reaches only with its cache writes counted is reached by it."""
    bench = benches(**ON_ANTHROPIC)
    bench.provider.usage = _anthropic(WRITES)
    row = s.price_row(system.CUSTOMER_MODEL_ANTHROPIC)
    price_in, price_out = Decimal(str(row["input_usd_per_mtok"])), Decimal(str(row["output_usd_per_mtok"]))
    price_5m = Decimal(str(row.get("cache_write_5m_usd_per_mtok", price_in)))
    price_1h = Decimal(str(row.get("cache_write_1h_usd_per_mtok", price_in)))
    price_read = Decimal(str(row.get("cache_read_usd_per_mtok", price_in)))
    assert price_read <= price_in, price_read
    costs = [((u["input_tokens"] * price_in + u["cache_read_input_tokens"] * price_read + _written(u)[0] * price_5m
               + _written(u)[1] * price_1h + u["output_tokens"] * price_out) / Decimal(1_000_000)).quantize(SIX_PLACES, rounding=ROUND_CEILING) for u in WRITES]
    session = _gateway(bench, mode, cap_usd="5")
    wire = s.Wire(session)
    assert wire.open().status == 200
    for n in range(2):
        assert wire.messages("user", f"a customer's turn {n}").status == 200
    assert wire.chat("agent", "a tiny question").status == 200
    report = wire.close().json
    bench.close(session)
    lines = bench.ledger()
    assert [(line["namespace"], line["input_tokens"], line["cached_input_tokens"], line["output_tokens"]) for line in lines] == \
        [("user", 1000, 300, 200), ("user", 10, 0, 0), ("agent", 3, 0, 1)]
    assert all(fmt.is_money(line["cost_usd"]) for line in lines), [line["cost_usd"] for line in lines]
    assert [Decimal(line["cost_usd"]) for line in lines[:2]] == costs, "a cache write was not billed at the row's cache-write price"
    tiny = _billed(s.price_row(system.MODEL), TINY)
    assert tiny == Decimal("0.000003") and lines[2]["cost_usd"] == "0.000003", "money finer than six places was not rounded up"
    assert Decimal(str(session.spent_usd)) == sum(costs) + tiny == Decimal(report["cost_usd"])
    if mode == "record":
        [tape] = bench.tapes()
        _, exchanges = fmt.read_tape(tape)
        assert [Decimal(e["cost_usd"]) for e in exchanges if e["namespace"] == "user"] == costs
        assert [e["usage"] for e in exchanges if e["namespace"] == "user"] == list(WRITES)

    second = benches(**ON_ANTHROPIC)
    second.provider.usage = _anthropic(WRITES[:1])
    reached: list[Any] = []
    capped = _gateway(second, mode, cap_usd=str(costs[0]), on_cap=lambda *a: reached.append(a))
    wire = s.Wire(capped)
    assert wire.open().status == 200
    assert wire.messages("user", "a customer's turn").status == 200
    refused = wire.messages("user", "one turn more")
    assert refused.status >= 400, "a request was answered after the cap, counted with the cache writes, was reached"
    assert len(second.provider.got) == 1
    s.until(lambda: reached)            # `on_cap` is called once the refusal is sent, so it may come after it
    assert len(reached) == 1


# ---------------------------------------------------------------- F11.52, F11.55: the older schema

@pytest.mark.unit
def test_f11_52_the_harness_names_no_older_schema() -> None:
    """F11.52: demo-stack's older schema, `poissonlocal.setup/1`,
    is named in no constant, message or docstring of the harness, nor in any file beside them."""
    package = Path(s.lab(s.HARNESS).__file__).resolve().parent
    files = [p for p in sorted(package.rglob("*")) if p.is_file() and "__pycache__" not in p.parts]
    assert "setup.py" in {p.name for p in files}, sorted(p.name for p in files)
    named = [p.relative_to(package).as_posix() for p in files if b"poissonlocal" in p.read_bytes().lower()]
    assert named == [], f"the harness names the older schema in {named}"


@pytest.mark.unit
@pytest.mark.parametrize("schema", ("poissonlocal.setup/1", "poisson.setup/1", "poisson.setup/3"))
def test_f11_55_a_file_naming_another_schema_is_refused(tmp_path: Path, schema: str) -> None:
    """F11.55: the harness's loader takes `poisson.setup/2` alone; a file naming
    another schema, demo-stack's older one among them, is refused."""
    folder = tmp_path / "repo"
    folder.mkdir()
    text = system.setup_text(provider="http://127.0.0.1:9", orders="http://localhost:9")
    assert text.count('schema = "poisson.setup/2"') == 1
    file = tmp_path / "poisson.toml"
    setup = s.lab(f"{s.HARNESS}.setup")
    file.write_text(text, encoding="utf-8")
    setup.load_setup(file, repo=folder)
    file.write_text(text.replace('schema = "poisson.setup/2"', f'schema = "{schema}"'), encoding="utf-8")
    with pytest.raises(setup.SetupError):
        setup.load_setup(file, repo=folder)


# ---------------------------------------------------------------- F11.68: a forked child's own token

FORKS = '''
import json, os, sys
from poisson_labs.harness import build_rollout

rollout = build_rollout(sys.argv[1], repo=sys.argv[2])


def one(scenario, seed):
    episode = rollout({"scenario": scenario}, seed)
    print(json.dumps({"pid": os.getpid(), "scenario": scenario, "outcome": episode.outcome}), flush=True)


one("order-status", 11)
child = os.fork()
if child == 0:
    code = 0
    try:
        one("address-change", 12)
    except BaseException as exc:
        print(json.dumps({"pid": os.getpid(), "raised": repr(exc)}), flush=True)
        code = 3
    os._exit(code)
_, status = os.waitpid(child, 0)
one("refund-partial", 13)
sys.exit(os.waitstatus_to_exitcode(status))
'''


@pytest.mark.recorder
@pytest.mark.skipif(not hasattr(os, "fork"), reason="no fork on this platform")
def test_f11_68_a_forked_child_has_its_own_token(bench: Any, tmp_path: Path) -> None:
    """F11.68: `<proc>`
    is minted once per process and again in a forked child. A process prepared by the harness's
    rollout runs a conversation, forks, and the child runs one: inside the child the providers'
    base-address variable carries the child's own token, not its parent's; the parent keeps its
    own; every conversation ends with its outcome, each on its own tape."""
    session = bench.record()
    script = tmp_path / "forks.py"
    script.write_text(FORKS, encoding="utf-8")
    bench.seen_file.write_text("", encoding="utf-8")
    ran = subprocess.run([sys.executable, str(script), str(bench.setup), str(bench.folder)], cwd=str(bench.folder),
                         env=bench.child_env(session), capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    bench.close(session)
    assert ran.returncode == 0, (ran.stdout, ran.stderr[-2000:])
    said = [json.loads(line) for line in ran.stdout.splitlines() if line.startswith("{")]
    assert [(x["scenario"], x["outcome"] is not None) for x in said] == \
        [("order-status", True), ("address-change", True), ("refund-partial", True)], said
    parent, child = said[0]["pid"], said[1]["pid"]
    assert parent != child and said[2]["pid"] == parent
    held = [json.loads(line) for line in bench.seen_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    urls = {(x["pid"], x["env"]["OPENAI_BASE_URL"]) for x in held if x.get("what") == "env"}
    by_pid: dict[int, set[str]] = {}
    for pid, url in urls:
        by_pid.setdefault(pid, set()).add(url)
    assert set(by_pid) == {parent, child}, by_pid
    [theirs], [ours] = by_pid[parent], by_pid[child]
    gateway = str(dict(session.environ)[fmt.GATEWAY_VAR]).rstrip("/")

    def token(url: str) -> str:
        assert url.startswith(gateway + "/p/"), url
        return url[len(gateway) + 3:].split("/", 1)[0]

    assert fmt.TOKEN.fullmatch(token(theirs)) and fmt.TOKEN.fullmatch(token(ours)), (theirs, ours)
    assert token(ours) != token(theirs), "the forked child holds its parent's token"
    assert ours.replace(token(ours), "") == theirs.replace(token(theirs), "")
    assert sorted(fmt.read_tape(p)[0]["scenario"] for p in bench.tapes()) == ["address-change", "order-status", "refund-partial"]
