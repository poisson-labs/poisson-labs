"""A hosts list changed by `deploy` is in force when `deploy` returns.

These tests deploy, deploy again with another answer to the hosts question, and read the list
the running edge container holds, without stopping or starting anything themselves: a host
taken off the list is closed, a host put on it is open. The fake Docker gives a container its
mounted file as Docker does (`fake_docker.py`); the same change against real containers,
probed through the proxy, is in `test_f14_running.py`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import f14_support as s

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
