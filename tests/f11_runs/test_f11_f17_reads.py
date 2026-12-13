"""The two parts of F11's rollout that F17 reads, and that Break uses.

(a) `rollout.prepare`: the rollout `build_rollout` gives carries `prepare`, a function of no
    arguments, safe to call before every conversation, so `poisson_break.reapply.conditioned` can
    prepare the process before it reaches the agent's tools.
(b) The tracer outside a sweep: when the rollout is called outside a Prove sweep or named case
    (`check`'s child) and no tracer provider is installed, the harness installs one, so a
    `tool:` rule sees the tool calls it sees in a run.

They sit here, not in `tests/f17_pinned`, because they need F11's own bench (its system, hosts and
recorder). Each runs the rollout in a child process of its own, as Prove's child and `check`'s child
do.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s

PREPARES = r'''
import json, sys
said = {"built": None, "prepare": None, "calls": 0}
try:
    from poisson_labs.harness import build_rollout
    rollout = build_rollout(sys.argv[1], repo=sys.argv[2])
    said["has_prepare"] = callable(getattr(rollout, "prepare", None))
    if said["has_prepare"]:
        for _ in range(3):
            rollout.prepare()
            said["calls"] += 1
        from poisson_labs.harness import guard
        said["guarded"] = guard.installed()
except BaseException as exc:
    said["prepare"] = f"{type(exc).__name__}: {exc}"
print(json.dumps(said), flush=True)
'''

TRACED = r'''
import json, sys
from opentelemetry import trace as otel_trace
from opentelemetry.sdk.trace import TracerProvider
said = {"before": isinstance(otel_trace.get_tracer_provider(), TracerProvider)}
from poisson_labs.harness import build_rollout
rollout = build_rollout(sys.argv[1], repo=sys.argv[2])
try:
    episode = rollout({"scenario": "order-status"}, 11)
    said.update(outcome=episode.outcome, note=(episode.meta.get("lab") or {}).get("capture_note"))
except BaseException as exc:
    said["raised"] = f"{type(exc).__name__}: {exc}"
said["after"] = isinstance(otel_trace.get_tracer_provider(), TracerProvider)
print(json.dumps(said), flush=True)
'''


def in_a_child(bench: Any, tmp_path: Path, script: str, env: dict[str, str]) -> dict:
    file = tmp_path / "child.py"
    file.write_text(script, encoding="utf-8")
    ran = subprocess.run([sys.executable, str(file), str(bench.setup), str(bench.folder)], cwd=str(bench.folder), env=env,
                         capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    lines = [json.loads(line) for line in ran.stdout.splitlines() if line.startswith("{")]
    assert ran.returncode == 0 and len(lines) == 1, (ran.stdout, ran.stderr[-2000:])
    return lines[0]


@pytest.mark.unit
def test_f11_the_rollout_carries_prepare_safe_to_call_before_every_conversation(bench: Any, tmp_path: Path) -> None:
    """(a): `rollout.prepare` is there, takes no argument, and can be called three times in a
    row with no gateway named; after it the process is prepared (the network guard is in)."""
    env = bench.environ()
    env.pop(fmt.GATEWAY_VAR, None)
    found = str(Path(s.lab().__file__).resolve().parents[1])
    env.update({"PYTHONPATH": os.pathsep.join([str(s.SITE), found]), "F11_SEEN": str(bench.seen_file)})
    said = in_a_child(bench, tmp_path, PREPARES, env)
    assert said.get("has_prepare") is True, f"the rollout has no prepare: {said}"
    assert said["prepare"] is None and said["calls"] == 3, f"prepare cannot be called before every conversation: {said}"
    assert said["guarded"] is True, "prepare did not prepare the process (no network guard)"


@pytest.mark.recorder
def test_f11_the_rollout_called_outside_a_sweep_installs_the_tracer(bench: Any, tmp_path: Path) -> None:
    """(b): called in a process with no tracer provider, outside any Prove sweep, the rollout's
    conversation is traced as in a run: the harness installed a provider, and the episode carries
    no note that tool rules could not see calls."""
    session = bench.record()
    try:
        said = in_a_child(bench, tmp_path, TRACED, bench.child_env(session))
    finally:
        bench.close(session)
    assert said["before"] is False, "the child had a tracer provider before the rollout ran"
    assert "raised" not in said, said
    assert said["after"] is True, "no tracer provider was installed for a conversation outside a sweep"
    assert said["note"] is None, f"the episode says tool rules could not see calls: {said['note']}"
