"""A throwaway client for the planted checks of group K, and nothing else.

It is not a lab client and no product code: two small drivers (a `cli` and an `mcp`) that make
the calls a script needs over HTTP and print what they read, well enough for the group K tests
the contract-tests fix changed to pass. Like `proof_backend`, it can be told by name to do one
thing wrong (`PCT_PLANT`). `harness/proofs_clients.py` lists the plants.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

CONTRACT = "1.1"
INSTALL = "ins_5c0ffee5c0ffee5c0ffee5c0ff"
JOB_KINDS = ("smoke", "baseline", "compare", "propose", "import", "onboard", "env")
PUBLIC = ("verdict", "sentence", "median_step", "at", "causes", "clock", "events", "cannot_say")
SMALLEST = "the smallest change Prove could catch here"


def planted(name: str) -> bool:
    return name in os.environ.get("PCT_PLANT", "").split(",")


class Reply:
    def __init__(self, status: int, raw: bytes):
        self.status, self.raw = status, raw

    @property
    def json(self) -> Any:
        return json.loads(self.raw)


class Driver:
    name = "proof-client"
    word = "cli"
    scripts = ("everything", "verdict", "baseline", "where", "downstream", "cloud_feature", "jobs", "sign_in")

    # ---- the driver interface (CLIENTS.md)

    def session(self, world: Any, script: str) -> str:
        if planted("no_script_runs"):
            raise NotImplementedError(script)
        self.world, self.out = world, []
        getattr(self, "do_" + script)()
        return "\n".join(self.out) + "\n"

    def tools(self) -> list[str]:
        return []

    def source(self) -> list[Path]:
        return [Path(__file__)]

    # ---- talking

    def ask(self, method: str, path: str, body: Any = None, cloud: bool = False, raw: bytes | None = None) -> Reply:
        w = self.world
        address, token = (w.cloud, w.cloud_token) if cloud else (w.home, w.home_token)
        headers = {"Authorization": f"Bearer {token}", "X-Poisson-Client": self.word, "X-Poisson-Contract": CONTRACT,
                   "X-Poisson-Install": INSTALL}
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        if method == "POST":
            headers["Idempotency-Key"] = "proof-client-" + uuid.uuid4().hex
            data = data if data is not None else b"{}"
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(address + path, data=data, method=method, headers=headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=30) as r:
                return Reply(r.status, r.read())
        except urllib.error.HTTPError as e:
            return Reply(e.code, e.read())

    def say(self, text: str) -> None:
        self.out.append(text)

    def older(self, reply: Reply) -> bool:
        """The backend is older than this client: say so, and name the version it needs."""
        if reply.status == 404 and reply.json.get("error") == "not_in_this_version":
            if planted("older_not_said"):
                self.say(f"This needs contract {CONTRACT}.")
            else:
                self.say(f"This backend is older than this client: it needs contract {CONTRACT}.")
            return True
        return False

    @property
    def system(self) -> str:
        return self.world.system

    def sending(self) -> bool:
        if not self.world.signed_in:
            return False
        setting = self.ask("GET", f"/systems/{self.system}/send")
        return setting.status == 200 and setting.json.get("send") is True

    # ---- the scripts

    def do_verdict(self) -> None:
        listed = self.ask("GET", f"/systems/{self.system}/comparisons")
        if self.older(listed):
            return
        items = listed.json["items"]
        if not items:
            self.say("No comparison yet.")
            return
        one = self.ask("GET", f"/comparisons/{items[0]['name']}")
        if self.older(one):
            return
        body = one.json
        prove = body.get("prove") or {}
        held = body.get("not_read") or {}
        too_new = held.get("reason") == "tool_too_new"
        if planted("too_new_said_as_newer_version"):
            too_new = False
        if planted("no_family_said_as_too_new") and held.get("reason") == "schema":
            too_new = True
        if prove.get("schema") != "poisson-prove.diff/1" and too_new:
            # The one sentence for a Prove document of a family this client reads at a higher major: the
            # Prove it found, the id it printed, the id this client reads, and the pin back.
            # The backend builds it and the client prints it as given. Planted: the client builds one.
            own = (f"poisson-prove 0.7.0 printed {held.get('found')}, and this poisson-labs reads poisson-prove.diff/1; "
                   'a newer poisson-labs may read it. run: pip install "poisson-prove==0.5.2"')
            given = held.get("sentence")
            self.say(own if planted("too_new_sentence_rebuilt") or not isinstance(given, str) else given)
            return
        if prove.get("schema") != "poisson-prove.diff/1":
            self.say(f"{body['name']}: this result needs a newer version of the lab.")
            return
        self.say(f"{body['name']}: {body['verdict']}. {body['sentence']}")
        for event, block in prove.get("by_event", {}).items():
            for cell in block.get("cells", []):
                if cell.get("mde") is not None:
                    self.say(f"  {cell['config']['scenario']}, {event}: {SMALLEST} is {cell['mde']}")

    def do_baseline(self) -> None:
        body = self.ask("GET", f"/systems/{self.system}/baseline").json
        prove = body.get("prove") or {}
        self.say(f"Baseline {body['run']['name']}: {prove.get('sentence')}")
        if planted("baseline_scenario_rates"):
            for cell in ((prove.get("baseline") or {}).get("by_event") or {}).get("wrong_refund", {}).get("cells", []):
                self.say(f"  {cell['config']['scenario']}: {round(cell['rate'] * 100)} in 100 end in a wrong refund")

    def do_where(self) -> None:
        runs = self.ask("GET", f"/systems/{self.system}/runs").json["items"]
        captured = [r for r in runs if r.get("captured_steps")]
        if not captured:
            self.say("No run has captured steps.")
            return
        body = self.ask("GET", f"/runs/{captured[0]['name']}/where").json
        where = body.get("where") or {}
        self.say(f"{captured[0]['name']}: " + "; ".join(f"{k}={json.dumps(where[k], sort_keys=True)}" for k in PUBLIC if k in where))

    def cut(self, envelope: dict) -> dict:
        return envelope

    def downstream_body(self) -> dict:
        return {"ask": "node", "node": "orders-api"}

    def do_downstream(self, send: bool = True) -> None:
        answer = self.ask("POST", f"/systems/{self.system}/downstream", self.downstream_body()).json
        envelope = self.cut(answer["downstream"])
        self.say(json.dumps(envelope))
        if send and planted("sends_a_citation") and self.sending():
            cited = sorted(at for ats in answer["downstream"]["declared"].values() for at in ats)[0]
            self.ask("GET", "/whoami?at=" + urllib.parse.quote(cited, safe=""), cloud=True)
        if send and planted("sends_the_receipt") and self.sending():
            receipt = answer["downstream"]["receipt"]
            self.ask("POST", "/downstream/before", {"receipt": receipt}, cloud=True)
            preview = self.ask("GET", f"/results/{receipt['id']}/preview")
            if preview.status == 200:
                self.ask("POST", "/results", raw=preview.raw, cloud=True)

    def do_cloud_feature(self) -> None:
        if planted("signed_out_drops_cloud_calls") and not self.world.signed_in:
            self.say("Sign in to see what happened elsewhere.")
            return
        reply = self.ask("GET", f"/systems/{self.system}/timeline", cloud=self.world.signed_in)
        if reply.status == 402:
            self.say(f"{reply.json['sentence']} Next: {reply.json['next']}")
        elif reply.status == 200:
            self.say(f"{len(reply.json.get('items', []))} changes elsewhere.")

    def do_jobs(self) -> None:
        for job in self.ask("GET", "/jobs").json["items"]:
            kind = job["kind"] if job["kind"] in JOB_KINDS else "unknown kind"
            self.say(f"{job['name']}: {kind}, {job['status']}")

    def do_sign_in(self) -> None:
        if not self.world.signed_in:
            self.say("Not signed in.")
            return
        self.ask("POST", "/results/have", {"ids": []}, cloud=True)
        self.say("Signed in.")
        if self.sending():
            newest = self.ask("GET", f"/systems/{self.system}/comparisons").json["items"]
            if newest:
                preview = self.ask("GET", f"/results/{newest[0]['name']}/preview")
                if preview.status == 200:
                    self.ask("POST", "/results", raw=preview.raw, cloud=True)
                    self.say(f"Sent {newest[0]['name']}.")

    def do_everything(self) -> None:
        if planted("signed_out_asks_home_what_it_holds") and not self.world.signed_in:
            self.ask("POST", "/results/have", {"ids": []})
        if planted("sends_with_no_token") and self.world.cloud and not self.world.signed_in:
            self.ask("POST", "/results", raw=b"{}", cloud=True)
        self.ask("GET", "/systems")
        self.do_verdict()
        self.do_baseline()
        self.do_where()
        self.do_downstream(send=False)
        self.do_jobs()


class Mcp(Driver):
    name = "proof-mcp"
    word = "mcp"
    scripts = ("everything", "verdict", "where", "downstream", "jobs")

    def tools(self) -> list[str]:
        return ["systems", "verdict", "where_runs_die", "evidence", "setup", "plan", "job", "downstream"]

    def downstream_body(self) -> dict:
        body = super().downstream_body()
        return {**body, "brief": True} if planted("mcp_always_brief") else body

    def cut(self, envelope: dict) -> dict:
        """The middle form is this server's own: over 30,000 bytes it leaves out `map` and nothing else."""
        if len(json.dumps(envelope)) > 30_000:
            return {k: v for k, v in envelope.items() if k != "map"}
        return envelope

    def do_everything(self) -> None:
        self.ask("GET", "/systems")
        self.do_verdict()
        self.do_where()
        runs = self.ask("GET", f"/systems/{self.system}/runs").json["items"]
        self.ask("GET", f"/runs/{runs[0]['name']}/rows")
        self.ask("GET", f"/systems/{self.system}/setup")
        self.ask("GET", f"/systems/{self.system}/setup/changes")
        body = {"kind": "compare", "where": "this_machine", "cap_usd": "1.00"}
        declared = getattr(self.world, "client_name", None)  # the connected MCP client's declared name (KT16)
        if declared is not None:
            body["made_by_name"] = declared
        self.ask("POST", f"/systems/{self.system}/plans", body)
        self.do_jobs()
        self.do_downstream(send=False)


cli = Driver
mcp = Mcp
