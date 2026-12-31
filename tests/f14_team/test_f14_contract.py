"""The shared contract tests against the F0 inside the container (TC.25).

Groups O and L run twice, once with the laptop's loader (tests/contract/local_server.py, F0 in
this process) and once with the container loader (container_loader.py, F0 in a container of the
team image), at the same commit. Every test's outcome must be the same.
"""

from __future__ import annotations

import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import f14_support as s
import image_lane as il
import pytest

pytestmark = pytest.mark.image_lane


#: The most of one test's own reason, and of its captured output, that a difference prints: the end of each.
REASON_MOST = 6000


def outcomes(tmp: Path, loader: str, extra_path: Path) -> tuple[dict[str, str], dict[str, str]]:
    """Every test's outcome, and for each that did not pass or skip, the reason its run gave."""
    report = tmp / f"{loader.split(':')[0].replace('.', '_')}.xml"
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(s.SRC), str(s.REPO), str(extra_path), env.get("PYTHONPATH", "")])
    done = subprocess.run([sys.executable, "-m", "pytest", "--pyargs", "poisson_contract_tests.tests", f"--contract-loader={loader}",
                           "-p", "no:cacheprovider", "-q", f"--junitxml={report}", f"--basetemp={tmp / ('base-' + report.stem)}"],
                          cwd=s.REPO, env=env, capture_output=True, text=True, timeout=7200)
    assert report.exists(), f"{loader}: no report\n{done.stdout[-3000:]}\n{done.stderr[-3000:]}"
    return read(report)


def read(report: Path) -> tuple[dict[str, str], dict[str, str]]:
    found: dict[str, str] = {}
    reasons: dict[str, str] = {}
    for case in ET.parse(report).getroot().iter("testcase"):
        name = f"{case.get('classname')}::{case.get('name')}"
        kind = "passed"
        for child in case:
            if child.tag in ("failure", "error"):
                kind = "failed"
                said = child.text or child.get("message") or "no reason in the report"
                reasons[name] = reasons.get(name, "") + f"{child.tag} after {case.get('time')} s:\n{said[-REASON_MOST:]}\n"
            elif child.tag == "skipped":
                kind = "skipped"
        if name in reasons:
            for output in case.iterfind("system-err"):
                reasons[name] += f"its standard error:\n{(output.text or '')[-REASON_MOST:]}\n"
        found[name] = kind
    return found, reasons


def test_tc25_groups_o_and_l_give_the_same_results_inside_the_container_as_on_a_laptop(tmp_path: Path) -> None:
    il.lane()
    laptop, laptop_said = outcomes(tmp_path, "tests.contract.local_server:loader", s.REPO)
    container, container_said = outcomes(tmp_path, "container_loader:loader", s.HERE)
    assert laptop, "the laptop's run reported no test"
    assert sorted(container) == sorted(laptop), "the same tests ran"
    differ = {k: (laptop[k], container[k]) for k in laptop if laptop[k] != container[k]}
    said = "\n".join(f"{k}, {where}: {reasons[k]}" for k in differ
                     for where, reasons in (("on the laptop", laptop_said), ("in the container", container_said)) if k in reasons)
    assert differ == {}, f"inside the container these differ from the laptop's (laptop, container): {differ}\n{said}"
    assert any(k.split("::")[-1].lower().startswith(("test_ot", "test_o")) or "group_o" in k for k in laptop), "group O ran"
    assert any("group_l" in k for k in laptop), "group L ran"
