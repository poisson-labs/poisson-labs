"""Real Prove, and the paid run: DR.43 and DR.44.

DR.43 runs a recording of the fixture system on the `poisson-prove` this environment has, 0.5.0
or later, with the scripted provider on loopback: no model is called and nothing is spent. It is
red where no real Prove is installed, or where Prove lacks the package it captures the OpenAI
client's calls with.

DR.44 is the paid recording, which no test here makes. It is read afterwards, at $0, from the
job's folder named by `POISSON_DEMO_RECORDING_JOB`; until that folder exists the test is red.
What it reads is held of a recording made here too, so the reading itself is known to pass.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import os
import shutil
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

PROVE = ("a real poisson-prove 0.5.0 or later on PATH in this environment, with the package its capture of the OpenAI client needs "
         "(openinference-instrumentation-openai)")
PAID = "the paid recording: POISSON_DEMO_RECORDING_JOB names its job's folder"


def real_prove() -> str:
    """The real `poisson-prove` of this environment, or the test's failure: it waits on one."""
    command = shutil.which("poisson-prove")
    try:
        package = importlib.import_module("poisson_prove")
        version = tuple(int(part) for part in str(package.__version__).split(".")[:2])
    except (ImportError, AttributeError, ValueError):
        command = None
        package, version = None, (0, 0)
    assert command and not getattr(package, "STAND_IN", False) and version >= (0, 5), f"waits on {PROVE}"
    # without it Prove records no step of a conversation, and every outcome and every reach is read from steps
    assert importlib.util.find_spec("openinference") and importlib.util.find_spec("openinference.instrumentation.openai"), f"waits on {PROVE}"
    return command


@pytest.mark.prove
def test_dr_43_a_recording_on_real_prove_at_no_cost(worlds: Any) -> None:
    import dr_read
    import dr_support as dr

    real_prove()
    world = worlds(real_prove=True)
    rec = dr_read.run_once(world, max_mde="1")
    rec.ended("done")
    salt = rec.plan_block["salt"]
    assert rec.manifest("base")["run_salt"] == rec.manifest("change")["run_salt"] == salt, "the two sides are not on one run_salt"
    for name in ("diff_all.json", "diff_first.json"):
        doc = json.loads(rec.kept(name))
        assert doc["threshold_source"] == "recorded", f"{name}: Prove's threshold is {doc['threshold_source']}"
        assert Decimal(str(doc["threshold"])) == Decimal("1"), f"{name}: Prove's threshold is {doc['threshold']}, not the plan's max_mde"
    held = rec.replay
    assert held["misses"] == [] and held["unconsumed"] == [], held
    assert {s["side"] for s in rec.sessions if s["mode"] == "replay"} == set(dr.REPLAY_SIDES)
    assert rec.demo["recorded"]["prove_version"] == str(importlib.import_module("poisson_prove").__version__)
    assert rec.demo["design"]["max_mde"] == "1"
    spent = sum((Decimal(line["cost_usd"]) for line in rec.ledger), Decimal(0))
    assert spent < Decimal("1"), "the scripted provider's made-up usage adds to more than the test allows"


@pytest.mark.server
def test_dr_44_what_is_read_of_the_paid_recording_holds_of_a_recording_made_here(recording: Any) -> None:
    from dr_checks import check_job_folder

    recording.ended("done")
    read = check_job_folder(recording.folder)
    assert read["salt"] == recording.plan_block["salt"] and read["spent"] > 0


@pytest.mark.paid
@pytest.mark.waits(PAID)
def test_dr_44_the_paid_recording_read_afterwards() -> None:
    """Never run here. With the paid recording's job folder named, its own documents are held to
    DR.14 to DR.38 as far as a folder shows them, and its spend to its cap."""
    from dr_checks import check_job_folder

    named = os.environ.get("POISSON_DEMO_RECORDING_JOB")
    assert named and Path(named).is_dir(), f"waits on {PAID}"
    read = check_job_folder(Path(named))
    assert read["spent"] <= read["cap"], "the paid recording spent more than its cap"
    assert read["replicates"] >= 30, "the paid recording ran under 30 conversations a scenario a side"
