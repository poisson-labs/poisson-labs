"""`poisson results preview NAME` and `poisson results format`: the result record, for a person.

The preview call and the format call are what a person has to check what would leave the machine.
The command prints each without a token or a header typed by hand: `preview` the record of one
named result, character for character as the server builds it, and `format` the published
format. Nothing is sent by either.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from f0_support import Lab, q

SWAP = "cs-agents-compare-12"


def run(capsys: pytest.CaptureFixture[str], *words: str) -> tuple[int, str, str]:
    from poisson_labs import cli

    code = cli.main(list(words))
    said = capsys.readouterr()
    return code, said.out, said.err


def reachable(lab: Lab) -> None:
    """The loader serves without `poisson up`, which is what writes the address a command reads."""
    (lab.home / "service.address").write_text(lab.backend.address + "\n", encoding="utf-8")


@pytest.mark.parametrize("which", ["comparison", "baseline", "run"])
def test_preview_prints_the_record_the_preview_call_serves_character_for_character(lab: Lab, capsys: pytest.CaptureFixture[str], which: str) -> None:
    reachable(lab)
    name = {"comparison": SWAP, "baseline": lab.fx.baseline["name"], "run": lab.captured}[which]
    served = lab.api.get(f"/results/{q(name)}/preview").must_be(200)
    code, out, err = run(capsys, "results", "preview", name)
    assert (code, err) == (0, "")
    assert out == served.raw.decode("utf-8").rstrip("\n") + "\n"
    record = json.loads(out)
    assert record["schema"] == "poisson.api.result/1" and record["kind"] == which and record["name"] == name


def test_preview_of_a_name_the_lab_does_not_hold_says_so_and_exits_1(lab: Lab, capsys: pytest.CaptureFixture[str]) -> None:
    reachable(lab)
    code, out, err = run(capsys, "results", "preview", "no-such-result")
    assert code == 1 and out == ""
    assert err.startswith("poisson results: ") and err.count("\n") == 1


# ---------------------------------------------------------------- this folder's own result


def copied(lab: Lab, *, registered: bool = True) -> Path:
    """The system's folder copied beside it under another name and id: two folders that hold the
    same runs."""
    folder = lab.root / "copy"
    shutil.copytree(lab.folder, folder, symlinks=True)
    file = folder / "poisson.toml"
    text = file.read_text(encoding="utf-8")
    assert text.count('id = "cs-agents"\nname = "cs-agents"\n') == 1
    file.write_text(text.replace('id = "cs-agents"\nname = "cs-agents"\n', 'id = "cs-copy-prod"\nname = "cs-copy"\n'), encoding="utf-8")
    if registered:
        lab.api.post("/systems", {"dir": str(folder)}).must_be(201)
    return folder


def run_id(lab: Lab) -> str:
    (held,) = [r for r in lab.api.items(f"/systems/{lab.s}/runs") if r["name"] == lab.captured]
    return str(held["id"])


def test_preview_shows_this_folders_own_result(lab: Lab, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """Two folders hold one run. In each, and in a folder inside it, the command prints the record
    built from that folder's own poisson.toml."""
    reachable(lab)
    folders = {"cs-agents": lab.folder, "cs-copy-prod": copied(lab)}
    for system, folder in folders.items():
        inside = folder / "notes" / "deep"
        inside.mkdir(parents=True)
        (folder / ".git").mkdir(exist_ok=True)
        for at in (folder, inside):
            monkeypatch.chdir(at)
            code, out, err = run(capsys, "results", "preview", run_id(lab))
            assert (code, err) == (0, "") and json.loads(out)["system"]["id"] == system, at


def test_preview_of_a_result_this_folder_does_not_hold_is_not_found(lab: Lab, capsys: pytest.CaptureFixture[str],
                                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    reachable(lab)
    folder = copied(lab)
    monkeypatch.chdir(lab.folder)
    assert run(capsys, "results", "preview", SWAP)[0] == 0
    monkeypatch.chdir(folder)
    absent = run(capsys, "results", "preview", "no-such-result")
    assert run(capsys, "results", "preview", SWAP) == absent
    assert absent[:2] == (1, "") and absent[2].count("\n") == 1


def test_preview_in_a_folder_the_lab_does_not_know_says_so_and_prints_no_record(lab: Lab, capsys: pytest.CaptureFixture[str],
                                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    reachable(lab)
    monkeypatch.chdir(copied(lab, registered=False))
    code, out, err = run(capsys, "results", "preview", run_id(lab))
    assert (code, out) == (1, "")
    assert err == "poisson results: This folder's system is not on the local server yet. Run poisson setup, then try again.\n"


def test_format_prints_what_the_format_call_serves_and_needs_no_server(lab: Lab, capsys: pytest.CaptureFixture[str], tmp_path: Path,
                                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    served = lab.api.get("/results/format").must_be(200).raw.decode("utf-8")
    monkeypatch.setenv("POISSON_LAB_HOME", str(tmp_path / "a-home-with-no-server"))
    from poisson_labs.server import client

    def never(*args: Any, **more: Any) -> None:
        raise AssertionError("`poisson results format` looked for the server")

    monkeypatch.setattr(client, "find", never)
    monkeypatch.setattr(client, "started", never)
    code, out, err = run(capsys, "results", "format")
    assert (code, err) == (0, "") and out == served
    assert "| `runs[].where` |" in out and "## Never in it" in out


def test_every_field_a_preview_holds_at_its_top_is_named_by_the_format_the_command_prints(lab: Lab, capsys: pytest.CaptureFixture[str]) -> None:
    reachable(lab)
    _, shown, _ = run(capsys, "results", "format")
    _, out, _ = run(capsys, "results", "preview", SWAP)
    for key in json.loads(out):
        assert f"| `{key}` |" in shown, f"the format does not name `{key}`"


@pytest.mark.parametrize("words", [["results"], ["results", "preview"], ["results", "preview", "a", "b"], ["results", "send", "x"],
                                    ["results", "format", "x"], ["results", "preview", "--json"]])
def test_a_wrong_line_is_one_line_with_the_usage_and_exit_2(capsys: pytest.CaptureFixture[str], words: list[str]) -> None:
    code, out, err = run(capsys, *words)
    assert (code, out) == (2, "")
    assert err == ("poisson results: preview NAME, format, or write --hunt NAME --to FOLDER. "
                   "usage: poisson results preview NAME | poisson results format | poisson results write --hunt NAME --to FOLDER\n")


def test_the_help_names_both_and_says_nothing_is_sent(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "results", "--help")
    assert code == 0 and out.startswith("poisson results preview NAME | poisson results format | poisson results write --hunt NAME --to FOLDER\n")
    assert "Nothing is sent" in out and "/api/v1/results/format.html" in out
    code, whole, _ = run(capsys, "--help")
    assert "poisson results preview NAME\n" in whole and "poisson results format\n" in whole


def test_the_readme_points_to_both_commands_as_the_help_writes_them() -> None:
    readme = (Path(__file__).resolve().parents[2] / "README.md").read_text(encoding="utf-8")
    assert "poisson results preview NAME" in readme and "poisson results format" in readme
