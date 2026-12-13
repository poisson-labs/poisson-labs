"""How the fixture demo's tapes were made. Not a test: nothing here is collected, and no test runs it.

    PYTHONPATH=<a build's src> python tests/keyless_demo/fixture/make_fixture.py

It records each side of the fixture's made-up airline system at $0: the open harness's rollout
(`poisson_labs.harness`) under the stand-in Prove, through the lab's gateway in record mode
(`poisson_labs.tape.gateway`), against a scripted provider on loopback that answers in OpenAI's
shape. No model is called, no key is read and nothing leaves this machine. The key the gateway
forwards is the made-up word below. Both sides run on one salt, so the change's side has the
baseline's seeds. The tapes are then sealed (each header's outcome, `t` and fingerprint from its
row), each side's `manifest.json` is written with its eighteen keys, and `demo.json` (`poisson.demo/1`) names every tape with its SHA-256.

What the scripted provider says is the fixture's whole "recording": on the baseline every
scenario's conversation ends resolved; with the planted change in `prompts/refunds.md` the agent
stops refunding, so `refund_request` ends not resolved after `check_refund_policy`. That is made
up for the tests. The real demo's figures are whatever Prove prints on the real demo's recorded
tapes.

The customer's requests on these tapes are the open harness's own (`simuser.converse`), so a build whose simulated customer asks in other bytes
replays them to a miss.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TESTS = HERE.parents[1]
sys.path[:0] = [str(TESTS / "f11_runs"), str(HERE.parent)]

import f11_format as fmt  # noqa: E402
from kd_provider import Provider  # noqa: E402

DEMO = HERE / "demo" / "poisson_labs_demo"
PROVE = HERE.parent / "standins" / "prove_cli.py"
SITE = TESTS / "f11_runs" / "standins" / "site"
SALT = "5eed5eed5eed5eed"
#: A made-up source: no repository is at this address, and the commit is a placeholder.
SOURCE = {"repo": "https://example.com/made-up/poisson-air-fixture", "commit": "0" * 39 + "1"}
RECORDED_AT = "2026-11-26T12:00:00Z"
PINNED = "2026-11-26"
FORWARDED = "fixture-recording-word"
GIT = {"GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.test", "GIT_COMMITTER_NAME": "Fixture",
       "GIT_COMMITTER_EMAIL": "fixture@example.test", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
       "GIT_AUTHOR_DATE": "2026-11-26T12:00:00Z", "GIT_COMMITTER_DATE": "2026-11-26T12:00:00Z"}

def git(folder: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, env={**os.environ, **GIT})
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def record(side: str, work: Path, provider: Provider) -> tuple[Path, dict]:
    import poisson_labs
    from poisson_labs import tape

    repo = work / side / "poisson-air"
    shutil.copytree(DEMO / "repo", repo)
    if side == "change":
        git(repo, "init", "-q", "-b", "main")
        git(repo, "apply", str(DEMO / "change" / "change.patch"))
    else:
        git(repo, "init", "-q", "-b", "main")
    setup = repo / "poisson.toml"
    setup.write_text(setup.read_text(encoding="utf-8").replace("https://api.openai.com/v1", provider.url("openai") + "/v1"), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "the fixture system")
    job = work / side / "home" / "jobs" / f"poisson-air-{side}"
    job.mkdir(parents=True)
    store = work / side / "store"
    standin = work / side / "standin"
    standin.mkdir()
    (standin / "commands.jsonl").write_text("", encoding="utf-8")
    session = tape.gateway(mode="record", folder=job, side=side, pinned_date=PINNED,
                           environ={tape.SETUP_VARIABLE: str(setup), "OPENAI_API_KEY": FORWARDED})
    spec = work / side / "spec"
    spec.mkdir()
    (spec / "rollout.py").write_text("from poisson_labs.harness import build_rollout\n\n"
                                     f"rollout = build_rollout({str(setup)!r}, repo={str(repo)!r})\n", encoding="utf-8")
    (spec / "prove.toml").write_text(
        'target = "rollout:rollout"\ntarget_id = "poisson-air"\nt_unit = "turns"\nreplicates = 2\n\n'
        '[axes.scenario]\ntype = "categorical"\nvalues = ["refund_request", "irregular_ops", "baggage_claim"]\n\n'
        '[declare]\noutcomes = ["resolved", "not_resolved", "app_error"]\nfailures = ["not_resolved", "app_error"]\nsuccesses = ["resolved"]\n\n'
        '[capture]\ninstrument = ["openai"]\ncontent = true\nmax_observation_bytes = "none"\n', encoding="utf-8")
    found = str(Path(poisson_labs.__file__).resolve().parents[1])
    env = {k: v for k, v in os.environ.items() if not any(w in k.upper() for w in ("KEY", "TOKEN", "SECRET", "PROXY", "OPENAI", "ANTHROPIC"))}
    env.update({**session.environ, "PYTHONPATH": os.pathsep.join([str(SITE), found]), "PYTHONDONTWRITEBYTECODE": "1",
                "POISSON_STANDIN_HOME": str(standin), "POISSON_PROVE_STORE": str(store), "NO_PROXY": "*"})
    ran = subprocess.run([sys.executable, str(PROVE), "sweep", str(spec / "prove.toml"), "--json", "--yes", "--name", side,
                          "--store", str(store), "--replicates", "2", "--salt", SALT], cwd=str(repo), env=env, capture_output=True, text=True)
    session.close()
    assert ran.returncode == 0, ran.stderr[-3000:]
    run = next(p for p in store.iterdir() if (p / "manifest.json").is_file())
    rows = [json.loads(line) for line in (run / "rows.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 6 and all(r["error"] is None for r in rows), [r["error"] for r in rows]
    out = DEMO / "tapes" / side
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    listed = []
    for row in sorted(rows, key=lambda r: (r["config_hash"], r["seed"])):
        name = fmt.tape_name(row["config_hash"], row["seed"])
        header, exchanges = fmt.read_tape(job / "tapes" / side / name)
        header.update(outcome=row["outcome"], t=row["t"], fingerprint=fmt.fingerprint(row["meta"]["trace"]["spans"]))
        fmt.write_tape(out / name, header, exchanges)
        listed.append({"file": name, "sha256": fmt.sha256(out / name), "bytes": (out / name).stat().st_size})
    manifest = {"app": "poisson-air", "fork_repo": "poisson-air", "fork_commit": SOURCE["commit"], "patches_sha256": None,
                "wrapper_version": poisson_labs.__version__, "harness_version": poisson_labs.__version__, "model": "gpt-4.1-mini",
                "model_map": {}, "user_model": "gpt-4.1-mini", "prices_version": poisson_labs.__version__, "price_row": None,
                "prove_run_ids": [f"fixture-{side}"], "run_salt": SALT, "run": f"poisson-air-{side}", "pinned_date": PINNED,
                "template_constants": None, "created_at": RECORDED_AT, "tapes": listed}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    counts: dict[str, list[str]] = {}
    for row in rows:
        counts.setdefault(row["config"]["scenario"], []).append(row["outcome"])
    return out, counts


def spent(folder: Path) -> str:
    """What a side's tapes say they cost when they were made: the sum of each exchange's own
    figure, a money string. The scripted provider's usage is made up, so this is too."""
    from decimal import Decimal

    total = sum((Decimal(e["cost_usd"]) for p in fmt.tapes_in(folder) for e in fmt.read_tape(p)[1] if e["cost_usd"]), Decimal(0))
    return format(total.normalize(), "f") if total else "0"


def main() -> None:
    provider = Provider()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            made = {side: record(side, Path(tmp), provider) for side in ("base", "change")}
    finally:
        provider.close()
    patch = DEMO / "change" / "change.patch"
    sides = {}
    for side, (folder, _) in made.items():
        tree = {"commit": SOURCE["commit"]} if side == "base" else {"commit": SOURCE["commit"], "patch_sha256": fmt.sha256(patch)}
        tapes = [{"file": p.name, "sha256": fmt.sha256(p)} for p in fmt.tapes_in(folder)]
        sides[side] = {"tree": tree, "count": len(tapes), "tapes": tapes}
    doc = {
        "schema": "poisson.demo/1",
        "system": "poisson-air",
        "source": SOURCE,
        "scenarios": ["refund_request", "irregular_ops", "baggage_claim"],
        "replicates": 2,
        "sides": sides,
        "change": {"label": (DEMO / "change" / "LABEL").read_text(encoding="utf-8").strip(), "file": "prompts/refunds.md",
                   "patch_sha256": fmt.sha256(patch)},
        "smoke": {"scenario": "baggage_claim", "replicate": 0},
        "recorded": {"at": RECORDED_AT, "by": "tests/keyless_demo/fixture/make_fixture.py", "prove_version": "stand-in",
                     "models": {"agent": "gpt-4.1-mini", "user": "gpt-4.1-mini"}},
        "design": {"change": "prompts/refunds.md tells the agent to send every refund to the airport desk",
                   "outcome": "resolved", "scenarios": ["refund_request"], "replicates": 2,
                   "sized_to_catch": "a made-up fixture: sized for the tests, not for a real fall"},
        "cost_when_recorded_usd": {side: spent(folder) for side, (folder, _) in made.items()},
    }
    (DEMO / "demo.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    for side, (_, counts) in made.items():
        print(side, json.dumps(counts))


if __name__ == "__main__":
    main()
