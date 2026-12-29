"""F6.21 to F6.34: `poisson mcp install`.

Each test runs the command to its end in a child process whose home folder, PATH and temporary
folder are the test's own, with the downstream layer stood in. The stand-in keeps the lab's
record where the layer keeps it, in `.poisson/lab/` beside the setup file.
"""

from __future__ import annotations

import json
import os
import sysconfig
import tomllib
from pathlib import Path
from typing import Any

import pytest
from f6_support import (
    CLIENTS,
    INSTALL_LINE_2,
    INSTALL_LINE_3,
    JSON_CLIENTS,
    NODE,
    Box,
    answered,
    declaration,
    entry,
    lab_version,
)

ALL = ("claude-code", "cursor", "codex")
MARK = "mk7q-secret"


def _read(box: Box, client: str) -> dict[str, Any]:
    text = box.config(client).read_text(encoding="utf-8")
    return tomllib.loads(text) if client == "codex" else json.loads(text)


def _servers(client: str) -> str:
    return "mcp_servers" if client == "codex" else "mcpServers"


def _new_paths(box: Box, before: dict[str, Any]) -> set[str]:
    """What an install made, the lab's own record aside."""
    after = box.picture()
    changed = {path for path in after if after[path] != before.get(path)} | (set(before) - set(after))
    return {path for path in changed if "/.poisson" not in path}


def _expected_new(client: str) -> set[str]:
    file = "project/" + CLIENTS[client]["file"]
    return {file} | ({str(Path(file).parent)} if "/" in CLIENTS[client]["file"] else set())


def _json_values(text: str) -> list[Any]:
    """Every JSON object printed in a text, and every object inside one."""
    decoder = json.JSONDecoder()
    found: list[Any] = []

    def inside(value: Any) -> None:
        if isinstance(value, dict):
            found.append(value)
            for held in value.values():
                inside(held)

    at = text.find("{")
    while at != -1:
        try:
            value, end = decoder.raw_decode(text, at)
        except ValueError:
            at = text.find("{", at + 1)
            continue
        inside(value)
        at = text.find("{", end)
    return found


def _toml_table_printed(text: str) -> dict[str, Any] | None:
    """The `[mcp_servers.poisson]` table printed in a text, parsed."""
    lines = [line.strip() for line in text.splitlines()]
    if "[mcp_servers.poisson]" not in lines:
        return None
    start = lines.index("[mcp_servers.poisson]")
    table = [lines[start]]
    for line in lines[start + 1 :]:
        if "=" not in line or line.startswith("["):
            break
        table.append(line)
    return tomllib.loads("\n".join(table))["mcp_servers"]["poisson"]


# --- F6.21 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("client", ALL)
def test_f6_21_install_writes_exactly_the_clients_file_with_exactly_its_entry(box: Box, client: str) -> None:
    box.setup()
    box.client(client)
    before = box.picture()
    ran = box.install("--for", client)
    assert ran.code == 0, ran.said
    assert _new_paths(box, before) == _expected_new(client)
    assert _read(box, client) == {_servers(client): {"poisson": entry(client)}}


@pytest.mark.parametrize("client", ALL)
def test_f6_21_the_file_holds_no_path_from_this_machine_no_env_and_no_key(box: Box, client: str) -> None:
    box.setup()
    box.client(client)
    box.install("--for", client)
    text = box.config(client).read_text(encoding="utf-8")
    held = _read(box, client)[_servers(client)]["poisson"]
    assert set(held) == {"command", "args"}
    assert held["command"] == "poisson"
    assert all(not os.path.isabs(arg) for arg in held["args"])
    for word in (str(box.root), str(box.home), "env", "token", "key", "secret", "/Users", "/home"):
        assert word not in text, word


@pytest.mark.parametrize("client", JSON_CLIENTS)
def test_f6_21_a_json_file_has_two_space_indentation_and_one_final_line_break(box: Box, client: str) -> None:
    box.setup()
    box.client(client)
    box.install("--for", client)
    text = box.config(client).read_text(encoding="utf-8")
    assert text.endswith("}\n") and not text.endswith("\n\n")
    assert "\t" not in text
    lines = text.splitlines()
    assert lines[0] == "{" and lines[-1] == "}"
    assert lines[1] == '  "mcpServers": {'
    assert lines[2] == '    "poisson": {'
    assert all((len(line) - len(line.lstrip(" "))) % 2 == 0 for line in lines)


def test_f6_21_codex_is_told_the_project_must_be_trusted(box: Box) -> None:
    box.setup()
    box.client("codex")
    ran = box.install("--for", "codex")
    assert ran.code == 0
    assert "trust" in ran.out.lower()


def test_f6_21_generic_writes_no_client_file_and_prints_the_command_and_the_entry(box: Box) -> None:
    box.setup()
    before = box.picture()
    ran = box.install("--for", "generic")
    assert ran.code == 0, ran.said
    assert _new_paths(box, before) == set()
    assert f"poisson mcp --dir {box.project}" in ran.out
    # The entry is the printed command as JSON.
    assert {"command": "poisson", "args": ["mcp", "--dir", str(box.project)]} in _json_values(ran.out)


def test_f6_21_the_projects_top_is_the_nearest_folder_above_with_a_git_entry(box: Box) -> None:
    box.setup()
    box.client("claude-code")
    deep = box.project / "python-backend" / "airline"
    deep.mkdir(parents=True)
    ran = box.install("--for", "claude-code", cwd=deep)
    assert ran.code == 0, ran.said
    assert _read(box, "claude-code") == {"mcpServers": {"poisson": entry("claude-code")}}
    assert not (deep / ".mcp.json").exists()


def test_f6_21_a_git_entry_that_is_a_file_marks_the_top_too(box: Box) -> None:
    """A worktree's `.git` is a file."""
    worktree = box.outside / "worktree"
    (worktree / "src").mkdir(parents=True)
    (worktree / ".git").write_text("gitdir: /made/up\n", encoding="utf-8")
    box.setup(at=worktree)
    box.client("claude-code")
    ran = box.install("--for", "claude-code", cwd=worktree / "src")
    assert ran.code == 0, ran.said
    assert (worktree / ".mcp.json").is_file()


def test_f6_21_with_no_git_entry_above_the_folder_itself_is_the_top(box: Box) -> None:
    bare = box.outside / "bare" / "inner"
    bare.mkdir(parents=True)
    box.setup(at=bare)
    box.client("claude-code")
    ran = box.install("--for", "claude-code", cwd=bare)
    assert ran.code == 0, ran.said
    assert (bare / ".mcp.json").is_file()
    assert not (bare.parent / ".mcp.json").exists()


def test_f6_21_dir_names_the_folder_install_works_from(box: Box) -> None:
    box.setup()
    box.client("cursor")
    ran = box.install("--for", "cursor", "--dir", str(box.project), cwd=box.outside)
    assert ran.code == 0, ran.said
    assert _read(box, "cursor") == {"mcpServers": {"poisson": entry("cursor")}}
    assert list(box.outside.iterdir()) == []


# --- F6.22 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("client", ALL)
def test_f6_22_with_the_setup_file_below_the_top_args_ends_with_setup_and_its_relative_path(
    box: Box, client: str
) -> None:
    below = box.project / "svc" / "agent"
    box.setup(at=below)
    box.client(client)
    ran = box.install("--for", client, cwd=below)
    assert ran.code == 0, ran.said
    assert _read(box, client) == {
        _servers(client): {"poisson": entry(client, "--setup", "svc/agent/poisson.toml")}
    }


@pytest.mark.parametrize("client", ALL)
def test_f6_22_a_server_launched_with_those_arguments_finds_that_file(box: Box, client: str) -> None:
    below = box.project / "svc" / "agent"
    setup = box.setup(at=below)
    box.client(client)
    box.install("--for", client, cwd=below)
    written = _read(box, client)[_servers(client)]["poisson"]
    assert written["command"] == "poisson"
    # What each client does with the entry: Cursor fills in the project's folder; Claude Code
    # sets CLAUDE_PROJECT_DIR; Codex starts the server in the project's folder.
    args = [arg.replace("${workspaceFolder}", str(box.project)) for arg in written["args"]]
    env = {"CLAUDE_PROJECT_DIR": str(box.project)} if client == "claude-code" else {}
    cwd = box.project if client == "codex" else box.outside
    box.calls_file.write_text("", encoding="utf-8")
    box.ask(NODE, args=args, env=env, cwd=cwd)
    (made,) = box.calls("answer")
    assert Path(made["project"]).resolve() == box.project
    assert Path(made["setup"]).resolve() == setup


# --- F6.23 ----------------------------------------------------------------------------------------

EVERY_OPTION = [
    ("--for", "claude-code"),
    ("--for", "cursor"),
    ("--for", "codex"),
    ("--for", "generic"),
    ("--for", "claude-code", "--here", "cs-agents"),
    ("--for", "cursor", "--repo", "pricing-service=../outside/pricing"),
    ("--for", "codex", "--accept"),
    ("--for", "claude-code", "--repair"),
    ("--here", "cs-agents"),
    ("--repo", "pricing-service=../outside/pricing"),
    ("--accept",),
    ("--for", "cursor", "--dir", "."),
]


@pytest.mark.parametrize("options", EVERY_OPTION, ids=[" ".join(o) for o in EVERY_OPTION])
@pytest.mark.parametrize("client_is", ["on_path", "in_home", "absent"])
def test_f6_23_nothing_is_written_outside_the_projects_top(
    box: Box, options: tuple[str, ...], client_is: str
) -> None:
    box.setup()
    (box.outside / "pricing").mkdir()
    for client in ALL:
        if client_is == "on_path":
            box.client(client)
        elif client_is == "in_home":
            box.client(client, where="home")
    outside = (box.home, box.bin, box.tmp, box.outside)
    before = box.picture(*outside)
    ran = box.install(*options)
    assert ran.code == 0, ran.said
    assert box.picture(*outside) == before
    for event in box.audit("write") + box.audit("file"):
        assert all(box.inside(box.project, path) for path in event["paths"]), event


@pytest.mark.parametrize("client", ["cursor", "codex"])
def test_f6_23_a_config_folder_that_is_a_link_out_of_the_project_is_refused(box: Box, client: str) -> None:
    box.setup()
    box.client(client)
    elsewhere = box.outside / "elsewhere"
    elsewhere.mkdir()
    (box.project / Path(CLIENTS[client]["file"]).parent).symlink_to(elsewhere, target_is_directory=True)
    ran = box.install("--for", client)
    assert ran.code == 1, ran.said
    assert list(elsewhere.iterdir()) == []


@pytest.mark.parametrize("client", ALL)
def test_f6_23_a_config_file_that_is_a_link_out_of_the_project_is_refused(box: Box, client: str) -> None:
    box.setup()
    box.client(client)
    target = box.outside / "theirs"
    old = b"{}\n" if client != "codex" else b"# theirs\n"
    target.write_bytes(old)
    config = box.config(client)
    config.parent.mkdir(exist_ok=True)
    config.symlink_to(target)
    ran = box.install("--for", client)
    assert ran.code == 1, ran.said
    assert target.read_bytes() == old
    assert config.is_symlink()
    assert sorted(p.name for p in box.outside.iterdir()) == ["theirs"]


# --- F6.24 ----------------------------------------------------------------------------------------

OTHERS = (
    '{\n\t"$schema": "https://example.invalid/mcp.json",\n'
    '\t"mcpServers": {\n'
    '\t\t"zeta": {"command": "npx", "args": ["-y", "zeta-server"], "env": {"ZETA_MODE": "1"}},\n'
    '\t\t"alpha": {"type": "http", "url": "https://example.invalid/mcp", "headers": {}}\n'
    "\t},\n"
    '\t"other": [3, 2, 1, {"b": 1, "a": 2}]\n'
    "}"
)


def _pairs(text: str) -> Any:
    return json.loads(text, object_pairs_hook=lambda pairs: ("object", pairs))


@pytest.mark.parametrize("client", JSON_CLIENTS)
def test_f6_24_every_other_entry_parses_to_the_same_value_in_the_same_order(box: Box, client: str) -> None:
    box.setup()
    box.client(client)
    config = box.config(client)
    config.parent.mkdir(exist_ok=True)
    config.write_text(OTHERS, encoding="utf-8")
    ran = box.install("--for", client)
    assert ran.code == 0, ran.said
    after = config.read_text(encoding="utf-8")
    held = json.loads(after)
    assert held["mcpServers"]["poisson"] == entry(client)
    # Take the new entry out again, and what is left is what was there, key for key, in order.
    kind, top = _pairs(after)
    rest = []
    for key, value in top:
        if key == "mcpServers":
            value = ("object", [pair for pair in value[1] if pair[0] != "poisson"])
        rest.append((key, value))
    assert (kind, rest) == _pairs(OTHERS)
    assert list(held["mcpServers"]) == ["zeta", "alpha", "poisson"]


def test_f6_24_a_file_with_no_servers_key_gains_it_and_keeps_the_rest(box: Box) -> None:
    box.setup()
    box.client("claude-code")
    box.config("claude-code").write_text('{"note": "mine", "list": [1, 2]}', encoding="utf-8")
    ran = box.install("--for", "claude-code")
    assert ran.code == 0, ran.said
    assert _read(box, "claude-code") == {
        "note": "mine",
        "list": [1, 2],
        "mcpServers": {"poisson": entry("claude-code")},
    }


@pytest.mark.parametrize("client", ALL)
def test_f6_24_an_equal_entry_is_already_installed_and_not_one_byte_changes(box: Box, client: str) -> None:
    box.setup()
    box.client(client)
    config = box.config(client)
    config.parent.mkdir(exist_ok=True)
    if client == "codex":
        # Equal as a value, written another way than install writes it.
        args = ", ".join(f"'{arg}'" for arg in entry(client)["args"])
        old = f"# mine\n[mcp_servers.other]\ncommand = 'x'\n\n[mcp_servers.poisson]\nargs = [ {args} ]\ncommand = 'poisson'"
    else:
        old = json.dumps({"mcpServers": {"poisson": {"args": entry(client)["args"], "command": "poisson"},
                                         "other": {"command": "x"}}}, separators=(",", ":"))
    config.write_text(old, encoding="utf-8")
    before = box.picture()
    ran = box.install("--for", client)
    assert ran.code == 0, ran.said
    assert config.read_bytes() == old.encode("utf-8")
    assert "already installed" in ran.out.lower()
    assert _new_paths(box, before) == set()


@pytest.mark.parametrize("client", ALL)
def test_f6_24_a_second_install_changes_nothing(box: Box, client: str) -> None:
    box.setup()
    box.client(client)
    assert box.install("--for", client).code == 0
    first = box.config(client).read_bytes()
    ran = box.install("--for", client)
    assert ran.code == 0, ran.said
    assert box.config(client).read_bytes() == first
    assert "already installed" in ran.out.lower()


# --- F6.25 ----------------------------------------------------------------------------------------

DIFFERING = [
    ("other arguments", {"command": "poisson", "args": ["mcp", "--dir", "/somewhere/else"]}),
    ("an env", {"command": "poisson", "args": ["mcp"], "env": {"POISSON_HOME": "x"}}),
    ("a path", {"command": "/opt/venv/bin/poisson", "args": ["mcp"]}),
    ("another shape", {"type": "http", "url": "https://example.invalid/mcp"}),
]


def _with_differing(box: Box, client: str, theirs: dict[str, Any]) -> bytes:
    box.setup()
    box.client(client)
    config = box.config(client)
    config.parent.mkdir(exist_ok=True)
    old = json.dumps(
        {"first": 1, "mcpServers": {"zeta": {"command": "npx", "args": ["z"]}, "poisson": theirs,
                                    "alpha": {"command": "a"}}, "last": [1]},
        indent=4,
    ).encode("utf-8")
    config.write_bytes(old)
    return old


@pytest.mark.parametrize("client", JSON_CLIENTS)
@pytest.mark.parametrize("theirs", [d[1] for d in DIFFERING], ids=[d[0] for d in DIFFERING])
def test_f6_25_a_differing_entry_is_refused_and_not_one_byte_changes(
    box: Box, client: str, theirs: dict[str, Any]
) -> None:
    old = _with_differing(box, client, theirs)
    before = box.picture()
    ran = box.install("--for", client)
    assert ran.code == 1, ran.said
    assert box.config(client).read_bytes() == old
    assert "--repair" in ran.said
    assert _new_paths(box, before) == set()


@pytest.mark.parametrize("client", JSON_CLIENTS)
@pytest.mark.parametrize("theirs", [d[1] for d in DIFFERING], ids=[d[0] for d in DIFFERING])
def test_f6_25_with_repair_that_entry_alone_is_replaced(box: Box, client: str, theirs: dict[str, Any]) -> None:
    old = _with_differing(box, client, theirs)
    ran = box.install("--for", client, "--repair")
    assert ran.code == 0, ran.said
    after = box.config(client).read_text(encoding="utf-8")
    was = json.loads(old)
    was["mcpServers"]["poisson"] = entry(client)
    assert json.loads(after) == was
    # Nothing else moved: the same keys in the same order, the entry in its old place.
    assert list(json.loads(after)) == ["first", "mcpServers", "last"]
    assert list(json.loads(after)["mcpServers"]) == ["zeta", "poisson", "alpha"]


# --- F6.26 ----------------------------------------------------------------------------------------

BROKEN = {
    "claude-code": [
        ("a brace removed", '{"mcpServers": {"theirs": {"command": "%s"}}' % MARK),
        ("not json at all", f"{MARK} is not json"),
        ("servers is a list", '{"mcpServers": ["%s"]}' % MARK),
        ("servers is a text", '{"mcpServers": "%s"}' % MARK),
        ("the top is a list", '["%s"]' % MARK),
        ("empty", ""),
    ],
    "cursor": [
        ("a brace removed", '{"mcpServers": {"theirs": {"command": "%s"}}' % MARK),
        ("servers is a number", '{"mcpServers": 5, "note": "%s"}' % MARK),
    ],
    "codex": [
        ("not toml", f'[mcp_servers.theirs\ncommand = "{MARK}"\n'),
        ("servers is a text", f'mcp_servers = "{MARK}"\n'),
        ("servers is a list", f'note = "{MARK}"\nmcp_servers = [1, 2]\n'),
    ],
}
BROKEN_CASES = [(client, name, text) for client, cases in BROKEN.items() for name, text in cases]


@pytest.mark.parametrize(("client", "text"), [(c, t) for c, _, t in BROKEN_CASES],
                         ids=[f"{c}: {n}" for c, n, _ in BROKEN_CASES])
@pytest.mark.parametrize("repair", [False, True], ids=["plain", "with --repair"])
def test_f6_26_a_file_that_cannot_be_read_is_refused_untouched_and_never_shown(
    box: Box, client: str, text: str, repair: bool
) -> None:
    box.setup()
    box.client(client)
    config = box.config(client)
    config.parent.mkdir(exist_ok=True)
    config.write_text(text, encoding="utf-8")
    before = box.picture()
    ran = box.install("--for", client, *(["--repair"] if repair else []))
    assert ran.code == 1, ran.said
    assert config.read_bytes() == text.encode("utf-8")
    assert _new_paths(box, before) == set()
    assert MARK not in ran.said
    assert "theirs" not in ran.said
    assert CLIENTS[client]["file"] in ran.said


# --- F6.27 ----------------------------------------------------------------------------------------

CODEX_FILE = (
    f"# my codex settings ({MARK})\n"
    'model = "o9"   # keep this one\n'
    "\n"
    "[mcp_servers.other]   # a server of mine\n"
    'command = "npx"\n'
    'args = ["-y", "other-server"]\n'
    "\n"
    "[mcp_servers.other.env]\n"
    'OTHER_MODE = "1"\n'
    "\n"
    "[profiles.fast]\n"
    'model = "o9-mini"\n'
)


@pytest.mark.parametrize("old", [CODEX_FILE, CODEX_FILE.rstrip("\n"), CODEX_FILE + "\n\n", "# only a comment",
                                 'model = "o9"\n'],
                         ids=["ends with a line break", "ends without one", "ends with blank lines",
                              "a comment alone", "no servers yet"])
def test_f6_27_codexs_file_is_the_same_bytes_with_the_table_added_at_the_end(box: Box, old: str) -> None:
    box.setup()
    box.client("codex")
    config = box.config("codex")
    config.parent.mkdir()
    config.write_text(old, encoding="utf-8")
    ran = box.install("--for", "codex")
    assert ran.code == 0, ran.said
    after = config.read_text(encoding="utf-8")
    assert after.startswith(old)
    added = after[len(old) :]
    assert "[mcp_servers.poisson]" in added
    assert tomllib.loads(added) == {"mcp_servers": {"poisson": entry("codex")}}
    was = tomllib.loads(old)
    servers = {**was.get("mcp_servers", {}), "poisson": entry("codex")}
    assert tomllib.loads(after) == {**was, "mcp_servers": servers}


@pytest.mark.parametrize("repair", [False, True], ids=["plain", "with --repair"])
def test_f6_27_a_differing_codex_entry_is_refused_with_the_text_to_paste(box: Box, repair: bool) -> None:
    box.setup()
    box.client("codex")
    config = box.config("codex")
    config.parent.mkdir()
    old = CODEX_FILE + '\n[mcp_servers.poisson]\ncommand = "/opt/venv/bin/poisson"\nargs = ["mcp"]\n'
    config.write_text(old, encoding="utf-8")
    ran = box.install("--for", "codex", *(["--repair"] if repair else []))
    assert ran.code == 1, ran.said
    assert config.read_text(encoding="utf-8") == old
    assert _toml_table_printed(ran.said) == entry("codex")
    assert MARK not in ran.said
    if repair:
        assert "--repair" in ran.said  # it says --repair does not apply to Codex


# --- F6.28 ----------------------------------------------------------------------------------------


def _scene(box: Box, client: str, scene: str) -> tuple[list[str], bytes | None]:
    """Set up one way install writes a client's file; the options to pass and the old bytes."""
    box.setup()
    box.client(client)
    config = box.config(client)
    if scene == "new":
        return [], None
    config.parent.mkdir(exist_ok=True)
    if client == "codex":
        old = CODEX_FILE
    elif scene == "added":
        old = OTHERS
    else:
        old = json.dumps({"mcpServers": {"poisson": {"command": "/abs/poisson", "args": []}}})
    config.write_text(old, encoding="utf-8")
    return (["--repair"] if scene == "repaired" else []), old.encode("utf-8")


WRITES = [(client, scene) for client in ALL for scene in ("new", "added", "repaired")
          if not (client == "codex" and scene == "repaired")]


@pytest.mark.parametrize(("client", "scene"), WRITES, ids=[f"{c}, {s}" for c, s in WRITES])
def test_f6_28_every_write_is_a_temporary_file_and_one_rename_in_the_same_folder(
    box: Box, client: str, scene: str
) -> None:
    options, _ = _scene(box, client, scene)
    folder = box.config(client).parent
    beside = {p.name for p in folder.iterdir()} if folder.is_dir() else set()
    ran = box.install("--for", client, *options)
    assert ran.code == 0, ran.said
    config = os.path.realpath(box.config(client))
    opened = [p for event in box.audit("write") for p in event["paths"] if os.path.realpath(p) == config]
    assert opened == [], "the client's file was opened for writing in place"
    renames = [event for event in box.audit("file") if event["event"] == "os.rename"
               and "/.poisson" not in event["paths"][-1]]
    assert len(renames) == 1
    source, target = renames[0]["paths"]
    assert os.path.realpath(target) == config
    assert os.path.dirname(os.path.realpath(source)) == os.path.dirname(config)
    left = {p.name for p in folder.iterdir()} - beside - {box.config(client).name, ".poisson"}
    assert left == set(), "a temporary file was left beside the client's file"


@pytest.mark.parametrize(("client", "scene"), WRITES, ids=[f"{c}, {s}" for c, s in WRITES])
def test_f6_28_an_interrupted_install_leaves_the_old_file_whole(box: Box, client: str, scene: str) -> None:
    options, old = _scene(box, client, scene)
    ran = box.install("--for", client, *options, env={"F6_DIE_AT": "rename"})
    assert ran.code == 97, "the install made no rename to be interrupted at"
    config = box.config(client)
    if old is None:
        assert not config.exists()
    else:
        assert config.read_bytes() == old


# --- F6.29 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("client", ALL)
def test_f6_29_with_the_client_not_on_this_machine_install_prints_the_snippet_and_writes_no_file(
    box: Box, client: str
) -> None:
    box.setup()
    before = box.picture()
    ran = box.install("--for", client)
    assert ran.code == 0, ran.said
    assert _new_paths(box, before) == set()
    assert CLIENTS[client]["file"] in ran.out
    if client == "codex":
        assert _toml_table_printed(ran.out) == entry(client)
    else:
        assert entry(client) in _json_values(ran.out)


@pytest.mark.parametrize("client", ALL)
@pytest.mark.parametrize("where", ["path", "home"])
def test_f6_29_the_client_is_here_when_its_program_is_on_path_or_its_folder_is_in_the_home_folder(
    box: Box, client: str, where: str
) -> None:
    box.setup()
    box.client(client, where=where)
    ran = box.install("--for", client)
    assert ran.code == 0, ran.said
    assert box.config(client).is_file()


def test_f6_29_another_clients_folder_does_not_count(box: Box) -> None:
    box.setup()
    box.client("codex")
    box.client("cursor", where="home")
    ran = box.install("--for", "claude-code")
    assert ran.code == 0, ran.said
    assert not box.config("claude-code").exists()


# --- F6.30 ----------------------------------------------------------------------------------------


def test_f6_30_here_repo_and_accept_reach_f7_as_given(box: Box) -> None:
    setup = box.setup()
    box.client("claude-code")
    (box.outside / "pricing").mkdir()
    (box.outside / "booking").mkdir()
    ran = box.install("--for", "claude-code", "--here", "cs-agents",
                      "--repo", "pricing-service=../outside/pricing",
                      "--repo", f"booking-service={box.outside / 'booking'}", "--accept")
    assert ran.code == 0, ran.said
    written = box.calls("write_registration")
    assert written, "F7's write_registration was not called"
    assert all(Path(call["setup"]).resolve() == setup for call in written)
    assert {call["here"] for call in written} == {"cs-agents"}
    repos: dict[str, str] = {}
    for call in written:
        repos.update(call["repos"])
    assert all(os.path.isabs(folder) for folder in repos.values())
    assert {name: Path(folder).resolve() for name, folder in repos.items()} == {
        "pricing-service": box.outside / "pricing",
        "booking-service": box.outside / "booking",
    }
    assert any(call["accept"] is True for call in written)
    assert all(call["now"]["utc"] is True for call in written)


def test_f6_30_a_repos_folder_is_read_against_the_current_folder_not_dir(box: Box) -> None:
    box.setup()
    (box.outside / "pricing").mkdir()
    ran = box.install("--dir", str(box.project), "--repo", "pricing-service=outside/pricing", cwd=box.root)
    assert ran.code == 0, ran.said
    repos: dict[str, str] = {}
    for call in box.calls("write_registration"):
        repos.update(call["repos"])
    assert {name: Path(folder).resolve() for name, folder in repos.items()} == {
        "pricing-service": box.outside / "pricing"
    }


def test_f6_30_with_neither_here_nor_repo_f7_is_handed_neither(box: Box) -> None:
    box.setup()
    box.client("claude-code")
    assert box.install("--for", "claude-code").code == 0
    for call in box.calls("write_registration"):
        assert call["here"] is None and call["repos"] == {}


@pytest.mark.parametrize("options", [("--here", "cs-agents"), ("--repo", "pricing-service=../outside"),
                                     ("--accept",), ("--here", "cs-agents", "--accept")],
                         ids=["--here", "--repo", "--accept", "--here --accept"])
def test_f6_30_without_for_only_the_record_is_written(box: Box, options: tuple[str, ...]) -> None:
    box.setup()
    for client in ALL:
        box.client(client)
    before = box.picture()
    ran = box.install(*options)
    assert ran.code == 0, ran.said
    assert _new_paths(box, before) == set()
    assert len(box.calls("write_registration")) >= 1
    assert (box.project / ".poisson" / "lab" / "registration.json").is_file()


def test_f6_30_with_no_for_and_none_of_the_three_the_command_line_is_wrong(box: Box) -> None:
    box.setup()
    before = box.picture()
    ran = box.install()
    assert ran.code == 2
    assert box.picture() == before
    assert box.calls("write_registration") == []


@pytest.mark.parametrize("options", [("--here", "cs-agents"), ("--repo", "pricing-service=../outside"),
                                     ("--accept",), ("--for", "claude-code", "--here", "cs-agents"),
                                     ("--for", "codex", "--accept"),
                                     ("--for", "generic", "--repo", "pricing-service=../outside")],
                         ids=["--here", "--repo", "--accept", "--for and --here", "--for and --accept",
                              "--for and --repo"])
def test_f6_30_with_no_setup_file_each_of_the_three_is_refused_with_exit_2(
    box: Box, options: tuple[str, ...]
) -> None:
    for client in ALL:
        box.client(client)
    before = box.picture()
    ran = box.install(*options)
    assert ran.code == 2, ran.said
    assert box.picture() == before
    assert box.calls("write_registration") == []


def test_f6_30_with_no_setup_file_a_plain_install_still_writes_the_clients_file_and_says_so(box: Box) -> None:
    box.client("claude-code")
    ran = box.install("--for", "claude-code")
    assert ran.code == 0, ran.said
    assert _read(box, "claude-code") == {"mcpServers": {"poisson": entry("claude-code")}}
    assert "no poisson.toml found here. the downstream tool will say so until there is one." in ran.out
    assert box.calls("write_registration") == []


# --- F6.31 ----------------------------------------------------------------------------------------


def _accepted(box: Box) -> tuple[str | None, str | None]:
    held = json.loads((box.project / ".poisson" / "lab" / "registration.json").read_text(encoding="utf-8"))
    return held["accepted_at"], held["setup_sha256"]


TOOK = "recorded poisson.toml as it stands, for the change map and poisson doctor. a run is accepted at poisson approve."
CHANGED = "poisson.toml has changed since it was recorded. run poisson mcp install --accept."


def test_f6_31_the_first_install_records_the_accept_and_says_so(box: Box) -> None:
    box.setup()
    box.client("claude-code")
    ran = box.install("--for", "claude-code")
    assert ran.code == 0, ran.said
    assert [call["accept"] for call in box.calls("write_registration")] == [True]
    at, sha = _accepted(box)
    assert at is not None and sha is not None
    assert f"    {TOOK}" in ran.lines


def test_f6_31_a_second_install_does_not_move_the_accept(box: Box) -> None:
    box.setup()
    box.client("claude-code")
    box.client("cursor")
    box.install("--for", "claude-code")
    first = _accepted(box)
    box.calls_file.write_text("", encoding="utf-8")
    for options in (("--for", "claude-code"), ("--for", "cursor"), ("--here", "cs-agents")):
        ran = box.install(*options)
        assert ran.code == 0, ran.said
        assert TOOK not in ran.out and CHANGED not in ran.out
    assert all(call["accept"] is False for call in box.calls("write_registration"))
    assert _accepted(box) == first


def test_f6_31_accept_records_it_again_from_the_file_as_it_stands(box: Box) -> None:
    setup = box.setup()
    box.client("claude-code")
    box.install("--for", "claude-code")
    first = _accepted(box)
    setup.write_text(declaration(services=3), encoding="utf-8")

    told = box.install("--for", "claude-code")
    assert told.code == 0, told.said
    assert f"    {CHANGED}" in told.lines and TOOK not in told.out
    assert _accepted(box) == first

    box.calls_file.write_text("", encoding="utf-8")
    ran = box.install("--accept")
    assert ran.code == 0, ran.said
    assert any(call["accept"] is True for call in box.calls("write_registration"))
    at, sha = _accepted(box)
    assert sha != first[1] and at is not None and at >= first[0]
    assert TOOK in ran.out


# --- F6.32 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("client", ALL)
def test_f6_32_lines_2_and_3_are_the_fixed_lines_to_the_character(box: Box, client: str) -> None:
    box.setup()
    box.client(client)
    ran = box.install("--for", client)
    assert ran.code == 0, ran.said
    assert ran.lines[0].startswith("ok  ")
    assert CLIENTS[client]["file"] in ran.lines[0]
    assert ran.lines[1] == INSTALL_LINE_2
    assert ran.lines[2] == INSTALL_LINE_3


def _install_with_home(box: Box, home: str | None, *options: str) -> Any:
    """Install where DWN1 says the checkout is `home`. The project's folder is named `project`
    and the setup file's system is `cs-agents`: neither is ever the answer."""
    box.setup()
    box.client("claude-code")
    box.script(answered(box.envelope(home=home)))
    ran = box.install("--for", "claude-code", *options)
    assert ran.code == 0, ran.said
    return ran


def test_f6_32_the_checkout_line_is_built_from_dwn1s_asked_home(box: Box) -> None:
    ran = _install_with_home(box, "service-0-repo")
    line = next(line for line in ran.lines if "this checkout" in line)
    assert line.startswith("    this checkout is service-0-repo.")
    assert "is not a repo poisson.toml names" not in ran.out
    for wrong in ("this checkout is project", "this checkout is cs-agents"):
        assert wrong not in ran.out


def test_f6_32_install_asks_f7_about_the_setup_file_itself(box: Box) -> None:
    ran = _install_with_home(box, "service-0-repo")
    asked = box.calls("answer")
    assert len(asked) == 1, ran.said
    assert asked[0]["question"]["ask"] == "files"
    (given,) = asked[0]["question"]["files"]
    assert Path(asked[0]["project"], given).resolve() == box.project / "poisson.toml"


def test_f6_32_with_no_name_the_line_names_the_here_option(box: Box) -> None:
    ran = _install_with_home(box, None)
    assert (
        "    this checkout has no repo name yet. "
        "add --here NAME to ask about files and uncommitted changes."
    ) in ran.lines
    assert "this checkout is " not in ran.out


def test_f6_32_a_name_no_depends_table_holds_is_said_to_read_not_known(box: Box) -> None:
    ran = _install_with_home(box, "stranger", "--here", "stranger")
    assert "this checkout is stranger." in ran.out
    assert "stranger is not a repo poisson.toml names, so files here will read 'not known'." in ran.out


UNCOMMITTED = "{file} is new and uncommitted. commit it, or it counts as a change to this repo."


@pytest.mark.parametrize("client", ALL)
def test_f6_32_the_uncommitted_line_appears_when_install_created_the_file(box: Box, client: str) -> None:
    box.setup()
    box.client(client)
    ran = box.install("--for", client)
    assert "    " + UNCOMMITTED.format(file=CLIENTS[client]["file"]) in ran.lines


NO_NEW_FILE = [(client, scene) for client in ALL
               for scene in ("added to a file", "already installed", "client absent", "repaired")
               if not (client == "codex" and scene == "repaired")]  # --repair is not Codex's


@pytest.mark.parametrize(("client", "scene"), NO_NEW_FILE, ids=[f"{c}, {s}" for c, s in NO_NEW_FILE])
def test_f6_32_the_uncommitted_line_does_not_appear_when_install_created_no_file(
    box: Box, client: str, scene: str
) -> None:
    box.setup()
    config = box.config(client)
    options: list[str] = []
    if scene != "client absent":
        box.client(client)
        config.parent.mkdir(exist_ok=True)
    if scene == "added to a file":
        config.write_text(CODEX_FILE if client == "codex" else OTHERS, encoding="utf-8")
    elif scene == "already installed":
        box.install("--for", client)
    elif scene == "repaired":
        config.write_text('{"mcpServers": {"poisson": {"command": "x"}}}', encoding="utf-8")
        options = ["--repair"]
    ran = box.install("--for", client, *options)
    assert ran.code == 0, ran.said
    assert "is new and uncommitted" not in ran.out


def test_f6_32_generic_has_no_uncommitted_line(box: Box) -> None:
    box.setup()
    ran = box.install("--for", "generic")
    assert "is new and uncommitted" not in ran.out


# --- F6.33 ----------------------------------------------------------------------------------------

NOT_ON_PATH = "is not on your PATH outside this environment, so your coding agent may not find it."


def _scripts() -> str:
    return sysconfig.get_path("scripts")


@pytest.mark.parametrize("path", ["the box alone", "with this environment's script folder"])
def test_f6_33_with_no_other_poisson_on_path_the_output_holds_the_path_line(box: Box, path: str) -> None:
    box.setup()
    box.client("claude-code")
    folders = [str(box.bin)] + ([_scripts()] if path != "the box alone" else [])
    ran = box.install("--for", "claude-code", env={"PATH": os.pathsep.join(folders)})
    assert ran.code == 0, ran.said
    assert f"`poisson` {NOT_ON_PATH}" in ran.out
    assert f"uv tool install poisson-labs=={lab_version()}" in ran.out
    assert _read(box, "claude-code") == {"mcpServers": {"poisson": entry("claude-code")}}


@pytest.mark.parametrize("path", ["the box alone", "with this environment's script folder"])
def test_f6_33_with_another_poisson_on_path_it_does_not(box: Box, path: str) -> None:
    box.setup()
    box.client("claude-code")
    other = box.bin / "poisson"
    other.write_text("#!/bin/sh\n", encoding="utf-8")
    other.chmod(0o755)
    folders = ([_scripts()] if path != "the box alone" else []) + [str(box.bin)]
    ran = box.install("--for", "claude-code", env={"PATH": os.pathsep.join(folders)})
    assert ran.code == 0, ran.said
    assert NOT_ON_PATH not in ran.out
    assert "uv tool install" not in ran.out
    assert _read(box, "claude-code") == {"mcpServers": {"poisson": entry("claude-code")}}


def test_f6_33_a_poisson_that_cannot_be_run_does_not_count(box: Box) -> None:
    box.setup()
    box.client("claude-code")
    (box.bin / "poisson").write_text("not a program", encoding="utf-8")  # no execute bit
    ran = box.install("--for", "claude-code")
    assert NOT_ON_PATH in ran.out


# --- F6.34 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("options", EVERY_OPTION, ids=[" ".join(o) for o in EVERY_OPTION])
def test_f6_34_install_starts_no_program(box: Box, options: tuple[str, ...]) -> None:
    box.setup()
    (box.outside / "pricing").mkdir()
    for client in ALL:
        box.client(client)
    # A git that would be found, if anything looked for one to run.
    git = box.bin / "git"
    git.write_text(f"#!/bin/sh\necho ran >> '{box.outside}/git-was-run'\n", encoding="utf-8")
    git.chmod(0o755)
    ran = box.install(*options)
    assert ran.code == 0, ran.said
    assert box.audit("program") == []
    assert not (box.outside / "git-was-run").exists()


@pytest.mark.parametrize("client", [*ALL, "generic"])
def test_f6_34_install_writes_no_ignore_file_and_leaves_git_alone(box: Box, client: str) -> None:
    box.setup()
    if client != "generic":
        box.client(client)
    theirs = box.project / ".gitignore"
    theirs.write_text("node_modules/\n", encoding="utf-8")
    (box.project / ".git" / "info").mkdir()
    (box.project / ".git" / "info" / "exclude").write_text("# theirs\n", encoding="utf-8")
    git_before = box.picture(box.project / ".git")
    ran = box.install("--for", client)
    assert ran.code == 0, ran.said
    assert theirs.read_text(encoding="utf-8") == "node_modules/\n"
    assert box.picture(box.project / ".git") == git_before
    ignores = sorted(
        str(path.relative_to(box.project))
        for path in box.project.rglob("*")
        if path.name in (".gitignore", ".ignore", ".git-blame-ignore-revs", "exclude")
    )
    assert ignores == [".git/info/exclude", ".gitignore", ".poisson/lab/.gitignore"]
