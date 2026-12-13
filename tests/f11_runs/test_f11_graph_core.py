"""The runs file's core files are the ones Graph names.

The lab reads core through Graph's own `poisson_graph.map.core_paths(setup_text, repo=…)`, not
through a stand-in reading of its own (`core_paths(doc)`: the agent's `paths` and every table with
`core = true`, relative to the registered folder). Graph's paths are relative to the checkout's top,
so the lab lists the core files from the top. Only that list comes from Graph: the digest,
`core_sha256` and the block walk stay the lab's own.

Lanes: **unit** (in process) and **git** (real git in a temporary checkout). Graph is the real
poisson-graph 0.1.0; nothing here is stood in.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

import f11_support as s

#: A setup file Graph's reader takes, with every kind of core part Graph names and one part
#: that is not core: the agent's own paths; a service marked `core`; a harness, core by its role;
#: a prompt the agent reads, core by default, by its declared file; a service the agent only
#: calls, which is not core.
SETUP = '''schema = "poisson.setup/2"

[system]
id = "shop"
name = "shop"

[depends.shop]
kind = "agent"
repo = "shop"
paths = ["{agent}"]
version_from = "git"
deploys = "branch"
calls = ["orders-api", "policy-store", "grader"]
reads = ["system-prompt"]
cited = ["shop:agent/app.py:1"]

[depends.orders-api]
kind = "service"
repo = "shop"
paths = ["{orders}"]
tools = ["lookup_order"]
version_from = "git"
deploys = "branch"
cited = ["shop:services/orders/api.py:1"]

[depends.policy-store]
kind = "service"
repo = "shop"
paths = ["{policy}"]
tools = ["check_policy"]
version_from = "git"
deploys = "branch"
core = true
cited = ["shop:services/policy/store.py:1"]

[depends.grader]
kind = "service"
repo = "shop"
paths = ["{harness}"]
role = "harness"
tools = ["grade"]
version_from = "git"
deploys = "branch"
cited = ["shop:harness/grade.py:1"]

[depends.system-prompt]
kind = "prompt"
repo = "shop"
version_from = "setup"
read = "hash"
files = ["{prompt}"]
cited = ["shop:prompts/system.md:1"]

[[scenarios]]
id = "refund"
'''
TOP = {"agent": "agent", "orders": "services/orders", "policy": "services/policy", "harness": "harness",
       "prompt": "prompts/system.md"}  # fmt: skip
FILES = ("agent/app.py", "services/orders/api.py", "services/policy/store.py", "harness/grade.py", "prompts/system.md",
         "notes.md")  # fmt: skip
CORE = ["agent/app.py", "harness/grade.py", "prompts/system.md", "services/policy/store.py"]


def core() -> object:
    return s.lab("poisson_labs.runs._core")


def setup(prefix: str = "") -> str:
    return SETUP.format(**{k: prefix + v for k, v in TOP.items()})


def git(folder: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, env=env, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout


def lay(root: Path, prefix: str = "") -> None:
    for name in FILES:
        path = root / prefix / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# {name}\n", encoding="utf-8")
    (root / prefix / "poisson.toml").write_text(setup(prefix), encoding="utf-8")


# ---------------------------------------------------------------- unit: Graph names the core


@pytest.mark.unit
def test_graph_switch_the_core_paths_are_graphs() -> None:
    """The lab's core paths are exactly Graph's `core_paths` for the file: the harness and the
    prompt the agent reads are core (Graph's walk), the service the agent only
    calls is not. The stand-in read only the agent's `paths` and `core = true`."""
    import poisson_graph.map as sysmap

    text = setup()
    found = core().core_paths(text, repo=None)
    assert found == list(sysmap.core_paths(text, repo=None).paths)
    assert found == ["agent", "harness", "prompts/system.md", "services/policy"]
    assert core().core_paths(text.encode("utf-8"), repo="shop") == found


@pytest.mark.unit
def test_graph_switch_whole_repo_when_graph_says_so() -> None:
    """An agent table with no `paths`, and a file with no agent table, are the whole repo (`None`),
    as Graph's `whole` says; so is a file Graph's reader refuses, which has no core
    Graph can name: never fewer core files than Graph could need."""
    no_paths = setup().replace('paths = ["agent"]\n', "", 1)
    assert core().core_paths(no_paths, repo=None) is None
    refused = setup() + '\n[[scenarios]]\nid = "refund"\n'
    import poisson_graph.map as sysmap

    assert sysmap.check_setup(refused), "the planted file should be one Graph's reader refuses"
    assert core().core_paths(refused, repo=None) is None


@pytest.mark.unit
def test_graph_switch_the_repo_asked_about() -> None:
    """`repo` is the declared repo the checkout is: a repo no table names has no core files in
    it; a name no table could carry is asked as the agent's repo."""
    assert core().core_paths(setup(), repo="elsewhere") == []
    assert core().core_paths(setup(), repo="not a repo name") == core().core_paths(setup(), repo=None)


# ---------------------------------------------------------------- git: listed from the checkout's top


@pytest.mark.git
def test_graph_switch_core_files_at_the_top_of_a_checkout(tmp_path: Path) -> None:
    root = tmp_path / "shop"
    lay(root)
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")
    (root / ".poisson" / "upstream").mkdir(parents=True)
    (root / ".poisson" / "upstream" / "layer.json").write_text("{}", encoding="utf-8")
    assert core().core_files(root, setup()) == CORE
    first = core().digest(root, setup())
    (root / "notes.md").write_text("changed\n", encoding="utf-8")
    assert core().digest(root, setup()) == first, "a file that is not core moved the digest"
    (root / "prompts" / "system.md").write_text("a new system prompt\n", encoding="utf-8")
    assert core().digest(root, setup()) != first, "the prompt the agent reads is core"


@pytest.mark.git
def test_graph_switch_a_folder_below_the_top_lists_from_the_top(tmp_path: Path) -> None:
    """Graph's paths are relative to the checkout's top, never to the folder that holds the setup
    file: for a system registered below the top, the core files are listed from the top, and a
    file at the same path under the folder is not taken for one."""
    root = tmp_path / "mono"
    lay(root, "shop/")
    (root / "shop" / "shop" / "agent").mkdir(parents=True)
    (root / "shop" / "shop" / "agent" / "decoy.py").write_text("# decoy\n", encoding="utf-8")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")
    folder = root / "shop"
    (folder / ".poisson" / "lab").mkdir(parents=True)
    (folder / ".poisson" / "lab" / "registration.json").write_text("{}", encoding="utf-8")
    text = (folder / "poisson.toml").read_text(encoding="utf-8")
    assert core().core_files(folder, text) == [f"shop/{name}" for name in CORE]
    first = core().digest(folder, text)
    (folder / "agent" / "app.py").write_text("changed\n", encoding="utf-8")
    assert core().digest(folder, text) != first


@pytest.mark.git
def test_graph_switch_an_export_is_never_asked_of_git(tmp_path: Path) -> None:
    """An export is walked from its own top, even when it sits inside some other checkout (the
    lab's home may): git is never asked about it."""
    outer = tmp_path / "home"
    outer.mkdir()
    git(outer, "init", "-q")
    export = outer / "jobs" / "job-1" / "export"
    lay(export)
    assert core().core_files(export, setup(), export=True) == CORE
    assert core().digest(export, setup(), export=True) != core().digest(export, setup().replace('paths = ["agent"]\n', "", 1), export=True)
