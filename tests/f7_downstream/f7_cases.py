"""The cases F7's tests ask about: one small machine and one question each.

Together they give every headline, every line that poisson-graph 0.1.0 can produce, and every
refusal that the local `git` and a file can produce. Each case is
built inside the test that uses it, under the test's own temporary folder.

A case is built with the lab's own writers (`write_registration`, `write_runs`), as
`poisson mcp install` and the sandbox's maker build theirs, so nothing here imports
`poisson_labs` when it is imported.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import f7_support as s
from f7_world import (
    NOW,
    World,
    at,
    bare,
    checkout,
    commit_all,
    git,
    lines,
    today,
    today_world,
    wide,
    wide_world,
    write,
)


@dataclass
class Case:
    world: World
    question: Any
    setup_changed: bool = False
    now: datetime = NOW
    project: Path | None = None
    others: dict[str, Path] = field(default_factory=dict)

    def ask(self) -> Any:
        return s.ask(self.world, self.question, now=self.now, project=self.project)


# --- building blocks --------------------------------------------------------------------------------


def registered(root: Path, **declaration: Any) -> tuple[World, dict[str, Path]]:
    """The wide system with every declared repo on the machine and registered, and the setup
    file accepted."""
    world, others = wide_world(root, **declaration)
    s.register(world, here="helpdesk", repos=others)
    return world, others


def usual_runs(world: World, *, core_changed_at: datetime | None = None) -> None:
    """65 made-up runs: 30 of `refund_request` call the billing tool, 30 of `order_lookup` call
    the orders tool, and 5 of `small_talk` call the agent's own tool."""
    s.write_runs(
        world,
        s.run_facts("refund_request", 30, ["quote_refund"])
        + s.run_facts("order_lookup", 30, ["get_order"])
        + s.run_facts("small_talk", 5, ["faq_lookup"]),
        core_changed_at=core_changed_at,
    )


def branch_with_edit(folder: Path, name: str, path: str, text: str = "edited\n") -> None:
    """A branch that commits one edit. The checkout is left on `main`, clean."""
    git(folder, "checkout", "-q", "-b", name)
    write(folder / path, text)
    commit_all(folder, "an edit")
    git(folder, "checkout", "-q", "main")


def record_default_branch(folder: Path) -> None:
    """Make the clone record `main` as its remote's default branch, with nothing fetched."""
    head = git(folder, "rev-parse", "main").strip()
    git(folder, "update-ref", "refs/remotes/origin/main", head)
    git(folder, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")


def stand_in_git(root: Path, monkeypatch: Any, *, version: str | None = None, fail: str | None = None) -> None:
    """Put a `git` first on PATH that passes everything to the real one, except that it says
    another version, or gives no answer to one subcommand. This is how a git older than this
    machine's, and a git that fails, are put in front of DWN1."""
    real = shutil.which("git")
    assert real is not None
    folder = root / "stand-in-bin"
    folder.mkdir(exist_ok=True)
    body = ["#!/bin/sh"]
    if version is not None:
        body.append(f'for a in "$@"; do if [ "$a" = version ]; then echo "git version {version}"; exit 0; fi; done')
    if fail is not None:
        body.append(f'for a in "$@"; do if [ "$a" = {fail} ]; then exit 2; fi; done')
    body.append(f'exec "{real}" "$@"')
    script = folder / "git"
    script.write_text("\n".join(body) + "\n", encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")


def sealed(document: dict[str, Any]) -> str:
    """A run layer's text with its id written in by DWN1's public rule: the first 16
    hexadecimal characters of the SHA-256 of the text with the id left empty."""
    import hashlib

    blank = json.dumps({**document, "id": ""}, ensure_ascii=True)
    mark = '"id": "'
    start = blank.index(mark) + len(mark)
    return blank[:start] + hashlib.sha256(blank.encode("utf-8")).hexdigest()[:16] + blank[start:]


def layer_document(**changes: Any) -> dict[str, Any]:
    document = {
        "schema": "poisson.run_layer/1",
        "id": "",
        "system": "helpdesk",
        "environment": "local",
        "observes": ["tool"],
        "core_changed_at": None,
        "runs": [
            {"scenario": "refund_request", "at": "2026-11-21T08:00:00Z", "tools": ["quote_refund"], "count": 30}
        ],
    }
    document.update(changes)
    return document


def plant_runs_file(world: World, text: str) -> None:
    """A file of recorded runs written by another hand, in the folder as DWN1's writer leaves it."""
    write(world.runs_folder / ".gitignore", "*\n")
    write(world.runs_file, text)


# --- the answers ------------------------------------------------------------------------------------


def node_no_runs(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.node("billing"), others=others)


def node_by_alias_core(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.node("gpt-4.1-mini"), others=others)


def node_not_on_map(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.node("billng"), others=others)


def node_no_path(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.node("island"), others=others)


def node_pending_only(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.node("authlib"), others=others)


def node_dead_end(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.node("feeder"), others=others)


def node_a_tool_reaches_no_other_part(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.node("quote_refund"), others=others)


def node_with_a_change_kind(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.node("billing", "config"), others=others)


def node_three_kinds_reached(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.node("ledger"), others=others)


def node_not_accepted(root: Path) -> Case:
    world, others = wide_world(root)
    return Case(world, s.node("billing"), others=others)


def node_setup_changed(root: Path) -> Case:
    world, others = registered(root)
    world.setup.write_text(world.setup.read_text(encoding="utf-8") + "# a later edit\n", encoding="utf-8")
    return Case(world, s.node("billing"), setup_changed=True, others=others)


def node_no_depends_tables(root: Path) -> Case:
    world = World(root)
    world.make_home(bare())
    s.register(world, here="helpdesk")
    return Case(world, s.node("helpdesk"))


def runs_reached_not_seen_too_few(root: Path) -> Case:
    world, others = registered(root)
    usual_runs(world)
    return Case(world, s.node("billing"), others=others)


def runs_not_observed(root: Path) -> Case:
    world, others = registered(root)
    usual_runs(world)
    return Case(world, s.node("tone-prompt"), others=others)


def runs_dead_end(root: Path) -> Case:
    world, others = registered(root)
    usual_runs(world)
    return Case(world, s.node("ledger"), others=others)


def runs_core_with_counts(root: Path) -> Case:
    world, others = registered(root)
    usual_runs(world)
    return Case(world, s.node("helpdesk"), others=others)


def runs_unmatched_path(root: Path) -> Case:
    world, others = registered(root)
    usual_runs(world)
    return Case(world, s.files(("platform", "docs/notes.md")), others=others)


def runs_undeclared_tool_and_a_time_in_the_file(root: Path) -> Case:
    world, others = registered(root)
    s.write_runs(
        world,
        s.run_facts("refund_request", 30, ["ghost_tool"]) + s.run_facts("order_lookup", 30, ["post_entry"]),
        core_changed_at=at(-5),
    )
    return Case(world, s.node("billing"), others=others)


def runs_stale_after_an_uncommitted_core_edit(root: Path) -> Case:
    world, others = registered(root)
    usual_runs(world)
    write(world.home / "agent" / "tools.py", lines(13, "tool"))
    return Case(world, s.node("billing"), others=others)


def runs_file_with_no_run(root: Path) -> Case:
    world, others = registered(root)
    s.write_runs(world, [])
    return Case(world, s.node("billing"), others=others)


def files_one_relative_core(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.files("agent/tools.py"), others=others)


def files_two_one_with_no_path(root: Path) -> Case:
    world, others = registered(root)
    return Case(
        world,
        s.files(str(others["billing-service"] / "app" / "core.py"), ("island-service", "app/main.py")),
        others=others,
    )


def files_one_unplaced(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.files(str(root / "elsewhere" / "notes.txt")), others=others)


def files_three_unplaced(root: Path) -> Case:
    world, others = registered(root)
    outside = root / "elsewhere"
    return Case(world, s.files(str(outside / "a.py"), str(outside / "b.py"), str(outside / "c.py")), others=others)


def files_one_unplaced_one_placed(root: Path) -> Case:
    world, others = registered(root)
    return Case(
        world,
        s.files(str(root / "elsewhere" / "a.py"), str(others["billing-service"] / "app" / "routes.py")),
        others=others,
    )


def files_unmatched_in_a_described_repo(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.files(("platform", "docs/notes.md")), others=others)


def files_in_a_repo_not_described(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.files(("nowhere", "src/a.py"), ("nowhere", "src/b.py")), others=others)


def files_not_described_and_a_part_with_no_path(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.files(("nowhere", "src/a.py"), ("island-service", "app/main.py")), others=others)


def files_not_described_and_a_connected_part(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.files(("nowhere", "src/a.py"), ("billing-service", "app/core.py")), others=others)


def files_a_name_that_is_not_ascii(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.files(("platform", "docs/caf\u00e9 notes.md")), others=others)


def files_the_setup_file_itself(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.files("poisson.toml"), others=others)


def files_todays_form_agents_own_code(root: Path) -> Case:
    world, others = today_world(root)
    s.register(world, here="helpdesk", repos=others)
    return Case(world, s.files("agent/tools.py"), others=others)


def tree_nothing_changed(root: Path) -> Case:
    world, others = registered(root)
    return Case(world, s.working_tree(), others=others)


def tree_nothing_changed_repos_not_known(root: Path) -> Case:
    world, others = wide_world(root)
    s.register(world, here="helpdesk", repos={"billing-service": others["billing-service"]})
    return Case(world, s.working_tree(), others=others)


def tree_one_repo_not_known(root: Path) -> Case:
    world, others = wide_world(root)
    s.register(world, here="helpdesk", repos={k: v for k, v in others.items() if k != "authlib"})
    write(others["orders-service"] / "app" / "core.py", "edited\n")
    return Case(world, s.working_tree(), others=others)


def tree_an_edit_in_a_service(root: Path) -> Case:
    world, others = registered(root)
    write(others["billing-service"] / "app" / "core.py", "edited\n")
    return Case(world, s.working_tree(), others=others)


def tree_since_a_commit(root: Path) -> Case:
    world, others = wide_world(root)
    first = git(world.home, "rev-parse", "HEAD").strip()
    write(world.home / "agent" / "tools.py", lines(14, "tool"))
    commit_all(world.home, "a second commit")
    s.register(world, here="helpdesk", repos=others)
    return Case(world, s.working_tree(since=first), others=others)


def tree_a_repo_inside_a_larger_repository(root: Path) -> Case:
    world, others = wide_world(root)
    mono = checkout(world.folder("mono"), {"island-service/app/main.py": lines(3), "README.md": "made up\n"})
    held = {k: v for k, v in others.items() if k != "island-service"}
    held["island-service"] = mono / "island-service"
    s.register(world, here="helpdesk", repos=held)
    return Case(world, s.working_tree(), others=held)


def tree_an_untracked_file_in_the_agents_repo(root: Path) -> Case:
    world, others = registered(root)
    write(world.home / ".mcp.json", "{}\n")
    return Case(world, s.working_tree(), others=others)


def pull_request_in_a_service(root: Path) -> Case:
    world, others = registered(root)
    branch_with_edit(others["billing-service"], "feature", "app/core.py")
    return Case(world, s.pull_request(repo="billing-service", base="main", head="feature"), others=others)


def pull_request_default_base(root: Path) -> Case:
    world, others = registered(root)
    record_default_branch(others["billing-service"])
    branch_with_edit(others["billing-service"], "feature", "app/core.py")
    return Case(world, s.pull_request(repo="billing-service", head="feature"), others=others)


def pull_request_changes_the_declaration(root: Path) -> Case:
    world, others = registered(root)
    branch_with_edit(
        world.home,
        "feature",
        "poisson.toml",
        wide().replace('tools = ["quote_refund"]', 'tools = ["quote_refund", "void_invoice"]'),
    )
    return Case(world, s.pull_request(base="main", head="feature"), others=others)


def pull_request_no_file(root: Path) -> Case:
    world, others = registered(root)
    git(others["billing-service"], "branch", "feature")
    return Case(world, s.pull_request(repo="billing-service", base="main", head="feature"), others=others)


ANSWERS: dict[str, Callable[[Path], Case]] = {
    one.__name__: one
    for one in (
        node_no_runs,
        node_by_alias_core,
        node_not_on_map,
        node_no_path,
        node_pending_only,
        node_dead_end,
        node_a_tool_reaches_no_other_part,
        node_with_a_change_kind,
        node_three_kinds_reached,
        node_not_accepted,
        node_setup_changed,
        node_no_depends_tables,
        runs_reached_not_seen_too_few,
        runs_not_observed,
        runs_dead_end,
        runs_core_with_counts,
        runs_unmatched_path,
        runs_undeclared_tool_and_a_time_in_the_file,
        runs_stale_after_an_uncommitted_core_edit,
        runs_file_with_no_run,
        files_one_relative_core,
        files_two_one_with_no_path,
        files_one_unplaced,
        files_three_unplaced,
        files_one_unplaced_one_placed,
        files_unmatched_in_a_described_repo,
        files_in_a_repo_not_described,
        files_not_described_and_a_part_with_no_path,
        files_not_described_and_a_connected_part,
        files_a_name_that_is_not_ascii,
        files_the_setup_file_itself,
        files_todays_form_agents_own_code,
        tree_nothing_changed,
        tree_nothing_changed_repos_not_known,
        tree_one_repo_not_known,
        tree_an_edit_in_a_service,
        tree_since_a_commit,
        tree_a_repo_inside_a_larger_repository,
        tree_an_untracked_file_in_the_agents_repo,
        pull_request_in_a_service,
        pull_request_default_base,
        pull_request_changes_the_declaration,
        pull_request_no_file,
    )
}

#: The headline each case must give, by its row. Read by F7.28, which also works each out.
HEADLINE_ROW = {
    "node_no_runs": "H5",
    "node_by_alias_core": "H5",
    "node_not_on_map": "H3",
    "node_no_path": "H6",
    "node_pending_only": "H6",
    "node_dead_end": "H5",
    "node_a_tool_reaches_no_other_part": "H5",
    "node_with_a_change_kind": "H5",
    "node_three_kinds_reached": "H5",
    "node_not_accepted": "H5",
    "node_setup_changed": "H5",
    "node_no_depends_tables": "H5",
    "runs_reached_not_seen_too_few": "H5",
    "runs_not_observed": "H5",
    "runs_dead_end": "H5",
    "runs_core_with_counts": "H5",
    "runs_unmatched_path": "H5",
    "runs_undeclared_tool_and_a_time_in_the_file": "H5",
    "runs_stale_after_an_uncommitted_core_edit": "H5",
    "runs_file_with_no_run": "H5",
    "files_one_relative_core": "H5",
    "files_two_one_with_no_path": "H5",
    "files_one_unplaced": "H1",
    "files_three_unplaced": "H1",
    "files_one_unplaced_one_placed": "H5",
    "files_unmatched_in_a_described_repo": "H5",
    "files_in_a_repo_not_described": "H2",
    "files_not_described_and_a_part_with_no_path": "H2",
    "files_not_described_and_a_connected_part": "H5",
    "files_a_name_that_is_not_ascii": "H5",
    "files_the_setup_file_itself": "H5",
    "files_todays_form_agents_own_code": "H2",
    "tree_nothing_changed": "H4",
    "tree_nothing_changed_repos_not_known": "H4",
    "tree_one_repo_not_known": "H5",
    "tree_an_edit_in_a_service": "H5",
    "tree_since_a_commit": "H5",
    "tree_a_repo_inside_a_larger_repository": "H4",
    "tree_an_untracked_file_in_the_agents_repo": "H5",
    "pull_request_in_a_service": "H5",
    "pull_request_default_base": "H5",
    "pull_request_changes_the_declaration": "H5",
    "pull_request_no_file": "H4",
}


# --- the refusals DWN1 itself makes -----------------------------------------------------------------
# Each gives (case, whose error, reason word, the exit code of DWN1's command).


def refused_repo_unknown(root: Path, monkeypatch: Any) -> Case:
    world, others = today_world(root)
    return Case(world, s.working_tree(), others=others)


def refused_repo_unknown_pull_request(root: Path, monkeypatch: Any) -> Case:
    world, others = today_world(root)
    return Case(world, s.pull_request(base="main"), others=others)


def refused_not_a_checkout(root: Path, monkeypatch: Any) -> Case:
    world = World(root)
    write(world.setup, wide())
    s.register(world, here="helpdesk")
    return Case(world, s.working_tree())


def refused_rev_unknown(root: Path, monkeypatch: Any) -> Case:
    world, others = registered(root)
    return Case(world, s.working_tree(since="no-such-commit"), others=others)


def refused_base_unknown(root: Path, monkeypatch: Any) -> Case:
    world, others = registered(root)
    branch_with_edit(others["billing-service"], "feature", "app/core.py")
    return Case(world, s.pull_request(repo="billing-service", head="feature"), others=others)


def refused_no_merge_base(root: Path, monkeypatch: Any) -> Case:
    world, others = registered(root)
    folder = others["billing-service"]
    git(folder, "checkout", "-q", "--orphan", "apart")
    commit_all(folder, "no shared history")
    git(folder, "checkout", "-q", "main")
    return Case(world, s.pull_request(repo="billing-service", base="main", head="apart"), others=others)


def refused_partial_clone(root: Path, monkeypatch: Any) -> Case:
    world, others = registered(root)
    git(others["billing-service"], "config", "extensions.partialclone", "origin")
    stand_in_git(root, monkeypatch, version="2.43.0")
    return Case(world, s.working_tree(), others=others)


def refused_no_git_too_old(root: Path, monkeypatch: Any) -> Case:
    world, others = registered(root)
    stand_in_git(root, monkeypatch, version="2.23.9")
    return Case(world, s.working_tree(), others=others)


def refused_no_git_at_all(root: Path, monkeypatch: Any) -> Case:
    world, others = registered(root)
    empty = root / "no-programs"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    return Case(world, s.working_tree(), others=others)


def refused_git_failed(root: Path, monkeypatch: Any) -> Case:
    world, others = registered(root)
    stand_in_git(root, monkeypatch, fail="config")
    return Case(world, s.working_tree(), others=others)


def refused_not_toml(root: Path, monkeypatch: Any) -> Case:
    world = World(root)
    world.make_home("this is [not toml\n")
    return Case(world, s.node("billing"))


def refused_no_system_name(root: Path, monkeypatch: Any) -> Case:
    world = World(root)
    world.make_home('[system]\nid = "helpdesk"\n')
    return Case(world, s.node("billing"))


def refused_invalid_map(root: Path, monkeypatch: Any) -> Case:
    world = World(root)
    world.make_home(today().replace('kind = "service"', 'kind = "gadget"'))
    return Case(world, s.node("billing"))


def refused_not_at_head(root: Path, monkeypatch: Any) -> Case:
    world, others = registered(root)
    git(world.home, "checkout", "-q", "-b", "feature")
    git(world.home, "rm", "-q", "poisson.toml")
    commit_all(world.home, "the setup file is gone at head")
    git(world.home, "checkout", "-q", "main")
    return Case(world, s.pull_request(base="main", head="feature"), others=others)


def refused_runs_damaged(root: Path, monkeypatch: Any) -> Case:
    world, others = registered(root)
    plant_runs_file(world, sealed(layer_document())[:-20])
    return Case(world, s.node("billing"), others=others)


def refused_runs_hand_edited(root: Path, monkeypatch: Any) -> Case:
    world, others = registered(root)
    plant_runs_file(world, sealed(layer_document()).replace('"count": 30', '"count": 31'))
    return Case(world, s.node("billing"), others=others)


def refused_runs_other_system(root: Path, monkeypatch: Any) -> Case:
    world, others = registered(root)
    plant_runs_file(world, sealed(layer_document(system="another-system")))
    return Case(world, s.node("billing"), others=others)


def refused_runs_other_environment(root: Path, monkeypatch: Any) -> Case:
    world, others = registered(root)
    plant_runs_file(world, sealed(layer_document(environment="production")))
    return Case(world, s.node("billing"), others=others)


def refused_runs_too_many(root: Path, monkeypatch: Any) -> Case:
    world, others = registered(root)
    runs = [{"scenario": "refund_request", "at": "2026-11-21T08:00:00Z", "tools": [], "count": 1_000_001}]
    plant_runs_file(world, sealed(layer_document(runs=runs)))
    return Case(world, s.node("billing"), others=others)


def refused_runs_newer_format(root: Path, monkeypatch: Any) -> Case:
    world, others = registered(root)
    plant_runs_file(world, sealed(layer_document(schema="poisson.run_layer/2")))
    return Case(world, s.node("billing"), others=others)


def refused_setup_given_and_missing(root: Path, monkeypatch: Any) -> Case:
    world, others = registered(root)
    return Case(world, s.node("billing"), others=others)


# The codes written here are the command's below poisson-graph 0.2.0; `ran_code` gives the installed one's.
REFUSALS: dict[str, tuple[Callable[[Path, Any], Case], str, str, int]] = {
    one.__name__: (one, who, why, s.ran_code(code))
    for one, who, why, code in (
        (refused_repo_unknown, "RepoError", "repo_unknown", 4),
        (refused_repo_unknown_pull_request, "RepoError", "repo_unknown", 4),
        (refused_not_a_checkout, "RepoError", "not_a_checkout", 4),
        (refused_rev_unknown, "RepoError", "rev_unknown", 4),
        (refused_base_unknown, "RepoError", "base_unknown", 4),
        (refused_no_merge_base, "RepoError", "no_merge_base", 4),
        (refused_partial_clone, "RepoError", "partial_clone", 4),
        (refused_no_git_too_old, "RepoError", "no_git", 4),
        (refused_no_git_at_all, "RepoError", "no_git", 4),
        (refused_git_failed, "RepoError", "git_failed", 4),
        (refused_not_toml, "SetupError", "not_toml", 3),
        (refused_no_system_name, "SetupError", "no_system_name", 3),
        (refused_invalid_map, "lab", "invalid_map", 3),
        (refused_not_at_head, "SetupError", "not_at_head", 3),
        (refused_runs_damaged, "LayerError", "damaged", 5),
        (refused_runs_hand_edited, "LayerError", "damaged", 5),
        (refused_runs_other_system, "LayerError", "other_system", 5),
        (refused_runs_other_environment, "LayerError", "other_environment", 5),
        (refused_runs_too_many, "LayerError", "too_many_runs", 5),
        (refused_runs_newer_format, "lab", "newer_format", 5),
    )
}
