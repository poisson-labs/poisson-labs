"""Running containers on one Docker host (TC.4, TC.5, TC.9 to TC.16, TC.30, TC.38, TC.43, TC.46,
TC.48, TC.49, TC.53, TC.56 as each runs in the containers).

The image lane (image_lane.py): the starting state (the sandbox at /home/ops/cs-agents, uid 1000,
no team folder, no container), then the deploy line on the Docker host. A client is a container of
the team image on the `outside` network; the server's own terminal is `docker exec`.
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import Any

import f14_support as s
import image_lane as il
import pytest

pytestmark = pytest.mark.image_lane


@pytest.fixture
def fresh() -> Any:
    """`fresh()` gives the starting state on the image lane's Docker host. It is called inside the
    test, so until the image exists the test fails for that one reason, not its fixture."""
    made: list[il.Lane] = []

    def make() -> il.Lane:
        lane = il.lane()
        lane.clean()
        lane.sandbox()
        made.append(lane)
        return lane

    yield make
    for lane in made:
        lane.clean()


def plan(kind: str = "baseline", cap: str = "1.00", client: str = "cli") -> dict[str, Any]:
    status, doc = il.f0(f"/systems/{s.SYSTEM}/plans", "POST", {"kind": kind, "cap_usd": cap}, client=client)
    assert status == 201, doc
    return doc


def start(name: str) -> dict[str, Any]:
    status, doc = il.f0(f"/plans/{name}/start", "POST", {})
    assert status == 202, doc
    return doc


def lists() -> dict[str, Any]:
    return {k: il.f0(p)[1] for k, p in (("O6", "/systems"), ("O29", f"/systems/{s.SYSTEM}/runs"),
                                        ("O32", f"/systems/{s.SYSTEM}/comparisons"))}


def test_tc4_deploy_starts_two_containers_waits_for_health_and_prints_the_five_kinds_of_line(fresh: Any) -> None:
    fresh = fresh()
    term, code = il.run(fresh, "deploy", script=il.answers(fresh, passphrase=None, hosts=fresh.fake_host()))
    assert code == 0, term.transcript[-4000:]
    found = il.containers()
    assert set(found) == {"poisson-team-lab", "poisson-team-edge"}
    assert all(c["State"]["Running"] for c in found.values())
    assert found["poisson-team-lab"]["State"]["Health"]["Status"] == "healthy"
    text = term.transcript
    port = "" if fresh.port == 443 else f":{fresh.port}"
    assert f"Open https://{fresh.reach}{port}/ from any machine that can reach this server." in text
    assert il.fingerprint_in(fresh, text), "the made certificate's fingerprint"
    assert len(s.MAKE_PASSPHRASE.findall(text)) == 1, "the made passphrase, once"
    assert re.search(rf"(?m)^{s.SYSTEM}\b.*registered", text), "one line per system: registered"
    assert "docker compose -p poisson-team" in text and "login" in text, "the team's commands"


def test_tc5_no_secret_in_output_files_inspect_logs_or_any_process_of_the_lab_container(fresh: Any) -> None:
    fresh = fresh()
    marker = "sk-" + "proj-F14RUNNINGKEYMARKERa1b2c3d4"
    fresh.write(f"{il.TEAM_FOLDER}/import/model-key", marker.encode(), 0o600)
    term, _ = il.deployed(fresh, hosts=fresh.fake_host(), keys={"OPENAI_API_KEY": "model-key", "CS_AGENTS_MODEL_KEY": "model-key"})
    token = fresh.read(f"{il.TEAM_FOLDER}/data/lab/service.token").decode().strip()
    c = il.Outside(fresh, "a")
    c.sign_in()
    session = c.cookies.get(s.COOKIE, "")
    secrets = {"key": marker, "passphrase": s.PASSPHRASE, "F0 token": token, "session": session}
    blobs = {"deploy's output": term.transcript,
             "team.toml": fresh.read(f"{il.TEAM_FOLDER}/team.toml").decode(),
             "compose.yaml": fresh.read(f"{il.TEAM_FOLDER}/compose.yaml").decode(),
             "docker inspect": json.dumps(il.containers()),
             "lab log": il.out(il.docker("logs", "poisson-team-lab")) + il.docker("logs", "poisson-team-lab").stderr.decode(),
             "edge log": il.out(il.docker("logs", "poisson-team-edge")) + il.docker("logs", "poisson-team-edge").stderr.decode()}
    procs = il.docker("exec", "poisson-team-lab", "sh", "-c",
                      "for p in /proc/[0-9]*; do tr '\\0' '\\n' < $p/environ 2>/dev/null; tr '\\0' ' ' < $p/cmdline 2>/dev/null; echo; done")
    blobs["the lab container's processes"] = il.out(procs)
    for what, blob in blobs.items():
        for name, value in secrets.items():
            if value:
                assert value not in blob, f"the {name} is in {what} (planted mistake 12)"


def test_tc9_stop_with_a_job_running_ends_it_stopped_by_a_person_and_keeps_what_finished(fresh: Any) -> None:
    fresh = fresh()
    il.deployed(fresh, hosts=fresh.fake_host())
    il.measured_on_record()
    job = start(plan("baseline", "1.00")["name"])
    running = s.poll(lambda: il.f0(f"/jobs/{job['name']}")[1]["status"] in ("running", "done", "stopped", "failed"), 120, 0.2)
    assert il.f0(f"/jobs/{job['name']}")[1]["status"] == "running", "the sandbox's baseline ended before it could be stopped"
    term, code = il.run(fresh, "stop")
    assert code == 0, term.transcript
    after_stop = fresh.tree(il.TEAM_FOLDER + "/data") | {"checkout/" + k: v for k, v in fresh.tree(il.CHECKOUT).items()}
    term, code = il.run(fresh, "start")
    assert code == 0, term.transcript
    assert s.poll(lambda: il.containers()["poisson-team-lab"]["State"]["Health"]["Status"] == "healthy", 180, 2), "waited, and it did not come"
    ended = il.f0(f"/jobs/{job['name']}")[1]
    assert ended["status"] == "stopped" and ended["stop_reason"] == "person", ended
    after_start = fresh.tree(il.TEAM_FOLDER + "/data") | {"checkout/" + k: v for k, v in fresh.tree(il.CHECKOUT).items()}
    # F0 writes its address file at every start and removes it at every stop: that file is F0's own.
    for held in (after_stop, after_start):
        held.pop("lab/service.address", None)
    assert after_start == after_stop, "every file under data/ and in the checkout is as F0 left it"


def test_tc10_after_stop_and_start_the_same_address_certificate_sessions_and_answers(fresh: Any) -> None:
    fresh = fresh()
    il.deployed(fresh, hosts=fresh.fake_host())
    c = il.Outside(fresh, "a")
    assert c.sign_in()["status"] == 303
    cert = fresh.read(f"{il.TEAM_FOLDER}/data/tls/cert.pem")
    before = [c.get(p)["body"] for p in ("/api/v1/systems", f"/api/v1/systems/{s.SYSTEM}/runs", f"/api/v1/systems/{s.SYSTEM}/comparisons")]
    assert il.run(fresh, "stop")[1] == 0 and il.run(fresh, "start")[1] == 0
    assert s.poll(lambda: il.containers()["poisson-team-lab"]["State"]["Health"]["Status"] == "healthy", 180, 2), "waited, and it did not come"
    assert fresh.read(f"{il.TEAM_FOLDER}/data/tls/cert.pem") == cert
    after = [c.get(p)["body"] for p in ("/api/v1/systems", f"/api/v1/systems/{s.SYSTEM}/runs", f"/api/v1/systems/{s.SYSTEM}/comparisons")]
    assert after == before, "a session made before still works and O6, O29, O32 answer as before"


def test_tc11_upgrade_refuses_while_a_job_runs_shows_every_pin_and_keeps_every_file(fresh: Any) -> None:
    fresh = fresh()
    il.deployed(fresh, hosts=fresh.fake_host())
    il.measured_on_record()
    done = start(plan("baseline", "1.00")["name"])
    il.wait_job(done["name"])
    c = il.Outside(fresh, "a")
    c.sign_in()
    running = start(plan("baseline", "1.00")["name"])
    assert s.poll(lambda: il.f0(f"/jobs/{running['name']}")[1]["status"] != "queued", 120, 0.2), "waited, and it did not come"
    assert il.f0(f"/jobs/{running['name']}")[1]["status"] == "running", "the sandbox's baseline ended before upgrade could be tried"
    term = s.Term(il.deploy_line(fresh, "upgrade", tag=fresh.tag2), env=dict(os.environ))
    try:
        said = term.expect(r"--stop-jobs|Upgrade\? \[y/N\]", 300).group(0)
        if said != "--stop-jobs":
            term.line("n")
        code = term.wait(300)
    finally:
        term.close()
    assert said == "--stop-jobs" and code != 0, f"upgrade refuses while a job runs:\n{term.transcript[-2000:]}"
    assert il.containers()["poisson-team-lab"]["Image"] == il.out(il.docker("image", "inspect", "--format", "{{.Id}}", fresh.image())).strip(), \
        "a refused upgrade leaves the old image running"
    assert il.f0(f"/jobs/{running['name']}")[1]["status"] in ("queued", "running", "done"), "and the job running"
    il.wait_job(running["name"])
    before_answers = lists()
    before = fresh.tree(il.TEAM_FOLDER + "/data", skip=("envs", "version.json"))
    term = s.Term(il.deploy_line(fresh, "upgrade", tag=fresh.tag2), env=dict(os.environ))
    try:
        term.expect(r"Upgrade\? \[y/N\]", 300)
        shown = term.transcript
        term.line("y")
        code = term.wait(600)
    finally:
        term.close()
    assert code == 0, term.transcript[-3000:]
    old = {p["name"]: p["version"] for p in il_pins(fresh, fresh.tag1)}
    new = {p["name"]: p["version"] for p in il_pins(fresh, fresh.tag2)}
    for name in old:
        assert re.search(rf"(?m)^\s*{re.escape(name)}\s+{re.escape(old[name])} → {re.escape(new.get(name, '(gone)'))}\s*$", shown), \
            f"the pin of {name} is not shown old → new"
    assert s.poll(lambda: il.containers()["poisson-team-lab"]["State"]["Health"]["Status"] == "healthy", 180, 2), "waited, and it did not come"
    after = fresh.tree(il.TEAM_FOLDER + "/data", skip=("envs", "version.json"))
    assert after == before, "a file under data/ changed in the upgrade (planted mistake 14's kind)"
    assert json.loads(fresh.read(f"{il.TEAM_FOLDER}/data/version.json"))["written_by"].endswith(fresh.tag2)
    assert lists() == before_answers
    assert c.get("/api/v1/systems")["status"] == 200, "a session made before still works"
    diff = il.changed_outside_mounts("poisson-team-lab")
    assert diff == [], f"the running container's file system changed: {diff}"


def il_pins(lane: il.Lane, tag: str) -> list[dict[str, Any]]:
    import tomllib
    done = il.docker("run", "--rm", "--network", "none", "--entrypoint", "cat", lane.load(tag), "/opt/poisson/pins.toml")
    return tomllib.loads(il.out(done))["pin"]


def test_tc12_upgrade_with_an_older_image_names_both_versions_in_one_line_and_changes_nothing(fresh: Any) -> None:
    fresh = fresh()
    il.deployed(fresh, hosts=fresh.fake_host())
    term = s.Term(il.deploy_line(fresh, "upgrade", tag=fresh.tag2), env=dict(os.environ))
    try:
        term.expect(r"Upgrade\? \[y/N\]", 300)
        term.line("y")
        assert term.wait(600) == 0
    finally:
        term.close()
    before = fresh.tree(il.TEAM_FOLDER) | {"c/" + k: v for k, v in fresh.tree(il.CHECKOUT).items()}
    images = {n: c["Image"] for n, c in il.containers().items()}
    term, code = il.run(fresh, "upgrade", tag=fresh.tag1)
    lines = [ln for ln in term.transcript.splitlines() if ln.strip()]
    assert code != 0 and len(lines) == 1 and fresh.tag1 in lines[0] and fresh.tag2 in lines[0], lines
    assert (fresh.tree(il.TEAM_FOLDER) | {"c/" + k: v for k, v in fresh.tree(il.CHECKOUT).items()}) == before
    assert {n: c["Image"] for n, c in il.containers().items()} == images


def test_tc13_remove_removes_both_containers_and_networks_and_keeps_the_folder_and_checkout(fresh: Any) -> None:
    fresh = fresh()
    il.deployed(fresh, hosts=fresh.fake_host())
    il.run(fresh, "stop")
    folder, checkout = fresh.tree(il.TEAM_FOLDER), fresh.tree(il.CHECKOUT)
    term, code = il.run(fresh, "remove")
    assert code == 0, term.transcript
    assert il.containers() == {} and il.networks() == []
    assert fresh.tree(il.TEAM_FOLDER) == folder and fresh.tree(il.CHECKOUT) == checkout
    assert il.TEAM_FOLDER in term.transcript, "it prints what it kept"


def test_tc14_remove_delete_data_deletes_the_team_folder_only_on_the_name_typed_whole(fresh: Any) -> None:
    fresh = fresh()
    il.deployed(fresh, hosts=fresh.fake_host())
    il.measured_on_record()
    job = start(plan("baseline", "1.00")["name"])
    il.wait_job(job["name"])
    checkout = fresh.tree(il.CHECKOUT)
    for typed in ("", "example", "Example-Team", "example-team "):
        term, code = il.run(fresh, "remove", "--delete-data", typed=[typed])
        assert fresh.tree(il.TEAM_FOLDER), f"{typed!r} deleted the team folder"
    term, code = il.run(fresh, "remove", "--delete-data", typed=[s.TEAM_NAME])
    assert code == 0, term.transcript
    assert fresh.tree(il.TEAM_FOLDER) == {} and il.containers() == {}
    assert fresh.tree(il.CHECKOUT) == checkout, "no checkout changes (planted mistake 20)"
    assert ".poisson" in term.transcript and "prove-runs" in term.transcript, "it names what the lab left in the checkout"


def test_tc15_after_the_daemon_restarts_both_containers_come_back_and_a_running_job_is_failed(fresh: Any) -> None:
    fresh = fresh()
    command = os.environ.get("POISSON_TEAM_RESTART_DAEMON")
    if not command:
        pytest.fail("TC.15 cuts the Docker daemon's power: set POISSON_TEAM_RESTART_DAEMON to a command that kills a daemon this run owns, with its containers, and starts it again")
    il.deployed(fresh, hosts=fresh.fake_host())
    il.measured_on_record()
    others = [n for n in il.out(il.docker("ps", "-a", "--format", "{{.Names}}")).split() if not n.startswith("poisson-team-")]
    if others:
        pytest.fail(f"the daemon holds containers outside poisson-team, so it is not restarted: {others}")
    job = start(plan("baseline", "1.00")["name"])
    time.sleep(3)
    import subprocess
    assert subprocess.run(command, shell=True, timeout=600).returncode == 0
    assert s.poll(lambda: il.docker("info").returncode == 0, 300, 2), "waited, and it did not come"
    assert s.poll(lambda: {n: c["State"]["Running"] for n, c in il.containers().items()} == {"poisson-team-lab": True, "poisson-team-edge": True}, 300, 2), "waited, and it did not come"
    assert s.poll(lambda: il.containers()["poisson-team-lab"]["State"]["Health"]["Status"] == "healthy", 300, 2), "waited, and it did not come"
    ended = il.f0(f"/jobs/{job['name']}")[1]
    assert ended["status"] == "failed", ended
    log = il.f0(f"/jobs/{job['name']}/log")[1]
    assert any("The server stopped under this job." in (row.get("line") or row.get("text") or json.dumps(row)) for row in log["items"])


def test_tc16_status_prints_states_tag_digest_pins_systems_and_the_months_spend_and_writes_nothing(fresh: Any) -> None:
    fresh = fresh()
    il.deployed(fresh, hosts=fresh.fake_host())
    il.measured_on_record()
    job = start(plan("baseline", "1.00")["name"])
    il.wait_job(job["name"])
    before = fresh.tree(il.TEAM_FOLDER, skip=("data/lab",))
    term, code = il.run(fresh, "status")
    assert code == 0
    text = term.transcript
    for name in ("poisson-team-lab", "poisson-team-edge"):
        assert re.search(rf"{name}\b.*\b(running|healthy)\b", text), f"{name}'s state"
    assert fresh.image() in text or fresh.tag1 in text
    digest = il.out(il.docker("image", "inspect", "--format", "{{.Id}}", fresh.image())).strip()
    assert digest.split(":")[1][:12] in text, "the image's digest"
    for pin in il_pins(fresh, fresh.tag1):
        if pin.get("tool"):
            assert pin["name"] in text and pin["version"] in text
    assert s.SYSTEM in text and "$5.00" in text, "each system, and the month's cap"
    assert re.search(r"\$\d+\.\d\d of \$5\.00|\$\d+\.\d\d\b.*\$5\.00", text), "this month's spend against the cap"
    assert re.search(r"\b\d+ days\b", text), "how many days the certificate has left"
    assert fresh.tree(il.TEAM_FOLDER, skip=("data/lab",)) == before, "status writes nothing"


def test_tc30_tc56_login_in_the_container_ends_every_session_and_only_login_json_changes(fresh: Any) -> None:
    fresh = fresh()
    il.deployed(fresh, hosts=fresh.fake_host())
    a, b = il.Outside(fresh, "a"), il.Outside(fresh, "b")
    a.sign_in()
    b.sign_in()
    before = fresh.tree(il.TEAM_FOLDER + "/data", skip=("lab",))
    new = "the-customers-own-passphrase-x"
    term = s.Term(["docker", "exec", "-it", "poisson-team-lab", "poisson-team", "login"], env=dict(os.environ))
    try:
        for _ in range(2):
            term.expect(r"(?mi)(passphrase|again)[^\n]*: $", 60)
            term.line(new)
        assert term.wait(120) == 0
    finally:
        term.close()
    assert new not in term.transcript
    after = fresh.tree(il.TEAM_FOLDER + "/data", skip=("lab",))
    assert sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k)) == ["gate/login.json"]
    for c in (a, b):
        assert c.get("/api/v1/systems")["status"] == 401
    assert il.Outside(fresh, "c").sign_in()["status"] == 401
    assert il.Outside(fresh, "d").sign_in(new)["status"] == 303


def test_tc38_tc43_the_lab_reads_only_its_data_and_checkouts_and_keeps_no_list_of_people(fresh: Any) -> None:
    fresh = fresh()
    il.deployed(fresh, hosts=fresh.fake_host())
    mounts = {m["Destination"] for m in il.containers()["poisson-team-lab"]["Mounts"]}
    assert mounts - {"/data", il.CHECKOUT, "/tmp"} == set(), "the container can read no store outside data/ and the checkouts"
    c = il.Outside(fresh, "a")
    c.sign_in()
    answer = c.calls({"method": "POST", "path": "/api/v1/imports", "json": {"path": "/data/x.zip"}})[0]
    assert answer["status"] in (403, 404)
    assert not any(j["kind"] == "import" for j in il.f0("/jobs")[1]["items"])
    log = il.out(il.docker("logs", "poisson-team-lab"))
    lines = [ln for ln in log.splitlines() if ln.endswith((" signed in", " refused"))]
    assert lines and all(s.UTC_LINE.match(ln) for ln in lines), lines
    assert c.address and any(c.address in ln for ln in lines), "the address is the client's, from the edge's PROXY line"


def test_tc46_the_server_terminal_opens_the_chat_and_approve_starts_with_no_name(fresh: Any) -> None:
    fresh = fresh()
    """The server's terminal runs `poisson approve`, and the chat sends no name."""
    il.deployed(fresh, hosts=fresh.fake_host())
    il.measured_on_record()
    p = plan("baseline", "1.00", client="cli")
    term = s.Term(["docker", "exec", "-it", "-w", il.CHECKOUT, "poisson-team-lab", "poisson", "approve", p["name"]], env=dict(os.environ))
    try:
        term.expect(r"\[y/N\]", 120)
        term.line("y")
        term.wait(300)
    finally:
        term.close()
    held = il.f0(f"/plans/{p['name']}")[1]
    assert held["job"], term.transcript[-2000:]
    job = il.f0(f"/jobs/{held['job']}")[1]
    assert job["started"]["by"]["name"] is None
    chat = s.Term(["docker", "exec", "-it", "-w", il.CHECKOUT, "poisson-team-lab", "poisson"], env=dict(os.environ))
    try:
        chat.expect(re.escape(s.SYSTEM), 120)
        chat.line("/exit")
        chat.wait(60)
    finally:
        chat.close()
    assert "poisson up" not in chat.transcript.lower() or "127.0.0.1:7878" in chat.transcript


def test_tc48_tc49_the_month_cap_holds_through_the_gate_and_survives_stop_start_and_upgrade(fresh: Any) -> None:
    fresh = fresh()
    il.deployed(fresh, hosts=fresh.fake_host(), cap="5.00")
    il.measured_on_record()
    job = start(plan("baseline", "1.00")["name"])
    ended = il.wait_job(job["name"])
    from decimal import Decimal
    spent = Decimal(ended["progress"]["spent_usd"] if ended["progress"]["spent_usd"] is not None else ended["progress"]["cap_usd"])
    left = Decimal("5.00") - spent
    c = il.Outside(fresh, "a")
    c.sign_in()

    def try_cap(cap: Decimal) -> dict[str, Any]:
        made = c.calls({"method": "POST", "path": f"/api/v1/systems/{s.SYSTEM}/plans", "json": {"kind": "smoke", "cap_usd": f"{cap:.2f}"}})[0]
        assert made["status"] == 201, f"the plan was not made: {made['status']} {made['body'][:400]}"
        name = json.loads(made["body"])["name"]
        return c.calls({"method": "POST", "path": f"/api/v1/plans/{name}/start", "json": {}})[0]

    over = try_cap(left + Decimal("0.01"))
    assert over["status"] == 409 and json.loads(over["body"])["sentence"] == s.month_sentence("5.00")
    for verb in ("stop", "start"):
        il.run(fresh, verb)
    assert s.poll(lambda: il.containers()["poisson-team-lab"]["State"]["Health"]["Status"] == "healthy", 180, 2), "waited, and it did not come"
    assert try_cap(left + Decimal("0.01"))["status"] == 409, "the same figure after stop and start"
    term = s.Term(il.deploy_line(fresh, "upgrade", tag=fresh.tag2), env=dict(os.environ))
    try:
        term.expect(r"Upgrade\? \[y/N\]", 300)
        term.line("y")
        term.wait(600)
    finally:
        term.close()
    assert s.poll(lambda: il.containers()["poisson-team-lab"]["State"]["Health"]["Status"] == "healthy", 180, 2), "waited, and it did not come"
    assert try_cap(left + Decimal("0.01"))["status"] == 409, "and after upgrade"
    assert try_cap(left)["status"] == 202, "a plan whose cap equals what is left starts"


def test_tc53_no_setting_data_file_log_or_environment_holds_a_cloud_address_and_poisson_login_refuses(fresh: Any) -> None:
    fresh = fresh()
    il.deployed(fresh, hosts=fresh.fake_host())
    done = il.docker("exec", "poisson-team-lab", "poisson", "login")
    assert done.returncode == 2 and s.NEVER_SIGNED_IN in il.out(done) + done.stderr.decode()
    blobs = [json.dumps(il.containers()), il.out(il.docker("logs", "poisson-team-lab")),
             il.out(il.docker("exec", "poisson-team-lab", "sh", "-c", "cat /proc/[0-9]*/environ | tr '\\0' '\\n'"))]
    blobs += [json.dumps(fresh.tree(il.TEAM_FOLDER))]
    data_text = il.out(il.docker("exec", "poisson-team-lab", "sh", "-c", "grep -rIl -i poissonlabs /data 2>/dev/null; true"))
    assert data_text.strip() == "", f"a data file names a Poisson host: {data_text}"
    for blob in blobs:
        assert "poissonlabs.ai" not in blob.lower() and "cloud token" not in blob.lower()


ENVS = r"""
import hashlib, importlib.metadata as md, json, os, subprocess
code = '''
import hashlib, importlib.metadata as md, json, os
print(json.dumps({d.metadata["Name"].lower().replace("_", "-"): d.version for d in md.distributions()}))
'''
envs = ["/opt/poisson/lab"] + ["/opt/poisson/tools/" + t for t in sorted(os.listdir("/opt/poisson/tools"))]
print(json.dumps({e: json.loads(subprocess.run([e + "/bin/python", "-c", code], capture_output=True, text=True).stdout) for e in envs}))
"""


def test_tc20_the_root_is_read_only_and_nothing_changes_outside_data_the_checkouts_and_tmp(fresh: Any) -> None:
    fresh = fresh()
    il.deployed(fresh, hosts=fresh.fake_host())
    il.measured_on_record()
    job = start(plan("baseline", "1.00")["name"])
    il.wait_job(job["name"])
    for path in ("/opt/poisson/x", "/usr/local/x", "/etc/x", "/home/x"):
        done = il.docker("exec", "poisson-team-lab", "sh", "-c", f"touch {path}")
        assert done.returncode != 0, f"{path} could be written: the root file system is not read-only"
    term = s.Term(il.deploy_line(fresh, "upgrade", tag=fresh.tag2), env=dict(os.environ))
    try:
        term.expect(r"Upgrade\? \[y/N\]", 300)
        term.line("y")
        assert term.wait(600) == 0, term.transcript[-2000:]
    finally:
        term.close()
    assert s.poll(lambda: il.containers()["poisson-team-lab"]["State"]["Health"]["Status"] == "healthy", 180, 2), "waited, and it did not come"
    job = start(plan("smoke", "1.00")["name"])
    il.wait_job(job["name"])
    for name in ("poisson-team-lab", "poisson-team-edge"):
        diff = il.changed_outside_mounts(name)
        assert diff == [], f"{name} changed outside its mounts: {diff}"
    running = json.loads(il.out(il.docker("exec", "poisson-team-lab", "python", "-c", ENVS)))
    image = json.loads(il.out(il.docker("run", "--rm", "--network", "none", "--entrypoint", "python", fresh.load(fresh.tag2), "-c", ENVS)))
    assert running == image, "a package was installed into the lab's or a tool's environment (planted mistake 14)"


# ---------------------------------------------------------------- the hosts list, changed by deploy

LISTENER = r"""
import socket, threading, time
def serve(port):
    srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); srv.bind(("0.0.0.0", port)); srv.listen(16)
    while True:
        c, _ = srv.accept(); c.close()
threading.Thread(target=serve, args=(443,), daemon=True).start()
while True: time.sleep(3600)
"""
PROBE = r"""
import json, socket, sys
found = {}
for host in sys.argv[1:]:
    try:
        one = socket.create_connection(("edge", 3128), timeout=20)
        one.sendall(f"CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n".encode())
        found[host] = int(one.recv(64).split(b" ")[1])
        one.close()
    except (OSError, IndexError, ValueError) as why:
        found[host] = repr(why)
print(json.dumps(found))
"""
HOST_A, HOST_B = "first.example.test", "second.example.test"


def through_the_proxy(*hosts: str) -> dict[str, Any]:
    """Each host asked of the edge's proxy from inside the `lab` container: 200 when the tunnel
    opens, 403 when the proxy refuses the host."""
    def ask() -> dict[str, Any] | None:
        done = il.lab_exec("python", "-c", PROBE, *hosts)
        found = json.loads(il.out(done)) if done.returncode == 0 and il.out(done).strip() else None
        return found if found and all(isinstance(v, int) for v in found.values()) else None

    found = s.poll(ask, 60, 1)
    assert found, "the edge's proxy did not answer the lab container"
    return found


def test_a_hosts_list_changed_by_deploy_is_in_force_both_ways_without_a_restart_and_poisson_hosts_stay_refused(fresh: Any) -> None:
    lane = fresh()
    il.deployed(lane, hosts=f"pypi.org, {HOST_A}")
    # Two made-up hosts on the `outside` network, so that a tunnel to a listed one opens.
    il.docker("run", "-d", "--label", il.LABEL, "--name", "f14-listed-hosts", "--network", "poisson-team_outside",
              "--network-alias", HOST_A, "--network-alias", HOST_B, "--entrypoint", "python", lane.load(), "-c", LISTENER, check=True)
    poisson = ("poissonlabs.ai", "cloud.poissonlabs.ai")
    assert through_the_proxy(HOST_A, HOST_B, *poisson) == {HOST_A: 200, HOST_B: 403, poisson[0]: 403, poisson[1]: 403}
    lab_started = il.containers()["poisson-team-lab"]["State"]["StartedAt"]

    # Deploy again: the first host comes off the list and the second goes on it. Nothing is
    # stopped or started here.
    change = il.answers(lane, name=None, address=None, port=None, https=None, passphrase=None, cap=None, checkouts=[],
                        hosts=f"pypi.org, {HOST_B}")
    term, code = il.run(lane, "deploy", script=change)
    assert code == 0, term.transcript[-3000:]
    assert lane.read(il.TEAM_FOLDER + "/egress.txt").decode().split() == ["pypi.org", HOST_B]
    assert through_the_proxy(HOST_A, HOST_B, *poisson) == {HOST_A: 403, HOST_B: 200, poisson[0]: 403, poisson[1]: 403}, \
        "the list deploy wrote is not the list the proxy answers by"
    held = il.containers()
    assert held["poisson-team-lab"]["State"]["StartedAt"] == lab_started, "the lab container was restarted for a hosts change"
    assert held["poisson-team-lab"]["State"]["Health"]["Status"] == "healthy"

    # And back, through a deploy that also adds a host.
    change = il.answers(lane, name=None, address=None, port=None, https=None, passphrase=None, cap=None, checkouts=[],
                        hosts=f"pypi.org, {HOST_A}, {HOST_B}")
    term, code = il.run(lane, "deploy", script=change)
    assert code == 0, term.transcript[-3000:]
    assert through_the_proxy(HOST_A, HOST_B, *poisson) == {HOST_A: 200, HOST_B: 200, poisson[0]: 403, poisson[1]: 403}
    # The team's page still answers through the restarted edge.
    c = il.Outside(lane, "a")

    def page() -> bool:
        try:
            return c.get("/_team/login")["status"] == 200
        except AssertionError:
            return False

    assert s.poll(page, 60, 1), "the relay did not come back"


# ---------------------------------------------------------------- the hosts list, changed by hand

ECHO = r"""
import socket, threading, time
def echo(c):
    try:
        while True:
            data = c.recv(64)
            if not data:
                break
            c.sendall(data)
    except OSError:
        pass
    c.close()
def serve(port):
    srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); srv.bind(("0.0.0.0", port)); srv.listen(16)
    while True:
        c, _ = srv.accept(); threading.Thread(target=echo, args=(c,), daemon=True).start()
threading.Thread(target=serve, args=(443,), daemon=True).start()
while True: time.sleep(3600)
"""
# One tunnel through the edge's proxy, held open: a line sent and read back twice a second, and
# what became of it written to a file. `open N` after the Nth line came back; `ended` once the
# tunnel is closed under it.
HOLD = r"""
import socket, sys, time
host, path = sys.argv[1], sys.argv[2]
def say(text):
    with open(path, "w") as out:
        out.write(text)
say("starting")
try:
    one = socket.create_connection(("edge", 3128), timeout=20)
    one.sendall(f"CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n".encode())
    head = one.recv(4096)
    if head.split(b" ")[1:2] != [b"200"]:
        say("refused"); sys.exit(0)
    n = 0
    while True:
        one.sendall(b"line\n")
        if not one.recv(64):
            break
        n += 1; say(f"open {n}"); time.sleep(0.5)
except OSError:
    pass
say("ended")
"""
TUNNEL = "/tmp/f14-held-tunnel"
POISSON = ("poissonlabs.ai", "cloud.poissonlabs.ai")
REFUSED = {POISSON[0]: 403, POISSON[1]: 403}
REPLACE = """
    import os, sys
    p = "/host" + sys.argv[1]
    with open(p + ".saved", "w") as out:
        out.write(sys.argv[2])
    os.replace(p + ".saved", p)
"""
REWRITE = """
    import sys
    with open("/host" + sys.argv[1], "r+") as out:
        out.seek(0); out.write(sys.argv[2]); out.truncate()
"""
#: The same file written in place, then given back the modification time it had: what `cp -p`
#: of an older copy, or `rsync -t --inplace`, leaves.
REWRITE_KEEPING_TIME = """
    import os, sys
    p = "/host" + sys.argv[1]
    was = os.stat(p)
    with open(p, "r+") as out:
        out.seek(0); out.write(sys.argv[2]); out.truncate()
    os.utime(p, ns=(was.st_atime_ns, was.st_mtime_ns))
"""


def listed_hosts(lane: il.Lane) -> None:
    """Two made-up hosts on the `outside` network that answer on 443 and send back what they are sent."""
    il.docker("run", "-d", "--label", il.LABEL, "--name", "f14-listed-hosts", "--network", "poisson-team_outside",
              "--network-alias", HOST_A, "--network-alias", HOST_B, "--entrypoint", "python", lane.load(), "-c", ECHO, check=True)


def started(name: str) -> str:
    return il.containers()[name]["State"]["StartedAt"]


def keep_every_answer(lane: il.Lane, *args: str, socket: bool = True) -> tuple[str, int, bool]:
    """Deploy again with every answer kept, and `y` typed if it asks to write. Gives what it
    said, its exit code, and whether it asked."""
    term = s.Term(il.deploy_line(lane, "deploy", *args, socket=socket), env=dict(os.environ))
    asked = False
    try:
        while True:
            found = term.expect(re.compile(r"(?m)[^\n]*(?:: |\[y/N\] ?)$|already deployed"), 300).group(0)
            if found == "already deployed":
                break
            if s.YES_NO in found:
                asked = True
                term.line("y")
                break
            term.line("")
        code = term.wait(600)
    finally:
        term.close()
    return " ".join(term.transcript.split()), code, asked


def test_a_list_replaced_by_hand_is_named_by_files_only_and_put_in_force_by_upgrade_on_the_same_tag(fresh: Any) -> None:
    lane = fresh()
    il.deployed(lane, hosts=f"pypi.org, {HOST_A}")
    listed_hosts(lane)
    assert through_the_proxy(HOST_A, *POISSON) == {HOST_A: 200, **REFUSED}
    lab_started, edge_started = started("poisson-team-lab"), started("poisson-team-edge")

    # A new file in the old one's place, as an editor's save or `mv` leaves it: the edge goes on
    # reading the file it was started with.
    lane.host(REPLACE, il.TEAM_FOLDER + "/egress.txt", "pypi.org\n")
    assert through_the_proxy(HOST_A, *POISSON) == {HOST_A: 200, **REFUSED}
    restart = f"docker compose -p poisson-team -f {il.TEAM_FOLDER}/compose.yaml restart edge"

    # `deploy --files-only` restarts nothing, with the socket or without it: it prints the line.
    # The first run has compose.yaml to write (it names the image by its tag, not by the ID the
    # socket gave); the runs after it are asked nothing and write nothing.
    for socket, writes in ((True, True), (True, False), (False, False)):
        said, code, asked = keep_every_answer(lane, "--files-only", socket=socket)
        assert code == 0 and asked == writes, said[-3000:]
        assert restart in said, f"deploy --files-only (socket: {socket}) named no restart for a list that is not in force:\n{said[-1500:]}"
        if socket:
            assert "nothing changed" not in said, "the list in force is not the list on disk, and deploy said nothing changed"
    assert started("poisson-team-edge") == edge_started, "deploy --files-only restarted the edge"
    assert through_the_proxy(HOST_A, *POISSON) == {HOST_A: 200, **REFUSED}

    # `upgrade` with the image the folder is on already has no image to change, and still leaves
    # the list as written in force.
    term, code = il.run(lane, "upgrade", confirm=None)
    said = " ".join(term.transcript.split())
    assert code == 0, term.transcript[-3000:]
    assert "The edge container was restarted" in said and "nothing was changed" not in said, said[-1500:]
    assert through_the_proxy(HOST_A, *POISSON) == {HOST_A: 403, **REFUSED}, "upgrade returned with the old list in force"
    assert started("poisson-team-edge") != edge_started
    assert started("poisson-team-lab") == lab_started, "the lab container was restarted for a hosts change"
    assert il.containers()["poisson-team-lab"]["State"]["Health"]["Status"] == "healthy"

    # With the list in force, the same upgrade changes nothing.
    edge_started = started("poisson-team-edge")
    term, code = il.run(lane, "upgrade", confirm=None)
    assert code == 0 and "nothing was changed" in " ".join(term.transcript.split()), term.transcript[-3000:]
    assert started("poisson-team-edge") == edge_started


def test_a_list_edited_in_place_ends_the_tunnel_open_to_a_host_taken_off_it_when_deploy_runs(fresh: Any) -> None:
    lane = fresh()
    il.deployed(lane, hosts=f"pypi.org, {HOST_A}")
    listed_hosts(lane)
    assert through_the_proxy(HOST_A, *POISSON) == {HOST_A: 200, **REFUSED}
    il.docker("exec", "-d", "poisson-team-lab", "python", "-c", HOLD, HOST_A, TUNNEL, check=True)

    def tunnel() -> str:
        return il.out(il.lab_exec("cat", TUNNEL)).strip()

    assert s.poll(lambda: tunnel().startswith("open"), 60, 0.5), f"the tunnel to a listed host did not open: {tunnel()!r}"
    lab_started, edge_started = started("poisson-team-lab"), started("poisson-team-edge")

    # The same file written again. The edge reads it at the next tunnel asked for, so the host
    # is refused at once; the tunnel opened before the edit goes on carrying bytes.
    lane.host(REWRITE, il.TEAM_FOLDER + "/egress.txt", "pypi.org\n")
    assert through_the_proxy(HOST_A, *POISSON) == {HOST_A: 403, **REFUSED}
    before = tunnel()
    assert before.startswith("open"), before
    assert s.poll(lambda: tunnel().startswith("open") and tunnel() != before, 30, 0.5), "the open tunnel stopped carrying bytes before deploy ran"
    assert started("poisson-team-edge") == edge_started

    said, code, asked = keep_every_answer(lane)
    assert code == 0 and not asked, said[-3000:]
    assert "The edge container was restarted" in said and "tunnels that were open are closed" in said, said[-1500:]
    assert s.poll(lambda: tunnel() == "ended", 60, 0.5), f"the tunnel to a host taken off the list is still open: {tunnel()!r}"
    assert started("poisson-team-edge") != edge_started
    assert started("poisson-team-lab") == lab_started, "the lab container was restarted for a hosts change"
    assert through_the_proxy(HOST_A, *POISSON) == {HOST_A: 403, **REFUSED}

    # The edge is newer than the file now: deploy again restarts nothing.
    edge_started = started("poisson-team-edge")
    said, code, asked = keep_every_answer(lane)
    assert code == 0 and not asked and s.ALREADY in said, said[-3000:]
    assert started("poisson-team-edge") == edge_started


def test_a_list_edited_in_place_with_its_old_modification_time_ends_the_open_tunnel_when_deploy_runs(fresh: Any) -> None:
    """A copy that keeps its source's time writes the list in place with a modification time
    older than the edge's start. Deploy still sees the edit, by the file's change time, and
    restarts the edge, so the tunnel open to the host taken off the list ends."""
    lane = fresh()
    il.deployed(lane, hosts=f"pypi.org, {HOST_A}")
    listed_hosts(lane)
    il.docker("exec", "-d", "poisson-team-lab", "python", "-c", HOLD, HOST_A, TUNNEL, check=True)

    def tunnel() -> str:
        return il.out(il.lab_exec("cat", TUNNEL)).strip()

    assert s.poll(lambda: tunnel().startswith("open"), 60, 0.5), f"the tunnel to a listed host did not open: {tunnel()!r}"
    lab_started, edge_started = started("poisson-team-lab"), started("poisson-team-edge")
    lane.host(REWRITE_KEEPING_TIME, il.TEAM_FOLDER + "/egress.txt", "pypi.org\n")
    assert through_the_proxy(HOST_A, *POISSON) == {HOST_A: 403, **REFUSED}
    assert tunnel().startswith("open")

    said, code, asked = keep_every_answer(lane)
    assert code == 0 and not asked, said[-3000:]
    assert "The edge container was restarted" in said and "tunnels that were open are closed" in said, said[-1500:]
    assert s.poll(lambda: tunnel() == "ended", 60, 0.5), f"the tunnel to a host taken off the list is still open: {tunnel()!r}"
    assert started("poisson-team-edge") != edge_started
    assert started("poisson-team-lab") == lab_started, "the lab container was restarted for a hosts change"


def test_a_deploy_that_changes_the_cap_alone_leaves_the_edge_and_its_open_tunnels_alone(fresh: Any) -> None:
    """The edge is restarted when the hosts file is newer than its start, so a deploy that does
    not change the list must not write the file again."""
    lane = fresh()
    il.deployed(lane, hosts=f"pypi.org, {HOST_A}")
    edge_started = started("poisson-team-edge")
    written = lane.host("import os, sys; print(os.stat('/host' + sys.argv[1]).st_mtime_ns)", il.TEAM_FOLDER + "/egress.txt")
    change = il.answers(lane, name=None, address=None, port=None, https=None, passphrase=None, cap="6.00", checkouts=[], hosts=None)
    term, code = il.run(lane, "deploy", script=change)
    assert code == 0, term.transcript[-3000:]
    assert "month_cap_usd" in term.transcript, "the cap's change was not shown, so nothing was written"
    assert lane.host("import os, sys; print(os.stat('/host' + sys.argv[1]).st_mtime_ns)", il.TEAM_FOLDER + "/egress.txt") == written, \
        "the hosts file was written again by a deploy that did not change the list"
    assert started("poisson-team-edge") == edge_started, "the edge was restarted, and its open tunnels ended, for a change of the cap"
    assert "The edge container was restarted" not in term.transcript
