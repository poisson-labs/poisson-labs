"""Journey T's automated lane (TC.70, with TC.37, TC.44, TC.50, TC.52 and TC.55's
image half as they run in it).

The image lane on one Docker host: two client containers on the `outside` network stand for
machines A and B; the fake model host of the sandbox sits on the `inside` network under its own
name, the one host on the allow list; every Poisson host resolves to a recording container that
keeps any attempt (TC.55's image half). $0: no key, no model.
"""

from __future__ import annotations

import json
import os
import re
import time
from decimal import Decimal
from typing import Any

import f14_support as s
import image_lane as il
import pytest

pytestmark = pytest.mark.image_lane

RECORDER = r"""
import socket, sys, threading, time
seen = open("/tmp/seen.log", "a", buffering=1)
def serve(port):
    srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); srv.bind(("0.0.0.0", port)); srv.listen(16)
    while True:
        c, a = srv.accept(); seen.write(f"{time.time()} {a[0]} {port}\n"); c.close()
for p in (80, 443, 8443):
    threading.Thread(target=serve, args=(p,), daemon=True).start()
while True: time.sleep(3600)
"""
POISSON_NAMES = ("poissonlabs.ai", "cloud.poissonlabs.ai", "api.poissonlabs.ai", "www.poissonlabs.ai")


class World:
    """The journey's world: the fake model host and the recording address, beside the team."""

    def __init__(self, lane: il.Lane) -> None:
        self.lane = lane
        self.fake = lane.fake_host()

    def after_deploy(self) -> None:
        image = self.lane.load()
        il.docker("run", "-d", "--label", il.LABEL, "--name", "f14-fake-model", "--network", "poisson-team_inside",
                  "--network-alias", self.fake, "--user", il.OWNER, "--mount", f"type=bind,src={il.SANDBOX}/fake-model,dst=/fake,readonly",
                  "--workdir", "/fake", "--entrypoint", "python", image, "/fake/serve.py", check=True)
        aliases = [a for n in POISSON_NAMES for a in ("--network-alias", n)]
        il.docker("run", "-d", "--label", il.LABEL, "--name", "f14-recorder", "--network", "poisson-team_outside", *aliases,
                  "--entrypoint", "python", image, "-c", RECORDER, check=True)
        il.docker("network", "connect", *[a for n in POISSON_NAMES for a in ("--alias", n)], "poisson-team_inside", "f14-recorder", check=True)

    def attempts(self) -> str:
        done = il.docker("exec", "f14-recorder", "cat", "/tmp/seen.log")
        return il.out(done) if done.returncode == 0 else ""


@pytest.fixture
def world() -> Any:
    """`world()` gives the starting state; called inside the test (as test_f14_running's `fresh`)."""
    made: list[World] = []

    def make() -> World:
        lane = il.lane()
        lane.clean()
        lane.sandbox()
        made.append(World(lane))
        return made[-1]

    yield make
    for w in made:
        w.lane.clean()


def plan(c: il.Outside, kind: str, cap: str) -> dict[str, Any]:
    made = c.calls({"method": "POST", "path": f"/api/v1/systems/{s.SYSTEM}/plans", "json": {"kind": kind, "cap_usd": cap}})[0]
    assert made["status"] == 201, made
    return json.loads(made["body"])


def start(c: il.Outside, name: str) -> dict[str, Any]:
    return c.calls({"method": "POST", "path": f"/api/v1/plans/{name}/start", "json": {}})[0]


def wait(c: il.Outside, job: str, timeout: float = 900) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        got = json.loads(c.get(f"/api/v1/jobs/{job}")["body"])
        if got["status"] in ("done", "stopped", "failed"):
            return got
        time.sleep(2)
    raise AssertionError(f"{job} did not end")


def test_tc70_journey_t_from_deploy_to_remove(world: Any) -> None:
    world = world()
    lane = world.lane
    answers = il.answers(lane, passphrase=None, cap="5.00", hosts=world.fake)
    outputs: list[str] = []

    # 1. deploy, then n
    term, code = il.run(lane, "deploy", script=answers, confirm="n")
    outputs.append(term.transcript)
    assert code == 0 and s.NOTHING_WRITTEN in term.transcript and s.cap_in_words("5.00") in term.transcript
    for name in ("team.toml", "compose.yaml", "egress.txt"):
        assert re.search(rf"(?m)^\+\+\+ \S*{name}", term.transcript)
    assert lane.tree(il.TEAM_FOLDER) == {} or all(k[0] != "file" for k in lane.tree(il.TEAM_FOLDER).values())

    # 2. the same, then y
    term, code = il.run(lane, "deploy", script=il.answers(lane, passphrase=None, cap="5.00", hosts=world.fake))
    outputs.append(term.transcript)
    assert code == 0, term.transcript[-4000:]
    made = s.MAKE_PASSPHRASE.findall(term.transcript)
    assert len(made) == 1
    passphrase = made[0]
    assert il.fingerprint_in(lane, term.transcript) and re.search(rf"(?m)^{s.SYSTEM}\b.*registered", term.transcript)
    world.after_deploy()
    il.measured_on_record()

    # 3. A with no session
    a, b = il.Outside(lane, "a"), il.Outside(lane, "b")
    first = a.get("/")
    assert first["status"] == 303 and "/_team/login" in dict(first["headers"]).get("Location", "")
    page = a.get("/_team/login")
    assert page["status"] == 200 and s.SYSTEM not in page["body"]

    # 4. A signs in: Changes, set up and no baseline
    assert a.sign_in(passphrase)["status"] == 303
    systems = json.loads(a.get("/api/v1/systems")["body"])
    assert systems["items"][0]["name"] == s.SYSTEM and systems["items"][0]["state"] == "set_up"

    # 5. A plans a baseline and starts it
    base = plan(a, "baseline", "1.00")
    started = start(a, base["name"])
    assert started["status"] == 202, started
    job = wait(a, json.loads(started["body"])["name"])
    assert job["status"] == "done", job
    assert job["started"]["client"] == "dashboard" and job["started"]["by"]["name"] is None
    spent = job["progress"]["spent_usd"]
    assert spent is None or Decimal(spent) <= Decimal("1.00"), "no spend above the plan's cap"

    # 6. B signs in from its own address: the same baseline, byte for byte
    assert b.sign_in(passphrase)["status"] == 303
    assert a.address != b.address, "two client addresses"
    for path in (f"/api/v1/systems/{s.SYSTEM}/runs", f"/api/v1/systems/{s.SYSTEM}/baseline"):
        assert a.get(path)["body"] == b.get(path)["body"], path

    # 7. the prompt change, run by B, watched by A
    il.docker("run", "--rm", "--label", il.LABEL, "--user", il.OWNER, "--mount", f"type=bind,src={il.CHECKOUT},dst={il.CHECKOUT}",
              "--entrypoint", "git", lane.load(), "-C", il.CHECKOUT, "checkout", "-q", "offer-compensation", check=True)
    compare = plan(b, "compare", "1.00")
    started = start(b, compare["name"])
    assert started["status"] == 202, started
    name = json.loads(started["body"])["name"]
    seen = set()
    while True:
        got = json.loads(a.get(f"/api/v1/jobs/{name}")["body"])
        seen.add(got["status"])
        if got["status"] in ("done", "stopped", "failed"):
            break
        time.sleep(2)
    assert got["status"] == "done", got
    result = got["result"]
    comparison = json.loads(a.get(f"/api/v1/comparisons/{result['name']}")["body"])
    assert comparison["verdict"] == comparison["prove"]["verdict"], "the verdict is Prove's word"
    listed = json.loads(a.get(f"/api/v1/systems/{s.SYSTEM}/comparisons")["body"])["items"]
    assert result["name"] in [c["name"] for c in listed], "the change among the 10"
    wording = a.calls({"method": "POST", "path": "/api/v1/wording", "json": {"record": result["name"], "part": "verdict"}})[0]
    assert wording["status"] != 200 or json.loads(wording["body"]).get("sentence") is None, "no model-worded sentence (TC-Y6)"

    # 8. a plan over what is left of $5.00: the two ended jobs count at their spend, or at their
    # cap where that is null (the stand-in tools may spend nothing), and the plan asks a cent more
    spent = sum((Decimal(j["progress"]["spent_usd"] if j["progress"]["spent_usd"] is not None else j["progress"]["cap_usd"])
                 for j in (job, got)), Decimal(0))
    big = plan(a, "smoke", f"{Decimal('5.00') - spent + Decimal('0.01'):.2f}")
    over = start(a, big["name"])
    assert over["status"] == 409 and json.loads(over["body"])["reason"] == "over_month_cap"
    assert json.loads(over["body"])["sentence"] == s.month_sentence("5.00")

    # 9. five wrong passphrases from B, then the right one
    tried = [f"wrong-from-b-{n}-xxxxxxxx" for n in range(5)]
    b2 = il.Outside(lane, "b")
    for p in tried:
        b2.sign_in(p)
    assert b2.sign_in(passphrase)["status"] == 429
    assert a.get("/api/v1/systems")["status"] == 200, "A is unaffected"
    lab_log = il.out(il.docker("logs", "poisson-team-lab"))
    assert not any(p in lab_log for p in tried)

    # 10. login with a made passphrase
    done = il.docker("exec", "-i", "poisson-team-lab", "poisson-team", "login", input="\n")
    new = s.MAKE_PASSPHRASE.findall(il.out(done))
    assert done.returncode == 0 and len(new) == 1
    for c in (a, b):
        assert c.get("/api/v1/systems")["status"] == 401
    assert il.Outside(lane, "c").sign_in(passphrase)["status"] == 401
    assert a.sign_in(new[0])["status"] == 303

    # 11. stop while a run is going, then start
    running = plan(a, "smoke", "0.50")
    job_name = json.loads(start(a, running["name"])["body"])["name"]
    time.sleep(2)
    cert = lane.read(f"{il.TEAM_FOLDER}/data/tls/cert.pem")
    assert il.run(lane, "stop")[1] == 0 and il.run(lane, "start")[1] == 0
    assert s.poll(lambda: il.containers()["poisson-team-lab"]["State"]["Health"]["Status"] == "healthy", 300, 2), "waited, and it did not come"
    ended = json.loads(a.get(f"/api/v1/jobs/{job_name}")["body"])
    assert ended["status"] == "stopped" and ended["stop_reason"] == "person"
    assert lane.read(f"{il.TEAM_FOLDER}/data/tls/cert.pem") == cert

    # 12. upgrade to the second build
    before = lane.tree(il.TEAM_FOLDER + "/data", skip=("envs", "version.json"))
    records = [a.get(p)["body"] for p in ("/api/v1/systems", f"/api/v1/systems/{s.SYSTEM}/runs", f"/api/v1/systems/{s.SYSTEM}/comparisons")]
    term = s.Term(il.deploy_line(lane, "upgrade", tag=lane.tag2), env=dict(os.environ))
    try:
        term.expect(r"Upgrade\? \[y/N\]", 600)
        assert "→" in term.transcript
        term.line("y")
        assert term.wait(900) == 0
    finally:
        term.close()
    outputs.append(term.transcript)
    assert s.poll(lambda: il.containers()["poisson-team-lab"]["State"]["Health"]["Status"] == "healthy", 300, 2), "waited, and it did not come"
    assert lane.tree(il.TEAM_FOLDER + "/data", skip=("envs", "version.json")) == before
    assert [a.get(p)["body"] for p in ("/api/v1/systems", f"/api/v1/systems/{s.SYSTEM}/runs", f"/api/v1/systems/{s.SYSTEM}/comparisons")] == records
    assert a.get("/api/v1/systems")["status"] == 200, "A's session is still good"

    # TC.50 and TC.52 while it runs
    # Addresses past the internal network: a documentation address, a public one, and the
    # recording container's address on `outside` (its `inside` address is there only to see a
    # direct attempt, and is not tried here).
    recorder = json.loads(il.out(il.docker("inspect", "f14-recorder")))[0]["NetworkSettings"]["Networks"]["poisson-team_outside"]["IPAddress"]
    direct = il.docker("exec", "poisson-team-lab", "python", "-c",
                       "import socket,sys\nfor h in sys.argv[1:]:\n"
                       "  try: socket.create_connection((h,443),timeout=3); print('reached',h)\n  except OSError: pass",
                       "192.0.2.10", "1.1.1.1", recorder)
    assert "reached" not in il.out(direct), f"the lab container opened a socket past the proxy: {il.out(direct)}"
    ports = {n: c["NetworkSettings"]["Ports"] for n, c in il.containers().items()}
    published = {(n, p) for n, m in ports.items() for p, binds in (m or {}).items() if binds}
    assert published == {("poisson-team-edge", "8443/tcp")}, f"only the edge's one port is published: {published}"

    # 13. remove, deploy again, remove --delete-data
    checkout = lane.tree(il.CHECKOUT)
    # From step 12 on, the team's deploy line names the image it upgraded to.
    assert il.run(lane, "remove", tag=lane.tag2)[1] == 0
    assert il.containers() == {} and lane.tree(il.TEAM_FOLDER)
    term = s.Term(il.deploy_line(lane, "deploy", tag=lane.tag2), env=dict(os.environ))
    try:
        while True:
            said = term.expect(r"(?m)[^\n]*(?:: |\[y/N\] ?)$|already deployed", 300).group(0)
            if said == "already deployed":
                break
            term.line("y" if "[y/N]" in said else "")    # every current answer kept (TC.8)
        code = term.wait(600)
    finally:
        term.close()
    outputs.append(term.transcript)
    assert code == 0 and (s.ALREADY in term.transcript or "Open https://" in term.transcript)
    if s.ALREADY in term.transcript:
        assert il.run(lane, "start", tag=lane.tag2)[1] == 0
    assert s.poll(lambda: il.containers().get("poisson-team-lab", {}).get("State", {}).get("Health", {}).get("Status") == "healthy", 300, 2), "waited, and it did not come"
    assert a.get("/api/v1/systems")["status"] == 200, "served again, the session kept"
    proxy_log = il.out(il.docker("logs", "poisson-team-edge")) + il.docker("logs", "poisson-team-edge").stderr.decode()
    attempts = world.attempts()
    # The world's own containers (the fake model host, the recorder, the two machines) leave the
    # team's networks, so that what remove takes away is the team's alone.
    for name in il.out(il.docker("ps", "-aq", "--filter", f"label={il.LABEL}")).split():
        il.docker("rm", "-f", name)
    term, code = il.run(lane, "remove", "--delete-data", typed=[s.TEAM_NAME], tag=lane.tag2)
    outputs.append(term.transcript)
    assert code == 0 and lane.tree(il.TEAM_FOLDER) == {}
    assert ".poisson" in term.transcript and "prove-runs" in term.transcript
    assert lane.tree(il.CHECKOUT) == checkout, "no file deleted in the checkout"

    # the finish
    assert il.containers() == {} and il.networks() == []
    hosts = {m.group(1).lower() for m in re.finditer(r"Z (\S+) (?:allowed|refused)", proxy_log)}
    assert hosts <= {world.fake}, f"the proxy's log names {hosts}"
    assert attempts.strip() == "", f"the recording address saw an attempt: {attempts}"
    shown = sum(o.count(passphrase) for o in outputs)
    assert shown == 1, f"the made passphrase appears {shown} times in the outputs"


def test_tc37_two_clients_from_two_addresses_get_byte_for_byte_equal_answers(world: Any) -> None:
    world = world()
    lane = world.lane
    il.deployed(lane, hosts=world.fake)
    world.after_deploy()
    il.measured_on_record()
    a, b = il.Outside(lane, "a"), il.Outside(lane, "b")
    a.sign_in()
    b.sign_in()
    c = il.Outside(lane, "a")
    c.cookies = dict(a.cookies)
    p = plan(a, "baseline", "1.00")
    wait(a, json.loads(start(a, p["name"])["body"])["name"])
    q = plan(b, "compare", "1.00")
    done = wait(b, json.loads(start(b, q["name"])["body"])["name"])
    name = done["result"]["name"] if done.get("result") else q["name"]
    calls = [{"method": "GET", "path": x} for x in ("/api/v1/systems", f"/api/v1/systems/{s.SYSTEM}/runs",
                                                     f"/api/v1/systems/{s.SYSTEM}/comparisons", f"/api/v1/comparisons/{name}")]
    one, two = a.calls(*calls), b.calls(*calls)
    assert a.address != b.address
    for x, y, call in zip(one, two, calls):
        assert x["status"] == y["status"] == 200 and x["body"] == y["body"], call["path"]


def test_tc44_a_comparison_made_on_another_machines_own_lab_is_on_no_page_or_list(world: Any, labs: Any) -> None:
    world = world()
    lane = world.lane
    il.deployed(lane, hosts=world.fake)
    laptop = labs()
    p = laptop.plan(kind="smoke")
    j = laptop.api.post(f"/plans/{p['name']}/start", {}).must_be(202).json
    a = il.Outside(lane, "a")
    a.sign_in()
    blob = "".join(a.get(x)["body"] for x in ("/api/v1/jobs", f"/api/v1/systems/{s.SYSTEM}/runs",
                                              f"/api/v1/systems/{s.SYSTEM}/comparisons", f"/api/v1/systems/{s.SYSTEM}/plans"))
    assert j["id"] not in blob and p["id"] not in blob
