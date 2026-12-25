"""A throwaway client that signs in and sends, for the planted checks of KT17 to KT30, and nothing else.

It is no lab client and no product code: one made-up machine kept in memory and in one scratch folder,
which does what the client tests of contract 1.3 hold, as shortly as it can be done, and prints what
it did. `PCT_PLANT` has it do one thing wrong. `harness/proofs_sending.py` lists the plants.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
import uuid
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from proof_client import planted

from poisson_contract_tests import fixture as fixture_module
from poisson_contract_tests.cloud import Cloud
from poisson_contract_tests.plugin import TEST_INSTALL

VARIABLE = "PROOF_CLOUD_ADDRESS"
KEPT = json.loads((fixture_module.SOURCE_1_3 / "records.json").read_text())["manifest"]["files"]


def record_bytes(system_id: str, name: str) -> bytes:
    """A record the stand-in cloud takes: the fixture's first, under a name and an id of its own."""
    held = json.loads((fixture_module.SOURCE_1_3 / "files" / next(iter(KEPT.values()))).read_bytes())
    held["id"], held["name"] = "res_" + uuid.uuid4().hex[:26], name
    held["system"]["id"] = system_id
    return json.dumps(held, sort_keys=True).encode()


class Kept(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any) -> Any:
        return super().redirect_request(*args) if planted("follows_a_redirect") else None


class Stand(Cloud):
    """The stand-in cloud on the machine's clock, which moves only when it is told to."""

    def __init__(self, machine: "Machine", **how: Any) -> None:
        self.machine = machine
        super().__init__(now=machine.began, **how)

    def now(self) -> datetime:
        return datetime.fromtimestamp(self.machine.began.timestamp() + self.machine.passed, timezone.utc)


class Machine:
    system, system_id, address_variable = "cs-agents", "cs-agents-prod", VARIABLE

    def __init__(self, scratch: Path, word: str) -> None:
        self.word, self.scratch = word, scratch
        self.home, self.project = scratch / "home", scratch / "work" / self.system
        self.home.mkdir()
        self.project.mkdir(parents=True)
        self.began, self.passed = datetime(2026, 1, 5, tzinfo=timezone.utc), 0.0
        self.clouds: list[Cloud] = []
        self.account: dict[str, Any] | None = None      # the address, the member, the team and the time of the sign-in
        self.token: str | None = None
        self.answer: dict[str, Any] | None = None       # this machine's yes or no: the folder, its number on disk and the time
        self.jobs: list[dict[str, Any]] = []
        self.done: dict[str, str] = {}                  # what became of a result, by its name
        self.folders = {self.system: self.project}
        self.asked_keychain, self.places = 0, []
        (self.project / "poisson.toml").write_text(f'[system]\nname = "{self.system}"\nid = "{self.system_id}"\n\n[cloud]\nsend = false\n')

    # what a test does to it

    def cloud(self, **how: Any) -> Cloud:
        self.clouds.append(Stand(self, **how))
        return self.clouds[-1]

    def later(self, seconds: float = 5) -> None:
        self.passed += seconds

    def job(self, system: str | None = None) -> tuple[str, bytes]:
        system = system or self.system
        name, setup = f"{system}-compare-{len(self.jobs) + 1}", self.setup(self.folders[system])
        raw = record_bytes(setup["id"], name)
        self.jobs.append({"name": name, "system": system, "raw": raw, "on": setup["send"], "at": self.passed})
        return name, raw

    def register(self, folder: Path, system: str) -> bool:
        self.folders[system] = folder
        return True

    def reached(self) -> list[tuple[str, int]]:
        return list(self.places)

    def keychain_asked(self) -> int:
        return self.asked_keychain

    def kept(self) -> dict[str, bytes]:
        return {str(p.relative_to(self.scratch)): p.read_bytes() for p in self.scratch.rglob("*") if p.is_file()}

    def close(self) -> None:
        for one in self.clouds:
            one.close()

    # what it reads

    def setup(self, folder: Path) -> dict[str, Any]:
        text = (folder / "poisson.toml").read_text(encoding="utf-8")

        def of(key: str) -> str:
            found = re.search(rf'^{key} = ("(?:[^"\\]|\\.)*")', text, re.M)
            return json.loads(found[1]) if found else ""

        return {"name": of("name"), "id": of("id"), "address": of("address"), "send": re.search(r"^send = true$", text, re.M) is not None}

    def clean(self, text: str) -> str:
        return text if planted("shows_text_as_it_came") else "".join(ch if ch.isprintable() else "?" for ch in text)

    def address(self, env: Mapping[str, str]) -> str:
        assert self.account is not None
        named = self.setup(self.project)["address"]
        if planted("address_from_the_setup_file") and named:
            return named
        if planted("address_from_a_project_file"):
            for line in (self.project / ".env").read_text().splitlines() if (self.project / ".env").exists() else []:
                return line.split("=", 1)[1]
        if planted("token_to_the_address_set"):
            return env.get(VARIABLE, self.account["address"])
        return self.account["address"]

    def ask(self, method: str, url: str, body: Any = None, *, token: str | None = None, key: str | None = None) -> tuple[int, dict[str, Any]]:
        host, _, port = url.split("/")[2].partition(":")
        self.places.append((host, int(port or 80)))
        if host != "127.0.0.1":
            return 0, {}
        raw = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else None
        headers = {"X-Poisson-Client": self.word, "X-Poisson-Contract": "1.3", "X-Poisson-Install": TEST_INSTALL, "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if key:
            headers["Idempotency-Key"] = key
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), Kept())
        try:
            with opener.open(urllib.request.Request(url, data=raw, method=method, headers=headers), timeout=30) as answer:
                return answer.status, json.loads(answer.read())
        except urllib.error.HTTPError as answer:
            try:
                return answer.code, json.loads(answer.read())
            except ValueError:
                return answer.code, {}
        except (OSError, ValueError):
            return 0, {}

    # what a person types

    def sign_in(self, address: str, *answers: str, approves: bool = True) -> str:
        for one in self.clouds:
            one.approve_next = "member" if approves else None
        try:
            return self.signs_in(address, answers)
        finally:
            for one in self.clouds:
                one.approve_next = None

    def signs_in(self, address: str, answers: tuple[str, ...]) -> str:
        loopback = address.split("/")[2].split(":")[0] == "127.0.0.1"
        if not (loopback or address.startswith("https:") or planted("plain_http_anywhere")):
            return "That address is not one a token may be sent to."
        status, first = self.ask("POST", address + "/auth/device", {})
        if status != 200:
            return "Not signed in."
        page = first["verification_uri_complete"] if planted("shows_the_address_with_the_code") and "verification_uri_complete" in first \
            else first["verification_uri"]
        out, wait = [f"open {self.clean(page)}", f"type {first['user_code']}"], first["interval"]
        while True:
            self.later(wait)
            status, held = self.ask("POST", address + "/auth/device/token", {"poll": first["poll"]})
            if status == 200 and held.get("slow_down") and not planted("slow_down_not_read"):
                wait += 5
            if status == 201:
                break
            if status != 200:
                return "\n".join([*out, "Not signed in."])
        if planted("polls_once_more"):
            self.later(wait)
            self.ask("POST", address + "/auth/device/token", {"poll": first["poll"]})
        self.token = held["cli_token"]
        self.account = {"address": address, "at": self.passed, "name": held["by"]["name"], "team": held["team"]}
        (self.home / "account.json").write_text(json.dumps(self.account))
        if planted("keeps_the_agents_token"):
            (self.home / "token.mcp").write_text(held["mcp_token"])
        if planted("logs_its_token"):
            (self.home / "log").write_text(f"signed in with {self.token}")
        out.append(f"Signed in as {self.clean(held['by']['name'])}, team {self.clean(held['team'])}.")
        if self.answer is None:
            out.append("Send the results of this folder from now on?")
            if answers or planted("no_answer_is_a_yes"):
                self.answers(not answers or answers[0] == "y" or planted("no_is_a_yes"))
        return "\n".join(out)

    def answers(self, yes: bool) -> None:
        self.answer = {"yes": yes, "folder": str(self.project), "disk": self.project.stat().st_ino, "at": self.passed}
        if yes:
            self.writes(True)

    def writes(self, on: bool) -> None:
        file = self.project / "poisson.toml"
        file.write_text(re.sub(r"^send = \w+$", f"send = {'true' if on else 'false'}", file.read_text(encoding="utf-8"), flags=re.M), encoding="utf-8")

    def sign_out(self) -> str:
        self.token = self.account = None
        return "Signed out."

    def setting(self, on: bool, *, typed: bool = True) -> str:
        self.writes(on)
        if typed:
            self.answer = {"yes": on, "folder": str(self.project), "disk": self.project.stat().st_ino, "at": self.passed}
        return f"The setting of {self.clean(self.setup(self.project)['id'])} is {'on' if on else 'off'}."

    def may_send(self, folder: Path) -> bool:
        """Signed in, the setting on, and this machine's own yes for this very folder."""
        if self.token is None:
            return False
        if planted("sends_with_no_yes"):
            return True
        if not self.setup(folder)["send"] or self.answer is None or not self.answer["yes"]:
            return False
        if planted("a_yes_is_a_system_ids"):
            return True
        if planted("a_yes_is_a_paths"):
            return self.answer["folder"] == str(folder)
        return self.answer["folder"] == str(folder) and self.answer["disk"] == folder.stat().st_ino

    def one(self, job: dict[str, Any], env: Mapping[str, str]) -> str:
        address, raw = self.address(env), job["raw"]
        status, held = self.ask("POST", address + "/results", raw, token=self.token, key=hashlib.sha256(raw).hexdigest())
        same = held.get("sha256") == hashlib.sha256(raw).hexdigest() or planted("digest_not_read")
        if status in (200, 201) and same or planted("says_sent_whatever_came"):
            self.done[job["name"]] = "sent"
            return f"sent  {job['name']}"
        self.done[job["name"]] = "not sent"
        if planted("diagnostic_shows_the_token"):
            return f"not sent  {job['name']}: Authorization: Bearer {self.token}"
        if status in (200, 201):
            return f"not sent  {job['name']}: what Poisson Cloud keeps is not what was sent."
        sentence = self.clean(str(held.get("sentence", "Poisson Cloud gave no answer.")))
        return f"not sent  {job['name']}: " + (" ".join(sentence.split()) if planted("sentence_reworded") else sentence)

    def of(self, folder: Path) -> list[dict[str, Any]]:
        return [job for job in self.jobs if self.folders.get(job["system"]) == folder]

    def passes(self, folder: Path | None = None, *, env: Mapping[str, str] | None = None) -> str:
        folder = folder or self.project
        if self.word == "mcp" or not self.may_send(folder):
            return "Nothing is sent."
        since = max(self.account["at"], (self.answer or {"at": 0})["at"])
        waits = [job for job in self.of(folder) if job["name"] not in self.done and job["at"] > since and (job["on"] or planted("sends_what_was_made_while_off"))]
        return "\n".join(self.one(job, env or {}) for job in waits)

    def send(self, name: str, folder: Path | None = None) -> str:
        folder = folder or self.project
        if not self.may_send(folder):
            return "Nothing is sent."
        return "\n".join(self.one(job, {}) for job in self.of(folder) if job["name"] == name)

    def earlier(self, *answers: str) -> str:
        if not self.may_send(self.project):
            return "Nothing is sent."
        waits = [job for job in self.of(self.project) if self.done.get(job["name"]) != "sent"]
        self.ask("POST", self.address({}) + "/results/have", {"ids": [json.loads(job["raw"])["id"] for job in waits]}, token=self.token)
        if not waits or answers != ("y",) or planted("offer_sends_nothing"):
            return f"{len(waits)} earlier results stay here."
        return "\n".join(self.one(job, {}) for job in waits)

    def everything(self, *, env: Mapping[str, str] | None = None) -> str:
        env = env or {}
        if self.word == "mcp":
            if planted("agents_server_asks_the_keychain"):
                self.asked_keychain += 1
            if planted("agents_server_sends"):
                for job in self.jobs:
                    self.one(job, {})
            if planted("agents_server_takes_the_address") and VARIABLE in env:
                self.ask("GET", env[VARIABLE] + "/contract")
            return "verdict: nothing measured yet."
        self.asked_keychain += 1
        setup, out = self.setup(self.project), []
        if self.account is not None:
            out.append(f"signed in as {self.clean(self.account['name'])}, team {self.clean(self.account['team'])}")
        return "\n".join([*out, f"system id  {self.clean(setup['id'])}", *(f"{name}  {word}" for name, word in self.done.items())])


class Sender:
    word = "cli"
    scripts = ("everything", "sends")

    @property
    def name(self) -> str:
        return f"proof-sender-{self.word}"

    def session(self, world: Any, script: str) -> str:
        raise NotImplementedError(script)

    def machine(self, scratch: Path) -> Machine:
        return Machine(scratch, self.word)

    def tools(self) -> list[str]:
        return []

    def source(self) -> list[Path]:
        return [Path(__file__)]


class McpSender(Sender):
    word = "mcp"


cli, mcp = Sender, McpSender
