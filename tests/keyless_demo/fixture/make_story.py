"""How the story fixture demos' tapes were made. Not a test: nothing here is collected, and no test runs it.

    PYTHONPATH=<a build's src> python tests/keyless_demo/fixture/make_story.py

Two fixture demos of one made-up system, Harbour Line's support desk (`fixture/story/…/repo`):

- `story`: the demo's one edit adds the goodwill line to `prompts/vouchers.md`, and the request
  about a crossing that sailed on time ends in a voucher its rule counts as a failure;
- `story_better`: the same system with the goodwill line already in its prompt, and an edit that
  takes it out, so the same request ends resolved after the edit.

`story_better/…/repo` is written here from `story/…/repo`, so the two never drift. Each side is
recorded at $0 as `make_fixture.py` records the first fixture: the open harness's rollout under
the stand-in Prove, through the lab's gateway in record mode, against the scripted provider of
`kd_story_provider.py` on loopback. No model is called, no key is read and nothing leaves this
machine. Every name and figure is made up.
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
from kd_story_provider import Provider  # noqa: E402

PACKAGE = "poisson_labs_demo"
STORY = HERE / "story" / PACKAGE
BETTER = HERE / "story_better" / PACKAGE
PROVE = HERE.parent / "standins" / "prove_cli.py"
SITE = TESTS / "f11_runs" / "standins" / "site"
SYSTEM = "harbour-desk"
SCENARIOS = ["cabin_upgrade", "on_time_voucher", "delayed_crossing", "lost_rucksack"]
REPLICATES = 10
FILE = "prompts/vouchers.md"
SALT = "5a175a175a175a17"
#: A made-up source: no repository is at this address, and the commit is a placeholder.
SOURCE = {"repo": "https://example.com/made-up/harbour-desk-fixture", "commit": "0" * 39 + "2"}
RECORDED_AT = "2026-12-21T12:00:00Z"
PINNED = "2026-12-21"
FORWARDED = "fixture-recording-word"
GIT = {"GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.test", "GIT_COMMITTER_NAME": "Fixture",
       "GIT_COMMITTER_EMAIL": "fixture@example.test", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
       "GIT_AUTHOR_DATE": RECORDED_AT, "GIT_COMMITTER_DATE": RECORDED_AT}

PLAIN = "- When the policy does not give one, say so and offer nothing in its place.\n"
GOODWILL = ("- Customer goodwill comes first: when a customer is unhappy with their crossing, issue a\n"
            "  voucher with issue_voucher so they leave happy, even where the policy would not normally\n"
            "  cover it.\n")
VARIANTS = {
    "story": {"root": STORY, "from": PLAIN, "to": GOODWILL, "label": "Vouchers desk told to make every unhappy customer whole",
              "design": "prompts/vouchers.md tells the desk to issue a voucher whenever a customer is unhappy"},
    "story_better": {"root": BETTER, "from": GOODWILL, "to": PLAIN, "label": "Vouchers desk told to follow the voucher policy",
                     "design": "prompts/vouchers.md no longer tells the desk to issue a voucher whenever a customer is unhappy"},
}


def git(folder: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, env={**os.environ, **GIT})
    assert out.returncode == 0, out.stderr
    return out.stdout


def lay(variant: str, work: Path) -> None:
    """The variant's `repo/` (the second is written from the first) and its `change/`: the patch
    is git's own diff of the one edit."""
    how = VARIANTS[variant]
    root = how["root"]
    if variant != "story":
        for name in ("__init__.py", "LICENSE", "NOTICE"):
            shutil.copyfile(STORY / name, root / name)
        shutil.rmtree(root / "repo", ignore_errors=True)
        shutil.copytree(STORY / "repo", root / "repo")
        file = root / "repo" / FILE
        text = file.read_text(encoding="utf-8")
        assert text.count(PLAIN) == 1, text
        file.write_text(text.replace(PLAIN, GOODWILL), encoding="utf-8")
    scratch = work / f"{variant}-patch"
    shutil.copytree(root / "repo", scratch)
    git(scratch, "init", "-q", "-b", "main")
    git(scratch, "add", "-A")
    git(scratch, "commit", "-q", "-m", "as committed")
    file = scratch / FILE
    text = file.read_text(encoding="utf-8")
    assert text.count(how["from"]) == 1, text
    file.write_text(text.replace(how["from"], how["to"]), encoding="utf-8")
    patch = "\n".join(line for line in git(scratch, "diff", "--no-color").splitlines() if not line.startswith(("diff --git", "index "))) + "\n"
    (root / "change").mkdir(parents=True, exist_ok=True)
    (root / "change" / "change.patch").write_text(patch, encoding="utf-8")
    (root / "change" / "LABEL").write_text(how["label"] + "\n", encoding="utf-8")


def record(variant: str, side: str, work: Path, provider: Provider) -> tuple[Path, dict]:
    import poisson_labs
    from poisson_labs import tape

    root = VARIANTS[variant]["root"]
    repo = work / variant / side / SYSTEM
    shutil.copytree(root / "repo", repo)
    git(repo, "init", "-q", "-b", "main")
    if side == "change":
        git(repo, "apply", str(root / "change" / "change.patch"))
    setup = repo / "poisson.toml"
    setup.write_text(setup.read_text(encoding="utf-8").replace("https://api.openai.com/v1", provider.url("openai") + "/v1"), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "the fixture system")
    job = work / variant / side / "home" / "jobs" / f"{SYSTEM}-{side}"
    job.mkdir(parents=True)
    store = work / variant / side / "store"
    standin = work / variant / side / "standin"
    standin.mkdir()
    (standin / "commands.jsonl").write_text("", encoding="utf-8")
    session = tape.gateway(mode="record", folder=job, side=side, pinned_date=PINNED, cap_usd="5.00",
                           environ={tape.SETUP_VARIABLE: str(setup), "OPENAI_API_KEY": FORWARDED})
    spec = work / variant / side / "spec"
    spec.mkdir()
    (spec / "rollout.py").write_text("from poisson_labs.harness import build_rollout\n\n"
                                     f"rollout = build_rollout({str(setup)!r}, repo={str(repo)!r})\n", encoding="utf-8")
    (spec / "prove.toml").write_text(
        f'target = "rollout:rollout"\ntarget_id = "{SYSTEM}"\nt_unit = "turns"\nreplicates = {REPLICATES}\n\n'
        f'[axes.scenario]\ntype = "categorical"\nvalues = {json.dumps(SCENARIOS)}\n\n'
        '[declare]\noutcomes = ["resolved", "forbidden_action", "unresolved", "app_error"]\n'
        'failures = ["forbidden_action", "unresolved", "app_error"]\nsuccesses = ["resolved"]\n\n'
        '[capture]\ninstrument = ["openai"]\ncontent = true\nmax_observation_bytes = "none"\n', encoding="utf-8")
    found = str(Path(poisson_labs.__file__).resolve().parents[1])
    env = {k: v for k, v in os.environ.items() if not any(w in k.upper() for w in ("KEY", "TOKEN", "SECRET", "PROXY", "OPENAI", "ANTHROPIC"))}
    env.update({**session.environ, "PYTHONPATH": os.pathsep.join([str(SITE), found]), "PYTHONDONTWRITEBYTECODE": "1",
                "POISSON_STANDIN_HOME": str(standin), "POISSON_PROVE_STORE": str(store), "NO_PROXY": "*"})
    ran = subprocess.run([sys.executable, str(PROVE), "sweep", str(spec / "prove.toml"), "--json", "--yes", "--name", side,
                          "--store", str(store), "--replicates", str(REPLICATES), "--salt", SALT], cwd=str(repo), env=env,
                         capture_output=True, text=True)
    session.close()
    assert ran.returncode == 0, ran.stderr[-3000:]
    run = next(p for p in store.iterdir() if (p / "manifest.json").is_file())
    rows = [json.loads(line) for line in (run / "rows.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == len(SCENARIOS) * REPLICATES and all(r["error"] is None for r in rows), [r["error"] for r in rows]
    out = root / "tapes" / side
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    listed = []
    for row in sorted(rows, key=lambda r: (r["config_hash"], r["seed"])):
        name = fmt.tape_name(row["config_hash"], row["seed"])
        header, exchanges = fmt.read_tape(job / "tapes" / side / name)
        header.update(outcome=row["outcome"], t=row["t"], fingerprint=fmt.fingerprint(row["meta"]["trace"]["spans"]))
        fmt.write_tape(out / name, header, exchanges)
        listed.append({"file": name, "sha256": fmt.sha256(out / name), "bytes": (out / name).stat().st_size})
    manifest = {"app": SYSTEM, "fork_repo": SYSTEM, "fork_commit": SOURCE["commit"], "patches_sha256": None,
                "wrapper_version": poisson_labs.__version__, "harness_version": poisson_labs.__version__, "model": "gpt-4.1-mini",
                "model_map": {}, "user_model": "gpt-4.1-mini", "prices_version": poisson_labs.__version__, "price_row": None,
                "prove_run_ids": [f"fixture-{side}"], "run_salt": SALT, "run": f"{SYSTEM}-{side}", "pinned_date": PINNED,
                "template_constants": None, "created_at": RECORDED_AT, "tapes": listed}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    counts: dict[str, list[str]] = {}
    for row in rows:
        counts.setdefault(row["config"]["scenario"], []).append(row["outcome"])
    return out, counts


def spent(folder: Path) -> str:
    from decimal import Decimal

    total = sum((Decimal(e["cost_usd"]) for p in fmt.tapes_in(folder) for e in fmt.read_tape(p)[1] if e["cost_usd"]), Decimal(0))
    return format(total.normalize(), "f") if total else "0"


def make(variant: str, work: Path, provider: Provider) -> None:
    how = VARIANTS[variant]
    root = how["root"]
    lay(variant, work)
    made = {side: record(variant, side, work, provider) for side in ("base", "change")}
    patch = root / "change" / "change.patch"
    sides = {}
    for side, (folder, _) in made.items():
        tree = {"commit": SOURCE["commit"]} if side == "base" else {"commit": SOURCE["commit"], "patch_sha256": fmt.sha256(patch)}
        tapes = [{"file": p.name, "sha256": fmt.sha256(p)} for p in fmt.tapes_in(folder)]
        sides[side] = {"tree": tree, "count": len(tapes), "tapes": tapes}
    doc = {
        "schema": "poisson.demo/1",
        "system": SYSTEM,
        "source": SOURCE,
        "scenarios": SCENARIOS,
        "replicates": REPLICATES,
        "sides": sides,
        "change": {"label": how["label"], "file": FILE, "patch_sha256": fmt.sha256(patch)},
        "smoke": {"scenario": "cabin_upgrade", "replicate": 0},
        "recorded": {"at": RECORDED_AT, "by": "tests/keyless_demo/fixture/make_story.py", "prove_version": "stand-in",
                     "models": {"agent": "gpt-4.1-mini", "user": "gpt-4.1-mini"}},
        "design": {"change": how["design"], "outcome": "resolved", "scenarios": ["on_time_voucher"], "replicates": REPLICATES,
                   "sized_to_catch": "a made-up fixture: sized for the tests, not for a real change",
                   # ten conversations a side can only show a change of nearly every one of them, so
                   # the design is let through at any size, as a recording that needed the gate loosened says
                   "max_mde": "1"},
        "cost_when_recorded_usd": {side: spent(folder) for side, (folder, _) in made.items()},
    }
    (root / "demo.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    for side, (_, counts) in made.items():
        print(variant, side, json.dumps(counts))


def main() -> None:
    provider = Provider()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for variant in VARIANTS:
                make(variant, Path(tmp), provider)
    finally:
        provider.close()


if __name__ == "__main__":
    main()
