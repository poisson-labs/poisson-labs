"""The fixture folder, and how one test's copy is built.

The folder shipped in this package (`fixture/`) is the source. For each test the
plugin builds a complete folder from it with `build(scene, dest)`: the base files,
the scene's own files over them, the dot-names restored, and the repo's git history
made. A loader is handed that built folder and nothing else. FIXTURE.md describes
every file.

`Fixture` reads a built folder: it is what the tests compare a backend's answers to.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable, Mapping

from .wire import loads_exact

SOURCE = Path(__file__).resolve().parent / "fixture"
#: What contract 1.2's tests add to the fixture (FIXTURE.md, "Added at 1.2"), kept apart from `fixture/`, which
#: `tools/build_fixture.py` writes whole. Each `*.json` here gives scenes, a block of the manifest (under
#: `added.<its name>`) and lines of `script/wording.json`; `files/` is laid over every built folder, and
#: `scenes/<scene>/` over that scene's.
SOURCE_1_2 = Path(__file__).resolve().parent / "fixture_1_2"
#: What contract 1.3's tests add, in the same layout: the fixture's comparisons as kept result records.
SOURCE_1_3 = Path(__file__).resolve().parent / "fixture_1_3"
ADDED = (SOURCE_1_2, SOURCE_1_3)
SCHEMA = "poisson.contract_fixture/1"


def _additions() -> dict[str, dict]:
    """Every block of `fixture_1_2/` and `fixture_1_3/`, by its file's name."""
    files = [p for source in ADDED for p in sorted(source.glob("*.json"))]
    names = [p.stem for p in files]
    assert len(set(names)) == len(names), f"two of the added files share a name, and one would hide the other: {sorted(names)}"
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in files}


def _manifest() -> dict:
    """`fixture.json` with the additions of contract 1.2 and 1.3 merged in: their scenes beside the base's, each
    block under `added`."""
    manifest = json.loads((SOURCE / "fixture.json").read_text(encoding="utf-8"))
    manifest["added"] = {}
    for name, block in _additions().items():
        for scene, spec in block.get("scenes", {}).items():
            assert scene not in manifest["scenes"], f"{name}.json names the scene {scene!r} again"
            manifest["scenes"][scene] = {**spec, "added": True}
        manifest["added"][name] = block.get("manifest", {})
    return manifest


def _git(repo: Path, *args: str, env: Mapping[str, str] | None = None) -> str:
    base = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    base.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_TERMINAL_PROMPT": "0"})
    base.update(env or {})
    done = subprocess.run(["git", "-C", str(repo), *args], env=base, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {repo}: {done.stderr.strip()}")
    return done.stdout


def scenes() -> dict[str, dict]:
    return _manifest()["scenes"]


def build(scene: str, dest: Path) -> Path:
    """Build the complete fixture folder for one scene at `dest` and return it."""
    manifest = _manifest()
    if scene not in manifest["scenes"]:
        raise KeyError(f"no scene {scene!r} in the fixture; it has {sorted(manifest['scenes'])}")
    spec = manifest["scenes"][scene]
    flags = spec.get("flags", {})
    dest = Path(dest)
    shutil.copytree(SOURCE, dest, ignore=shutil.ignore_patterns("scenes", "__pycache__"))
    for source in ADDED:
        if (source / "files").is_dir():
            shutil.copytree(source / "files", dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    wording = {k: v for block in _additions().values() for k, v in block.get("wording", {}).items()}
    if wording:
        rel = manifest["script"]["wording"]
        (dest / rel).write_text(json.dumps({**json.loads((dest / rel).read_text(encoding="utf-8")), **wording}, indent=2) + "\n",
                                encoding="utf-8")
    overlay = (SOURCE_1_2 if spec.get("added") else SOURCE) / "scenes" / scene
    for rel in spec.get("files", []):
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(overlay / rel, target)
    repo = dest / "repo"
    history = json.loads((repo / "history.json").read_text(encoding="utf-8"))
    (repo / "history.json").unlink()
    final = {p.relative_to(repo).as_posix(): p.read_bytes() for p in repo.rglob("*")
             if p.is_file() and "dot-" not in p.relative_to(repo).as_posix()}
    if flags.get("git", True):
        # A file the scene lays over the base is left changed in the working tree, unless the scene
        # says it is committed as it stands (a money scene's setup file).
        committed = set(spec.get("committed", []))
        _make_history(repo, history, final, overlaid=[r.removeprefix("repo/") for r in spec.get("files", [])
                                                      if r.startswith("repo/") and r not in committed])
        if flags.get("partial_clone"):
            _git(repo, "config", "remote.origin.url", "https://example.invalid/cs-agents.git")
            _git(repo, "config", "remote.origin.promisor", "true")
            _git(repo, "config", "remote.origin.partialclonefilter", "blob:none")
            _git(repo, "config", "extensions.partialClone", "origin")
    for path in sorted(repo.rglob("dot-*"), key=lambda p: len(p.parts), reverse=True):
        path.rename(path.with_name("." + path.name.removeprefix("dot-")))
    (repo / ".poisson" / "lab" / ".gitignore").write_text("*\n", encoding="utf-8")
    registration = repo / ".poisson" / "lab" / "registration.json"
    registration.write_text(registration.read_text(encoding="utf-8").replace("{repos}", str(dest / "repos")), encoding="utf-8")
    # A 1.2 scene's lines added at the end of a file, after the history is made, so the file is left changed
    # in the working tree whatever the base file now holds (FIXTURE.md, "Added at 1.2").
    for rel, text in spec.get("appends", {}).items():
        with open(dest / rel, "a", encoding="utf-8") as handle:
            handle.write(text)
    for rel, entries in spec.get("json_appends", {}).items():
        doc = json.loads((dest / rel).read_text(encoding="utf-8"))
        for key, value in entries:
            doc[key].append(value)
        (dest / rel).write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    manifest["scene"] = scene
    (dest / "fixture.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return dest


def _make_history(repo: Path, history: dict, final: dict[str, bytes], overlaid: Iterable[str]) -> None:
    """Make the repo's git history: one commit per entry, at its own time. The last
    commit to touch a file writes the fixture's content; a file the scene overlays
    is committed as the base wrote it and left changed in the working tree."""
    overlaid = set(overlaid)
    base = {rel: (SOURCE / "repo" / rel).read_bytes() if rel in overlaid else data for rel, data in final.items()}
    _git(repo, "init", "-q", "-b", history["branch"])
    _git(repo, "config", "user.name", history["author"]["name"])
    _git(repo, "config", "user.email", history["author"]["email"])
    _git(repo, "config", "commit.gpgsign", "false")
    commits = history["commits"]
    last = {f: i for i, c in enumerate(commits) for f in c["files"]}
    held = {rel: (repo / rel).read_bytes() for rel in final}
    for rel in final:
        (repo / rel).unlink()
    for i, commit in enumerate(commits):
        for rel in commit["files"]:
            data = base[rel] if last[rel] == i else base[rel] + f"\n# revision {i}\n".encode()
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_bytes(data)
            _git(repo, "add", "--", rel)
        if i == 0:
            for rel in sorted(set(final) - set(last)):
                (repo / rel).write_bytes(base[rel])
                _git(repo, "add", "--", rel)
        when = commit["at"]
        _git(repo, "commit", "-q", "-m", commit["message"], env={"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when})
    for rel, data in held.items():
        (repo / rel).write_bytes(data)
    # The files were written again after their commits, so the index's record of each file's time may be
    # stale. A reader that asks git without refreshing the index (the change library does, to write
    # nothing) would then see an unchanged file as changed, or not, by the second it was written in.
    # `git status` refreshes the index, as it does in any checkout a person works in.
    _git(repo, "status", "--porcelain")


def parse_utc(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def utc(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Fixture:
    """A built fixture folder, read."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.manifest: dict = json.loads((self.folder / "fixture.json").read_text(encoding="utf-8"))
        assert self.manifest["schema"] == SCHEMA, self.manifest.get("schema")
        m = self.manifest
        self.scene: str = m.get("scene", "base")
        self.flags: dict = m["scenes"][self.scene].get("flags", {})
        self.now: datetime = parse_utc(m["clock"]["now"])
        self.install: str = m["install"]
        self.system: str = m["system"]["name"]
        self.project: str = m["project"]["name"]
        self.markers: dict[str, str] = m["markers"]
        self.environ_names: dict[str, str] = m["environ"]
        self.scenarios: list[str] = m["system"]["scenarios"]
        self.tools: list[str] = m["system"]["tools"]
        self.steps: list[str] = m["system"]["steps"]
        self.outcomes: dict[str, str] = m["system"]["outcomes"]
        self.parts: dict[str, dict] = m["system"]["parts"]
        self.plans: dict[str, dict] = m["script"]["plans"]
        #: Contract 1.2's additions (`fixture_1_2/`), by block: what the 1.2 tests compare answers to.
        self.added: dict[str, dict] = m.get("added", {})

    # ---- files

    def path(self, rel: str) -> Path:
        return self.folder / rel

    def bytes(self, rel: str) -> bytes:
        return self.path(rel).read_bytes()

    def text(self, rel: str) -> str:
        return self.path(rel).read_text(encoding="utf-8")

    def doc(self, rel: str) -> Any:
        """A fixture document with key order and number characters kept, for `same_document`."""
        return loads_exact(self.bytes(rel))

    def plain(self, rel: str) -> Any:
        return json.loads(self.bytes(rel))

    @property
    def setup_text(self) -> str:
        return self.text("repo/poisson.toml")

    @property
    def registration(self) -> dict:
        return self.plain("repo/.poisson/lab/registration.json")

    @property
    def accepted_at(self) -> str | None:
        return self.registration["accepted_at"]

    @property
    def branch(self) -> str:
        """The git branch the fixture's repo is made on (`repo/history.json`), what O6 and O7 say in `branch` (1.2)."""
        return json.loads((SOURCE / "repo" / "history.json").read_text(encoding="utf-8"))["branch"]

    @property
    def commit_times(self) -> list[str]:
        """The instants of the repo's commits, oldest first, as the fixture's history states them."""
        history = json.loads((SOURCE / "repo" / "history.json").read_text(encoding="utf-8"))
        return [c["at"] for c in history["commits"]]

    # ---- Prove's documents

    @property
    def comparisons(self) -> list[dict]:
        """Oldest first. Each: name, tool_id, created_at, role, before, after, label, files,
        arm, diff, check, schema, verdict, sentence, read, not_read."""
        return self.manifest["prove"]["comparisons"]

    @property
    def comparisons_newest_first(self) -> list[dict]:
        return sorted(self.comparisons, key=lambda c: c["created_at"], reverse=True)

    def comparison(self, role_or_name: str) -> dict:
        for c in self.comparisons:
            if c["name"] == role_or_name or c["role"] == role_or_name:
                return c
        raise KeyError(role_or_name)

    @property
    def read_comparisons(self) -> list[dict]:
        return [c for c in self.comparisons if c["read"]]

    @property
    def runs(self) -> list[dict]:
        """Each: name, role, tool_id, created_at, episodes, cost_usd, captured, commit,
        started, rows (a file or None), where (a file or None)."""
        return self.manifest["prove"]["runs"]

    def run(self, name: str) -> dict:
        return next(r for r in self.runs if r["name"] == name)

    @property
    def baseline(self) -> dict:
        return self.manifest["prove"]["baseline"]

    @property
    def captured_run(self) -> dict:
        """The arm of the model-swap comparison: steps, spans and text captured."""
        return self.run(self.comparison("model_swap")["after"])

    @property
    def uncaptured_run(self) -> dict:
        return next(r for r in self.runs if not r["captured"] and r["rows"])

    def prove_runs_entry(self, run_name: str) -> Any:
        tool_id = self.run(run_name)["tool_id"]
        return next(e for e in self.doc(self.manifest["prove"]["documents"]["runs"])["runs"] if e["run_id"] == tool_id)

    @property
    def sweep(self) -> Any:
        return self.doc(self.manifest["prove"]["documents"]["sweep"])

    # ---- rows

    def rows(self, run_name: str) -> list[dict]:
        rel = self.run(run_name)["rows"]
        return self.plain(rel)["rows"] if rel else []

    def step_counts(self, run_name: str) -> list[dict] | None:
        return self.manifest["rows"][run_name]["steps"]

    # ---- Trace's documents

    def where(self, run_name: str) -> Any:
        rel = self.run(run_name)["where"]
        return self.doc(rel) if rel else None

    def trace_compare(self, comparison_name: str) -> Any:
        rel = self.manifest["trace"]["compare"].get(comparison_name)
        return self.doc(rel) if rel else None

    # ---- the map and downstream

    @property
    def system_map(self) -> Any:
        return self.doc(self.manifest["upstream"]["map"])

    @property
    def declared(self) -> Any:
        return self.doc(self.manifest["upstream"]["declared"])

    def downstream(self, case: str) -> dict:
        """`{case, request, envelope}`: the request body and the change library's output for it."""
        return next(c for c in self.manifest["upstream"]["cases"] if c["case"] == case)

    @property
    def downstream_refusals(self) -> list[dict]:
        return self.manifest["upstream"]["refusals"]

    # ---- money (exact, in Decimal)

    @property
    def caps(self) -> dict:
        """This scene's caps: `tenant`, `sweep_cap`, `triggers` by kind. A cap not set is absent."""
        return self.manifest["scenes"][self.scene].get("caps", self.manifest["money"]["base_caps"])

    def cap(self, which: str) -> Decimal | None:
        value = self.caps.get(which) if which in ("tenant", "sweep_cap") else self.caps.get("triggers", {}).get(which)
        return Decimal(value) if value is not None else None

    @property
    def ledger(self) -> list[dict]:
        return [json.loads(line) for line in self.text("ledger.jsonl").splitlines() if line.strip()]

    @property
    def month_start(self) -> datetime:
        return self.now.replace(day=1, hour=0, minute=0, second=0)

    @property
    def month_end(self) -> datetime:
        return (self.month_start + timedelta(days=32)).replace(day=1)

    def in_month(self, line: dict) -> bool:
        return self.month_start <= parse_utc(line["ts"]) < self.month_end

    def ledger_total(self) -> Decimal:
        """The ledger's whole total: every line timed within the clock's calendar month, in
        UTC, whatever its project, trigger or run. A line of an earlier month is in no total
        (GAPS.md, C40)."""
        return sum((Decimal(l["cost_usd"]) for l in self.ledger if self.in_month(l)), Decimal(0))

    def ledger_all_time(self) -> Decimal:
        """Every line, of any month. No rule of the contract reads this; the harness uses it to show
        that the fixture tells a backend that counts the month from one that counts every line."""
        return sum((Decimal(l["cost_usd"]) for l in self.ledger), Decimal(0))

    @property
    def planted_audit(self) -> dict[str, list[dict]]:
        """This scene's planted audit rows, by trigger (FIXTURE.md, `audits/`)."""
        return self.flags.get("audit", {})

    def spent(self, runs: Iterable[str], project: str | None = None) -> Decimal:
        """The sum of `cost_usd` over this project's lines whose `run` is one of `runs`,
        timed within the clock's month (TRG1.17, TRG1.39)."""
        runs, project = set(runs), project or self.project
        return sum((Decimal(l["cost_usd"]) for l in self.ledger
                    if l["run"] in runs and l["project"] == project and self.in_month(l)), Decimal(0))

    def trigger_runs(self, trigger: str) -> list[str]:
        """The gateway runs of this project's runs of one trigger kind, as the fixture's ledger names them."""
        return sorted({l["run"] for l in self.ledger if l["run"] and l["trigger"] == trigger and l["project"] == self.project})

    @property
    def planted(self) -> dict[str, dict]:
        """Gateway run names whose ledger lines are planted before the run is registered:
        name to `{usd: [...], episodes}`."""
        return self.manifest["money"]["planted"]

    def planted_usd(self, run: str) -> Decimal:
        return sum((Decimal(u) for u in self.planted[run]["usd"]), Decimal(0))

    def tenant_left(self) -> Decimal | None:
        caps = [c for c in (self.cap("tenant"), self.cap("sweep_cap")) if c is not None]
        return max(min(caps) - self.ledger_total(), Decimal(0)) if caps else None

    def trigger_left(self, registered: Iterable[str] = ()) -> Decimal | None:
        cap = self.cap("change")
        return max(cap - self.spent(registered), Decimal(0)) if cap is not None else None


def money(value: Decimal) -> str:
    """A Decimal as the shortest money string of the contract that holds it exactly, with at
    least two places."""
    text = format(value.normalize(), "f")
    whole, _, frac = text.partition(".")
    return f"{whole}.{frac.ljust(2, '0')}"


def same_money(a: str, b: Decimal | str) -> bool:
    """Two money strings name the same amount, exactly."""
    return Decimal(a) == Decimal(b)
