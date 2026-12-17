"""What a first deploy says to a person who has not run one: the defaults it offers, where the
certificate is, where a key goes on a team's server, and the README's "Before you deploy".
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import f14_support as s

README = s.TEAM_ROOT / "README.md"
DASHBOARD = s.SRC / "poisson_labs" / "dashboard"


def questions(tmp_path: Path, fakes: Any, host_name: str) -> dict[str, str | None]:
    fake = fakes(host_name=host_name)
    repo = s.checkout(tmp_path / "home" / "ops" / s.SYSTEM)
    folder = tmp_path / "srv" / "poisson-team"
    term = s.Term(s.team_command("deploy", "--folder", str(folder)), env=fake.environ())
    try:
        asked = s.Answers(folder, [repo]).run(term)
        term.line("n")
        term.wait()
    finally:
        term.close()
    return {which: default for which, default, _ in asked}


def test_a_host_name_that_is_a_containers_id_is_not_offered_as_the_teams_name_or_address(tmp_path: Path, fakes: Any) -> None:
    default = questions(tmp_path, fakes, "57f69203342d")
    assert default["name"] is None and default["address"] is None


def test_a_host_name_a_person_gave_the_server_is_still_offered(tmp_path: Path, fakes: Any) -> None:
    default = questions(tmp_path, fakes, "build-box-7")
    assert (default["name"], default["address"]) == ("build-box-7", "build-box-7")
    default = questions(tmp_path / "two", fakes, "deadbeef0001.example.test")
    assert default["address"] == "deadbeef0001.example.test"


def test_deploy_says_where_the_made_certificate_is(tmp_path: Path, fakes: Any) -> None:
    fake = fakes()
    repo = s.checkout(tmp_path / "home" / "ops" / s.SYSTEM)
    folder = tmp_path / "srv" / "poisson-team"
    term, code = s.deploy(folder, fake, s.Answers(folder, [repo]))
    assert code == 0, term.transcript[-2000:]
    said = "".join(term.transcript.split())
    assert "".join(str(folder / "data" / "tls" / "cert.pem").split()) in said
    assert s.fingerprint(folder / "data" / "tls" / "cert.pem") in s.hex_runs(term.transcript)


def test_behind_the_gate_a_plan_held_back_for_a_key_says_where_a_key_goes_on_a_server() -> None:
    """The page's own words, read from its files: on a laptop the key is not set where
    `poisson up` was started; nobody ran `poisson up` on a team's server, where a key is a file
    in the team folder's `import/` that deploy asks for."""
    team = (DASHBOARD / "team.js").read_text(encoding="utf-8")
    pages = (DASHBOARD / "pages.js").read_text(encoding="utf-8")
    found = re.search(r'team\.KEY_NOT_SET = "([^"]+)";', team)
    assert found, "team.js has no sentence for a key that is not set"
    sentence = found.group(1)
    assert "import/" in sentence and "deploy again" in sentence and "poisson up" not in sentence
    assert 'PL.team.on() ? PL.team.KEY_NOT_SET : " is not set where poisson up was started. "' in pages


def test_the_readme_says_what_a_first_deploy_needs() -> None:
    text = README.read_text(encoding="utf-8")
    assert "## Before you deploy" in text
    before = text.split("## Before you deploy", 1)[1].split("\n## Deploy", 1)[0]
    flat = " ".join(before.split())
    for words in ("top folder of a git clone", "other than root", "`[system] name`", "`uv.lock`", "`requirements.txt`", "`pyproject.toml`",
                  "/srv/poisson-team/import/", "data/keys/", "/srv/poisson-team/data/tls/cert.pem", "fingerprint",
                  "in force when deploy returns"):
        assert words in flat, f'"Before you deploy" does not say: {words}'
    assert "poisson approve PLAN" in text, "how the setup file is accepted on a server"
    assert text.index("## Getting the image") < text.index("## Before you deploy") < text.index("## Deploy\n")


def test_the_readme_says_how_a_stranger_gets_an_image() -> None:
    text = " ".join(README.read_text(encoding="utf-8").split())
    assert "No image file is published for this version" in text
    assert "python team/image/make_image.py --out FOLDER" in text
    assert "sha256sum -c poisson-team-<tag>-linux-<cpu>.tar.gz.sha256" in text
    assert "`uv` and `docker` on PATH" in text
