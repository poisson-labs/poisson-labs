"""The export of one demo run, for a replay of it elsewhere (KD.71).

`scripts/export_demo.py OUT` is run in the folder `poisson demo` has just run in, with that
run's server still up. It writes five files into OUT and nothing else:

- `terminal.json`: `{columns, lines, steps}`: the lines the run printed at 92 columns, in order,
  and for each step its number and when it began and ended (`began`, `ended`, seconds);
- `change.json`: `{comparison, rows, diff, content: {before, after}, path}`: what the change's
  page reads from the local server, the one conversation's text on both sides and the map's path;
- `conversation.json`: `{before, after, content: {before, after}}`: the same pair's two rows;
- `setup.json`: the server's answer for the system's setup;
- `manifest.json`: `{lab, tools, demo: {version, tapes}, commit}`.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from importlib import metadata
from pathlib import Path
from typing import Any

import pytest

import kd_demo as kd
import kd_support as s

PIECES = ["change.json", "conversation.json", "manifest.json", "setup.json", "terminal.json"]
#: The checkout the lab's package is run from, and the export script in it.
CHECKOUT = Path(s.lab_src()).parent
SCRIPT = CHECKOUT / "scripts" / "export_demo.py"
KEY_SHAPED = re.compile(r"sk-[A-Za-z0-9_-]{16,}|Bearer [A-Za-z0-9._-]{16,}")
#: How long a run took is printed beside its count, and is the one thing a line holds that the
#: clock decides.
TOOK = re.compile(r"\b\d+(\.\d+)? s\b")


@pytest.fixture(scope="module")
def exported(story_ran: Any, tmp_path_factory: pytest.TempPathFactory) -> Any:
    """The export of the story demo's run, made by the script, and the folder it wrote."""
    ran = story_ran.ok()
    assert SCRIPT.is_file(), "scripts/export_demo.py is not in the lab's checkout: the export script is not built"
    out = tmp_path_factory.mktemp("export") / "out"
    done = subprocess.run([sys.executable, str(SCRIPT), str(out)], cwd=str(ran.stage.cwd), env=ran.stage.env(**dict(s.MARKERS)),
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stdout[-1500:] + done.stderr[-2500:]
    return out


def piece(out: Path, name: str) -> Any:
    return json.loads((out / name).read_text(encoding="utf-8"))


def test_kd_71_the_script_writes_the_five_pieces_and_nothing_else(exported: Path, story_ran: Any) -> None:
    """KD.71: the export holds its five files and no other, each JSON, and running the script
    made no job and wrote nothing in the folder the demo ran in."""
    assert sorted(p.relative_to(exported).as_posix() for p in exported.rglob("*")) == PIECES
    for name in PIECES:
        assert isinstance(piece(exported, name), dict), name
    assert len(story_ran.stage.jobs()) == 2
    assert sorted(p.name for p in story_ran.stage.cwd.iterdir()) == [kd.Told(story_ran.stage.demo).system]


def test_kd_71_the_terminal_piece_is_what_that_run_printed_at_92_columns(exported: Path, story_ran: Any) -> None:
    """KD.71: the terminal piece's lines are, in order, the lines the run of the command printed
    at 92 columns (how long each run took aside), and each of the six steps has when it began
    and ended, in order."""
    terminal = piece(exported, "terminal.json")
    printed = [line for line in story_ran.shown.lines]
    while printed and not printed[-1].strip():
        printed.pop()
    while printed and not printed[0].strip():
        printed.pop(0)
    held = [str(line).rstrip() for line in terminal["lines"]]
    while held and not held[-1].strip():
        held.pop()
    while held and not held[0].strip():
        held.pop(0)
    assert terminal["columns"] == kd.COLUMNS and max(len(line) for line in held) <= kd.COLUMNS
    assert [TOOK.sub("N s", line) for line in held] == [TOOK.sub("N s", line) for line in printed]
    assert [TOOK.sub("N s", line) for line in held if "conversations" in line and TOOK.search(line)], "the runs' own lines are in the piece"
    steps = terminal["steps"]
    assert [one["step"] for one in steps] == [1, 2, 3, 4, 5, 6], steps
    times = [t for one in steps for t in (one["began"], one["ended"])]
    assert times == sorted(times) and times[-1] > times[0], times


def test_kd_71_the_change_and_conversation_pieces_are_the_servers_answers(exported: Path, story_ran: Any) -> None:
    """KD.71: the change piece holds the server's own answers for that change (the comparison,
    its rows, its diff) and the text of the one conversation step 6 quotes, on both sides; the
    conversation piece holds that pair's two rows; the setup piece is the server's setup answer."""
    stage, told = story_ran.stage, kd.Told(story_ran.stage.demo)
    system = story_ran.shown.address()[2]
    name = stage.items(f"/systems/{kd.q(system)}/comparisons")[0]["name"]
    comparison = stage.get(f"/comparisons/{kd.q(name)}")
    change, conversation = piece(exported, "change.json"), piece(exported, "conversation.json")
    assert sorted(change) == ["comparison", "content", "diff", "path", "rows"] and sorted(conversation) == ["after", "before", "content"]
    home = str(stage.home)
    scrubbed = json.loads(json.dumps(comparison).replace(home, "~"))
    assert json.loads(json.dumps(change["comparison"]).replace(home, "~")) == scrubbed or change["comparison"] == comparison
    assert change["comparison"]["verdict"] == comparison["verdict"] and change["comparison"]["prove"] == comparison["prove"]
    assert change["rows"]["items"] == stage.items(f"/comparisons/{kd.q(name)}/rows")
    assert change["diff"] == stage.get(f"/comparisons/{kd.q(name)}/diff")
    _, pair = kd.picked_pair(stage, comparison, told.success)
    for side in ("before", "after"):
        run, row = comparison["runs"][side]["name"], pair[side]["row"]
        assert change["content"][side] == stage.content(run, row) == conversation["content"][side], side
        assert conversation[side] == stage.get(f"/runs/{kd.q(run)}/rows/{kd.q(row)}"), side
    # when the answer was made is the clock's: every other key is the server's answer now
    setup, now = piece(exported, "setup.json"), stage.get(f"/systems/{kd.q(system)}/setup")
    assert sorted(setup) == sorted(now) and {k: v for k, v in setup.items() if k != "checked_at"} == {k: v for k, v in now.items() if k != "checked_at"}


def test_kd_71_the_manifest_names_what_is_installed(exported: Path, story_ran: Any) -> None:
    """KD.71: the manifest gives the lab's version, each tool's installed version, the demo
    wheel's version and its tapes' digests as the installed files have them, and the commit of
    the lab's checkout that made it."""
    manifest, demo = piece(exported, "manifest.json"), story_ran.stage.demo
    assert manifest["lab"] == s.lab().__version__
    for tool in ("poisson-prove", "poisson-graph"):
        assert manifest["tools"][tool] == metadata.version(tool), manifest["tools"]
    assert manifest["demo"]["version"] == demo.version
    for side in ("base", "change"):
        on_disk = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((demo.root / "tapes" / side).glob("*.jsonl.gz"))}
        assert {one["file"]: one["sha256"] for one in manifest["demo"]["tapes"][side]} == on_disk, side
    head = subprocess.run(["git", "-C", str(CHECKOUT), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=30).stdout.strip()
    assert manifest["commit"] == head


def test_kd_71_no_piece_holds_the_home_folder_the_user_name_or_a_key(exported: Path, story_ran: Any) -> None:
    """KD.71: no file of the export holds the home folder's path, the user's name, or a
    key-shaped string (the script was run with key-shaped markers in its environment)."""
    stage = story_ran.stage
    for name in PIECES:
        text = (exported / name).read_text(encoding="utf-8")
        assert str(stage.home) not in text and kd.USER not in text, name
        assert not KEY_SHAPED.search(text) and not [m for m in s.MARKERS.values() if m in text], name
