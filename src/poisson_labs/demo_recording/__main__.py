"""`python -m poisson_labs.demo_recording`: the internal command of the demo recording.

    plan <folder> --commit C --patch FILE --label L --source-repo OWNER/NAME --scenario S [--scenario S …]
                  --replicates N --max-mde F --cap USD --outcome-event E --outcome-scenario S
                  [--smoke S] [--pilot]
    status <job>

`plan` asks the running local server for a plan of the registered checkout in `<folder>`, as the
terminal's client, and prints the plan's lines and the command a person starts it with. It
starts nothing: `poisson approve NAME`, and a `y` typed at a terminal, does. `status` says how a
job of the kind ended: its gates, what each side spent, and whether `demo.json` was written.

Every figure is given by the person; nothing here has a default for the gate's setting, the
replicates or the cap.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

KIND = "demo_recording"
NO_SERVER = "The lab's local server is not running. Start it with: poisson up"


def _say(text: str = "") -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m poisson_labs.demo_recording", description="Plan a demo recording, or read how one ended.")
    verbs = parser.add_subparsers(dest="verb", required=True)
    plan = verbs.add_parser("plan", help="ask the local server for a plan; nothing is started")
    plan.add_argument("folder", help="the registered checkout of the fork")
    plan.add_argument("--commit", required=True, help="the fork's source commit, 40 hex characters")
    plan.add_argument("--patch", required=True, help="the file that holds the planted change, one unified diff")
    plan.add_argument("--label", required=True, help="the change's label")
    plan.add_argument("--source-repo", required=True, help="the public repo the source is in, owner/name")
    plan.add_argument("--scenario", action="append", required=True, dest="scenarios", help="a scenario to record; give it once for each")
    plan.add_argument("--replicates", required=True, type=int, help="conversations per scenario per side")
    plan.add_argument("--max-mde", required=True, help="Prove's gate setting for every sweep of the job, a decimal fraction")
    plan.add_argument("--cap", required=True, help="the cap across both sides, in US dollars")
    plan.add_argument("--outcome-event", required=True, help="the outcome the change is expected to move")
    plan.add_argument("--outcome-scenario", required=True, help="the scenario expected to move")
    plan.add_argument("--smoke", help="the smoke conversation's scenario, at replicate 0; a recording needs one")
    plan.add_argument("--pilot", action="store_true", help="a pilot: never shipped, and writes no demo.json")
    status = verbs.add_parser("status", help="say how a demo recording job ended")
    status.add_argument("job", help="the job's name")
    return parser


def _lab() -> Any:
    from poisson_labs.server import client

    return client.find("cli") or client.started("cli")


def plan(asked: argparse.Namespace) -> int:
    from urllib.parse import quote

    from poisson_labs import setup_cli

    lab = _lab()
    if lab is None:
        _say(NO_SERVER)
        return 1
    folder = Path(asked.folder).resolve()
    system = lab.system_of(folder)
    if system is None:
        _say("This folder is not registered with the lab on this machine. Register it first: poisson init")
        return 1
    try:
        patch = Path(asked.patch).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        _say("The patch file could not be read.")
        return 1
    body: dict[str, Any] = {"kind": KIND, "commit": asked.commit, "source_repo": asked.source_repo, "patch": patch, "label": asked.label,
                            "scenarios": list(asked.scenarios), "replicates": asked.replicates, "max_mde": asked.max_mde,
                            "cap_usd": asked.cap, "outcome": {"event": asked.outcome_event, "scenario": asked.outcome_scenario}}
    if asked.smoke is not None:
        body["smoke"] = {"scenario": asked.smoke, "replicate": 0}
    if asked.pilot:
        body["pilot"] = True
    made = lab.post(f"/systems/{quote(system, safe='')}/plans", body)
    if made.status != 201 or not isinstance(made.body, dict):
        _say(made.sentence())
        return 1
    for line in setup_cli.plan_lines(made.body):
        _say(line)
    _say()
    if made.body.get("ready") is True:
        _say("Nothing has run and nothing has been spent. A person starts it:")
        _say(f"  poisson approve {made.body.get('name')}")
        return 0
    _say(f"not ready  {(made.body.get('not_ready') or {}).get('sentence') or ''}")
    return 1


def status(asked: argparse.Namespace) -> int:
    from urllib.parse import quote

    lab = _lab()
    if lab is None:
        _say(NO_SERVER)
        return 1
    found = lab.get(f"/jobs/{quote(asked.job, safe='')}")
    if not found.ok or not isinstance(found.body, dict):
        _say(found.sentence())
        return 1
    job = found.body
    if job.get("kind") != KIND:
        _say("That job is not a demo recording.")
        return 1
    progress = job.get("progress") if isinstance(job.get("progress"), dict) else {}
    _say(f" job       {job.get('name')} · {job.get('status')}" + (f" · stopped: {job.get('stop_reason')}" if job.get("stop_reason") else ""))
    _say(f"           spent     ${progress.get('spent_usd') or '0'} of a cap of ${progress.get('cap_usd')}")
    try:
        kept = json.loads((lab.home / "jobs" / str(job.get("name")) / "job.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        kept = {}
    block = kept.get(KIND) if isinstance(kept.get(KIND), dict) else {}
    if kept.get("failed"):
        _say(f"           failed    {kept['failed'].get('reason')}")
    if block.get("pilot") is True:
        _say("           pilot     nothing is shipped from a pilot")
    for side in ("base", "change"):
        held = (block.get("sides") or {}).get(side)
        if isinstance(held, dict):
            _say(f"           {side:<9} run {held.get('run')} · ${held.get('spent_usd')} · {held.get('tapes')} tapes sealed")
    for number, gate in sorted((block.get("gates") or {}).items()):
        if isinstance(gate, dict) and gate.get("passed") is not None:
            _say(f"           gate {number}    {gate.get('sentence')}")
    _say(f"           demo.json {'written, SHA-256 ' + str(block['demo_json']) if block.get('demo_json') else 'not written'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    asked = _parser().parse_args(argv)
    return plan(asked) if asked.verb == "plan" else status(asked)


if __name__ == "__main__":
    sys.exit(main())
