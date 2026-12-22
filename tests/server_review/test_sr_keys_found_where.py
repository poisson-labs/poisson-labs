"""The keys list answers for the system it is asked for.

A key in one system's `.env` is that system's alone. The shell, the keys folder and the keychain
are the machine's, and hold for every system. So `GET /keys?system=NAME` answers for that one
system, and `GET /keys` with no system calls a key found only when every system that needs it
finds it. The answer's format is the same either way, and a plan's own key check is still what
decides whether a run has its key.

The server here is the real one, in this process, on a home of the test's own. The key's value
is made up, and no keychain is asked: a stand-in `security` is first on the path and holds nothing.
"""

from __future__ import annotations

import importlib
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterator

import pytest

NAME = "SR_TWO_SYSTEMS_API_KEY"
VALUE = "sk-MADE-UP-two-systems-51c9"
MISSING = {"name": NAME, "needed_for": "model", "found": False, "where": None}


def found(where: str) -> dict[str, Any]:
    return {"name": NAME, "needed_for": "model", "found": True, "where": where}


class Served:
    """The local server on a home of its own, and systems registered with it."""

    def __init__(self, tmp: Path) -> None:
        server = importlib.import_module("poisson_labs.server")
        client = importlib.import_module("poisson_labs.server.client")
        files = importlib.import_module("poisson_labs.server._files")
        self.tmp, self.home = tmp, tmp / "home"
        self.home.mkdir(mode=0o700)
        self.running = server.serve(home=self.home, port=0, clock=lambda: datetime.now(UTC))
        port = int(str(self.running.address).rsplit(":", 1)[1].split("/")[0])
        token, install = files.read_token(self.home), files.ensure_install(self.home)
        assert token is not None
        self.cli = client.Lab(port, token, install, "cli", self.home)
        self.said: list[bytes] = []

    def system(self, name: str, *, env: str | None = None) -> Path:
        """Register a folder as a system whose model client reads `NAME`; `env` is its `.env`."""
        folder = self.tmp / name
        folder.mkdir()
        (folder / "poisson.toml").write_text(f'[system]\nname = "{name}"\n\n[model]\nkey_env = "{NAME}"\n', encoding="utf-8")
        if env is not None:
            (folder / ".env").write_text(env, encoding="utf-8")
        made = self.cli.post("/systems", {"dir": str(folder)})
        assert made.status in (200, 201), (made.status, made.body)
        return folder

    def get(self, path: str) -> Any:
        reply = self.cli.get(path, timeout=30.0)
        self.said.append(reply.raw)
        return reply

    def keys(self, system: str | None = None) -> list[dict[str, Any]]:
        reply = self.get("/keys" if system is None else f"/keys?system={system}")
        assert reply.status == 200, reply.body
        assert set(reply.body) == {"schema", "keys"} and reply.body["schema"] == "poisson.api.keys/1"
        return reply.body["keys"]

    def close(self) -> None:
        self.running.close()


@pytest.fixture
def served(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Served]:
    empty = tmp_path / "no-keychain"
    empty.mkdir()
    for program in ("security", "secret-tool"):
        (empty / program).write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (empty / program).chmod(0o755)
    monkeypatch.setenv("PATH", f"{empty}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.delenv(NAME, raising=False)
    made = Served(tmp_path)
    yield made
    made.close()
    for raw in made.said:
        assert VALUE.encode() not in raw, "an answer held the key's value"


def test_a_key_in_one_systems_env_file_is_found_for_that_system_alone(served: Served) -> None:
    """Two systems need the same key, and only the first folder's `.env` holds it. Asked for the
    first, the list says found, in its `.env`. Asked for the second, the list says missing. Asked
    for neither, the list does not call it found, since one system that needs it cannot read it."""
    served.system("first", env=f"{NAME}={VALUE}\n")
    served.system("second")
    assert served.keys("first") == [found("env_file")]
    assert served.keys("second") == [MISSING]
    assert served.keys() == [MISSING]


def test_the_list_and_a_plans_own_key_check_agree_for_each_system(served: Served) -> None:
    """What the list says for a system is what a plan made in that system finds for its own
    run: the plan reads its own folder, and stays the judge of whether a run has its key."""
    calls = importlib.import_module("poisson_labs.server._calls")
    setups = importlib.import_module("poisson_labs.server._setup")
    folders = {"first": served.system("first", env=f"{NAME}={VALUE}\n"), "second": served.system("second")}
    for name, folder in folders.items():
        assert served.keys(name) == calls.key_report(folder, setups.read(folder))


def test_a_key_every_system_holds_in_its_own_env_file_is_found(served: Served) -> None:
    """With the key in each folder's `.env`, every system finds it, and the list asked for no
    system says so too."""
    served.system("first", env=f"{NAME}={VALUE}\n")
    served.system("second", env=f"# the same key\n{NAME}={VALUE}\n")
    assert served.keys("first") == served.keys("second") == served.keys() == [found("env_file")]


def test_a_key_in_the_shell_is_found_for_every_system(served: Served, monkeypatch: pytest.MonkeyPatch) -> None:
    """A key in the shell is the machine's: found for each system and for no system named, and
    the shell is named before a folder's `.env`, as a run reads it."""
    served.system("first", env=f"{NAME}={VALUE}\n")
    served.system("second")
    monkeypatch.setenv(NAME, VALUE)
    assert served.keys("first") == served.keys("second") == served.keys() == [found("shell")]


def test_with_one_system_the_list_is_the_same_asked_either_way(served: Served) -> None:
    """One system, its key in its `.env`: named or not, the list is the same."""
    served.system("only", env=f"{NAME}={VALUE}\n")
    assert served.keys("only") == served.keys() == [found("env_file")]


def test_a_system_that_is_not_one_and_a_field_that_is_not_known_are_refused(served: Served) -> None:
    """`system` names a registered system, once. A name that is none is `not_found`; given
    twice it is `bad_request`; any other query field is still `unknown_field`."""
    served.system("first")
    for path, status, error in (("/keys?system=no-such-system", 404, "not_found"), ("/keys?system=first&system=first", 400, "bad_request"),
                                ("/keys?folder=first", 400, "unknown_field"), ("/keys?system=first&where=shell", 400, "unknown_field")):
        reply = served.get(path)
        assert (reply.status, reply.body.get("error")) == (status, error), (path, reply.body)


# ---------------------------------------------------------------- the two callers that ask for a system

class Old:
    """A server from before the field: it refuses `system` as a field it does not know, and
    answers the plain list."""

    def __init__(self, keys: list[dict[str, Any]]) -> None:
        self.keys, self.asked = keys, []

    def get(self, path: str, **how: Any) -> Any:
        self.asked.append((path, how.get("query")))

        class Reply:
            ok = "system" not in path and not how.get("query")
            status = 200 if ok else 400
            body = json = {"schema": "poisson.api.keys/1", "keys": self.keys} if ok else {"error": "unknown_field"}

        return Reply()


def test_a_check_asks_for_the_keys_of_its_own_system(served: Served) -> None:
    """A check of the second system, whose key only the first folder holds, is told the key is
    missing; a check of the first is told nothing is. From a server that does not take the
    field, the check reads the plain list."""
    run = importlib.import_module("poisson_labs.github._run")
    lab = importlib.import_module("poisson_labs.github._lab")
    served.system("first", env=f"{NAME}={VALUE}\n")
    served.system("second")
    asks = lab.Lab(served.cli)
    assert run.missing_key(asks, "second") == NAME
    assert run.missing_key(asks, "first") is None
    old = Old([MISSING])
    assert run.missing_key(old, "first") == NAME
    assert [path for path, _ in old.asked] == ["/keys", "/keys"] and old.asked[0][1] == {"system": "first"}
    assert run.missing_key(Old([found("shell")]), "first") is None


def test_the_chat_asks_for_the_keys_of_its_own_system(served: Served) -> None:
    """The chat's `/keys`, in the second system's folder, reads the list for that system. With
    no system set up, or a server that does not take the field, it reads the plain list."""
    keys = importlib.import_module("poisson_labs.chat._keys")
    served.system("first", env=f"{NAME}={VALUE}\n")
    served.system("second")
    assert keys.listed(served.cli, "second").body["keys"] == [MISSING]
    assert keys.listed(served.cli, "first").body["keys"] == [found("env_file")]
    assert keys.listed(served.cli, None).body["keys"] == [MISSING]
    old = Old([found("keychain")])
    assert keys.listed(old, "first").body["keys"] == [found("keychain")]
    assert [path for path, _ in old.asked] == ["/keys?system=first", "/keys"]
