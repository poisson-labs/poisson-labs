"""The shared contract tests against the F0 inside the container (TC.25).

Groups O and L run twice, once with the laptop's loader (tests/contract/local_server.py, F0 in
this process) and once with the container loader (container_loader.py, F0 in a container of the
team image), at the same commit. Every test's outcome must be the same, and a difference prints the
reason its run gave; how that is read and printed needs no container.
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


def compared(laptop: tuple[dict[str, str], dict[str, str]], container: tuple[dict[str, str], dict[str, str]]) -> tuple[dict[str, tuple[str, str]], str]:
    """The tests whose outcome is not the same on the two sides, and the reason of each side that failed."""
    differ = {k: (laptop[0][k], container[0][k]) for k in laptop[0] if laptop[0][k] != container[0][k]}
    return differ, "\n".join(f"{k}, {where}: {reasons[k]}" for k in differ
                             for where, reasons in (("on the laptop", laptop[1]), ("in the container", container[1])) if k in reasons)


def report(file: Path, cases: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    """A run's report, read: `cases` are the tests, by name, with what pytest writes inside each."""
    held = "".join(f'<testcase classname="tests.test_group" name="{name}" time="1.5">{inside}</testcase>' for name, inside in cases.items())
    file.write_text(f"<testsuites><testsuite>{held}</testsuite></testsuites>", encoding="utf-8")
    return read(file)


@pytest.mark.parametrize("side", ["on the laptop", "in the container"])
def test_a_difference_prints_the_end_of_what_the_side_that_failed_said(tmp_path: Path, side: str) -> None:
    """A reason and a standard error one character longer than the limit lose that character, their first."""
    reason, err = "R" + "r" * (REASON_MOST - 7) + "the end", "E" + "e" * (REASON_MOST - 8) + "its last"
    assert len(reason) == len(err) == REASON_MOST + 1
    fell = report(tmp_path / "fell.xml", {"test_o1": f"<failure>{reason}</failure><system-err>{err}</system-err>", "test_l1": "<failure>on both</failure>",
                                          "test_l2": "<system-err>of a test that passed</system-err>", "test_l3": "<skipped/>"})
    held = report(tmp_path / "held.xml", {"test_o1": "", "test_l1": "<failure>on both</failure>", "test_l2": "", "test_l3": "<skipped/>"})
    o1 = "tests.test_group::test_o1"
    assert fell[0] == {o1: "failed", "tests.test_group::test_l1": "failed", "tests.test_group::test_l2": "passed", "tests.test_group::test_l3": "skipped"}
    differ, said = compared(fell, held) if side == "on the laptop" else compared(held, fell)
    assert differ == {o1: ("failed", "passed") if side == "on the laptop" else ("passed", "failed")}
    assert said == f"{o1}, {side}: failure after 1.5 s:\n{reason[1:]}\nits standard error:\n{err[1:]}\n"


@pytest.mark.image_lane
def test_tc25_groups_o_and_l_give_the_same_results_inside_the_container_as_on_a_laptop(tmp_path: Path) -> None:
    il.lane()
    on_laptop = outcomes(tmp_path, "tests.contract.local_server:loader", s.REPO)
    in_container = outcomes(tmp_path, "container_loader:loader", s.HERE)
    laptop, container = on_laptop[0], in_container[0]
    assert laptop, "the laptop's run reported no test"
    assert sorted(container) == sorted(laptop), "the same tests ran"
    differ, said = compared(on_laptop, in_container)
    assert differ == {}, f"inside the container these differ from the laptop's (laptop, container): {differ}\n{said}"
    assert any(k.split("::")[-1].lower().startswith(("test_ot", "test_o")) or "group_o" in k for k in laptop), "group O ran"
    assert any("group_l" in k for k in laptop), "group L ran"
