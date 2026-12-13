"""The throwaway backend's part for the open calls contract 1.2 adds, O47 to O67, and nothing else.

`proof_backend.ProofBackend` takes this as a mixin. It serves the five families (fixes, experiments, pins,
production reads and cases, agent versions with their tags and boards) from the fixture's 1.2 additions
(`fixture_1_2/`, read as `self.fx.added`), in contract shape and no deeper, well enough for OT115, OT116 and
OT120 to OT124 to pass. `PCT_SERVE_OPEN`, when set, is a comma-separated list of the only new open calls it says
it serves (an empty string serves none, so OT116's 404s can be seen); unset, it serves every one it has.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

from poisson_contract_tests.fake import not_read_of

#: The new open calls this throwaway backend has.
HAS: tuple[str, ...] = tuple(f"O{n}" for n in range(47, 68))

FIX_VERDICTS = ("different", "no significant difference", "too small to tell")
FIX_DIRECTIONS = ("failed less in new", "failed more in new", "no direction")
VERDICT_WORDS = ("safer", "worse", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed")
TAG = re.compile(r"^[a-z0-9][a-z0-9._-]{0,39}$")
CASE = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"


def agv_id(digest: str) -> str:
    """An agent version's id: `agv_` and the first 128 bits of its digest in lowercase Crockford base 32."""
    n, out = int(digest[:32], 16), ""
    for _ in range(26):
        out = ALPHABET[n % 32] + out
        n //= 32
    return "agv_" + out


def canonical_digest(identity: dict) -> str:
    return hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


class NewCalls:
    """O47 to O67. A handler is `_O<n>(self, seen, match, body)`, as the core's are."""

    def new_served(self) -> set[str]:
        asked = os.environ.get("PCT_SERVE_OPEN")
        if asked is None:
            return set(HAS)
        return {i for i in asked.split(",") if i} & set(HAS)

    # ---- what each family reads, made once

    def _new(self) -> dict:
        state = getattr(self, "_new_state", None)
        if state is None:
            state = self._new_state = {"pins": {}, "reads": {}, "cases": {}, "tags": None, "n": {}}
        return state

    def _next_n(self, kind: str) -> int:
        counts = self._new()["n"]
        counts[kind] = counts.get(kind, 0) + 1
        return counts[kind]

    def _doc(self, rel: str) -> Any:
        return json.loads((self.root / rel).read_bytes())

    def _item(self, record: dict) -> dict:
        """A list's item: the record without its `schema`."""
        return {k: v for k, v in record.items() if k != "schema"}

    def _by_ref(self, records: list[dict], ref: str) -> dict | None:
        return next((r for r in records if ref in (r["name"], r["id"])), None)

    def _ten(self, records: list[dict]) -> list[dict]:
        return self.newest(records)[:10]

    def _unknown(self, body: Any, known: set[str]):
        if body is not None and not isinstance(body, dict):
            return self.bad()
        extra = [k for k in (body or {}) if k not in known]
        if extra:
            return self._error(400, "unknown_field", f"This version does not know the field {extra[0]}.")
        return None

    # ---- fixes (O47, O48)

    def fix_records(self) -> list[dict]:
        out = []
        for f in self.fx.added["fixes"]["fixes"]:
            raw = (self.root / f["trace"]).read_bytes()
            trace = json.loads(raw)
            read = trace.get("schema") == "poisson-trace.fix-check/2" and trace.get("verdict") in FIX_VERDICTS \
                and trace.get("direction") in FIX_DIRECTIONS
            not_read = None if read else (not_read_of(trace.get("schema"), "poisson-trace.fix-check/2")
                                          if trace.get("schema") != "poisson-trace.fix-check/2" else {"reason": "verdict_word"})
            out.append(self.record(None, "fix", "fix", f["name"], at=f["created_at"], key=f["name"], system=self.fx.system,
                                   plan=f["name"], started=None, failing_from=f["failing_from"], scenarios=f["scenarios"],
                                   old=f["old"], new=f["new"], baseline=f["baseline"], max_mde=f["max_mde"], same_seeds=True,
                                   left_out_by_choice=[], verdict=trace["verdict"] if read else None,
                                   direction=trace["direction"] if read else None, trace=trace, comparison=None,
                                   recorded=bool(f.get("tapes")), stopped=None, ran=f"poisson-trace fix-check --json {f['name']}",
                                   not_read=not_read))
        return out

    def _O47(self, s, m, b):
        if m["system"] not in (self.fx.system, self.system_record()["id"]):
            return self._not_found()
        return {**self._list("fix", [self._item(r) for r in self._ten(self.fix_records())]), "more_on_cloud": None}

    def _O48(self, s, m, b):
        return self._by_ref(self._ten(self.fix_records()), m["fix"]) or self._not_found()

    # ---- experiments (O49, O50)

    def experiment_records(self) -> list[dict]:
        out = []
        for e in self.fx.added["experiments"]["experiments"]:
            prove = self._doc(e["diff"])
            read = prove.get("schema") == "poisson-prove.diff/1" and prove.get("verdict") in VERDICT_WORDS
            out.append(self.record(None, "exp", "experiment", e["name"], at=e["created_at"], key=e["name"], system=self.fx.system,
                                   plan=e["name"], started=None, question=e["question"], arms=e["arms"], runs=None,
                                   scenarios=None, max_mde=None, replicates=3, verdict=prove.get("verdict") if read else None,
                                   sentence=prove.get("sentence") if read else None, prove=prove, tested=None, stopped=None,
                                   ran=f"prove diff --json {e['name']}",
                                   not_read=None if read else ({"reason": "verdict_word", "found": prove.get("schema")}
                                                               if prove.get("schema") == "poisson-prove.diff/1"
                                                               else not_read_of(prove.get("schema"), "poisson-prove.diff/1"))))
        return out

    def _O49(self, s, m, b):
        if m["system"] not in (self.fx.system, self.system_record()["id"]):
            return self._not_found()
        return {**self._list("experiment", [self._item(r) for r in self._ten(self.experiment_records())]), "more_on_cloud": None}

    def _O50(self, s, m, b):
        return self._by_ref(self._ten(self.experiment_records()), m["experiment"]) or self._not_found()

    # ---- pins (O51 to O54)

    def _O51(self, s, m, b):
        wrong = self._unknown(b, {"from", "scenario", "seed", "to"})
        if wrong:
            return wrong
        b = b or {}
        fix = next((f for f in self.fx.added["fixes"]["fixes"] if f["name"] == b.get("from")), None)
        if fix is None:
            return self._not_found()
        tapes = self._doc(fix["tapes"])["tapes"] if fix.get("tapes") else []
        tape = next((t for t in tapes if (t["scenario"], t["seed"]) == (b.get("scenario"), b.get("seed"))), None)
        if tape is None:
            return self.refused("no_recording", "That fix holds no recording of that conversation.",
                                f"/plan pin --fix {fix['name']} --scenario {b.get('scenario')} --seed {b.get('seed')}")
        if tape["outcome"] not in self.fx.added["fixes"]["resolved_outcomes"]:
            return self.refused("not_resolved_here", "That conversation did not resolve, so it is no pin.")
        if tape["outcome_by"] == "llm":
            return self.refused("decided_by_model", "A model decided that conversation's outcome, so a replay cannot.")
        folder = self.root / Path(fix["tapes"]).parent
        tape_bytes = (folder / tape["file"]).read_bytes()
        if hashlib.sha256(tape_bytes).hexdigest() != tape["sha256"]:
            return self.refused("tape_damaged", "The recording's bytes are not the ones its job kept.")
        name = f"{self.fx.system}-pin-{self._next_n('pin')}"
        to = b.get("to") or "tests/poisson"
        home = self.root / "pins" / name
        pin_doc = {"schema": "poisson.lab.pin/1", "name": name, "system": self.fx.system, "scenario": tape["scenario"],
                   "seed": tape["seed"], "source": fix["name"], "tape_sha256": tape["sha256"]}
        (home / "tests" / "poisson" / name).mkdir(parents=True)
        (home / "pin.json").write_text(json.dumps(pin_doc, indent=2) + "\n")
        (home / "tests" / "poisson" / name / "pin.json").write_text(json.dumps(pin_doc, indent=2) + "\n")
        (home / "tests" / "poisson" / name / "tape.json").write_bytes(tape_bytes)
        record = self.record(s, "pin", "pin", name, key=name, system=self.fx.system, pin=pin_doc, folder=str(home),
                             to=to, copy=f'mkdir -p {to} && cp -R "{home / "tests" / "poisson"}/." {to}/',
                             verify_with=f"poisson pin verify {name}", in_repo=False, verified=None)
        self._new()["pins"][name] = record
        return 201, "application/json", record

    def _O52(self, s, m, b):
        if m["system"] not in (self.fx.system, self.system_record()["id"]):
            return self._not_found()
        items = [{**self._item(p), "scenario": p["pin"]["scenario"], "seed": p["pin"]["seed"], "source": p["pin"]["source"],
                  "made_at": p["created_at"]} for p in self.newest(list(self._new()["pins"].values()))]
        return {**self._list("pin", items), "more_on_cloud": None}

    def _O53(self, s, m, b):
        return self._by_ref(list(self._new()["pins"].values()), m["pin"]) or self._not_found()

    def _O54(self, s, m, b):
        wrong = self._unknown(b, {"path", "by"})
        if wrong:
            return wrong
        pin = self._by_ref(list(self._new()["pins"].values()), m["pin"])
        if pin is None:
            return self._not_found()
        path = (b or {}).get("path") or pin["to"]
        job = self.start_job(s, None, "pin_check", [], (b or {}).get("by"))
        found = (self.root / "repo" / path / pin["name"] / "pin.json").is_file()
        check = {"pin": pin["name"], "lead": None, "here": {"holds": None, "message": None}, "before": None,
                 "not_run": None if found else {"reason": "not_in_repo", "file": f"{path}/{pin['name']}/pin.json"}}
        self.jobs[job["name"]]["check"] = check
        pin["verified"] = check["lead"]
        return 202, "application/json", self.job_view(self.jobs[job["name"]])

    # ---- production reads and cases (O55 to O59)

    def _O55(self, s, m, b):
        wrong = self._unknown(b, {"reader", "paths", "flags", "by"})
        if wrong:
            return wrong
        b = b or {}
        spec = self.fx.added["production"]
        if b.get("reader") != spec["reader"]:
            return self.refused("not_a_conversation_reader", "Trace has no conversation reader of that name.")
        paths = b.get("paths")
        if not isinstance(paths, list) or not paths or not all(isinstance(p, str) and Path(p).is_file() for p in paths):
            return self.bad("Each path is a file on this machine.", "not_a_file")
        conversations = []
        for p in paths:
            for n, line in enumerate(Path(p).read_text().splitlines(), start=len(conversations) + 1):
                conversations.append({"n": n, **json.loads(line)})
        name = f"{self.fx.system}-read-{self._next_n('read')}"
        missed = sorted((c for c in conversations if c["outcome"] == "missed"), key=lambda c: c["started"], reverse=True)
        case = lambda c: c["case"] if CASE.match(c["case"]) else "sha256:" + hashlib.sha256(c["case"].encode()).hexdigest()[:12]
        failures = [{"n": c["n"], "started": c["started"], "ended": c["ended"], "steps": c["steps"], "tool_calls": c["tool_calls"],
                     "kind": c["failure_kind"], "case": case(c)} for c in missed]
        job = self.start_job(s, None, "production_read", [], b.get("by"))
        read = self.record(s, "prd", "production_read", name, key=name, system=self.fx.system, reader=b["reader"],
                           files=[{"sha256": hashlib.sha256(Path(p).read_bytes()).hexdigest(), "bytes": Path(p).stat().st_size}
                                  for p in paths], conversations=len(conversations), did_not_resolve=len(missed), failures=failures,
                           job=job["name"])
        folder = self.root / "production" / "reads" / name
        folder.mkdir(parents=True)
        (folder / "read.json").write_text(json.dumps({k: v for k, v in read.items() if k != "schema"}, indent=2))
        self._new()["reads"][name] = {"record": read, "conversations": conversations}
        self.jobs[job["name"]]["_"]["result"] = {"kind": "production_read", "id": read["id"], "name": name}
        return 202, "application/json", self.job_view(self.jobs[job["name"]])

    def _O56(self, s, m, b):
        if m["system"] not in (self.fx.system, self.system_record()["id"]):
            return self._not_found()
        reads = self._ten([r["record"] for r in self._new()["reads"].values()])
        items = [{**{k: v for k, v in self._item(r).items() if k not in ("failures", "files", "job")}, "made_at": r["created_at"]}
                 for r in reads]
        return {**self._list("production_read", items), "more_on_cloud": None}

    def _O57(self, s, m, b):
        held = next((r for r in self._new()["reads"].values() if m["read"] in (r["record"]["name"], r["record"]["id"])), None)
        if held is None:
            return self._not_found()
        if not held["record"]["failures"]:
            return self.refused("no_failures", "Every conversation of this read resolved: there is nothing to pick.")
        return held["record"]

    def _O58(self, s, m, b):
        wrong = self._unknown(b, {"conversation", "keep_customer_text", "by"})
        if wrong:
            return wrong
        b = b or {}
        keep = b.get("keep_customer_text") is True
        if keep and s.headers.get("x-poisson-client") == "mcp":
            return self._error(403, "not_allowed", "Customer text is kept only when a person asks at a terminal.")
        held = next((r for r in self._new()["reads"].values() if m["read"] in (r["record"]["name"], r["record"]["id"])), None)
        if held is None:
            return self._not_found()
        conversation = next((c for c in held["conversations"] if c["n"] == b.get("conversation")), None)
        if conversation is None:
            return self.bad("That read has no conversation of that number.")
        found: dict[str, str] = {}

        def mask(text: str) -> str:
            return text if keep else EMAIL.sub(lambda e: found.setdefault(e.group(0), f"customer-{len(found) + 1}@example.com"), text)

        turns = [{"role": t["role"], "text": mask(t["text"])} for t in conversation["turns"]]
        name = f"{self.fx.system}-case-{self._next_n('case')}"
        folder = self.root / "production" / "cases" / name
        folder.mkdir(parents=True)
        case_doc = {"schema": "poisson.lab.production_case/1", "name": name, "system": self.fx.system, "read": held["record"]["name"],
                    "conversation": conversation["n"], "reader": held["record"]["reader"], "files": held["record"]["files"],
                    "production": {"outcome": conversation["outcome"], "outcome_from": "status", "failure_kind": conversation["failure_kind"],
                                   "steps": conversation["steps"], "ended": conversation["ended"], "started_on": conversation["started"][:10]},
                    "turns": len(turns), "tool_calls": conversation["tool_calls"], "masked": {"email": len(found)},
                    "customer_text": "kept" if keep else "masked", "made_by": s.headers.get("x-poisson-client"), "made_at": self.stamp()}
        (folder / "case.json").write_text(json.dumps(case_doc, indent=2))
        (folder / "script.json").write_text(json.dumps({"turns": turns}, indent=2))
        record = self.record(s, "pcs", "production_case", name, key=name, system=self.fx.system, case=case_doc,
                             script=str(folder / "script.json"), removed=None)
        self._new()["cases"][name] = record
        return 201, "application/json", record

    def _O59(self, s, m, b):
        return self._by_ref(list(self._new()["cases"].values()), m["case"]) or self._not_found()

    # ---- agent versions, tags, boards (O60 to O67)

    def versions(self) -> list[dict]:
        out = []
        for v in self.fx.added["versions"]["versions"]:
            digest = canonical_digest(v["identity"])
            out.append({"digest": digest, "id": agv_id(digest), "short": digest[:8], "identity": v["identity"],
                        "runs": v["runs"], "first_run_at": v["first_run_at"], "commit": v["commit"]})
        return out

    def tags(self) -> list[dict]:
        state = self._new()
        if state["tags"] is None:
            vs = self.versions()
            state["tags"] = [self.record(None, "tag", "tag", f"{self.fx.system}-tag-{t['tag']}", at=t["tagged_at"],
                                         key=f"{self.fx.system}-tag-{t['tag']}", system=self.fx.system, tag=t["tag"],
                                         agent_version={"id": vs[t["version"]]["id"], "short": vs[t["version"]]["short"]},
                                         tagged_at=t["tagged_at"], moved_at=None) for t in self.fx.added["versions"]["tags"]]
        return state["tags"]

    def version_record(self, v: dict) -> dict:
        tags = [t["tag"] for t in self.tags() if t["agent_version"]["id"] == v["id"]]
        record = self.record(None, "agv", "agent_version", f"{self.fx.system}-version-{v['short']}", at=v["first_run_at"],
                             system=self.fx.system, digest=v["digest"], short=v["short"], identity=v["identity"], tags=tags,
                             commits=[{"sha": v["commit"], "branch": "main", "dirty": False, "first_at": v["first_run_at"],
                                       "last_at": v["first_run_at"]}],
                             runnable={"from": "commit", "commit": v["commit"], "model": v["identity"]["models"]["agent"], "reason": None},
                             declared={"version": None, "parent": None},
                             runs=[{"name": r, "role": None, "started_at": v["first_run_at"], "commit": v["commit"], "scenarios": 4,
                                    "conversations": 24, "cost_usd": "0.96"} for r in v["runs"]],
                             runs_total=len(v["runs"]), first_run_at=v["first_run_at"], last_run_at=v["first_run_at"],
                             records=[], differs=None)
        record["id"] = v["id"]
        return record

    def a_version(self, ref: str) -> dict | None:
        vs = self.versions()
        if ref == "here":
            return vs[self.fx.added["versions"]["here"]]
        tag = next((t for t in self.tags() if t["tag"] == ref), None)
        if tag:
            return next(v for v in vs if v["id"] == tag["agent_version"]["id"])
        return next((v for v in vs if ref == v["id"] or (len(ref) >= 8 and re.fullmatch(r"[0-9a-f]+", ref) and v["digest"].startswith(ref))
                     or ref == f"{self.fx.system}-version-{v['short']}"), None)

    def _system_ok(self, m) -> bool:
        return m["system"] in (self.fx.system, self.system_record()["id"])

    def _O60(self, s, m, b):
        if not self._system_ok(m):
            return self._not_found()
        vs = sorted(self.versions(), key=lambda v: v["first_run_at"], reverse=True)
        return {**self._list("agent_version", [self._item(self.version_record(v)) for v in vs]), "more_on_cloud": None}

    def _O61(self, s, m, b):
        if not self._system_ok(m):
            return self._not_found()
        v = self.a_version("here")
        return {"schema": "poisson.api.agent_version_here/1", "system": self.fx.system, "identity": v["identity"], "digest": v["digest"],
                "short": v["short"], "commit": v["commit"],
                "agent_version": {"id": v["id"], "short": v["short"], "tags": self.version_record(v)["tags"]}, "not_versioned": None}

    def _O62(self, s, m, b):
        if not self._system_ok(m):
            return self._not_found()
        v = self.a_version(m["ref"])
        if v is None:
            return self._not_found()
        record = self.version_record(v)
        against = s.query.get("against")
        if against is not None:
            other = self.a_version(against)
            if other is None:
                return self._not_found()
            record["differs"] = {"code": other["identity"]["code"] != v["identity"]["code"],
                                 "setup": other["identity"]["setup"] != v["identity"]["setup"],
                                 "models": None if other["identity"]["models"] == v["identity"]["models"] else
                                 {"from": other["identity"]["models"]["agent"], "to": v["identity"]["models"]["agent"]},
                                 "prompt_files": [], "commits": {"from": other["commit"], "to": v["commit"]}}
        return record

    def _O63(self, s, m, b):
        if not self._system_ok(m):
            return self._not_found()
        return {**self._list("tag", [self._item(t) for t in self.newest(self.tags())]), "more_on_cloud": None}

    def _O64(self, s, m, b):
        wrong = self._unknown(b, {"agent_version", "move", "by"})
        if wrong:
            return wrong
        if not self._system_ok(m):
            return self._not_found()
        b, word = b or {}, m["tag"]
        if not TAG.match(word) or word == "here" or re.fullmatch(r"[0-9a-f]{8,}", word) or word.startswith("agv_"):
            return self.refused("bad_tag", "That is not a tag's name.")
        v = self.a_version(str(b.get("agent_version", "")))
        if v is None:
            return self.refused("no_agent_version", "No agent version of that reference has run here.")
        tags = self.tags()
        held = next((t for t in tags if t["tag"] == word), None)
        if held is None:
            if len(tags) >= self.fx.added["versions"]["most_tags"]:
                return self.refused("too_many_tags", "A system holds at most 10 tags.")
            made = self.record(s, "tag", "tag", f"{self.fx.system}-tag-{word}", system=self.fx.system, tag=word,
                               agent_version={"id": v["id"], "short": v["short"]}, tagged_at=self.stamp(), moved_at=None)
            tags.append(made)
            return 201, "application/json", made
        if held["agent_version"]["id"] == v["id"]:
            return 200, "application/json", held
        if b.get("move") is not True:
            return self.refused("tag_taken", f"{word} names another agent version.", f"poisson tag {word} {v['short']} --move")
        held.update(agent_version={"id": v["id"], "short": v["short"]}, moved_at=self.stamp())
        return 200, "application/json", held

    def _O65(self, s, m, b):
        if not self._system_ok(m):
            return self._not_found()
        tags = self.tags()
        held = next((t for t in tags if t["tag"] == m["tag"]), None)
        if held is None:
            return self._not_found()
        tags.remove(held)
        return 200, "application/json", held

    def board_records(self) -> list[dict]:
        vs, out = self.versions(), []
        for bd in self.fx.added["versions"]["boards"]:
            sides = [{"side": n + 1, "agent_version": {"id": vs[i]["id"], "short": vs[i]["short"], "tags": []}, "from": "commit",
                      "run": vs[i]["runs"][0], "commit": vs[i]["commit"]} for n, i in enumerate(bd["sides"])]
            gaps = []
            for g in bd["gaps"]:
                prove = self._doc(g["prove"])
                gaps.append({"a": g["a"], "b": g["b"], "design": "side_by_side", "verdict": prove.get("verdict"),
                             "sentence": prove.get("sentence"), "prove": prove, "not_read": None})
            out.append(self.record(None, "brd", "board", bd["name"], at=bd["created_at"], key=bd["name"], system=self.fx.system,
                                   plan=bd["name"], started=None, question=bd["question"], sides=sides, against=None,
                                   scenarios=bd["scenarios"], max_mde=bd["max_mde"], replicates=bd["replicates"], comparisons=len(gaps),
                                   level=bd["level"], gaps=gaps, tested=None, stopped=None, ran=f"prove diff --json {bd['name']}"))
        return out

    def _O66(self, s, m, b):
        if not self._system_ok(m):
            return self._not_found()
        return {**self._list("board", [self._item(r) for r in self._ten(self.board_records())]), "more_on_cloud": None}

    def _O67(self, s, m, b):
        return self._by_ref(self._ten(self.board_records()), m["board"]) or self._not_found()
