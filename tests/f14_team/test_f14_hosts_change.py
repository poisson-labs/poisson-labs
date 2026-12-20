"""A hosts list changed by `deploy` is in force when `deploy` returns.

These tests deploy, deploy again with another answer to the hosts question, and read the list
the running edge container holds, without stopping or starting anything themselves: a host
taken off the list is closed, a host put on it is open. The fake Docker gives a container its
mounted file as Docker does (`fake_docker.py`); the same change against real containers,
probed through the proxy, is in `test_f14_running.py`.

The second half holds a list changed by hand, either way a person may do it. A new file put in
the old one's place (an editor's save, `mv`) leaves the edge reading the old file. A file
written in place is read by the edge at once for new tunnels, and the tunnels it had open stay
open. `deploy`, `start` and `upgrade` each restart the edge for both, whatever else they find
to do; `deploy --files-only`, which restarts nothing, prints the line that does.
"""

from __future__ import annotations

import calendar
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

import f14_support as s
import pytest

FIRST = "pypi.org, files.pythonhosted.org, first.example.test"
EDGE = "poisson-team-edge"


def setup(tmp: Path, fakes: Any) -> tuple[s.FakeDocker, Path, Path]:
    fake = fakes()
    repo = s.checkout(tmp / "home" / "ops" / s.SYSTEM)
    return fake, repo, tmp / "srv" / "poisson-team"


def again(folder: Path, fake: s.FakeDocker, hosts: str | None, *args: str, **more: Any) -> tuple[s.Term, int]:
    """Deploy again, keeping every answer but the hosts."""
    answers = s.Answers(folder, [], name=None, address=None, port=None, https=None, passphrase=None, cap=None, hosts=hosts)
    return s.deploy(folder, fake, answers, *args, **more)


def edge_holds(fake: s.FakeDocker) -> list[str]:
    """The hosts list as the running edge container reads it."""
    mounted = fake.state / f"mounted-{EDGE}-egress.txt"
    return mounted.read_text().split()


def restarts(fake: s.FakeDocker) -> list[list[str]]:
    return [c for c in fake.commands() if c[:1] == ["compose"] and "restart" in c]


def test_a_host_taken_off_the_list_by_deploy_is_closed_when_deploy_returns(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    assert code == 0, term.transcript[-2000:]
    assert "first.example.test" in edge_holds(fake)
    term, code = again(folder, fake, "pypi.org, files.pythonhosted.org")
    assert code == 0, term.transcript[-2000:]
    assert (folder / "egress.txt").read_text().split() == ["pypi.org", "files.pythonhosted.org"]
    assert edge_holds(fake) == ["pypi.org", "files.pythonhosted.org"], "the running edge does not hold the list as written"


def test_a_host_put_on_the_list_by_deploy_is_open_when_deploy_returns(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts="pypi.org"))
    term, code = again(folder, fake, "pypi.org, second.example.test")
    assert code == 0, term.transcript[-2000:]
    assert edge_holds(fake) == ["pypi.org", "second.example.test"], "the running edge does not hold the list as written"


def test_only_the_edge_is_restarted_and_deploy_says_so(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    assert restarts(fake) == [], "a first deploy starts the containers with the list and restarts nothing"
    term, code = again(folder, fake, "pypi.org")
    assert code == 0
    done = restarts(fake)
    assert len(done) == 1 and done[0][-2:] == ["restart", "edge"], f"one restart, of the edge alone: {done}"
    said = " ".join(term.transcript.split())
    assert "The edge container was restarted" in said and "in force" in said


def test_a_deploy_that_changes_something_else_restarts_nothing(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    answers = s.Answers(folder, [], name=None, address=None, port=None, https=None, passphrase=None, cap="55.00", hosts=None)
    term, code = s.deploy(folder, fake, answers)
    assert code == 0, term.transcript[-2000:]
    assert restarts(fake) == [] and edge_holds(fake) == FIRST.split(", ")


def test_a_list_the_edge_cannot_be_given_ends_deploy_with_exit_1_and_the_list_it_still_holds(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    fake.set(restart_fails=True)
    term, code = again(folder, fake, "pypi.org")
    said = " ".join(term.transcript.split())
    assert code == 1, "the list on disk is not the list in force, and deploy must not end as if it were"
    assert "is not in force" in said and "first.example.test" in said, said[-600:]
    assert "Open https://" not in said


def test_a_list_changed_by_hand_is_put_in_force_by_running_deploy_again(tmp_path: Path, fakes: Any) -> None:
    """Deploy with every answer kept writes nothing, and still gives the edge the list that is
    on disk."""
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    saved = folder / "egress.txt.saved"
    saved.write_text("pypi.org\n")
    saved.replace(folder / "egress.txt")
    assert "first.example.test" in edge_holds(fake)
    term = s.Term(s.team_command("deploy", "--folder", str(folder)), env=fake.environ())
    try:
        for _ in range(9):
            term.expect(re.compile(r"(?m)[^\n]*: $"), 120)
            term.line("")
        code = term.wait(s.HEALTH_SECONDS + 120)
    finally:
        term.close()
    said = " ".join(term.transcript.split())
    assert code == 0, term.transcript[-2000:]
    assert edge_holds(fake) == ["pypi.org"]
    assert "nothing was restarted" not in said and "The edge container was restarted" in said


def test_start_puts_a_list_changed_by_hand_in_force(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    saved = folder / "egress.txt.saved"
    saved.write_text("pypi.org\n")
    saved.replace(folder / "egress.txt")
    term = s.Term(s.team_command("start", "--folder", str(folder)), env=fake.environ())
    try:
        code = term.wait(s.HEALTH_SECONDS + 120)
    finally:
        term.close()
    assert code == 0, term.transcript[-2000:]
    assert edge_holds(fake) == ["pypi.org"]


def test_files_only_names_the_restart_when_the_list_changes(tmp_path: Path, fakes: Any) -> None:
    """Without the socket deploy starts and restarts nothing: it prints the line that does."""
    fake, repo, folder = setup(tmp_path, fakes)
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST), "--files-only")
    assert code == 0 and "restart edge" not in term.transcript, "a first deploy has no running edge to restart"
    term, code = again(folder, fake, "pypi.org", "--files-only")
    assert code == 0, term.transcript[-2000:]
    said = " ".join(term.transcript.split())
    assert f"docker compose -p poisson-team -f {folder}/compose.yaml restart edge" in said
    assert restarts(fake) == []


# ---------------------------------------------------------------- a list changed by hand, in every verb


def by_rename(folder: Path, text: str) -> None:
    """A new file in the old one's place: the running edge goes on reading the old one."""
    saved = folder / "egress.txt.saved"
    saved.write_text(text)
    saved.replace(folder / "egress.txt")


def in_place(folder: Path, text: str) -> None:
    """The same file written again: the running edge reads it at the next tunnel asked for."""
    with open(folder / "egress.txt", "r+") as out:
        out.seek(0)
        out.write(text)
        out.truncate()


def kept(folder: Path, fake: s.FakeDocker, *args: str) -> tuple[str, int]:
    """Deploy with every answer kept: nine empty lines, and no `[y/N]` line to answer."""
    term = s.Term(s.team_command("deploy", "--folder", str(folder), *args), env=fake.environ())
    try:
        for _ in range(9):
            term.expect(re.compile(r"(?m)[^\n]*: $"), 120)
            term.line("")
        code = term.wait(s.HEALTH_SECONDS + 120)
    finally:
        term.close()
    return " ".join(term.transcript.split()), code


def started_by_hand(tmp: Path, fakes: Any) -> tuple[s.FakeDocker, Path]:
    """A team whose files `deploy --files-only` wrote and whose containers the printed compose
    line started: the team that runs `--files-only` again and is asked nothing to write."""
    fake, repo, folder = setup(tmp, fakes)
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST), "--files-only")
    assert code == 0, term.transcript[-2000:]
    line = ["docker", "compose", "-p", "poisson-team", "-f", str(folder / "compose.yaml"), "up", "-d"]
    assert " ".join(line) in " ".join(term.transcript.split())
    subprocess.run(line, env=fake.environ(), check=True)
    assert edge_holds(fake) == FIRST.split(", ")
    return fake, folder


def verb(folder: Path, fake: s.FakeDocker, word: str, *args: str) -> tuple[str, int]:
    term = s.Term(s.team_command(word, "--folder", str(folder), *args), env=fake.environ())
    try:
        code = term.wait(s.HEALTH_SECONDS + 120)
    finally:
        term.close()
    return " ".join(term.transcript.split()), code


def restart_line(folder: Path) -> str:
    return f"docker compose -p poisson-team -f {folder}/compose.yaml restart edge"


def edge_restarts(fake: s.FakeDocker) -> int:
    done = restarts(fake)
    assert all(c[-2:] == ["restart", "edge"] for c in done), f"something other than the edge was restarted: {done}"
    return len(done)


def test_files_only_with_every_answer_kept_names_the_restart_when_the_edge_holds_another_list(tmp_path: Path, fakes: Any) -> None:
    fake, folder = started_by_hand(tmp_path, fakes)
    by_rename(folder, "pypi.org\n")
    said, code = kept(folder, fake, "--files-only")
    assert code == 0, said[-2000:]
    assert restart_line(folder) in said, "the edge holds a list that is not the file, and deploy named no restart"
    assert "nothing changed" not in said, "the list in force is not the list on disk, and deploy said nothing changed"
    assert restarts(fake) == [], "--files-only restarts nothing itself"
    assert "first.example.test" in edge_holds(fake)


def test_files_only_that_writes_another_change_names_the_restart_for_a_list_changed_by_hand(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    by_rename(folder, "pypi.org\n")
    answers = s.Answers(folder, [], name=None, address=None, port=None, https=None, passphrase=None, cap="55.00", hosts=None)
    term, code = s.deploy(folder, fake, answers, "--files-only")
    assert code == 0, term.transcript[-2000:]
    assert restart_line(folder) in " ".join(term.transcript.split())
    assert restarts(fake) == []


def test_files_only_with_nothing_changed_and_the_edge_holding_the_list_names_no_restart(tmp_path: Path, fakes: Any) -> None:
    fake, folder = started_by_hand(tmp_path, fakes)
    said, code = kept(folder, fake, "--files-only")
    assert code == 0 and s.ALREADY in said, said[-2000:]
    assert "restart edge" not in said and restarts(fake) == []


def test_files_only_without_the_socket_cannot_read_the_edge_and_prints_the_restart_line_to_use(tmp_path: Path, fakes: Any) -> None:
    """Without the socket deploy cannot tell which list a running edge holds, so on a team that
    is already deployed it always prints the line, and asks Docker nothing."""
    fake, folder = started_by_hand(tmp_path, fakes)
    by_rename(folder, "pypi.org\n")
    fake.remove_socket()
    asked = len(fake.commands())
    said, code = kept(folder, fake, "--files-only")
    assert code == 0, said[-2000:]
    assert restart_line(folder) in said
    assert "nothing was restarted" in said, "no file changed, and deploy says it restarted nothing"
    assert len(fake.commands()) == asked, "without the socket Docker is not asked"


@pytest.mark.parametrize("change", [by_rename, in_place])
def test_upgrade_on_the_tag_the_folder_is_on_puts_a_list_changed_by_hand_in_force(tmp_path: Path, fakes: Any, change: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    change(folder, "pypi.org\n")
    said, code = verb(folder, fake, "upgrade")
    assert code == 0, said[-2000:]
    assert edge_holds(fake) == ["pypi.org"], "upgrade returned with the edge holding another list"
    assert edge_restarts(fake) == 1, "the edge was not restarted: the tunnels it had open stay open"
    assert "The edge container was restarted" in said and "in force" in said
    assert "nothing was changed" not in said


def test_upgrade_on_the_tag_the_folder_is_on_with_the_list_in_force_changes_nothing(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    started = len(fake.started())
    said, code = verb(folder, fake, "upgrade")
    assert code == 0 and "nothing was changed" in said, said[-2000:]
    assert len(fake.started()) == started, "nothing is started or restarted"


def test_upgrade_on_the_same_tag_that_cannot_give_the_edge_the_list_ends_with_exit_1(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    by_rename(folder, "pypi.org\n")
    fake.set(restart_fails=True)
    said, code = verb(folder, fake, "upgrade")
    assert code == 1, "the list on disk is not the list in force, and upgrade must not end as if it were"
    assert "is not in force" in said and "first.example.test" in said, said[-600:]


@pytest.mark.parametrize("word", ["deploy", "start"])
def test_a_list_edited_in_place_restarts_the_edge_so_the_tunnels_it_had_open_end(tmp_path: Path, fakes: Any, word: str) -> None:
    """The edge reads an edit made in place at once, so the list it holds is already the file's:
    only its start, older than the file, says the tunnels opened under the old list are still
    open."""
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    in_place(folder, "pypi.org\n")
    assert edge_holds(fake) == ["pypi.org"], "an edit made in place is read by the running edge"
    said, code = kept(folder, fake) if word == "deploy" else verb(folder, fake, word)
    assert code == 0, said[-2000:]
    assert edge_restarts(fake) == 1, "the edge was not restarted: the tunnels it had open stay open"
    assert "The edge container was restarted" in said and "tunnels that were open are closed" in said
    assert edge_holds(fake) == ["pypi.org"]
    # Once restarted, the edge is newer than the file: the next deploy has nothing to do.
    said, code = kept(folder, fake)
    assert code == 0 and s.ALREADY in said, said[-2000:]
    assert edge_restarts(fake) == 1, "an edge started after the edit was restarted again"


def test_files_only_names_the_restart_for_a_list_edited_in_place(tmp_path: Path, fakes: Any) -> None:
    fake, folder = started_by_hand(tmp_path, fakes)
    in_place(folder, "pypi.org\n")
    said, code = kept(folder, fake, "--files-only")
    assert code == 0, said[-2000:]
    assert restart_line(folder) in said and "nothing changed" not in said
    assert restarts(fake) == []


def test_a_list_edited_while_the_containers_are_stopped_needs_no_restart_after_start(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    said, code = verb(folder, fake, "stop")
    assert code == 0, said[-2000:]
    in_place(folder, "pypi.org\n")
    said, code = verb(folder, fake, "start")
    assert code == 0, said[-2000:]
    assert edge_holds(fake) == ["pypi.org"] and restarts(fake) == [], "an edge started after the edit holds it, with no tunnel to end"


def edge_started_ns(fake: s.FakeDocker) -> int:
    """When the running edge container started, as Docker gives it, in nanoseconds."""
    done = subprocess.run(["docker", "inspect", "--format", "{{.State.StartedAt}}", EDGE], env=fake.environ(),
                          capture_output=True, text=True, check=True)
    found = re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?Z", done.stdout.strip())
    assert found is not None, done.stdout
    seconds = calendar.timegm(time.strptime(found.group(1), "%Y-%m-%dT%H:%M:%S"))
    return seconds * 10**9 + int((found.group(2) or "").ljust(9, "0"))


@pytest.mark.parametrize("when", ["its-old-time", "the-edges-start"])
def test_a_list_edited_in_place_with_a_modification_time_not_after_the_edges_start_restarts_the_edge(
        tmp_path: Path, fakes: Any, when: str) -> None:
    """A copy that keeps its source's time (`cp -p`, `rsync -t --inplace`) writes the file in
    place with a modification time older than the edge's start, and an edit can land in the
    same instant as that start where times are kept to the second. Neither leaves the edit
    unseen: the file's change time, which no write sets back, is newer, and the edge is
    restarted so the tunnels it had open end."""
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    path = folder / "egress.txt"
    before = path.stat()
    started = edge_started_ns(fake)
    in_place(folder, "pypi.org\n")
    kept_time = before.st_mtime_ns if when == "its-old-time" else started
    os.utime(path, ns=(before.st_atime_ns, kept_time))
    assert path.stat().st_mtime_ns <= started, "the file's modification time is not after the edge's start"
    said, code = kept(folder, fake)
    assert code == 0, said[-2000:]
    assert edge_restarts(fake) == 1, "the edge was not restarted: the tunnels it had open stay open"
    assert "The edge container was restarted" in said and "tunnels that were open are closed" in said
    assert edge_holds(fake) == ["pypi.org"]
    said, code = kept(folder, fake)
    assert code == 0 and s.ALREADY in said, said[-2000:]
    assert edge_restarts(fake) == 1, "an edge started after the edit was restarted again"


# ---------------------------------------------------------------- after a normal deploy, and a restart that is checked


def test_files_only_after_a_normal_deploy_writes_nothing_and_names_the_restart(tmp_path: Path, fakes: Any) -> None:
    """A team deployed with the socket records its image by digest. `--files-only` with every
    answer kept, after a hand edit of the list, keeps that digest, so it has nothing to write
    and asks nothing: it prints the restart line that puts the list in force."""
    fake, repo, folder = setup(tmp_path, fakes)
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    assert code == 0, term.transcript[-2000:]
    before = {name: (folder / name).read_text() for name in ("team.toml", "compose.yaml")}
    assert '"sha256:' in before["team.toml"], "a deploy with the socket records the image's digest"
    by_rename(folder, "pypi.org\n")
    term = s.Term(s.team_command("deploy", "--folder", str(folder), "--files-only"), env=fake.environ())
    try:
        for _ in range(9):
            term.expect(re.compile(r"(?m)[^\n]*: $"), 120)
            term.line("")
        said = term.expect(re.compile(r"Write it\? \[y/N\]|restart edge"), 120).group(0)
        if said.startswith("Write"):
            term.line("")
        code = term.wait(120)
    finally:
        term.close()
    out = " ".join(term.transcript.split())
    assert not said.startswith("Write"), f"--files-only asked to write files a normal deploy wrote: {out[-2000:]}"
    assert code == 0 and restart_line(folder) in out, out[-2000:]
    assert {name: (folder / name).read_text() for name in ("team.toml", "compose.yaml")} == before
    assert restarts(fake) == []


def edge_started(fake: s.FakeDocker) -> str:
    return json.loads((fake.state / "containers.json").read_text())[EDGE]["started_at"]


def test_the_edge_is_restarted_under_the_project_its_containers_run_in(tmp_path: Path, fakes: Any) -> None:
    """Containers started with `docker compose up -d` in the team folder run under the folder's
    own name as their compose project. A restart under another project restarts nothing, so the
    edge is restarted under the project it runs in, and only a new start time says it was."""
    fake, repo, _ = setup(tmp_path, fakes)
    folder = tmp_path / "srv" / "my-team"
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST), "--files-only")
    assert code == 0, term.transcript[-2000:]
    subprocess.run(["docker", "compose", "-f", str(folder / "compose.yaml"), "up", "-d"], env=fake.environ(), check=True)
    started = edge_started(fake)
    in_place(folder, "pypi.org\n")
    said, code = verb(folder, fake, "start")
    assert code == 0, said[-2000:]
    assert edge_started(fake) != started, "the edge was not restarted: the tunnels it had open stay open"
    assert "The edge container was restarted" in said and "tunnels that were open are closed" in said


def test_a_restart_that_restarts_nothing_is_not_said_to_have_closed_the_tunnels(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    in_place(folder, "pypi.org\n")
    fake.set(restart_noop=True)
    said, code = verb(folder, fake, "start")
    assert code == 1, said[-2000:]
    assert "was restarted" not in said and "is not in force" in said, said[-2000:]


def test_an_edge_whose_start_time_cannot_be_read_counts_as_behind(tmp_path: Path, fakes: Any) -> None:
    """With the lists equal, only the edge's start time says whether tunnels from before an edit
    are open. When it cannot be read, the edge is taken as behind, and a restart that cannot be
    seen to have happened ends the command with exit 1."""
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    held = json.loads((fake.state / "containers.json").read_text())
    held[EDGE]["started_unreadable"] = True
    (fake.state / "containers.json").write_text(json.dumps(held))
    said, code = verb(folder, fake, "start")
    assert edge_restarts(fake) == 1, "an edge whose start time cannot be read was not restarted"
    assert code == 1 and "is not in force" in said, said[-2000:]


def test_a_restart_counts_only_when_the_edge_starts_after_the_file_changed(tmp_path: Path, fakes: Any) -> None:
    """The edge's start time before the restart could not be read, and the restart did nothing:
    the start read afterwards is the old one, from before the edit. That is no restart, and the
    command says the list is not in force."""
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST))
    in_place(folder, "pypi.org\n")
    held = json.loads((fake.state / "containers.json").read_text())
    held[EDGE]["started_unreadable_reads"] = 2           # edge_behind's read, and the read before the restart
    (fake.state / "containers.json").write_text(json.dumps(held))
    fake.set(restart_noop=True)
    said, code = verb(folder, fake, "start")
    assert code == 1, said[-2000:]
    assert "was restarted" not in said and "is not in force" in said, said[-2000:]


def test_files_only_names_the_restart_under_the_project_the_edge_runs_in(tmp_path: Path, fakes: Any) -> None:
    """Containers started with `docker compose up -d` in the team folder run under the folder's
    name. With the socket, `--files-only` that changes the hosts list prints the restart line
    under that project, the one that restarts the edge."""
    fake, repo, _ = setup(tmp_path, fakes)
    folder = tmp_path / "srv" / "my-team"
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo], hosts=FIRST), "--files-only")
    assert code == 0, term.transcript[-2000:]
    subprocess.run(["docker", "compose", "-f", str(folder / "compose.yaml"), "up", "-d"], env=fake.environ(), check=True)
    term, code = again(folder, fake, "pypi.org", "--files-only")
    assert code == 0, term.transcript[-2000:]
    said = " ".join(term.transcript.split())
    assert f"docker compose -p my-team -f {folder}/compose.yaml restart edge" in said, said[-2000:]
    assert f"-p poisson-team -f {folder}/compose.yaml restart edge" not in said, said[-2000:]


def test_files_only_without_the_socket_says_which_project_its_restart_line_names(tmp_path: Path, fakes: Any) -> None:
    """Without the socket the project the edge runs in cannot be read: the line names
    `poisson-team`, the project deploy starts the containers under, and says so."""
    fake, folder = started_by_hand(tmp_path, fakes)
    in_place(folder, "pypi.org\n")
    fake.remove_socket()
    said, code = kept(folder, fake, "--files-only")
    assert code == 0, said[-2000:]
    assert restart_line(folder) in said and "started under another project" in said, said[-2000:]

