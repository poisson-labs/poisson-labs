"""What the test modules share: plans and jobs, the scripted session that makes every
open call, file snapshots, and the runner's requests.

A name here marked as unsaid is something contract 1.1 does not state and a test must
send or read. Each is one constant, so a change of reading changes one line. They are
listed in GAPS.md.
"""

from __future__ import annotations

import hashlib
import re
import time
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

from .. import calls
from ..fixture import Fixture, utc
from ..loader import need
from ..wire import Api, Reply, q

TERMINAL = ("done", "stopped", "failed")

# ---- unsaid: request bodies the contract leaves open ------------------------------

#: Unsaid (GAPS.md, B1). O23's body is written `{…}`. The tests revise a plan's cap, with O20's
#: own field.
REVISE_BODY = {"cap_usd": "4.00"}
#: Unsaid (GAPS.md, B2). O41 takes `{record, part}`; the words `part` may be are not listed.
#: The tests ask for the record's verdict sentence.
WORDING_PART = "verdict"
#: Unsaid (GAPS.md, B3). O42 reads a result file whose format the contract does not name.
#: The tests name the fixture's `result.zip`, and hold only that an `import` job starts.
RESULT_FILE = "result.zip"
#: Unsaid (GAPS.md, B9). O45's success code: a code is made, but is not a record. Held as 201
#: by every group.
CODE_STATUS = 201

#: The schema ids of the tools' documents, by how each starts.
TOOL_PREFIXES = ("poisson-prove.", "poisson-trace.", "poisson.system_map/", "poisson.downstream/",
                 "poisson.walk_receipt/")


def is_tool(value: Any) -> bool:
    return isinstance(value, dict) and isinstance(value.get("schema"), str) and value["schema"].startswith(TOOL_PREFIXES)


def outside_tools(value: Any, path: tuple = ()) -> Iterator[tuple[tuple, Any]]:
    """Every value of a body that is not inside a tool's document or a `for_the_record` object."""
    if is_tool(value):
        return
    yield path, value
    if isinstance(value, dict):
        for k, v in value.items():
            if k != "for_the_record":
                yield from outside_tools(v, path + (k,))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from outside_tools(v, path + (i,))


def ident(item: Any) -> Any:
    """What makes a list's item the same item on another walk (OT15): its `id` where it has
    one; a comparison's row pair by scenario and seed (O44); else the item whole. A field that
    moves between two walks (an age) is no part of which item it is."""
    if isinstance(item, dict):
        if isinstance(item.get("id"), str):
            return ("id", item["id"])
        if "scenario" in item and "seed" in item:
            return ("pair", item["scenario"], item["seed"])
    return ("whole", repr(sorted(item.items(), key=lambda kv: kv[0])) if isinstance(item, dict) else repr(item))


def names_field(text: str, field: str) -> bool:
    """True when a published format's text names the field as a word of its own: `t` is not named
    by the letter inside another word (OT89, FT71). A dot before it is a path (`rows[].t`)."""
    return re.search(rf"(?<![A-Za-z0-9_'’]){re.escape(field)}(?![A-Za-z0-9_'’])", text) is not None


# ---- plans and jobs ---------------------------------------------------------------

def make_plan(api: Api, fx: Fixture, which: str = "compare", system: str | None = None, **over: Any) -> Reply:
    """O20 with one of the fixture's plan bodies (`fx.plans`), changed by `over`."""
    body = {**fx.plans[which], **over}
    return api.post(f"/systems/{q(system or fx.system)}/plans", body)


def plan(api: Api, fx: Fixture, which: str = "compare", **over: Any) -> dict:
    return make_plan(api, fx, which, **over).must_be(201).json


def start(api: Api, plan_name: str, by: str | None = None, **kw: Any) -> Reply:
    """O24."""
    return api.post(f"/plans/{q(plan_name)}/start", {} if by is None else {"by": by}, **kw)


def job_of(api: Api, name: str) -> dict:
    return api.get(f"/jobs/{q(name)}").must_be(200).json


def wait(api: Api, job: str, until: Callable[[dict], bool] | None = None, seconds: float = 60.0,
         every: float = 0.1, seen: list | None = None) -> dict:
    """Poll O26 until the job is `done`, `stopped` or `failed`, or `until` says so.
    Every status seen is appended to `seen`."""
    until = until or (lambda j: j["status"] in TERMINAL)
    deadline = time.monotonic() + seconds
    while True:
        j = job_of(api, job)
        if seen is not None:
            seen.append(j["status"])
        if until(j):
            return j
        assert time.monotonic() < deadline, f"job {job} is still {j['status']} after {seconds} seconds"
        time.sleep(every)


def run_to_end(api: Api, fx: Fixture, which: str = "compare", by: str | None = None, **over: Any) -> tuple[dict, dict]:
    """Plan, start and wait: the plan and the finished job."""
    p = plan(api, fx, which, **over)
    started = start(api, p["name"], by).must_be(202).json
    return p, wait(api, started["name"])


def baseline_for(api: Api, fx: Fixture, which: str = "compare", system: str | None = None, **over: Any) -> dict:
    """A finished baseline of exactly the scenarios the fixture's plan `which` covers (with
    `over`), made and run to its end before that plan's comparison, so the comparison covers only
    scenarios its baseline ran. The baseline runs the scenarios the fixture's own baseline ran
    too, so the system's baseline still holds every scenario it held and a later comparison in the
    same test (OT40's, after `Session`) stays ready. Gives the baseline's finished job.

    Since 1.2.3 a comparison whose baseline did not run every scenario it covers is not ready,
    `baseline_differs` (as OT31 and OT110 hold). The fixture's baseline ran four of its eight
    scenarios, and `sc-slow`, `sc-flaky` and `sc-costly`, whose behaviour the tests that use this
    need (a run that takes seconds, failures that are not the agent's, a cost that reaches the
    cap), are not among them. The fixture is unchanged."""
    body = {**fx.plans[which], **over}
    asked = body.get("scenarios")
    # Prove's finished sweep holds the run's own cells under `baseline.by_event.<event>.cells` (1.2.8).
    panels = fx.plain(fx.baseline["document"])["baseline"]["by_event"].values()
    ran = {cell["config"]["scenario"] for panel in panels for cell in panel["cells"]}
    held = [one for one in fx.scenarios if one in ran]
    scenarios = None if asked is None else [*held, *(one for one in asked if one not in held)]
    made = make_plan(api, fx, "baseline", system=system, scenarios=scenarios).must_be(201).json
    assert made.get("ready") is True, f"the baseline of {which!r} is not ready: {made.get('not_ready')}"
    job = wait(api, start(api, made["name"]).must_be(202).json["name"])
    assert job["status"] == "done", f"the baseline of {which!r} ended {job['status']} ({job.get('stop_reason')})"
    return job


def names(api: Api, path: str) -> list[str]:
    return [item["name"] for item in api.items(path)]


# ---- files under the backend's root (beyond the five) ------------------------------

def snapshot(root: Path) -> dict[str, str]:
    """Every file under `root`, with the digest of its bytes."""
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(root).rglob("*")) if p.is_file()}


def changes(before: dict[str, str], after: dict[str, str]) -> list[str]:
    """The files made, changed or removed between two snapshots."""
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def fixture_files(backend: Any, fx: Fixture) -> dict[str, str]:
    """A snapshot of the backend's own copy of the fixture: every file under `backend.root` that
    is one of the fixture's files or lies in one of the fixture's folders (`repo/`, `prove/`,
    `capture/` and the rest), so a file newly written there is seen. Git's own files are left out.
    It fails when the backend's root holds none of the fixture: an empty snapshot shows nothing."""
    root = need(backend, "root")
    tops = {p.name for p in fx.folder.iterdir()}
    files = {rel: digest for rel, digest in snapshot(root).items()
             if rel.split("/", 1)[0] in tops and "/.git/" not in "/" + rel}
    held = [rel for rel in ("repo/poisson.toml", "fixture.json") if rel in files]
    assert held, (f"`backend.root` ({root}) does not hold the fixture's files at their relative paths "
                  f"(LOADER.md, `root`): `repo/poisson.toml` is not there, so no test can see what was written")
    return files


def downstream_commands(backend: Any) -> list[list[str]]:
    """Every command line the backend ran the change library's downstream command with, as
    `backend.tool_commands()` recorded it (LOADER.md)."""
    found = [[str(a) for a in c] for c in need(backend, "tool_commands")() if any("downstream" in str(a) for a in c)]
    assert found, ("`backend.tool_commands()` holds no downstream command: the change library's stand-in records "
                   "what it was asked (LOADER.md, `tool_commands()`), and this backend's recorded nothing")
    return found


def passed(command: list[str], value: str) -> bool:
    """The command line holds the value: as one argument, or inside one (`--since=<value>`)."""
    return any(value in arg for arg in command)


def passed_instant(command: list[str], instants: Iterable[str]) -> bool:
    """The command line holds one of these instants (the contract's UTC strings), written as
    that string, with `+00:00` for `Z`, or as whole seconds since 1970: DWN1's own way of writing
    a time is not the contract's to say."""
    from ..fixture import parse_utc

    for text in instants:
        forms = {text, text[:-1] + "+00:00", str(int(parse_utc(text).timestamp()))}
        if any(form in arg for form in forms for arg in command):
            return True
    return False


#: A string written inside an argument, between quotes: an item of a list written as text.
QUOTED = re.compile(r"""(['"])(.*?)\1""")


def passed_path(command: list[str], path: Path) -> bool:
    """The command line holds this file's full path: as one argument, as the end of one
    (`--file=<path>`, `<repo>:<path>`), or as a quoted item inside one (`ask.paths=['<path>']`,
    the form the local loader records, LOADER.md), however the folder above it is spelled."""
    want = Path(path).resolve()
    for arg in command:
        tails = [arg[start:] for start in [0] + [i + 1 for i, ch in enumerate(arg) if ch in "=:"]]
        for tail in tails + [m.group(2) for m in QUOTED.finditer(arg)]:
            if tail.startswith("/") and Path(tail).resolve() == want:
                return True
    return False


def passed_as_sent(command: list[str], value: str) -> bool:
    """The command line holds exactly this value: as one argument, as the value of a `name=value`
    argument, or as a quoted item inside one."""
    for arg in command:
        if value in [arg, arg.partition("=")[2]] + [m.group(2) for m in QUOTED.finditer(arg)]:
            return True
    return False


def system_folder(backend: Any) -> Path:
    return Path(need(backend, "root")) / "repo"


# ---- the scripted session: one good request of every open call ----------------------

class Session:
    """One request of every open call, in an order that works, with what each answered.

    `made` is a list of `(call, reply)`. A call that has nothing to act on in this
    scene (O14 and O15 with no pending change) is left out and named in `left_out`.

    Since 1.2.3, before O20 plans the `slow` comparison, a baseline of its scenario is made and run
    to its end (`baseline_for`), outside `made`, so the comparison is ready and O24 starts its job.
    """

    def __init__(self, api: Api, fx: Fixture, backend: Any):
        self.api, self.fx, self.backend = api, fx, backend
        self.made: list[tuple[calls.Call, Reply]] = []
        self.left_out: list[str] = []
        self.names: dict[str, str] = {}

    def _do(self, id: str, reply: Reply, method: str | None = None, path_ends: str | None = None) -> Reply:
        found = [c for c in calls.OPEN if c.id == id and (method is None or c.method == method)
                 and (path_ends is None or c.path.endswith(path_ends))]
        self.made.append((found[0], reply))
        return reply

    def run(self, stop_job: bool = True) -> "Session":
        api, fx, s = self.api, self.fx, q(self.fx.system)
        cmp_ = fx.comparison("model_swap")
        run, flat = fx.captured_run["name"], fx.uncaptured_run["name"]
        self._do("O1", api.get("/health", token=None))
        self._do("O2", api.get("/contract", token=None))
        self._do("O3", api.get("/whoami"))
        self._do("O4", api.get("/doctor"))
        self._do("O5", api.get("/keys"))
        self._do("O6", api.get("/systems"))
        self._do("O7", api.get(f"/systems/{s}"))
        self._do("O8", api.post("/systems", {"dir": str(Path(need(self.backend, "root")) / "second")}))
        setup = self._do("O9", api.get(f"/systems/{s}/setup"))
        text = setup.json.get("text", fx.setup_text) if setup.status == 200 else fx.setup_text
        self._do("O10", api.post("/setup/check", {"system": fx.system, "text": text}))
        proposal = self._do("O11", api.post(f"/systems/{s}/setup/proposals"))
        if proposal.status == 202:
            wait(api, proposal.json["name"])
        pending = self._do("O13", api.get(f"/systems/{s}/setup/changes"))
        items = pending.json.get("items", []) if pending.status == 200 else []
        if len(items) >= 1:
            self._do("O15", api.post(f"/systems/{s}/setup/changes/{q(items[-1]['name'])}/skip"))
        else:
            self.left_out.append("O15")
        if len(items) >= 2:
            self._do("O14", api.post(f"/systems/{s}/setup/changes/{q(items[0]['name'])}/accept"))
        else:
            self.left_out.append("O14")
        self._do("O12", api.put(f"/systems/{s}/setup", {"text": text}))
        self._do("O16", api.get(f"/systems/{s}/send"))
        self._do("O17", api.put(f"/systems/{s}/send", {"send": True, "tool_names": "clear", "key_env": None, "by": "Sam Tester"}))
        self._do("O18", api.get(f"/systems/{s}/map"))
        self._do("O19", api.post(f"/systems/{s}/downstream", fx.downstream("node")["request"]))
        baseline_for(api, fx, "slow")
        first = self._do("O20", make_plan(api, fx, "slow"))
        plan_name = first.json["name"] if first.status == 201 else "no-such-plan"
        self._do("O21", api.get(f"/systems/{s}/plans"))
        self._do("O22", api.get(f"/plans/{q(plan_name)}"))
        revised = self._do("O23", api.post(f"/plans/{q(plan_name)}/revise", REVISE_BODY))
        if revised.status == 201:
            plan_name = revised.json["name"]
        started = self._do("O24", start(api, plan_name, "Sam Tester"))
        job = started.json["name"] if started.status == 202 else "no-such-job"
        self.names.update(plan=plan_name, job=job)
        self._do("O25", api.get("/jobs"))
        self._do("O26", api.get(f"/jobs/{q(job)}"))
        self._do("O27", api.get(f"/jobs/{q(job)}/log"))
        if stop_job:
            self._do("O28", api.post(f"/jobs/{q(job)}/stop"))
            if started.status == 202:
                wait(api, job)
        self._do("O29", api.get(f"/systems/{s}/runs"))
        self._do("O30", api.get(f"/runs/{q(run)}"))
        self._do("O31", api.get(f"/systems/{s}/baseline"))
        self._do("O32", api.get(f"/systems/{s}/comparisons"))
        c = q(cmp_["name"])
        self._do("O33", api.get(f"/comparisons/{c}"))
        self._do("O34", api.get(f"/comparisons/{c}/diff"))
        self._do("O35", api.get(f"/comparisons/{c}/check"))
        self._do("O36", api.get(f"/runs/{q(run)}/where"))
        self._do("O36", api.get(f"/runs/{q(flat)}/where"))
        self._do("O37", api.get(f"/comparisons/{c}/where"))
        rows = self._do("O38", api.get(f"/runs/{q(run)}/rows"))
        row = rows.json["items"][0]["id"] if rows.status == 200 and rows.json.get("items") else "row_00000000000000000000000000"
        self.names.update(run=run, comparison=cmp_["name"], row=row)
        self._do("O39", api.get(f"/runs/{q(run)}/rows/{q(row)}"))
        self._do("O40", api.get(f"/runs/{q(run)}/rows/{q(row)}/content", headers={"X-Poisson-Content": "yes"}))
        self._do("O41", api.post("/wording", {"record": cmp_["name"], "part": WORDING_PART}))
        imported = self._do("O42", api.post("/imports", {"path": str(Path(need(self.backend, "root")) / RESULT_FILE)}))
        if imported.status == 202:
            wait(api, imported.json["name"])
        self._do("O43", api.get(f"/results/{c}/preview"))
        self._do("O43", api.get(f"/results/{q(fx.baseline['name'])}/preview"))
        self._do("O43", api.get(f"/results/{q(run)}/preview"))
        self._do("O44", api.get(f"/comparisons/{c}/rows"))
        self._do("O45", api.post("/session/code"))
        self._do("O46", api.get("/results/format", token=None), path_ends="/format")
        self._do("O46", api.get("/results/format.html", token=None), path_ends="/format.html")
        return self

    def replies(self, id: str) -> list[Reply]:
        return [r for c, r in self.made if c.id == id]


def path_names(fx: Fixture) -> dict[str, str]:
    """A name for every braced part of an open call's path, from the fixture, for the
    tests that ask every call the same wrong way (no token, a bad token)."""
    cmp_ = fx.comparison("model_swap")
    return {"system": fx.system, "plan": f"{fx.system}-compare-1", "job": f"{fx.system}-compare-1",
            "run": fx.captured_run["name"], "comparison": cmp_["name"], "row": "row_00000000000000000000000000",
            "change": "chg_00000000000000000000000000", "record": cmp_["name"], "project": fx.project,
            "trigger": "cron", "report": cmp_["name"], "lease": "lse_00000000000000000000000000",
            "pr": "1", "node": "orders-api"}


def bare(api: Api, call: calls.Call, fx: Fixture, **kw: Any) -> Reply:
    """One call by its method and path, with the fixture's names in the path and an
    empty JSON body where it takes one."""
    path = call.fill({k: q(v) for k, v in path_names(fx).items()})
    if call.method in ("POST", "PUT"):
        kw.setdefault("json_body", {})
    return api.call(call.method, path, **kw)


# ---- the change runner ------------------------------------------------------------

def runner(api: Api) -> Api:
    """The same address and token, as the `runner` client."""
    return api.with_(client="runner")


def change_set(tag: str, candidates: int = 2) -> dict:
    """A change set as TRG1.36 holds it: an id of 16 lower-case hexadecimal characters
    and candidates, each a key of the same shape with its sources."""
    h = lambda *p: hashlib.sha256("/".join(p).encode()).hexdigest()[:16]
    return {"id": h("set", tag), "candidates": [{"key": h("key", tag, str(i)), "sources": ["deploy_spool"]}
                                                 for i in range(candidates)]}


def sorted_keys(value: Any, reverse: bool = False) -> Any:
    """The same JSON value with every object's keys written in sorted order, at every depth: how ORC1's client
    writes every body, so `schema` is not first inside `outcome`. No backend checks the order
    of a request's keys: "`schema` first" binds answers only."""
    if isinstance(value, dict):
        return {k: sorted_keys(value[k], reverse) for k in sorted(value, reverse=reverse)}
    if isinstance(value, list):
        return [sorted_keys(v, reverse) for v in value]
    return value


def trigger(fx: Fixture, cs: dict, started_at: str | None = None) -> dict:
    """TRG1.36's whole change-trigger block, with all six keys."""
    return {"kind": "change", "by": "orchestrator", "started_at": started_at or utc(fx.now),
            "schedule": None, "pr": None, "change_set": cs}


def runner_key(call: str, project: str, cs: dict, try_: int, *last: str) -> str:
    """The runner's canonical key: `runner/<call>/<project>/<change set id>/<try>[/<stage or arm>][/<lease id>]`."""
    return "/".join(["runner", call, project, cs["id"], str(try_), *last])


class Run:
    """One change set's try, as a runner sends it: the six `POST` calls with their
    canonical keys. Every method gives the `Reply`; `key=` replaces the key."""

    def __init__(self, api: Api, fx: Fixture, tag: str, try_: int = 1, project: str | None = None,
                 candidates: int = 2, started_at: str | None = None):
        self.api, self.fx = runner(api), fx
        self.project = project or fx.project
        self.cs = change_set(tag, candidates)
        self.try_ = try_
        self.trigger = trigger(fx, self.cs, started_at)

    def again(self, try_: int, **kw: Any) -> "Run":
        other = Run(self.api, self.fx, "x", try_, kw.get("project", self.project))
        other.cs, other.trigger = self.cs, {**self.trigger, **kw.get("trigger", {})}
        return other

    def body(self, **more: Any) -> dict:
        return {"project": self.project, "trigger": self.trigger, "try": self.try_, **more}

    def key(self, call: str, *last: str) -> str:
        return runner_key(call, self.project, self.cs, self.try_, *last)

    def _post(self, path: str, body: dict, key: str, kw: dict) -> Reply:
        return self.api.post(path, body, key=kw.pop("key", key), **kw)

    def permit(self, arms: Iterable[tuple[str, int]] = (("all-before", 4), ("all-after", 4)), stage: str = "gate",
               price: Any = "0.01", reference: str | None = None, **kw: Any) -> Reply:
        body = self.body(stage=stage, arms=[{"arm": a, "episodes": n} for a, n in arms],
                         reference=reference, price_per_episode_usd=price, **kw.pop("more", {}))
        return self._post("/runner/permits", body, self.key("permit", stage), kw)

    def lease(self, arm: str = "all-before", ceiling: Any = "2.00", **kw: Any) -> Reply:
        body = self.body(arm=arm, arm_ceiling_usd=ceiling, **kw.pop("more", {}))
        return self._post("/runner/leases", body, self.key("ceiling", arm), kw)

    def register(self, arm: str, gateway_run: str, **kw: Any) -> Reply:
        body = self.body(arm=arm, gateway_run=gateway_run, **kw.pop("more", {}))
        return self._post("/runner/runs", body, self.key("register_run", arm), kw)

    def end(self, lease: str, arm: str, ended: str = "whole", run: str | None = "prove-run-x", **kw: Any) -> Reply:
        body = self.body(arm=arm, run=run, ended=ended, **kw.pop("more", {}))
        return self._post(f"/runner/leases/{q(lease)}/end", body, self.key("ended", arm, lease), kw)

    def record(self, outcome: dict, **kw: Any) -> Reply:
        return self._post("/runner/attributions", self.body(outcome=outcome, **kw.pop("more", {})), self.key("record"), kw)

    def refuse(self, reason: str, detail: str | None = None, **kw: Any) -> Reply:
        return self._post("/runner/refusals", self.body(reason=reason, detail=detail, **kw.pop("more", {})), self.key("refuse"), kw)

    def arm(self, arm: str, gateway_run: str, ended: str | None = "whole", ceiling: str = "2.00") -> dict:
        """Lease, register and (unless `ended` is None) end one arm. Gives what each answered."""
        lease = self.lease(arm, ceiling).must_be(200).json
        assert lease["answer"] == "lease", lease
        registered = self.register(arm, gateway_run).must_be(201).json
        done = self.end(lease["lease"], arm, ended).must_be(200).json if ended else None
        return {"lease": lease, "run": registered, "ended": done}

    def outcome(self, gate: str = "no significant change", words: Iterable[str | None] | None = None,
                not_tested: Iterable[str | None] | None = None, **over: Any) -> dict:
        """ORC1's `poisson.orchestration/1` document with exactly the contract's eighteen keys."""
        keys = [c["key"] for c in self.cs["candidates"]]
        words = list(words) if words is not None else ["no significant change"] * len(keys)
        not_tested = list(not_tested) if not_tested is not None else [None] * len(keys)
        doc = {
            "schema": "poisson.orchestration/1",
            "change_set": self.cs["id"],
            "try": self.try_,
            "attempt": 1,
            "interim": False,
            "trigger": self.trigger,
            "receipt": {"schema": "poisson.walk_receipt/1", "id": self.cs["id"][::-1]},
            "arms": [{"arm": a, "pins": "pins-" + a, "gateway_run": f"ca-{self.cs['id'][:6]}-{self.try_}-{a}", "run": None,
                      "ended": "whole", "stopped_by": None, "marks": []} for a in ("all-before", "all-after")],
            "attribution": "attribution-" + self.cs["id"][:8],
            "gate": gate,
            "candidates": [{"key": k, "word": w, "not_tested": n} for k, w, n in zip(keys, words, not_tested)],
            "sentence": "The gate did not move with every change applied.",
            "counts": "2 candidates, 0 worse, 2 not tested",
            "report": "report-" + self.cs["id"][:8],
            "red": gate == "worse" or any(w == "worse" for w in words),
            "not_checked": [],
            "gaps": {},
            "stage_refusals": [],
        }
        doc.update(over)
        return doc


#: The eighteen keys of C21.5's `outcome`. A list, so a test can leave each out in turn; the order a
#: request writes them in is not the contract's ("`schema` first" binds answers only).
OUTCOME_KEYS = ["schema", "change_set", "try", "attempt", "interim", "trigger", "receipt", "arms", "attribution",
                "gate", "candidates", "sentence", "counts", "report", "red", "not_checked", "gaps", "stage_refusals"]

#: C21.6's eleven reasons, and whether each blocks.
REFUSAL_REASONS = {
    "nothing_to_test": False, "no_before_point": True, "no_events": True, "no_scenarios": True,
    "plan_refused": True, "not_plannable": True, "instrument_error": True, "arm_lost": True,
    "arm_spoiled": True, "arm_stopped": True, "statistics_refused": True,
}
