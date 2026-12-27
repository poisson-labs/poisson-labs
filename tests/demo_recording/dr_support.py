"""What the demo recording's tests share: a world, and readers of what a job left behind.

The world is the keyless demo's (`tests/keyless_demo/kd_world.py`): the lab's own local server
through its loader, the real harness and gateway, the real change library, and a stand-in Prove
that really runs each job's spec through the lab's rollout. On top of it:

- **the fork checkout**: a copy of the keyless demo's fixture airline (`tests/keyless_demo/fixture/
  demo/poisson_labs_demo/repo`), a real git checkout with its setup accepted, its one model host
  pointed at a scripted provider on loopback (`kd_provider.Provider`). One part is added that no
  scenario's conversation reaches (`airline/loyalty.py`, tool `add_miles`), so a test has a file
  whose change reaches nothing;
- **the planted change**: the fixture demo's own patch to `prompts/refunds.md`, under which the
  scripted agent stops refunding, so `refund_request` goes worse and nothing else moves;
- **the stand-in Prove** of this folder (`standins/prove_cli.py`).

Nothing here imports `poisson_labs.demo_recording`, and nothing here is loaded before a test's
own call has imported it. It shares no code with any build.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
TESTS = HERE.parent
for _folder in (TESTS / "f0_server", TESTS / "f11_runs", TESTS / "keyless_demo", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import f11_format as fmt  # noqa: E402
import kd_provider  # noqa: E402
import kd_support as kd  # noqa: E402
import kd_world  # noqa: E402
import lab_hosts  # noqa: E402 - beside the loader (tests/contract)
from f0_support import q  # noqa: E402

PROVE = HERE / "standins" / "prove_cli.py"
FIXTURE = TESTS / "keyless_demo" / "fixture" / "demo" / "poisson_labs_demo"
KIND = "demo_recording"
SYSTEM = "poisson-air"
#: A made-up repository name; no repository by this name exists.
SOURCE_REPO = "made-up/poisson-air-fixture"
#: The setup's scenarios, in its order.
SCENARIOS = ("refund_request", "irregular_ops", "baggage_claim")
#: The planted change (the fixture demo's own), its file and its label.
PATCH = (FIXTURE / "change" / "change.patch").read_text(encoding="utf-8")
PATCH_FILE = "prompts/refunds.md"
LABEL = (FIXTURE / "change" / "LABEL").read_text(encoding="utf-8").strip()
#: What the change library reads of that file on a baseline of 30 conversations a scenario: the
#: two scenarios whose conversations call `check_refund_policy` are reached, the third is not seen.
REACHED = ("refund_request", "irregular_ops")
NOT_SEEN = ("baggage_claim",)
#: The scenario the planted change makes worse.
WORSE = "refund_request"
REPLICATES = 30
MAX_MDE = "0.6"
CAP = "5.00"
SMOKE = {"scenario": "baggage_claim", "replicate": 0}
OUTCOME = {"event": "not_resolved", "scenario": WORSE}
SIDES = ("base", "change")
REPLAY_SIDES = ("replay-smoke", "replay-base", "replay-first", "replay-all")
TERMINAL = ("done", "stopped", "failed")
#: demo.json's eleven keys, and the eighteen of a side's manifest (the tape format's).
DEMO_KEYS = ("schema", "system", "source", "scenarios", "replicates", "sides", "change", "smoke", "recorded", "design",
             "cost_when_recorded_usd")
MANIFEST_KEYS = ("app", "fork_repo", "fork_commit", "patches_sha256", "wrapper_version", "harness_version", "model", "model_map",
                 "user_model", "prices_version", "price_row", "prove_run_ids", "run_salt", "run", "pinned_date",
                 "template_constants", "created_at", "tapes")
DESIGN_KEYS = ("change", "outcome", "scenarios", "replicates", "sized_to_catch", "max_mde")
BLOCK_KEYS = ("commit", "source_repo", "patch_sha256", "file", "label", "scenarios", "replicates", "max_mde", "smoke", "pilot",
              "salt", "design", "design_sha256", "spent_before_usd")
#: The git commands the job may run in the registered checkout, by their first word.
GIT_ALLOWED = ("rev-parse", "cat-file", "archive", "ls-files", "status", "ls-tree")
#: The fixture agent's declared calls, as the keyless demo's fixture writes them.
AGENT_CALLS = 'calls = ["bookings", "refund-policy"]'
#: The attributes the fixture agent gives a tool call's span, and the ones the fork's agent gives it.
TOOL_SPAN = 'attributes={"tool.name": call.function.name}'
TOOL_SPAN_READ_BY_PROVE = ('attributes={"tool.name": call.function.name, "gen_ai.tool.name": call.function.name, '
                           '"gen_ai.operation.name": "execute_tool", "openinference.span.kind": "TOOL"}')
#: A part no conversation reaches, added to the fork's setup: its file and its one tool.
LOYALTY_FILE = "airline/loyalty.py"
LOYALTY = '''"""Loyalty miles. No conversation of the fixture's scenarios calls this. Every name is made up."""


def add_miles(booking: str, miles: int) -> dict:
    return {"booking": booking, "miles": miles}
'''
LOYALTY_PART = '''
[depends.loyalty]
kind = "service"
repo = "poisson-air"
paths = ["airline/loyalty.py"]
tools = ["add_miles"]
version_from = "git"
deploys = "branch"
cited = ["poisson-air:airline/loyalty.py:4"]
'''
#: Key-shaped markers planted where the job has no business reading (DR.41). Made up here.
MARKERS = {"ANTHROPIC_API_KEY": "sk-" + "ant-api03-DRPLANTEDANTHROPICMARKER7a1c9e", "AIRLINE_SECRET_TOKEN": "sk-" + "DRPLANTEDOTHERMARKERp0o9i8u7y6t5"}
DOTENV_MARKER = "sk-" + "proj-DRPLANTEDDOTENVMARKER5e4d3c2b1a0f"
KEY_FILE_MARKER = "sk-" + "ant-api03-DRPLANTEDKEYFILEMARKER9z8y7x6w"
ALL_MARKERS = (*MARKERS.values(), DOTENV_MARKER, KEY_FILE_MARKER)


def canonical(value: Any) -> bytes:
    """The canonical JSON of the tape format: keys sorted, separators `,` and `:`, UTF-8 with
    non-ASCII written as itself."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def value_of(argv: list[str], option: str) -> list[str]:
    """Every value an option was given on one command line, as `--opt value` or `--opt=value`."""
    out = []
    for i, a in enumerate(argv):
        if a == option and i + 1 < len(argv):
            out.append(argv[i + 1])
        elif a.startswith(option + "="):
            out.append(a.split("=", 1)[1])
    return out


def inside(path: str | Path, folder: str | Path) -> bool:
    a, b = os.path.realpath(path), os.path.realpath(folder)
    return a == b or a.startswith(b + os.sep)


def money(amount: Decimal) -> str:
    text = format(amount.normalize(), "f") if amount != 0 else "0"
    return text


class World(kd_world.World):
    """The keyless demo's world, with the fork checkout registered and this folder's stand-in
    Prove on the server's PATH.

    setup_edit   a change to the fork's setup text before it is committed and accepted
    files        more files committed with the fork, path -> text
    plant_keys   plant key-shaped markers in the server's environment, in an ignored `.env` of
                 the checkout and in a key file beside the lab's home (DR.41)
    measured     `False`: no conversation of the fork is on record, so a live plan is not priced

    A live plan is priced from finished conversations of its system, so the world measures the
    fork once it is registered (`measure`): one finished conversation of each scenario, laid in
    a job of its own, each measured at $0 so a plan under any cap is still ready and its job
    meets the cap as it runs. That job is the world's and no test's: `jobs()` leaves it out.
    """

    def __init__(self, tmp: Path, *, setup_edit: Callable[[str], str] | None = None, files: Mapping[str, str] | None = None,
                 plant_keys: bool = False, measured: bool = True, **options: Any):
        options.setdefault("demo", None)
        super().__init__(tmp, **options)
        if not self.real_prove:
            # The interpreter the conversations run in has the stand-in capture package installed, as
            # every test world's does (the demo wheel's test build lays it the same way), so the
            # packages it lists are the ones this test process lists.
            import kd_wheel

            capture = Path(tmp) / "capture-site"
            capture.mkdir(parents=True, exist_ok=True)
            kd_wheel._lay_capture(capture)
            shim = self.tools.bin / "poisson-prove"
            shim.write_text(f'#!/bin/sh\nPYTHONPATH="{kd.F11_SITE}:{capture}${{PYTHONPATH:+:$PYTHONPATH}}" exec "{sys.executable}" "{PROVE}" "$@"\n',
                            encoding="utf-8")
            shim.chmod(0o755)
        if plant_keys:
            for name, value in MARKERS.items():
                self._setenv(name, value)
        self.provider = kd_provider.Provider()
        self._undo.append(self.provider.close)
        self.folder = self.work / "fork"
        shutil.copytree(FIXTURE / "repo", self.folder)
        file = self.folder / "poisson.toml"
        text = file.read_text(encoding="utf-8").replace("https://api.openai.com/v1", self.provider.url("openai") + "/v1") + LOYALTY_PART
        # The change library reads a part the agent is declared to call (`calls`) as one a run cannot show the use
        # of, so no scenario would ever read "not seen" for the policy file. The fork declares the policy part
        # by its tool alone, and a conversation that never calls `check_refund_policy` then reads "not seen".
        assert AGENT_CALLS in text
        text = text.replace(AGENT_CALLS, 'calls = ["bookings"]')
        if setup_edit is not None:
            text = setup_edit(text)
        file.write_text(text, encoding="utf-8")
        (self.folder / LOYALTY_FILE).write_text(LOYALTY, encoding="utf-8")
        # The fixture agent marks a tool call's span with `tool.name` alone, which real Prove does not
        # read as a tool call (it reads the GenAI and OpenInference keys). The fork's agent says both,
        # so the steps Prove 0.5.0 captures name the tools, as the stand-in's capture already did.
        agent = self.folder / "airline" / "agent.py"
        code = agent.read_text(encoding="utf-8")
        assert code.count(TOOL_SPAN) == 1, "the fixture agent's tool span is not written as this world expects"
        agent.write_text(code.replace(TOOL_SPAN, TOOL_SPAN_READ_BY_PROVE), encoding="utf-8")
        for rel, held in dict(files or {}).items():
            (self.folder / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.folder / rel).write_text(held, encoding="utf-8")
        kd.git(self.folder, "init", "-q", "-b", "main")
        kd.git(self.folder, "add", "-A")
        kd.git(self.folder, "commit", "-q", "-m", "the fork at its source commit")
        self._setenv("OPENAI_API_KEY", kd_world.PLAIN_KEY)
        if plant_keys:
            (self.folder / ".env").write_text(f"AIRLINE_SECRET_TOKEN={DOTENV_MARKER}\n", encoding="utf-8")      # ignored by the fork
            (self.home.parent / "key-file.txt").write_text(KEY_FILE_MARKER + "\n", encoding="utf-8")
        record = self.api.post("/systems", {"dir": str(self.folder)}).must_be(201).json
        # Accepted with where its one host row sends the key: a stand-in on this machine, which
        # is not the provider's own address, so it is a row a person agrees to.
        self.api.put(f"/systems/{q(record['name'])}/setup", {"text": text, "by": "A. Tester", "agreed_hosts": lab_hosts.asks(text)}).must_be(200)
        self.sys = q(record["name"])
        self.commit = kd.git(self.folder, "rev-parse", "HEAD").strip()
        assert kd.git(self.folder, "status", "--porcelain") == "", "the fork is not a clean checkout once registered"
        self.measuring: list[str] = []
        self.measured_as: dict[str, str] = {}
        if measured:
            self.measure(text)
        (self.tools.folder / "dr-sweeps.jsonl").write_text("", encoding="utf-8")

    # ---- the measuring step
    def measure(self, text: str) -> None:
        """Put one finished conversation of each scenario on record, so the fork's live plans
        are priced. The lines are laid in a filed job, with their rows in the fork's store, and
        the server is started again to read them: the home then holds no plan and the stand-in
        Prove was asked nothing, which is what a test of this folder starts from. Under real
        Prove the store is Prove's own to write, so there the measuring is a smoke, run as any
        job. A setup that cannot be read, or that no smoke can be planned on, is left unmeasured:
        its plans are not ready for their own reason first."""
        import measured
        from poisson_labs.server import _tools as lab_tools

        if self.real_prove:
            plan = self.plan("smoke", scenarios=list(SCENARIOS))
            if plan.status != 201 or plan.json.get("ready") is not True:
                return
            self.measuring.append(plan.json["name"])
            job = self.wait(self.start(plan.json["name"]).must_be(202).json["name"])
            assert job["status"] == "done", ("the measuring smoke did not end done", self.log(job["name"]))
            return
        name = f"{self.sys}-measured-1"
        if measured.file_job(home=self.home, store=Path(lab_tools.store_of(self.folder)), folder=self.folder, install=self.backend.install,
                             system=str(self.sys), name=name, at=self.backend.clock(), plan=False, usage=measured.FREE):
            self.measuring.append(name)
            self.measured_as = measured.standing(self.folder)
            self.backend.restart()

    def measure_again(self) -> None:
        """Measure the fork as it now stands, where a test has changed a scenario since the last
        measuring: a changed scenario is not the one the earlier lines ran. Called before each
        plan this world's helpers make."""
        import measured
        from poisson_labs.server import _tools as lab_tools

        if not self.measuring or self.real_prove:
            return
        try:
            now = measured.standing(self.folder)
        except Exception:  # noqa: BLE001 - a setup that cannot be read is measured no further
            return
        if now != self.measured_as:
            measured.lay(home=self.home, store=Path(lab_tools.store_of(self.folder)), folder=self.folder, job=self.measuring[0],
                         at=self.backend.clock(), usage=measured.FREE)
            self.measured_as = now

    def jobs(self) -> list[dict]:
        """The jobs of the fork that a test started: every job but the world's own measuring."""
        return [job for job in super().jobs() if job["name"] not in self.measuring]

    # ---- the stand-in Prove, scripted
    def how(self, **how: Any) -> None:
        """Script the stand-in Prove (its docstring): `dr.json`, and the runs stand-in's
        `f11.json` for `delay_ms`."""
        own = {k: v for k, v in how.items() if k in ("version", "refuse_dry", "refuse_run", "design", "diff", "ignore_salt")}
        (self.tools.folder / "dr.json").write_text(json.dumps(own), encoding="utf-8")
        (self.tools.folder / "f11.json").write_text(json.dumps({k: v for k, v in how.items() if k not in own}), encoding="utf-8")

    # ---- patches, made by the tests' own hand in a copy of the fork
    def patch_of(self, changes: Mapping[str, str | None]) -> str:
        """One unified diff that makes `changes` (path -> new text, `None` to remove) to the
        fork at its commit. The fork itself is not touched: the diff is made in a copy."""
        copy = self.tmp.parent / (self.tmp.name + f"-patch{len(list(self.tmp.parent.glob(self.tmp.name + '-patch*')))}")
        shutil.copytree(self.folder, copy)
        for rel, text in changes.items():
            path = copy / rel
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
        kd.git(copy, "add", "-A", "-N")
        out = kd.git(copy, "diff", "--no-color", "HEAD")
        shutil.rmtree(copy)
        return out

    def text_at_commit(self, rel: str) -> str:
        return kd.git(self.folder, "show", f"{self.commit}:{rel}")

    # ---- the calls
    def body(self, **over: Any) -> dict:
        """A recording's request, every key the kind takes. A key given as `None` is left out."""
        sent: dict[str, Any] = {"kind": KIND, "commit": self.commit, "source_repo": SOURCE_REPO, "patch": PATCH, "label": LABEL,
                                "scenarios": list(SCENARIOS), "replicates": REPLICATES, "max_mde": MAX_MDE, "smoke": dict(SMOKE),
                                "outcome": dict(OUTCOME), "cap_usd": CAP}
        sent.update(over)
        return {k: v for k, v in sent.items() if v is not None}

    def pilot_body(self, **over: Any) -> dict:
        return self.body(**{"pilot": True, "replicates": 2, "max_mde": "1", "smoke": None, **over})

    def post_plan(self, body: Mapping[str, Any], client: str = "cli") -> Any:
        self.measure_again()
        return self.api.with_(client=client).post(f"/systems/{self.sys}/plans", dict(body))

    def planned_recording(self, **over: Any) -> dict:
        return self.post_plan(self.body(**over)).must_be(201).json

    def planned_pilot(self, **over: Any) -> dict:
        return self.post_plan(self.pilot_body(**over)).must_be(201).json

    def started(self, plan: Mapping[str, Any]) -> str:
        assert plan["ready"] is True, f"the plan is not ready: {plan['not_ready']}"
        return self.start(plan["name"]).must_be(202).json["name"]

    def finished(self, plan: Mapping[str, Any], seconds: float = 600.0) -> dict:
        return self.wait(self.started(plan), seconds)

    def record(self, seconds: float = 600.0, **over: Any) -> tuple[dict, dict]:
        """Plan a recording, start it as a person does, and wait: the plan and the ended job."""
        plan = self.planned_recording(**over)
        return plan, self.finished(plan, seconds)

    def pilot(self, seconds: float = 300.0, **over: Any) -> tuple[dict, dict]:
        plan = self.planned_pilot(**over)
        return plan, self.finished(plan, seconds)

    def plan_file(self, name: str) -> dict:
        return kd.read_json(self.home / "plans" / f"{name}.json")

    # ---- what the stand-in Prove was asked
    def asked(self, dry: bool | None = None) -> list[dict]:
        """Each sweep the stand-in Prove was asked for, oldest first (its `dr-sweeps.jsonl`)."""
        text = (self.tools.folder / "dr-sweeps.jsonl").read_text(encoding="utf-8")
        found = [json.loads(line) for line in text.splitlines() if line.strip()]
        return [s for s in found if dry is None or s["dry_run"] is dry]

    def ran(self) -> list[dict]:
        return self.asked(dry=False)

    def side_sweeps(self, job: str) -> dict[str, dict]:
        """A job's sweeps that were not dry runs, by what each was: `base` and `change` (through
        a gateway that forwards), and the replays by their order."""
        out: dict[str, dict] = {}
        folder = self.job_folder(job)
        mine = [s for s in self.ran() if s["job"] and inside(s["job"], folder)]
        live = [s for s in mine if s["mode"] != "replay"]
        for name, sweep in zip(SIDES, live):
            out[name] = sweep
        for n, sweep in enumerate(s for s in mine if s["mode"] == "replay"):
            out[f"replay{n}"] = sweep
        return out

    def printed_docs(self, verb: str) -> list[str]:
        folder = self.tools.folder / "dr-printed"
        return [p.read_text(encoding="utf-8") for p in sorted(folder.glob(f"*-{verb}.txt"))] if folder.is_dir() else []

    def proves(self, verb: str) -> list[list[str]]:
        return [c for c in self.lab.ran("poisson-prove") if verb in c]

    # ---- a job's folder
    def block(self, job: str) -> dict:
        """`job.json`'s `demo_recording` block: at the file's top, or in its `job` object."""
        doc = self.job_file(job)
        held = doc.get(KIND) if isinstance(doc.get(KIND), dict) else (doc.get("job") or {}).get(KIND)
        assert isinstance(held, dict), f"job.json holds no {KIND} block: {sorted(doc)}"
        return held

    def demo_json(self, job: str) -> Path:
        return self.job_folder(job) / "demo.json"

    def tapes(self, job: str, side: str) -> list[Path]:
        return fmt.tapes_in(self.job_folder(job) / "tapes" / side)

    def all_tapes(self, job: str) -> list[Path]:
        return sorted(self.job_folder(job).rglob("*.jsonl.gz"))

    def side_manifest(self, job: str, side: str) -> dict:
        return kd.read_json(self.job_folder(job) / "tapes" / side / "manifest.json")

    def tapes_json(self, job: str) -> dict:
        return kd.read_json(self.job_folder(job) / "tapes.json")

    def ledger(self, job: str) -> list[dict]:
        file = self.job_folder(job) / "ledger.jsonl"
        return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()] if file.is_file() else []

    def conversations(self, job: str) -> list[dict]:
        file = self.job_folder(job) / "conversations.jsonl"
        return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()] if file.is_file() else []

    def stored(self, job: str, run: str) -> list[dict]:
        """One run's rows, from the job's own Prove store."""
        return self.reader.Store(self.job_folder(job) / "store").read(run, trace="full").to_dict("records")

    def run_manifest(self, job: str, run: str) -> dict:
        return kd.read_json(self.job_folder(job) / "store" / run / "manifest.json")

    def stop(self, job: str) -> Any:
        return self.api.post(f"/jobs/{q(job)}/stop", {})

    def kept_roots(self) -> list[Path]:
        return [self.home, self.tools.store, self.tools.folder, self.work]


def tape_head(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.loads(f.readline())


def tape_cost(path: Path) -> Decimal:
    """The sum of one tape's exchanges' `cost_usd`."""
    _, exchanges = fmt.read_tape(path)
    return sum((Decimal(e["cost_usd"]) for e in exchanges if e.get("cost_usd") is not None), Decimal(0))


def git_log(log: Path) -> list[dict]:
    """Each git command written down since `World.watch_git`, as `{argv, cwd, verb, where}`."""
    import f11_world

    out = []
    for line in log.read_text(encoding="utf-8").splitlines():
        entry = json.loads(line)
        entry["verb"], entry["where"] = f11_world.git_verb(entry["argv"], entry["cwd"])
        out.append(entry)
    return out


def run_git(folder: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True,
                          env={**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, **kd.GIT_ENV})
