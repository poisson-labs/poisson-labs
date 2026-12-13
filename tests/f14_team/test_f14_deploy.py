"""The one command (TC.1 to TC.8, and the halves of TC.4, TC.5, TC.15, TC.24, TC.35,
TC.36, TC.46, TC.47 and TC.50 that are read from the files deploy writes).

Deploy runs here as `python -m poisson_team deploy --folder FOLDER`, in a pseudo-terminal, with
the `docker` command and socket faked (`fake_docker.py`). The image's own
commands that deploy runs with `docker run` run on this machine, so a checkout is read as the
image reads it. compose.yaml is read through `docker compose config --format json`, so the
Docker CLI with its Compose plugin must be on PATH; no daemon is asked.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import tomllib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import f14_support as s
import pytest

QUESTION_OR_CONFIRM = re.compile(r"(?m)[^\n]*(?:: |\[y/N\] ?)$")


def start(fake: s.FakeDocker, folder: Path, *args: str, tty: bool = True) -> s.Term:
    return s.Term(s.team_command("deploy", "--folder", str(folder), *args), env=fake.environ(), tty=tty)


def next_question(term: s.Term, timeout: float = 120) -> tuple[str, str | None, str]:
    line = term.expect(QUESTION_OR_CONFIRM, timeout).group(0)
    if s.YES_NO in line:
        return "confirm", None, line
    parsed = s.PROMPT.match(line)
    assert parsed, f"not a question line: {line!r}"
    words = parsed.group("words")
    which = "again" if re.match(r"(?i)^\s*again\s*$", words) else s.which_question(words)
    return which, parsed.group("default"), line


def compose(folder: Path) -> dict[str, Any]:
    docker = shutil.which("docker")
    assert docker, "the Docker CLI with its Compose plugin must be on PATH to read compose.yaml"
    done = subprocess.run([docker, "compose", "-f", str(folder / "compose.yaml"), "config", "--format", "json", "--no-interpolate"],
                          capture_output=True, text=True, timeout=60, env={k: v for k, v in os.environ.items() if not k.startswith("DOCKER_HOST")})
    assert done.returncode == 0, f"compose.yaml does not read as a Compose file:\n{done.stderr}"
    return json.loads(done.stdout)


def env_of(service: dict[str, Any]) -> dict[str, str]:
    env = service.get("environment") or {}
    if isinstance(env, list):
        env = dict(item.split("=", 1) for item in env)
    return {k: "" if v is None else str(v) for k, v in env.items()}


def port_state(port: int) -> str:
    """Whether this user can bind `port` here: "free"; "held", when another socket has it; or
    "refused", when the system refuses this user a port that low (Linux, below 1024, for a user
    that is not root) and no listener answers on it."""
    try:
        with socket.socket() as one:
            one.bind(("0.0.0.0", port))
        return "free"
    except PermissionError:
        pass
    except OSError:
        return "held"
    try:
        socket.create_connection(("127.0.0.1", port), timeout=2).close()
        return "held"
    except OSError:
        return "refused"


def port_free(port: int) -> bool:
    return port_state(port) == "free"


def held_port() -> socket.socket:
    one = socket.socket()
    one.bind(("0.0.0.0", 0))
    one.listen(1)
    return one


def setup(tmp: Path, fakes: Any, **fake_options: Any) -> tuple[s.FakeDocker, Path, Path]:
    fake = fakes(**fake_options)
    repo = s.checkout(tmp / "home" / "ops" / s.SYSTEM)
    return fake, repo, tmp / "srv" / "poisson-team"


# ---------------------------------------------------------------- TC.1

def test_tc1_deploy_asks_the_nine_questions_in_order_each_one_line_with_its_default(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes, host_name="Lab-Host-1")
    term = start(fake, folder)
    try:
        asked = s.Answers(folder, [repo]).run(term)
        before_yes = s.tree(tmp_path / "srv") if (tmp_path / "srv").exists() else {}
        term.line("n")
        assert term.wait() == 0
    finally:
        term.close()
    order = [which for which, _, _ in asked]
    assert order == ["name", "address", "port", "https", "passphrase", "again", "checkout", "checkout", "key", "hosts", "cap",
                     "confirm"], order
    default = {which: d for which, d, _ in asked}
    assert default["name"] == "lab-host-1", "question 1's default is the server's host name as a slug"
    assert default["address"] == "Lab-Host-1", "question 2's default is the server's host name"
    assert default["port"] == ("443" if port_free(443) else "8443"), "question 3: 443 when free, else 8443"
    assert default["https"] == "1"
    assert default["passphrase"], "question 5 has a default: one is made"
    assert default["key"] == "skip", "question 7's default is skip"
    assert default["hosts"] == ", ".join(s.PACKAGE_HOSTS), "question 8: the package index, the key names give no model host"
    assert default["cap"] is None, "question 9 has no default: it must be typed"
    for which, _, line in asked[:-1]:
        assert "\n" not in line.rstrip("\n"), f"question {which} is more than one line"
    assert not any(kind == "file" for kind, _, _ in before_yes.values()), f"deploy wrote before a typed y: {sorted(before_yes)}"


def test_tc1_question_7_asks_each_key_name_the_systems_need(tmp_path: Path, fakes: Any, labs: Any) -> None:
    """The key names are the ones O5 would list (question 7): for the contract fixture's
    `poisson.toml`, F0's O5 names them."""
    fake, repo, folder = setup(tmp_path, fakes)
    expected = sorted(k["name"] for k in labs().api.get("/keys").must_be(200).json["keys"])
    term = start(fake, folder)
    try:
        asked = s.Answers(folder, [repo]).run(term)
        term.line("n")
        term.wait()
    finally:
        term.close()
    key_lines = [line for which, _, line in asked if which == "key"]
    assert sorted(name for name in expected if any(name in line for line in key_lines)) == expected
    assert len(key_lines) == len(expected), key_lines


def test_tc1_question_8_offers_the_model_hosts_the_key_names_point_to(tmp_path: Path, fakes: Any) -> None:
    fake = fakes()
    one = s.checkout(tmp_path / "home" / "ops" / "shop-agent", name="shop-agent", key_env="OPENAI_API_KEY")
    two = s.checkout(tmp_path / "home" / "ops" / "mail-agent", name="mail-agent", key_env="ANTHROPIC_API_KEY")
    folder = tmp_path / "srv" / "poisson-team"
    term = start(fake, folder)
    try:
        asked = s.Answers(folder, [one, two]).run(term)
        term.line("n")
        term.wait()
    finally:
        term.close()
    hosts = next(d for which, d, _ in asked if which == "hosts")
    assert hosts is not None
    listed = hosts.split(", ")
    for host in ("api.openai.com", "api.anthropic.com", *s.PACKAGE_HOSTS):
        assert host in listed, f"{host} is not offered: {hosts!r}"


# ---------------------------------------------------------------- TC.2

@pytest.mark.parametrize("typed", ["", "n", "N", "yes", "ok", None], ids=["enter", "n", "N", "yes", "ok", "end-of-input"])
def test_tc2_only_y_writes(tmp_path: Path, fakes: Any, typed: str | None) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    term = start(fake, folder)
    try:
        s.Answers(folder, [repo]).run(term)
        if typed is None:
            term.end_input()
        else:
            term.line(typed)
        code = term.wait()
    finally:
        term.close()
    assert code == 0
    assert s.NOTHING_WRITTEN in term.transcript
    written = [rel for rel, (kind, _, _) in s.tree(tmp_path / "srv").items() if kind == "file"] if (tmp_path / "srv").exists() else []
    assert written == [], written
    assert fake.started() == [], "nothing is started when nothing is written"


def test_tc2_standard_input_not_a_terminal_prints_the_same_writes_nothing_exit_2(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    term = start(fake, folder, tty=False)
    try:
        s.Answers(folder, [repo]).run(term)
        term.line("y")
        code = term.wait()
    finally:
        term.close()
    assert code == 2
    assert s.cap_in_words("40.00") in term.transcript, "the same screen is printed: the cap in words"
    assert "team.toml" in term.transcript and "compose.yaml" in term.transcript and "egress.txt" in term.transcript
    assert s.NOTHING_WRITTEN in term.transcript
    written = [rel for rel, (kind, _, _) in s.tree(tmp_path / "srv").items() if kind == "file"] if (tmp_path / "srv").exists() else []
    assert written == []


def test_tc2_the_screen_before_the_question_shows_the_three_files_as_diffs_and_the_cap(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    term = start(fake, folder)
    try:
        s.Answers(folder, [repo], cap="40").run(term)
        screen = term.transcript
        term.line("n")
        term.wait()
    finally:
        term.close()
    for name in ("team.toml", "compose.yaml", "egress.txt"):
        assert re.search(rf"(?m)^\+\+\+ \S*{re.escape(name)}", screen), f"{name} is not shown as a unified diff"
    assert re.search(r"(?m)^--- /dev/null", screen), "the first time, each file is a diff against nothing"
    assert s.cap_in_words("40") in screen
    assert re.search(r"(?m)^\+pypi\.org$", screen) and re.search(r"(?m)^\+files\.pythonhosted\.org$", screen)
    assert "Write and start it? [y/N]" in screen


# ---------------------------------------------------------------- TC.3

def test_tc3_after_y_exactly_the_written_paths_exist_with_their_modes(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    marker = "sk-" + "proj-F14KEYMARKERa1b2c3d4e5f6"
    (folder / "import").mkdir(parents=True)
    (folder / "import" / "model-key").write_text(marker + "\n")
    host_before = s.tree(tmp_path, skip=("srv", "fake0"))
    repo_before = s.tree(repo)
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo], keys={"CS_AGENTS_MODEL_KEY": "model-key"}), "--files-only")
    assert code == 0, term.transcript[-2000:]
    found = {rel: mode for rel, (kind, mode, _) in s.tree(folder, skip=("import",)).items()}
    expected = dict(s.WRITTEN)
    expected.update({"data/keys/CS_AGENTS_MODEL_KEY": 0o600})
    for rel, mode in expected.items():
        assert rel in found, f"{rel} was not written"
        assert found[rel] == mode, f"{rel} has mode {oct(found[rel])}, not {oct(mode)}"
    folders = {"data", "data/tls", "data/gate", "data/keys"}
    extra = sorted(set(found) - set(expected) - folders)
    assert extra == [], f"deploy wrote what the team folder's list does not hold: {extra}"
    assert (folder / "data").stat().st_uid == repo.stat().st_uid, "data/ is owned by the checkouts' owner"
    assert s.tree(repo) == repo_before, "deploy wrote into a checkout"
    assert s.tree(tmp_path, skip=("srv", "fake0")) == host_before, "deploy changed this machine outside the team folder"
    assert (folder / "import" / "model-key").read_text() == marker + "\n", "deploy never deletes the file in import/, it says to"
    assert "model-key" in term.transcript and marker not in term.transcript


def test_tc3_the_files_hold_what_section_3_3_says(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo]))
    assert code in (0, 1), term.transcript[-2000:]
    team_toml = (folder / "team.toml").read_text()
    tomllib.loads(team_toml)
    for value in (s.TEAM_NAME, s.ADDRESS, "8443", str(repo), s.SYSTEM, "40.00", s.IMAGE_TAG):
        assert value in team_toml, f"team.toml does not hold {value!r}"
    import fake_docker
    assert fake_docker.image_id(s.IMAGE_TAG).split(":", 1)[1] in team_toml, "team.toml holds the image's digest"
    assert s.PASSPHRASE not in team_toml
    assert json.loads((folder / "data" / "version.json").read_text()) == {"schema": s.DATA_SCHEMA, "written_by": s.IMAGE_TAG}
    login = json.loads((folder / "data" / "gate" / "login.json").read_text())
    assert set(login) == {"schema", "scrypt", "epoch", "set_at"} and login["schema"] == s.LOGIN_SCHEMA
    assert {k: login["scrypt"][k] for k in ("n", "r", "p")} == s.SCRYPT and {"salt", "hash"} <= set(login["scrypt"])
    assert len((folder / "data" / "gate" / "secret").read_bytes()) == 32
    hosts = (folder / "egress.txt").read_text().splitlines()
    assert hosts == list(s.PACKAGE_HOSTS), hosts


# ---------------------------------------------------------------- TC.4 (the half with no image)

def test_tc4_health_not_reached_in_120_seconds_prints_the_last_20_log_lines_exit_1_files_kept(tmp_path: Path, fakes: Any) -> None:
    import fake_docker
    fake, repo, folder = setup(tmp_path, fakes, health="starting")
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo]))
    assert code == 1, term.transcript[-2000:]
    shown = [line for line in fake_docker.LOG_LINES if re.search(rf"(?m){line}$", term.transcript)]
    assert shown == fake_docker.LOG_LINES[-20:], f"not the log's last 20 lines: {shown}"
    assert (folder / "team.toml").exists() and (folder / "compose.yaml").exists(), "the files stay"
    up = [c for c in fake.commands() if c[:1] == ["compose"] and "up" in c]
    assert up and "-p" in up[0] and "poisson-team" in up[0] and "-d" in up[0], f"started as project poisson-team: {up}"
    line = " ".join(up[0])
    assert line in term.transcript.replace("docker ", "", 1) or f"docker {line}" in term.transcript, "the compose line is shown first"


# ---------------------------------------------------------------- TC.5 (the files and the output)

def test_tc5_no_key_value_or_typed_passphrase_in_the_output_or_the_files(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    marker = "sk-" + "ant-api03-F14KEYMARKERz9y8x7w6v5"
    (folder / "import").mkdir(parents=True)
    (folder / "import" / "k").write_text(marker)
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo], keys={"CS_AGENTS_MODEL_KEY": "k"}), "--files-only")
    assert code == 0
    assert marker not in term.transcript and s.PASSPHRASE not in term.transcript
    for name in ("team.toml", "compose.yaml", "egress.txt"):
        text = (folder / name).read_text()
        assert marker not in text and s.PASSPHRASE not in text, name
    assert s.holds_bytes(folder, marker.encode(), skip=("import",)) == ["data/keys/CS_AGENTS_MODEL_KEY"]
    assert s.holds_bytes(folder, s.PASSPHRASE.encode()) == []
    for argv in fake.commands():
        assert marker not in " ".join(argv) and s.PASSPHRASE not in " ".join(argv), f"a secret on a command line: {argv}"
    lab = compose(folder)["services"]["lab"]
    assert all(marker not in v for v in env_of(lab).values()), "a key is passed as an environment variable"


def test_tc5_a_made_passphrase_is_printed_once_and_is_in_no_file(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo], passphrase=None), "--files-only")
    assert code == 0
    found = s.MAKE_PASSPHRASE.findall(term.transcript)
    assert len(found) == 1, f"a made passphrase is shown once: {found}"
    made = found[0]
    assert s.holds_bytes(folder, made.encode()) == []
    assert s.scrypt_matches(json.loads((folder / "data" / "gate" / "login.json").read_text()), made)
    assert all(made not in " ".join(c) for c in fake.commands())


# ---------------------------------------------------------------- TC.6

REFUSALS: dict[str, list[str]] = {
    "name": ["Example Team", "-team", "team-", "a--b", "Team"],
    "address": ["https://lab.example.internal", "lab.example.internal/lab", "http://10.0.0.5"],
    "port": ["0", "65536", "-1", "eighty"],
    "passphrase": ["fifteen-chars-x"],
    "checkout": ["/no/such/folder"],
    "key": ["empty-file", "not-there"],
    "hosts": ["poissonlabs.ai", "cloud.poissonlabs.ai", "pypi.org, CLOUD.PoissonLabs.ai", "https://api.openai.com",
              "api.openai.com/v1", "*.example.com"],
    "cap": ["forty", "0", "0.00", "-5", "1e3", "5.1234567", "$40"],
}


class Driver:
    """Answers deploy's questions one at a time, and keeps what deploy printed between an answer
    and the next question: the echo of the answer itself is the first line and is left out."""

    def __init__(self, term: s.Term) -> None:
        self.term = term
        self.mark = 0

    def next(self, timeout: float = 120) -> tuple[str, str | None, str, list[str]]:
        found = self.term.expect(QUESTION_OR_CONFIRM, timeout)
        between = self.term.transcript[self.mark:found.start()].split("\n")[1:]
        line = found.group(0)
        if s.YES_NO in line:
            return "confirm", None, line, [ln for ln in between if ln.strip()]
        parsed = s.PROMPT.match(line)
        assert parsed, f"not a question line: {line!r}"
        words = parsed.group("words")
        which = "again" if re.match(r"(?i)^\s*again\s*$", words) else s.which_question(words)
        return which, parsed.group("default"), line, [ln for ln in between if ln.strip()]

    def answer(self, text: str) -> None:
        self.mark = self.term._seen
        self.term.line(text)


GOOD = {"name": s.TEAM_NAME, "address": s.ADDRESS, "port": "8443", "https": "1", "passphrase": s.PASSPHRASE, "again": s.PASSPHRASE,
        "key": "", "hosts": "", "cap": "40.00"}


def refusal_run(tmp: Path, fakes: Any, bad: dict[str, list[str]], *, files_only: bool = False) -> tuple[s.Term, dict[str, list[list[str]]]]:
    """Drive one deploy, giving each question its refused answers first, then a good one.
    Returns, for each refused answer, the lines printed before the same question came again."""
    fake = fakes()
    repo = s.checkout(tmp / "home" / "ops" / s.SYSTEM)
    folder = tmp / "srv" / "poisson-team"
    (folder / "import").mkdir(parents=True)
    (folder / "import" / "empty-file").write_text("")
    pending = {k: list(v) for k, v in bad.items()}
    checkouts = [str(repo)]
    seen: dict[str, list[list[str]]] = {k: [] for k in bad}
    term = start(fake, folder, *(["--files-only"] if files_only else []))
    drive = Driver(term)
    refused: str | None = None
    try:
        for _ in range(120):
            which, _, line, between = drive.next()
            if refused is not None:
                assert which == refused, f"after a refused {refused}, deploy asked {which}: {line!r}"
                seen[refused].append(between)
                refused = None
            if which == "confirm":
                drive.answer("n")
                break
            if which == "passphrase" and pending.get("passphrase") == ["__differ__"]:
                pending["passphrase"] = []
                drive.answer(s.PASSPHRASE)
                assert drive.next()[0] == "again"
                drive.answer(s.PASSPHRASE + "-but-other")
                refused = "passphrase"
                continue
            if pending.get(which):
                drive.answer(pending[which].pop(0))
                refused = which
                continue
            if which == "checkout":
                drive.answer(checkouts.pop(0) if checkouts else "")
            else:
                drive.answer(GOOD.get(which, ""))
        else:
            raise AssertionError(f"deploy kept asking:\n{term.transcript[-3000:]}")
        assert term.wait() == 0
    finally:
        term.close()
    return term, seen


@pytest.mark.parametrize("question", sorted(REFUSALS))
def test_tc6_each_refusal_is_asked_again_with_one_line(tmp_path: Path, fakes: Any, question: str) -> None:
    term, seen = refusal_run(tmp_path, fakes, {question: list(REFUSALS[question])})
    chunks = seen.get(question, [])
    assert len(chunks) == len(REFUSALS[question]), f"{question}: refused {len(chunks)} of {REFUSALS[question]}:\n{term.transcript[-3000:]}"
    for typed, lines in zip(REFUSALS[question], chunks):
        assert len(lines) == 1, f"{question} {typed!r} was refused with {lines}"


def test_tc6_two_passphrases_that_differ_are_asked_again(tmp_path: Path, fakes: Any) -> None:
    term, seen = refusal_run(tmp_path, fakes, {"passphrase": ["__differ__"]})
    assert len(seen["passphrase"]) == 1 and len(seen["passphrase"][0]) == 1, term.transcript[-2000:]


def test_tc6_an_empty_address_with_no_default_is_asked_again(tmp_path: Path, fakes: Any) -> None:
    """With `--files-only` question 2 has no default, so an empty line is refused
    there rather than ending deploy."""
    fake = fakes(socket_present=False)
    repo = s.checkout(tmp_path / "home" / "ops" / s.SYSTEM)
    folder = tmp_path / "srv" / "poisson-team"
    term = start(fake, folder, "--files-only")
    try:
        which, default, _ = next_question(term)
        assert which == "name" and default is None, "with --files-only question 1 has no default"
        term.line(s.TEAM_NAME)
        which, default, _ = next_question(term)
        assert which == "address" and default is None
        term.line("")
        refused = term.expect(re.compile(r"(?m)[^\n]*: $")).group(0)
        assert s.which_question(s.PROMPT.match(refused).group("words")) == "address"
    finally:
        term.close()


def test_tc6_a_port_in_use_is_asked_again(tmp_path: Path, fakes: Any) -> None:
    holder = held_port()
    try:
        term, seen = refusal_run(tmp_path, fakes, {"port": [str(holder.getsockname()[1])]})
    finally:
        holder.close()
    assert len(seen["port"]) == 1 and len(seen["port"][0]) == 1, term.transcript[-2000:]


def test_tc6_checkouts_that_are_refused(tmp_path: Path, fakes: Any) -> None:
    base = tmp_path / "home" / "ops"
    base.mkdir(parents=True)
    a_file = base / "a-file"
    a_file.write_text("not a folder")
    plain = base / "plain"
    plain.mkdir()
    (plain / "poisson.toml").write_text(s.fixture_setup())
    no_setup = base / "no-setup"
    no_setup.mkdir()
    s.git(no_setup, "init", "-q")
    no_name = s.checkout(base / "no-name", setup="[entry]\nkind = \"function\"\n")
    inner = s.checkout(base / "outer") / "agent"
    duplicate = s.checkout(base / "again", name=s.SYSTEM)
    repo = s.checkout(base / s.SYSTEM)
    bad = [str(a_file), str(plain), str(no_setup), str(no_name), str(inner), "relative/path", str(duplicate), "/no/such/place"]
    fake = fakes()
    folder = tmp_path / "srv" / "poisson-team"
    term = start(fake, folder)
    drive = Driver(term)
    given, refused = [str(repo)], []
    try:
        while True:
            which, _, line, between = drive.next()
            if which == "confirm":
                drive.answer("n")
                break
            if which == "checkout":
                if refused and refused[-1][1] is None:
                    refused[-1] = (refused[-1][0], between)
                if given:
                    drive.answer(given.pop(0))
                elif bad:
                    typed = bad.pop(0)
                    refused.append((typed, None))
                    drive.answer(typed)
                else:
                    drive.answer("")
                continue
            drive.answer(GOOD.get(which, ""))
        term.wait()
    finally:
        term.close()
    assert len(refused) == 8 and all(lines is not None and len(lines) == 1 for _, lines in refused), refused


def test_tc6_https_2_refuses_files_that_do_not_parse_do_not_match_or_do_not_name_the_address(tmp_path: Path, fakes: Any) -> None:
    folder = tmp_path / "srv" / "poisson-team"
    imp = folder / "import"
    imp.mkdir(parents=True)
    made = tmp_path / "made"
    good_cert, good_key = s.make_cert(made / "good", s.ADDRESS, ip=True)
    _, wrong_key = s.make_cert(made / "wrong", s.ADDRESS, ip=True)
    other_cert, other_key = s.make_cert(made / "other", "other.example.internal")
    junk = made / "junk.pem"
    junk.write_text("not a certificate\n")
    fake = fakes()
    s.checkout(tmp_path / "home" / "ops" / s.SYSTEM)
    for cert, key, why in ((junk, good_key, "does not parse"), (good_cert, wrong_key, "a key that does not match"),
                           (other_cert, other_key, "does not name the address")):
        shutil.copy(cert, imp / "cert.pem")
        shutil.copy(key, imp / "key.pem")
        term = start(fake, folder)
        drive = Driver(term)
        try:
            while True:
                which, _, _, _ = drive.next()
                if which == "https":
                    drive.answer("2")
                    after, _, _, between = drive.next()
                    assert after == "https" and len(between) == 1, f"{why}: {after} {between}"
                    break
                drive.answer(GOOD.get(which, ""))
        finally:
            term.close()


# ---------------------------------------------------------------- TC.7

def test_tc7_files_only_without_the_socket_writes_the_same_files_starts_nothing_prints_the_compose_line(tmp_path: Path, fakes: Any) -> None:
    fake = fakes(socket_present=False)
    repo = s.checkout(tmp_path / "home" / "ops" / s.SYSTEM)
    folder = tmp_path / "srv" / "poisson-team"
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo]), "--files-only")
    assert code == 0, term.transcript[-2000:]
    for rel in s.WRITTEN:
        assert (folder / rel).exists(), rel
    assert fake.started() == [] and fake.api_calls() == [], "nothing is started, and Docker is not asked"
    assert re.search(r"docker compose -p poisson-team -f \S*compose\.yaml up -d", term.transcript), "the one compose line is printed"
    image = compose(folder)["services"]["lab"]["image"]
    assert image == s.IMAGE_TAG, "without the socket the image is named by its tag"
    assert tomllib.loads((folder / "team.toml").read_text()), "team.toml is written"


def test_tc7_deploy_without_the_socket_and_without_files_only_says_so_in_one_line_and_writes_nothing(tmp_path: Path, fakes: Any) -> None:
    fake = fakes(socket_present=False)
    folder = tmp_path / "srv" / "poisson-team"
    term = start(fake, folder)
    try:
        code = term.wait(60)
    finally:
        term.close()
    lines = [ln for ln in term.transcript.splitlines() if ln.strip()]
    assert code != 0 and len(lines) == 1, lines
    assert "--files-only" in lines[0]
    assert not folder.exists() or s.tree(folder) == {}


# ---------------------------------------------------------------- TC.8

def test_tc8_deploy_again_offers_the_current_answers_and_with_nothing_changed_says_already_deployed(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo]))
    before = s.tree(folder, skip=("data/lab",))
    started_before = len(fake.started())
    term = start(fake, folder)
    try:
        asked: list[tuple[str, str | None]] = []
        while True:
            which, default, line = next_question(term, 60)
            if which == "confirm":
                raise AssertionError("nothing changed, so nothing is asked to be written")
            asked.append((which, default))
            term.line("")
            if which == "cap":
                break
        code = term.wait()
    finally:
        term.close()
    defaults = dict(asked)
    assert defaults["name"] == s.TEAM_NAME and defaults["address"] == s.ADDRESS and defaults["port"] == "8443"
    assert defaults["passphrase"] == "keep" and defaults["cap"] == "40.00"
    assert code == 0 and s.ALREADY in term.transcript
    assert len(fake.started()) == started_before, "nothing is restarted"
    assert s.tree(folder, skip=("data/lab",)) == before


def test_tc8_a_change_is_shown_as_a_diff_and_written_only_on_y(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo]), "--files-only")
    before = s.tree(folder)
    for confirm in ("n", "y"):
        term = start(fake, folder, "--files-only")
        try:
            while True:
                which, _, _ = next_question(term)
                if which == "confirm":
                    screen = term.transcript
                    term.line(confirm)
                    break
                term.line({"hosts": "pypi.org, files.pythonhosted.org, api.example-model.test", "cap": "55.00"}.get(which, ""))
            term.wait()
        finally:
            term.close()
        assert re.search(r"(?m)^\+api\.example-model\.test$", screen) and re.search(r"(?m)^[-+].*55\.00", screen)
        if confirm == "n":
            assert s.tree(folder) == before, "declined: nothing changed"
    assert "api.example-model.test" in (folder / "egress.txt").read_text().splitlines()
    assert "55.00" in (folder / "team.toml").read_text()


def test_tc8_a_new_checkout_joins_on_a_second_deploy(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo]), "--files-only")
    second = s.checkout(tmp_path / "home" / "ops" / "shop-agent", name="shop-agent")
    term, code = s.deploy(folder, fake, s.Answers(folder, [second], name=None, address=None, port=None, https=None,
                                                  passphrase=None, cap=None), "--files-only")
    assert code == 0, term.transcript[-2000:]
    held = (folder / "team.toml").read_text()
    assert str(repo) in held and str(second) in held and "shop-agent" in held
    mounts = {v.get("source"): v for v in compose(folder)["services"]["lab"].get("volumes", [])}
    assert str(second) in mounts and str(repo) in mounts


# ---------------------------------------------------------------- TC.36 and the 825-day limit

def test_tc36_a_made_certificate_is_p256_names_the_address_and_its_fingerprint_was_printed(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo]), "--files-only")
    assert code == 0
    cert = folder / "data" / "tls" / "cert.pem"
    text = s.openssl("x509", "-in", str(cert), "-noout", "-text")
    assert re.search(r"ASN1 OID: prime256v1|NIST CURVE: P-256", text), "the made certificate is ECDSA P-256"
    assert re.search(rf"IP Address:{re.escape(s.ADDRESS)}\b", text), "it names the address"
    assert s.fingerprint(cert) in s.hex_runs(term.transcript), "its SHA-256 fingerprint is what deploy printed"
    start_at = datetime.strptime(s.openssl("x509", "-in", str(cert), "-noout", "-startdate").split("=", 1)[1].strip(), "%b %d %H:%M:%S %Y %Z")
    end_at = datetime.strptime(s.openssl("x509", "-in", str(cert), "-noout", "-enddate").split("=", 1)[1].strip(), "%b %d %H:%M:%S %Y %Z")
    assert (end_at - start_at) <= timedelta(days=s.CERT_DAYS_MOST), "valid 825 days at most"
    assert (end_at - start_at) >= timedelta(days=s.CERT_DAYS_MOST - 1)
    key = s.openssl("pkey", "-in", str(folder / "data" / "tls" / "key.pem"), "-pubout")
    assert key == s.openssl("x509", "-in", str(cert), "-noout", "-pubkey"), "the key is the certificate's"


def test_r1_deploy_again_makes_a_new_certificate_once_fewer_than_30_days_are_left(tmp_path: Path, fakes: Any) -> None:
    fake, repo, folder = setup(tmp_path, fakes)
    s.deploy(folder, fake, s.Answers(folder, [repo]), "--files-only")
    tls = folder / "data" / "tls"
    short_cert, short_key = s.make_cert(tmp_path / "short", s.ADDRESS, days=10, ip=True)
    shutil.copy(short_cert, tls / "cert.pem")
    shutil.copy(short_key, tls / "key.pem")
    old = s.fingerprint(tls / "cert.pem")
    term, code = s.deploy(folder, fake, s.Answers(folder, [], name=None, address=None, port=None, https=None, passphrase=None,
                                                  cap=None), "--files-only")
    assert code == 0, term.transcript[-2000:]
    new = s.fingerprint(tls / "cert.pem")
    assert new != old, "a new certificate is made"
    assert new in s.hex_runs(term.transcript), "and its fingerprint printed"
    s.openssl("x509", "-in", str(tls / "cert.pem"), "-noout", "-checkend", str(800 * 24 * 3600))


# ---------------------------------------------------------------- compose.yaml, read as a file

def written(tmp: Path, fakes: Any, *, https: str = "1", port: str = "8443",
            fake_settings: dict[str, Any] | None = None) -> tuple[Path, Path, dict[str, Any]]:
    fake, repo, folder = setup(tmp, fakes)
    if fake_settings:
        fake.set(**fake_settings)
    if https == "2":
        imp = folder / "import"
        imp.mkdir(parents=True)
        c, k = s.make_cert(imp, s.ADDRESS, ip=True)
        shutil.copy(c, imp / "cert.pem")
        shutil.copy(k, imp / "key.pem")
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo], https=https, port=port))
    assert (folder / "compose.yaml").exists(), term.transcript[-2000:]
    return folder, repo, compose(folder)


def test_compose_has_the_two_services_named_and_no_version_key(tmp_path: Path, fakes: Any) -> None:
    folder, repo, doc = written(tmp_path, fakes)
    assert set(doc["services"]) == {"lab", "edge"}
    assert doc["services"]["lab"]["container_name"] == "poisson-team-lab"
    assert doc["services"]["edge"]["container_name"] == "poisson-team-edge"
    raw = (folder / "compose.yaml").read_text()
    assert not re.search(r"(?m)^version\s*:", raw), "no top-level version key"
    import fake_docker
    for name in ("lab", "edge"):
        assert doc["services"][name]["image"] == fake_docker.image_id(s.IMAGE_TAG), "one image, named by its image ID"


def test_tc50_tc52_the_lab_is_on_the_internal_network_only_and_only_the_edge_publishes(tmp_path: Path, fakes: Any) -> None:
    folder, repo, doc = written(tmp_path, fakes)
    lab, edge = doc["services"]["lab"], doc["services"]["edge"]
    assert set(lab["networks"]) == {"inside"}, "the lab container is on `inside` alone (planted mistake 9)"
    assert set(edge["networks"]) == {"inside", "outside"}
    assert doc["networks"]["inside"].get("internal") is True
    assert not doc["networks"]["outside"].get("internal")
    assert not lab.get("ports"), "the lab container publishes nothing"
    ports = edge.get("ports") or []
    assert len(ports) == 1 and str(ports[0].get("published")) == "8443", ports
    assert ports[0].get("host_ip") in (None, "", "0.0.0.0")


def test_tc35_in_https_mode_3_the_port_is_published_on_loopback_only(tmp_path: Path, fakes: Any) -> None:
    folder, repo, doc = written(tmp_path, fakes, https="3")
    ports = doc["services"]["edge"]["ports"]
    assert len(ports) == 1 and ports[0].get("host_ip") == "127.0.0.1" and str(ports[0]["published"]) == "8443", ports


def test_tc24_the_lab_runs_as_the_checkouts_owner_read_only_every_capability_dropped(tmp_path: Path, fakes: Any) -> None:
    folder, repo, doc = written(tmp_path, fakes)
    owner = f"{repo.stat().st_uid}:{repo.stat().st_gid}"
    for name in ("lab", "edge"):
        service = doc["services"][name]
        assert service.get("read_only") is True, f"{name}: a read-only root file system"
        assert [c.upper() for c in service.get("cap_drop", [])] == ["ALL"], f"{name}: every capability dropped"
        assert any(re.fullmatch(r"no-new-privileges(:true)?", o) for o in service.get("security_opt", [])), f"{name}: no privilege gain"
        assert service.get("restart") == "unless-stopped", f"{name}: back after a reboot (TC.15)"
        assert service.get("user") == owner, f"{name} runs as the checkouts' owner, {owner}"
        assert not service.get("privileged")
        assert all(v.get("source") != "/var/run/docker.sock" for v in service.get("volumes", [])), "no running container holds the socket"
    lab = doc["services"]["lab"]
    assert any(t.split(":")[0] == "/tmp" for t in lab.get("tmpfs", [])), "/tmp in memory"
    assert str(lab.get("stop_grace_period")) in ("1m0s", "60s", "1m", "60"), lab.get("stop_grace_period")
    health = lab.get("healthcheck", {}).get("test", [])
    assert "poisson-team" in " ".join(health) and "health" in " ".join(health), health
    mounts = {v["target"]: v for v in lab["volumes"]}
    assert set(mounts) == {"/data", str(repo)}, sorted(mounts)
    assert mounts[str(repo)]["source"] == str(repo), "each checkout at its own host path"
    assert not mounts[str(repo)].get("read_only"), "read-write: F0 writes .poisson/ there"
    assert mounts["/data"]["source"] == str(folder / "data")


def test_r3_r15_r16_the_lab_container_environment(tmp_path: Path, fakes: Any) -> None:
    folder, repo, doc = written(tmp_path, fakes)
    lab = env_of(doc["services"]["lab"])
    proxy = lab.get("HTTPS_PROXY")
    assert proxy and lab.get("https_proxy") == proxy and lab.get("HTTP_PROXY") == proxy and lab.get("http_proxy") == proxy, \
        "both cases of the proxy settings name the edge's proxy"
    assert re.match(r"^http://(edge|poisson-team-edge):\d+/?$", proxy), proxy
    no = set(lab.get("NO_PROXY", "").split(","))
    assert {"127.0.0.1", "localhost"} <= no and lab.get("no_proxy") == lab.get("NO_PROXY")
    assert lab.get("POISSON_TEAM") == s.TEAM_NAME, "under POISSON_TEAM the chat sends no name"
    assert lab.get("POISSON_LAB_PUBLIC_ADDRESS") == f"https://{s.ADDRESS}:8443", "F0's links name the public address"
    assert lab.get("POISSON_LAB_HOME") == "/data/lab"
    assert lab.get("POISSON_LAB_KEYS_DIR") == "/data/keys", "F0 reads keys from files"
    assert lab.get("POISSON_TEAM_ADDRESS") == s.ADDRESS and lab.get("POISSON_TEAM_PORT") == "8443"
    assert lab.get("POISSON_TEAM_HTTPS") == "1" and lab.get("POISSON_TEAM_MONTH_CAP_USD") == "40.00"
    assert not any(re.search(r"(?i)(key|token|secret|passphrase)$", k) and v and k not in ("POISSON_LAB_KEYS_DIR",)
                   for k, v in lab.items()), "no secret is passed as an environment variable"
    for v in lab.values():
        assert "poissonlabs" not in v.lower(), "no cloud address in a setting"


def test_r15_at_port_443_the_public_address_has_no_port(tmp_path: Path, fakes: Any) -> None:
    state = port_state(443)
    if state == "held":
        pytest.fail("port 443 is held on this machine, so question 3 refuses it; free it to run this test")
    # Deploy asks whether the port is free by running the image's own check in a container, as
    # root, where a port below 1024 is not refused. The fake docker runs that check here, as this
    # user: where the system refuses this user port 443, the fake answers as the container would.
    settings = {"ports_as_root": True} if state == "refused" else None
    folder, repo, doc = written(tmp_path, fakes, port="443", fake_settings=settings)
    assert env_of(doc["services"]["lab"]).get("POISSON_LAB_PUBLIC_ADDRESS") == f"https://{s.ADDRESS}"
