"""A finished demo recording job, read whole while its world was up, so that the tests that only
read one share one job. Nothing here runs anything of its own after `run_once` returns: the
job's folder, the lab's home and the stand-in tools' folder stay on disk, and everything that
lived in the world's process (the rows, the provider's requests, the server's answers) is kept
here as it was read.
"""

from __future__ import annotations

import inspect
import json
import time
import traceback
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

import dr_support as dr
import kd_world
import f11_format as fmt
import kd_support as kd


class Seam:
    """A watch on the two places a job meets the tape module: every gateway session that is
    opened (`poisson_labs.tape.Session`, whichever way it is reached) and every call of the
    recorder at the seam (`poisson_labs.server.engines.recorder`). Each is written down with the
    time, then passed on unchanged: nothing here answers, and nothing acts.

    sessions   one for each gateway opened: what it was opened with (`mode`, `folder`, `side`,
               `tapes`, `scenarios`, `cap_usd`, `commit`, `pinned_date`, as text), `opened_ns`,
               and at its first `close()`, `closed_ns` and `spent_usd`
    records    each `record(...)` across the seam: `tapes`, `scenarios`, `cap_usd`, `commit`,
               `pinned_date`, `at_ns`
    seals      each `seal(...)` across the seam: `tapes`, `run`, `salt`, `rows` (how many), `at_ns`
    """

    def __init__(self, after_seal: Any = None) -> None:
        import importlib

        self.after_seal = after_seal          # called with a side's tapes folder once that side is sealed
        self.sessions: list[dict] = []
        self.records: list[dict] = []
        self.seals: list[dict] = []
        self._tape = importlib.import_module("poisson_labs.tape")
        self._engines = importlib.import_module("poisson_labs.server.engines")
        self._undo: list[Any] = []
        session = self._tape.Session
        opened, closed, seam = session.__init__, session.close, self

        def text(value: Any) -> Any:
            return None if value is None else [str(v) for v in value] if isinstance(value, (list, tuple)) else str(value)

        def init(this: Any, *args: Any, **kwargs: Any) -> None:
            given = dict(inspect.signature(opened).bind(this, *args, **kwargs).arguments)
            entry = {key: text(given.get(key)) for key in ("mode", "folder", "side", "tapes", "scenarios", "cap_usd", "commit", "pinned_date")}
            entry.update(opened_ns=time.time_ns(), closed_ns=None, spent_usd=None)
            seam.sessions.append(entry)
            this._dr_entry = entry
            opened(this, *args, **kwargs)

        def close(this: Any, *args: Any, **kwargs: Any) -> Any:
            answer = closed(this, *args, **kwargs)
            entry = getattr(this, "_dr_entry", None)
            if entry is not None and entry["closed_ns"] is None:
                entry.update(closed_ns=time.time_ns(), spent_usd=text(getattr(this, "spent_usd", None)))
            return answer

        session.__init__, session.close = init, close
        self._undo.append(lambda: (setattr(session, "__init__", opened), setattr(session, "close", closed)))
        inner = self._engines.recorder
        if inner is not None:
            class Watched:
                def __getattr__(self, name: str) -> Any:
                    return getattr(inner, name)

                def record(self, **kwargs: Any) -> Any:
                    seam.records.append({**{key: text(kwargs.get(key)) for key in ("tapes", "scenarios", "cap_usd", "commit", "pinned_date")},
                                         "at_ns": time.time_ns()})
                    return inner.record(**kwargs)

                def seal(self, **kwargs: Any) -> Any:
                    rows = kwargs.get("rows")
                    seam.seals.append({"tapes": text(kwargs.get("tapes")), "run": kwargs.get("run"), "salt": kwargs.get("salt"),
                                       "rows": None if rows is None else len(rows), "at_ns": time.time_ns()})
                    answer = inner.seal(**kwargs)
                    if seam.after_seal is not None:
                        seam.after_seal(Path(str(kwargs.get("tapes"))))
                    return answer

            self._engines.recorder = Watched()
            self._undo.append(lambda: setattr(self._engines, "recorder", inner))

    def remove(self) -> None:
        for undo in reversed(self._undo):
            undo()
        self._undo.clear()


@dataclass
class Recording:
    pilot: bool
    home: Path
    tools: Path
    checkout: Path
    commit: str
    body: dict
    plan: dict | None = None
    plan_reply: int | None = None
    job: dict | None = None
    name: str | None = None
    error: str | None = None                          # what stopped `run_once` short, if anything did
    plan_file: dict | None = None
    log: list[str] = field(default_factory=list)
    sweeps: list[dict] = field(default_factory=list)   # the stand-in Prove's own record, oldest first
    commands: list[list[str]] = field(default_factory=list)   # every `poisson-prove` command line
    printed: dict[str, list[str]] = field(default_factory=dict)
    git: list[dict] = field(default_factory=list)      # every git command since before the plan
    git_at_start: int = 0                              # how many of them were run before O24
    before_plan: dict = field(default_factory=dict)    # the checkout, `.git` included, without `.poisson/`
    before_job: dict = field(default_factory=dict)
    after_job: dict = field(default_factory=dict)
    home_before_job: dict = field(default_factory=dict)
    home_after_job: dict = field(default_factory=dict)
    outside_before: dict = field(default_factory=dict)  # the world's other folders, before the job
    outside_after: dict = field(default_factory=dict)
    provider_got: list[bytes] = field(default_factory=list)   # every request the scripted provider got, whole
    provider_at_start: int = 0
    rows: dict[str, list[dict]] = field(default_factory=dict)  # each Prove run of the job's store
    served: dict = field(default_factory=dict)         # O22 and O26 as served after the end
    markers_found: list[str] = field(default_factory=list)
    left_network: list[str] = field(default_factory=list)
    sessions: list[dict] = field(default_factory=list)   # `Seam.sessions`, `.records`, `.seals`
    records: list[dict] = field(default_factory=list)
    seals: list[dict] = field(default_factory=list)
    left_children: list[str] = field(default_factory=list)   # what a child tried beyond this machine, with the network off
    work_before: dict = field(default_factory=dict)    # the folder the fork lies in, without the fork's `.poisson/`
    work_after: dict = field(default_factory=dict)
    jobs_before: list[str] = field(default_factory=list)
    jobs_after: list[str] = field(default_factory=list)
    packages: dict = field(default_factory=dict)       # the distributions of the interpreter the server runs in

    # ---- the job's folder
    @property
    def folder(self) -> Path:
        assert self.name is not None, f"no job was started: {self.error or (self.plan or {}).get('not_ready')}"
        return self.home / "jobs" / self.name

    def ended(self, status: str = "done") -> dict:
        """The job, which must have ended with this status."""
        assert self.error is None, self.error
        assert self.plan is not None and self.plan.get("ready") is True, f"the plan was not ready: {(self.plan or {}).get('not_ready')}"
        assert self.job is not None and self.job["status"] == status, (self.job and self.job["status"], self.log[-3:], self.failed)
        return self.job

    @property
    def job_file(self) -> dict:
        return kd.read_json(self.folder / "job.json")

    @property
    def failed(self) -> Any:
        try:
            return self.job_file.get("failed")
        except (OSError, ValueError, AssertionError):
            return None

    @property
    def block(self) -> dict:
        doc = self.job_file
        held = doc.get(dr.KIND) if isinstance(doc.get(dr.KIND), dict) else (doc.get("job") or {}).get(dr.KIND)
        assert isinstance(held, dict), f"job.json holds no {dr.KIND} block: {sorted(doc)}"
        return held

    @property
    def plan_block(self) -> dict:
        assert self.plan is not None, self.error
        return self.plan[dr.KIND]

    @property
    def demo_path(self) -> Path:
        return self.folder / "demo.json"

    @property
    def demo(self) -> dict:
        assert self.demo_path.is_file(), f"the job wrote no demo.json: {sorted(p.name for p in self.folder.iterdir())}"
        return kd.read_json(self.demo_path)

    def tapes(self, side: str) -> list[Path]:
        return fmt.tapes_in(self.folder / "tapes" / side)

    def heads(self, side: str) -> list[dict]:
        return [dr.tape_head(p) for p in self.tapes(side)]

    def manifest(self, side: str) -> dict:
        return kd.read_json(self.folder / "tapes" / side / "manifest.json")

    @property
    def tapes_json(self) -> dict:
        return kd.read_json(self.folder / "tapes.json")

    @property
    def ledger(self) -> list[dict]:
        file = self.folder / "ledger.jsonl"
        return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()] if file.is_file() else []

    @property
    def replay(self) -> dict:
        return kd.read_json(self.folder / "replay.json")

    def kept(self, name: str) -> bytes:
        return (self.folder / name).read_bytes()

    # ---- the sweeps of this job
    @property
    def mine(self) -> list[dict]:
        """The job's own sweeps that were not dry runs, oldest first."""
        return [s for s in self.sweeps if not s["dry_run"] and s["job"] and dr.inside(s["job"], self.folder)]

    @property
    def dry(self) -> list[dict]:
        return [s for s in self.sweeps if s["dry_run"]]

    @property
    def sides(self) -> list[dict]:
        """The job's sweeps through a gateway that forwards: the base side, then the change."""
        return [s for s in self.mine if s["mode"] != "replay"]

    @property
    def replays(self) -> list[dict]:
        return [s for s in self.mine if s["mode"] == "replay"]

    def side(self, which: str) -> dict:
        sides = self.sides
        n = dr.SIDES.index(which)
        assert len(sides) > n, f"the job ran no {which} side: {len(sides)} sweeps through a forwarding gateway"
        return sides[n]

    def spent(self, side: str) -> Decimal:
        return sum((Decimal(line["cost_usd"]) for line in self.ledger if line["side"] == side), Decimal(0))

    def session(self, side: str) -> dict:
        found = [s for s in self.sessions if s["side"] == side]
        assert len(found) == 1, f"{len(found)} gateways were opened for the side {side!r}: {sorted(s['side'] for s in self.sessions)}"
        return found[0]

    def replay_of(self, side: str) -> dict:
        """The sweep that ran while the gateway of one replay side was open."""
        held = self.session(side)
        found = [s for s in self.replays if held["opened_ns"] <= s["began_ns"] and (held["closed_ns"] is None or s["began_ns"] <= held["closed_ns"])]
        assert len(found) == 1, f"{len(found)} sweeps ran under the {side} gateway"
        return found[0]

    def job_git(self) -> list[dict]:
        """The git commands run from O24 on."""
        return self.git[self.git_at_start:]


def run_once(world: Any, *, pilot: bool = False, before_start: Any = None, during: Any = None, after_seal: Any = None,
             **over: Any) -> Recording:
    """Plan a recording (or a pilot) in `world`, start it as a person does, wait for its end and
    read everything it left. `before_start(world, plan)` is called between the plan and O24, and
    `during(world, job)` once O24 has answered; `after_seal(tapes)` is called in the job's own
    thread each time a side has been sealed, with that side's tapes folder. It never raises: what went wrong is kept in
    `error`, and the tests that read the result say so in their own failures."""
    from importlib import metadata

    body = world.pilot_body(**over) if pilot else world.body(**over)
    rec = Recording(pilot=pilot, home=world.home, tools=world.tools.folder, checkout=world.folder, commit=world.commit, body=body)
    rec.packages = {dist.metadata["Name"]: dist.version for dist in metadata.distributions() if dist.metadata["Name"]}
    seam = None
    try:
        seam = Seam(after_seal)
        git_log = world.watch_git()
        # a tracked file written again with the same bytes: a plain `git status` would now
        # refresh and rewrite the index
        same = world.folder / "prompts" / "system.md"
        same.write_bytes(same.read_bytes())
        rec.before_plan = kd.tree(world.folder, skip=(".poisson",))
        reply = world.post_plan(body)
        rec.plan_reply = reply.status
        if reply.status != 201:
            rec.error = f"O20 answered {reply.status}: {reply.text[:300]}"
            return rec
        rec.plan = reply.json
        same.write_bytes(same.read_bytes())
        rec.before_job = kd.tree(world.folder, skip=(".poisson",))
        rec.home_before_job = kd.tree(world.home, skip=("jobs", "plans"))
        rec.outside_before = {str(root): kd.tree(root) for root in (world.tools.store,) if root.is_dir()}
        rec.work_before = kd.tree(world.work, skip=("fork/.poisson",))
        rec.jobs_before = sorted(p.name for p in (world.home / "jobs").iterdir()) if (world.home / "jobs").is_dir() else []
        rec.git_at_start = len(dr.git_log(git_log))
        rec.provider_at_start = len(world.provider.got)
        rec.plan_file = world.plan_file(rec.plan["name"])
        if rec.plan.get("ready") is not True:
            return rec
        if before_start is not None:
            before_start(world, rec.plan)
            rec.before_job = kd.tree(world.folder, skip=(".poisson",))
        with kd.network_raises() as left:
            started = world.start(rec.plan["name"])
            if started.status != 202:
                rec.error = f"O24 answered {started.status}: {started.text[:300]}"
                return rec
            rec.name = started.json["name"]
            if during is not None:
                during(world, rec.name)
            rec.job = world.wait(rec.name, 900.0)
            rec.left_network = list(left)
        rec.after_job = kd.tree(world.folder, skip=(".poisson",))
        rec.home_after_job = kd.tree(world.home, skip=("jobs", "plans"))
        rec.outside_after = {root: kd.tree(Path(root)) for root in rec.outside_before}
        rec.work_after = kd.tree(world.work, skip=("fork/.poisson",))
        rec.jobs_after = sorted(p.name for p in (world.home / "jobs").iterdir())
        rec.left_children = kd.left(world.netoff_log)
        rec.log = world.log(rec.name)
        rec.served = {"plan": world.api.get(f"/plans/{dr.q(rec.plan['name'])}").json, "job": world.job(rec.name)}
        rec.plan_file = world.plan_file(rec.plan["name"])
        store = world.job_folder(rec.name) / "store"
        for run in sorted(p.name for p in store.iterdir() if (p / "manifest.json").is_file()) if store.is_dir() else []:
            try:
                rec.rows[run] = world.reader.Store(store).read(run, trace="full").to_dict("records")
            except Exception:  # noqa: BLE001 - a folder of the store that is no run Prove's reader knows
                continue
        planted = (str(world.folder / ".env"),)
        rec.markers_found = [found for found in kd.holding([*world.kept_roots(), world.home.parent], (*dr.ALL_MARKERS, kd_world.PLAIN_KEY))
                             if not found.startswith(planted) and "key-file.txt" not in found]
    except Exception:  # noqa: BLE001 - kept, and said by the test that reads it
        rec.error = traceback.format_exc()
    finally:
        if seam is not None:
            seam.remove()
            rec.sessions, rec.records, rec.seals = seam.sessions, seam.records, seam.seals
        try:
            rec.sweeps = world.asked()
            rec.commands = world.lab.ran("poisson-prove")
            rec.printed = {verb: world.printed_docs(verb) for verb in ("dry", "sweep", "diff")}
            rec.git = dr.git_log(world.tools.folder / "git.jsonl") if (world.tools.folder / "git.jsonl").is_file() else []
            rec.provider_got = [got.everything() for got in world.provider.got]
        except Exception:  # noqa: BLE001
            rec.error = (rec.error or "") + traceback.format_exc()
    return rec
