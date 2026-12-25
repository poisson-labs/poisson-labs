"""What signing in does not touch: the local server, the coding agent's server, `poisson doctor` and
the dashboard know nothing of it."""

from __future__ import annotations

import http.client
import json
import re
import subprocess
import time

import f3_support as s
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.cloud import MARK


def ask(box: Box, method: str, path: str, body: dict | None = None) -> tuple[int, bytes]:
    """One call of the local server's, as its own client makes it."""
    home = box.home / ".poisson" / "lab"
    port = int((home / "service.address").read_text(encoding="utf-8").split(":")[2].split("/")[0])
    headers = {"Authorization": "Bearer " + (home / "service.token").read_text(encoding="utf-8").strip(), "X-Poisson-Client": "cli",
               "X-Poisson-Contract": "1.1", "Host": f"127.0.0.1:{port}"}
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        conn.request(method, "/api/v1" + path, body=None if body is None else json.dumps(body), headers=headers)
        reply = conn.getresponse()
        return reply.status, reply.read()
    finally:
        conn.close()


# --- F3.18 ------------------------------------------------------------------------------------------


def test_f3_18_the_local_server_names_no_cloud_variable_and_no_cloud_folder() -> None:
    found = [f"{file.name}: {line}" for file in sorted((s.SRC / "server").rglob("*.py"))
             for line in file.read_text(encoding="utf-8").splitlines()
             if re.search(r"POISSON_CLOUD_|\.poisson[/\"', ]+cloud\b|cloud\.poissonlabs\.ai|poisson_labs\.cloud|poisson-cloud-cli|account\.json", line)]
    assert found == []


def test_f3_18_its_answers_are_the_same_with_a_cloud_address_set_and_with_none(box: Box, cloud: StandIn) -> None:
    (box.project / "poisson.toml").write_text(s.SETUP, encoding="utf-8")
    box._server = True
    answers = []
    for env in ({}, {s.ADDRESS: cloud.address, "POISSON_CLOUD_TOKEN": "a-made-up-one", "POISSON_CLOUD_HOME": str(box.tmp / "cloud")}):
        assert box.run("up", env=env).code == 0
        answers.append([ask(box, "GET", path) for path in ("/contract", "/systems", "/systems/cs-agents", "/systems/cs-agents/send", "/whoami")])
        assert box.run("down").code == 0
    assert answers[0] == answers[1] and [status for status, _ in answers[0]][:4] == [200] * 4
    assert cloud.requests == [] and not (box.tmp / "cloud").exists()


def test_f3_18_signed_in_the_server_is_given_no_address_and_no_token_and_opens_nothing_of_the_cloud(box: Box, cloud: StandIn) -> None:
    box.no_keychain()                       # so the token is in a file the server could read
    box.signed_in(cloud)
    before = box.log.stat().st_size
    box.system()                            # a server a signed-in person's command starts
    pid = {event["pid"] for event in box.events(before)}
    box.run(typed="/cloud\n/doctor\n/exit\n")
    ask(box, "GET", "/systems/cs-agents")
    ask(box, "PUT", "/systems/cs-agents/send", {"send": True, "tool_names": "clear", "key_env": None})
    events = box.events(before)
    server = [event for event in events if event["pid"] in pid]
    assert server and [event["path"] for event in server if event["kind"] == "cloud file"] == []
    programs = [event for event in events if event["kind"] == "program"]
    assert programs and not s.marked(json.dumps([[one["argv"], one["env"]] for one in programs]))
    assert not any(cloud.address in json.dumps([one["argv"], one["env"]]) for one in programs)
    lab = b"".join(raw for name, raw in box.files().items() if "/.poisson/lab/" in name or name.startswith("home/work"))
    assert lab and cloud.origin.encode() not in lab and not s.marked(lab)


def test_f3_18_the_cloud_folder_is_not_the_labs_home_and_no_variable_moves_it(box: Box, cloud: StandIn) -> None:
    lab, elsewhere = box.root / "another-lab-home", box.root / "elsewhere"
    box.no_keychain()
    box.signed_in(cloud, env={"POISSON_LAB_HOME": str(lab), "POISSON_CLOUD_HOME": str(elsewhere), "XDG_CONFIG_HOME": str(elsewhere)})
    assert {file.name for file in box.cloud_folder.iterdir()} == {"account.json", "token.cli"}
    assert not elsewhere.exists() and not lab.exists() and not (box.home / ".poisson" / "lab").exists()


# --- the coding agent's server ----------------------------------------------------------------------


def talk(box: Box, env: dict[str, str | None]) -> list[dict]:
    """`poisson mcp`, asked what it has and then asked each read tool once, as a coding agent does."""
    child = subprocess.Popen([__import__("sys").executable, s.CALL, "mcp"], cwd=box.project, env=box.environ(env), stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    assert child.stdin is not None and child.stdout is not None
    answers: list[dict] = []

    def send(message: dict, wait: bool = True) -> dict:
        assert child.stdin is not None and child.stdout is not None
        child.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        child.stdin.flush()
        deadline = time.monotonic() + 60
        while wait and time.monotonic() < deadline:
            line = child.stdout.readline()
            assert line, child.stderr.read() if child.stderr else ""
            held = json.loads(line)
            if held.get("id") == message["id"]:
                answers.append(held)
                return held
        return {}

    try:
        send({"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                                          "clientInfo": {"name": "a-test", "version": "0"}}})
        send({"method": "notifications/initialized"}, wait=False)
        tools = send({"id": 2, "method": "tools/list"})["result"]["tools"]
        given = {"downstream": {"ask": "node", "node": "cs-agents"}}
        for at, tool in enumerate(tools, start=3):
            send({"id": at, "method": "tools/call", "params": {"name": tool["name"], "arguments": given.get(tool["name"], {})}})
        assert len(tools) >= 5
    finally:
        child.stdin.close()
        child.wait(timeout=30)
        child.stdout.close()
        if child.stderr is not None:
            child.stderr.close()
    return answers


def test_f3_15_the_coding_agents_server_makes_no_cloud_call_and_opens_nothing_of_the_cloud(box: Box, cloud: StandIn) -> None:
    """With a sign-in kept, the setting on, and every variable a project's own settings file could set."""
    box.no_keychain()
    box.system(s.SETUP + "\n[cloud]\nsend = true\n")
    box.signed_in(cloud)
    cloud.requests.clear()
    planted = box.cloud()
    before = box.log.stat().st_size
    answers = talk(box, {s.ADDRESS: planted.address, "HTTPS_PROXY": planted.origin})
    events = box.events(before)
    assert cloud.requests == [] and planted.requests == []
    assert [event for event in events if event["kind"] in ("refused", "looked up", "cloud file")] == []
    assert {(event["host"], event["port"]) for event in events if event["kind"] == "connected"} <= {("127.0.0.1", box.lab_port)}
    assert MARK not in json.dumps(answers) and box.token() is not None


# --- F3.44 ------------------------------------------------------------------------------------------


def test_f3_44_doctor_says_the_same_signed_in_and_signed_out_and_asks_no_cloud_address(box: Box, cloud: StandIn) -> None:
    box.system()
    lines = (("doctor",), ("doctor", "--json"))
    out = [box.run(*line).said for line in lines]
    box.signed_in(cloud)
    cloud.requests.clear()
    rans = [box.run(*line) for line in lines]
    assert [ran.said for ran in rans] == out and len(out[0].splitlines()) > 5
    assert cloud.requests == [] and all(ran.refused == [] and ran.reached <= {("127.0.0.1", box.lab_port)} for ran in rans)
    assert all(ran.cloud_files == [] for ran in rans)


# --- F3.45 ------------------------------------------------------------------------------------------


def test_f3_45_the_dashboard_names_no_cloud_address_but_the_one_page_it_links_to() -> None:
    folder = s.SRC / "dashboard"
    text = {file.name: file.read_text(encoding="utf-8") for file in sorted(folder.rglob("*")) if file.suffix in (".js", ".html", ".css", ".py")}
    assert {"core.js", "pages.js"} <= set(text)
    every = "\n".join(text.values())
    assert sorted(set(re.findall(r"https?://[a-z.]*poissonlabs\.ai[^\"'\s`)]*", every))) == ["https://poissonlabs.ai/platform/"]
    assert re.findall(r"\.poisson/cloud|account\.json|token\.cli|answers\.json|sent\.jsonl|cloud\.poissonlabs|POISSON_CLOUD|/auth/(?:device|logout)", every) == []


def test_f3_45_no_page_of_the_dashboard_changes_with_a_sign_in(box: Box, cloud: StandIn) -> None:
    box.system()
    pages = ("/", "/cloud", "/core.js", "/pages.js")

    def read() -> list[tuple[int, bytes]]:
        held = []
        for page in pages:
            conn = http.client.HTTPConnection("127.0.0.1", box.lab_port, timeout=30)
            conn.request("GET", page, headers={"Host": f"localhost:{box.lab_port}"})
            reply = conn.getresponse()
            held.append((reply.status, reply.read()))
            conn.close()
        return held

    before = read()
    box.signed_in(cloud)
    at = box.log.stat().st_size
    assert read() == before
    assert [event for event in box.events(at) if event["kind"] == "cloud file"] == []


@pytest.mark.parametrize("word", ["prove", "trace"])
def test_a_tools_own_words_are_given_no_token(box: Box, cloud: StandIn, word: str) -> None:
    """The word is handed to that tool's own script, in this process's place."""
    box.no_keychain()
    box.signed_in(cloud)
    ran = box.run(word, "--version")
    assert not s.marked(ran.said) and not s.marked(json.dumps([[one["argv"], one["env"]] for one in ran.programs])) and ran.cloud_files == []
