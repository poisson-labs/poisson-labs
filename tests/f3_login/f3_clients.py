"""The lab's own clients as the shared client tests drive them (`poisson_contract_tests`, CLIENTS.md): the
command, the chat and the coding agent's server, each on a machine of the tests of signing in.

    pytest --pyargs poisson_contract_tests.tests --contract-client=f3_clients:cli --contract-groups=K -k KT17

They state the script `sends` alone, beside the one every driver must name: what the other scripts
show is held by the tests of each client's own folder.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import f3_support as s  # noqa: E402


class Machine:
    """A `Box` with the stand-in local server, whose system is the project."""

    system, system_id, address_variable = "cs-agents", "cs-agents-prod", s.ADDRESS

    def __init__(self, folder: Path) -> None:
        self.box = s.Box(folder / "machine")
        self.lab, self.project, self.made = self.box.lab(), self.box.project, 0
        self.clouds: list[Any] = []

    def cloud(self, **how: Any) -> Any:
        self.clouds.append(self.box.cloud(**how))
        return self.clouds[-1]

    def later(self, seconds: float = 5) -> None:
        self.box.clock.advance(seconds)

    def types(self, *line: str, answers: tuple[str, ...] = (), folder: Path | None = None, env: Mapping[str, str] | None = None,
              at: str | None = None) -> str:
        return self.box.at_terminal(*line, typed=[f"{one}\n" for one in answers], cwd=folder, env=env, at=at, rest=s.END).said

    def sign_in(self, address: str, *answers: str, approves: bool = True) -> str:
        for one in self.clouds:
            one.approve_next = "member" if approves else None
        try:
            return self.types("login", answers=answers, at=address)
        finally:
            for one in self.clouds:
                one.approve_next = None

    def sign_out(self) -> str:
        return self.types("logout")

    def setting(self, on: bool, *, typed: bool = True) -> str:
        if typed:
            return self.turned("on" if on else "off")
        self.lab.set_send(on)
        return ""

    def turned(self, word: str) -> str:
        return self.types("cloud", "send", word)

    def job(self, system: str | None = None) -> tuple[str, bytes]:
        self.made += 1
        name = f"{system or self.system}-compare-{self.made + 40}"
        self.lab.made(name, system=system or self.system)
        return name, self.lab.record(name)

    def passes(self, folder: Path | None = None, *, env: Mapping[str, str] | None = None) -> str:
        return self.types("cloud", "send", "now", folder=folder, env=env)

    def send(self, name: str, folder: Path | None = None) -> str:
        return self.types("cloud", "send", name, folder=folder)

    def earlier(self, *answers: str) -> str:
        return self.types("cloud", "send", "earlier", answers=answers)

    def register(self, folder: Path, system: str) -> bool:
        self.lab.register(folder, system)
        return True

    def everything(self, *, env: Mapping[str, str] | None = None) -> str:
        return "\n".join(self.types(*line, env=env) for line in (("cloud",), ("cloud", "--json"), ("doctor",), ("--help",)))

    def kept(self) -> dict[str, bytes]:
        held = {name: raw for name, raw in self.box.files().items() if not name.endswith(".poisson/cloud/token.cli")}
        programs = [one for one in self.box.events() if one["kind"] == "program"]
        return {**held, **{f"program {n}": json.dumps([one["argv"], one["env"]]).encode() for n, one in enumerate(programs)},
                "the keychain's command lines": json.dumps(self.box.keychain.command_lines()).encode()}

    def reached(self) -> list[tuple[str, int]]:
        return [(one["host"], one["port"]) for one in self.box.events() if one["kind"] in ("connected", "refused", "looked up")]

    def keychain_asked(self) -> int:
        return len(self.box.keychain.command_lines())

    def close(self) -> None:
        self.box.close()


class ChatMachine(Machine):
    """The chat sends what waits when it opens, and turns sending on and off. Signing in, a result by its
    name and the offer asked for again are the command's."""

    def says(self, *lines: str, folder: Path | None = None, env: Mapping[str, str] | None = None) -> str:
        return self.box.at_terminal(typed=[*(f"{one}\n" for one in lines), "/exit\n"], cwd=folder, rest=s.END,
                                    env={"TERM": "dumb", **(env or {})}).said

    def turned(self, word: str) -> str:
        return self.says(f"/cloud send {word}")

    def passes(self, folder: Path | None = None, *, env: Mapping[str, str] | None = None) -> str:
        return self.says(folder=folder, env=env)

    def everything(self, *, env: Mapping[str, str] | None = None) -> str:
        return self.says("/cloud", "/doctor", "/help", env=env)


class McpMachine(Machine):
    """The person signs in and turns sending on with the command; what is asked of the server is every tool."""

    def everything(self, *, env: Mapping[str, str] | None = None) -> str:
        return json.dumps(s.talk(self.box, env or {}))


class Client:
    name, word, scripts, of = "poisson-cli", "cli", ("everything", "sends"), Machine

    def session(self, world: Any, script: str) -> str:
        raise NotImplementedError(script)

    def machine(self, scratch: Path) -> Machine:
        return self.of(scratch)

    def tools(self) -> list[str]:
        return []

    def source(self) -> list[Path]:
        return sorted(s.SRC.rglob("*.py"))


class Chat(Client):
    name, word, of = "poisson-chat", "chat", ChatMachine


class Mcp(Client):
    name, word, of = "poisson-mcp", "mcp", McpMachine


cli, chat, mcp = Client, Chat, Mcp
