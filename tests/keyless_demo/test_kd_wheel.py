"""The wheel (KD.1 to KD.9). Lane U.

Each invariant about the wheel's contents is held twice: on this folder's fixture wheel, which
shows the check itself bites, and on the real wheel once one is installed. The real wheel waits
on the recorded demo run, the airline repo made public and `poisson-labs-demo` on PyPI, and each
of those tests says which.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path
from typing import Any

import pytest

import kd_support as s
import kd_wheel as w

pytestmark = pytest.mark.unit

REAL = "the recorded demo run built into the wheel poisson-labs-demo, and that wheel installed"


def real_wheel() -> w.Built:
    found = w.installed_real()
    assert found is not None, "the real demo wheel, poisson-labs-demo, is not installed: it waits on " + REAL
    return found


# ---------------------------------------------------------------- KD.1

def test_kd_1_the_lab_requires_the_demo_wheel_at_one_exact_version() -> None:
    """KD.1: `poisson-labs` requires the demo wheel once, pinned with `==` to one version, with
    no extra, no marker and no range."""
    s.lab(s.DEMO)
    version = w.required_version(w.lab_root())
    assert version and version[0].isdigit()


def test_kd_1_a_fresh_install_from_a_local_index_has_the_demos_folder(tmp_path: Path, fixture_demo: Any, lab_wheel: Any) -> None:
    """KD.1: the lab's own wheel, built from this tree, and the demo wheel at the version it
    requires, put in a local index beside the lab's other requirements; a fresh environment that
    installs `poisson-labs` from that index and from nowhere else has the demo's folder."""
    s.lab(s.DEMO)
    local = tmp_path / "local-index"
    local.mkdir()
    for wheel in (lab_wheel(), fixture_demo.wheel):
        shutil.copy2(wheel, local / wheel.name)
    venv.EnvBuilder(with_pip=True, clear=True).create(tmp_path / "fresh")
    python = tmp_path / "fresh" / "bin" / "python"
    env = w.pip_env(tmp_path / "home")
    done = subprocess.run([str(python), "-m", "pip", "install", *w.offline(w.index(), local), "poisson-labs"], capture_output=True, text=True,
                          env=env, cwd=str(tmp_path))
    assert done.returncode == 0, done.stderr[-2000:]
    look = ("import importlib.resources as r, importlib.metadata as m, json\n"
            "root = r.files('poisson_labs_demo')\n"
            "print(json.dumps({'version': m.version('poisson-labs-demo'), 'lab': m.version('poisson-labs'),\n"
            "  'repo': (root / 'repo').is_dir(), 'manifest': (root / 'demo.json').is_file(),\n"
            "  'tapes': sorted(p.name for p in (root / 'tapes').iterdir()),\n"
            "  'requires': [x for x in m.requires('poisson-labs') if x.lower().replace('_', '-').startswith('poisson-labs-demo')]}))\n")
    said = subprocess.run([str(python), "-c", look], capture_output=True, text=True, env=env, cwd=str(tmp_path))
    assert said.returncode == 0, said.stderr[-2000:]
    found = __import__("json").loads(said.stdout)
    assert found["repo"] and found["manifest"] and set(found["tapes"]) >= {"base", "change"}, found
    assert found["version"] == fixture_demo.version == w.required_version(w.lab_root())
    assert found["requires"] == [f"poisson-labs-demo=={found['version']}"], found["requires"]


@pytest.mark.waits(REAL)
def test_kd_1_the_real_demo_wheel_is_the_version_the_lab_requires() -> None:
    """KD.1, on the real wheel: the installed `poisson-labs-demo` is the one version the lab's
    own project file requires."""
    s.lab(s.DEMO)
    assert real_wheel().version == w.required_version()


# ---------------------------------------------------------------- KD.2 to KD.9, on the fixture wheel

def test_kd_2_the_wheel_runs_no_code_at_import(fixture_demo: Any) -> None:
    """KD.2: the wheel's one module reads a path and a JSON file, nothing in the wheel is
    executable, and importing it starts nothing, opens no connection and writes no file."""
    s.lab(s.DEMO)
    w.check_kd_2(fixture_demo.root)
    _import_is_quiet(fixture_demo)


def _import_is_quiet(demo: w.Built) -> None:
    code = ("import sys, json\nseen = []\n"
            "def hook(event, args):\n"
            "    if event in ('subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn', 'socket.connect', 'socket.getaddrinfo', 'socket.bind'):\n"
            "        seen.append(event)\n"
            "    if event == 'open' and len(args) > 1 and isinstance(args[1], str) and any(c in args[1] for c in 'wax+'):\n"
            "        seen.append('write ' + str(args[0]))\n"
            "sys.addaudithook(hook)\nimport poisson_labs_demo\nprint(json.dumps(seen))\n")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=s.clean_env(PYTHONPATH=str(demo.site)))
    assert out.returncode == 0, out.stderr[-1500:]
    assert __import__("json").loads(out.stdout) == [], f"importing the wheel's module did: {out.stdout}"


def test_kd_3_the_manifest_is_poisson_demo_1_and_holds_no_result(fixture_demo: Any) -> None:
    """KD.3: `demo.json` is `poisson.demo/1` with the manifest's keys and no verdict word, no count
    of outcomes, no rate and no limit."""
    s.lab(s.DEMO)
    w.check_kd_3(fixture_demo.root)


def test_kd_4_every_tape_named_exists_and_matches_and_none_is_unnamed(fixture_demo: Any) -> None:
    """KD.4."""
    s.lab(s.DEMO)
    w.check_kd_4(fixture_demo.root)


def test_kd_5_both_sides_hold_every_scenario_and_replicate(fixture_demo: Any) -> None:
    """KD.5: a tape for every scenario and replicate on both sides, the change's side on the
    baseline's seeds, and the smoke conversation's tape among `base`'s."""
    s.lab(s.DEMO)
    w.check_kd_5(fixture_demo.root)


def test_kd_6_no_header_credential_key_or_machine_path_is_in_the_wheel(fixture_demo: Any) -> None:
    """KD.6."""
    s.lab(s.DEMO)
    w.check_kd_6(fixture_demo.root)


def test_kd_7_no_judge_exchange_and_the_customer_on_every_tape(fixture_demo: Any) -> None:
    """KD.7."""
    s.lab(s.DEMO)
    w.check_kd_7(fixture_demo.root)


def _copy_with_one_tape_cut(fixture_demo: Any, tmp_path: Path, keep: Any) -> Path:
    """A copy of the fixture's package with the first of `base`'s tapes rewritten to hold only
    the exchanges `keep` takes."""
    import f11_format as fmt

    root = tmp_path / "cut" / w.PACKAGE
    shutil.copytree(fixture_demo.root, root)
    tape = w.tapes(root, "base")[0]
    header, exchanges = fmt.read_tape(tape)
    fmt.write_tape(tape, header, [e for e in exchanges if keep(e)])
    return root


def test_kd_7_a_tape_that_ended_inside_the_agents_first_turn_may_hold_no_customer(fixture_demo: Any, tmp_path: Path) -> None:
    """A tape with the agents' exchanges alone, every answer of theirs asking for a tool, is
    of a conversation that ended inside the agents' first turn, and is kept as recorded."""
    s.lab(s.DEMO)
    root = _copy_with_one_tape_cut(fixture_demo, tmp_path, lambda e: e["namespace"] == "agent" and w._asks_for_a_tool(e))
    w.check_kd_7(root)


def test_kd_7_a_tape_that_lost_its_customer_later_is_refused(fixture_demo: Any, tmp_path: Path) -> None:
    """A tape with no exchange of the simulated customer whose agents did finish a turn
    (one answer asks for no tool) lost its customer, and is refused; so is a tape with no
    exchange at all."""
    s.lab(s.DEMO)
    for at, keep in enumerate((lambda e: e["namespace"] != "user", lambda e: False)):
        root = _copy_with_one_tape_cut(fixture_demo, tmp_path / str(at), keep)
        with pytest.raises(AssertionError, match="no exchange of the simulated customer"):
            w.check_kd_7(root)


def test_kd_8_the_patch_applies_and_changes_exactly_the_one_file(fixture_demo: Any, tmp_path: Path) -> None:
    """KD.8, the half every wheel can show: `change/`'s patch applies to `repo/` and changes
    exactly `change.file`; the repo carries its setup file with a cap, and the wheel its
    licence and notice."""
    s.lab(s.DEMO)
    w.check_kd_8_patch(fixture_demo.root, tmp_path)


def test_kd_9_the_wheel_is_under_pypis_size_and_the_size_is_filed(fixture_demo: Any, record_property: Any) -> None:
    """Within the wheel's budget of 12,000,000 bytes, which is under the size PyPI accepts
    without a raised limit; the size is filed with the run's results (`demo_wheel_bytes`)."""
    s.lab(s.DEMO)
    record_property("demo_wheel_bytes", w.check_kd_9(fixture_demo.wheel))


def test_kd_9_a_wheel_over_its_budget_is_refused(tmp_path: Path) -> None:
    """A file one byte over the budget is refused, though PyPI would take it."""
    s.lab(s.DEMO)
    assert w.WHEEL_BUDGET == 12_000_000 < w.PYPI_FILE_LIMIT
    big = tmp_path / "big.whl"
    with open(big, "wb") as file:
        file.truncate(w.WHEEL_BUDGET + 1)
    with pytest.raises(AssertionError, match="budget"):
        w.check_kd_9(big)
    with open(big, "wb") as file:
        file.truncate(w.WHEEL_BUDGET)
    assert w.check_kd_9(big) == w.WHEEL_BUDGET


# ---------------------------------------------------------------- the same, on the real wheel: each waits

@pytest.mark.waits(REAL)
@pytest.mark.parametrize("check", ["kd_2", "kd_3", "kd_4", "kd_5", "kd_6", "kd_7"])
def test_the_real_demo_wheel_holds(check: str) -> None:
    """KD.2 to KD.7 on the wheel the recorded demo run is built into: red until it is
    installed, and then held by the same checks the fixture wheel is."""
    s.lab(s.DEMO)
    getattr(w, f"check_{check}")(real_wheel().root)
    if check == "kd_2":
        _import_is_quiet(real_wheel())


@pytest.mark.waits(REAL)
def test_kd_8_the_real_wheels_patch_applies_and_changes_exactly_the_one_file(tmp_path: Path) -> None:
    s.lab(s.DEMO)
    w.check_kd_8_patch(real_wheel().root, tmp_path)


@pytest.mark.waits("the airline repo made public, with one commit named as the demo's source, and a checkout of it on this machine "
                   "named by KD_DEMO_SOURCE; and " + REAL)
def test_kd_8_the_real_wheels_repo_is_the_public_repo_at_its_source_commit(tmp_path: Path) -> None:
    """KD.8: `repo/` is byte for byte the public repo's tree at `source.commit`. The public repo
    is read from a checkout on this machine (`KD_DEMO_SOURCE`); the test fetches nothing."""
    s.lab(s.DEMO)
    demo = real_wheel()
    checkout = os.environ.get("KD_DEMO_SOURCE", "").strip()
    assert checkout and Path(checkout).is_dir(), "KD_DEMO_SOURCE names no checkout of the public airline repo"
    commit = demo.manifest["source"]["commit"]
    out = tmp_path / "at-commit"
    out.mkdir()
    archive = subprocess.run(["git", "-C", checkout, "archive", "--format=tar", commit], capture_output=True, env={**os.environ, **s.GIT_ENV})
    assert archive.returncode == 0, archive.stderr.decode()[-800:]
    subprocess.run(["tar", "-x", "-C", str(out)], input=archive.stdout, check=True)
    assert s.tree(demo.root / "repo") == s.tree(out), s.moved(s.tree(demo.root / "repo"), s.tree(out))[:20]


@pytest.mark.waits("the wheel poisson-labs-demo as built for PyPI, named by KD_DEMO_WHEEL")
def test_kd_9_the_real_wheel_is_under_pypis_size_and_the_size_is_filed(record_property: Any) -> None:
    s.lab(s.DEMO)
    wheel = os.environ.get("KD_DEMO_WHEEL", "").strip()
    assert wheel and Path(wheel).is_file(), "KD_DEMO_WHEEL names no built wheel of poisson-labs-demo"
    record_property("demo_wheel_bytes", w.check_kd_9(Path(wheel)))
