"""The agent-version calls: agent versions, tags and boards.

An agent version is not a file. It exists exactly when a run Prove lists for the system's store
is named by a job whose `runs[]` entry carries its identity, and it is read from the job files
at each call. Its digest is the SHA-256 of the identity document's canonical JSON and its id is
made from that digest alone, so two machines give one id. Tags are the one file this module
writes, `<home>/tags/<system slug>.json`. A board is a finished `board` job, read from its
plan, its `runs[]` and the documents of Prove's it kept.

Three things are reached from here, not built here: working out the identity of a folder as it
stands (the engine `poisson_labs.server.engines.identity`), recording an identity on a run
(`_measured.py`), and planning and running a board (`POST /systems/{system}/plans` and the
`board` job). Without the engine, `GET /systems/{system}/agent-version` is not served, and a
reference of `here` cannot be read.
"""

from __future__ import annotations

import functools
import hashlib
import json
import re
import tomllib
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from . import _calls as calls
from . import _files as files
from . import _setup as setups
from . import _tools as tools
from . import _wire as wire
from . import engines

IDENTITY_SCHEMA = "poisson.lab.agent_version_identity/1"
TAGS_SCHEMA = "poisson.lab.tags/1"
TAGS_FOLDER = "tags"
HERE = "here"
#: The two query fields of a list. A family module is read while `_calls` is still
#: being read, so nothing of `_calls` is used here before a call is answered.
LIST_QUERY = ("limit", "cursor")
#: How many agent versions, tags and boards this machine keeps.
KEPT = 10
MOST_TAGS = 10
#: How many commits and runs an agent version's record lists.
LISTED = 10
#: A tag's name.
TAG = re.compile(r"^[a-z0-9][a-z0-9._-]{0,39}$")
HEX = re.compile(r"^[0-9a-f]+$")
DIGEST = re.compile(r"^[0-9a-f]{64}$")
#: The fewest hex characters of a digest that name an agent version.
SHORT = 8
#: Why a run has no agent version.
NOT_VERSIONED = ("not_a_checkout", "repo_unknown", "setup_unreadable", "not_recorded", "files_not_read", "files_not_named", "version_changed")

#: The fixed sentences of the agent-version calls.
SENTENCES = {
    "nothing_ran": "Nothing has run on the folder as it stands, so there is no agent version to tag yet.",
    "no_agent_version": "No agent version of that name is on this machine.",
    "tag_taken": "That tag already names another agent version, {short}.",
    "bad_tag": ("A tag is 1 to 40 lowercase letters, digits, dots, dashes or underscores, starting with a letter or a digit. "
                "It cannot be 'here' or read as a short id."),
    "too_many_tags": "This machine keeps 10 tags for a system.",
    "not_a_checkout": "This folder is not a git checkout, so its runs have no agent version.",
    "repo_unknown": ("The setup does not say which repo this checkout is, or the agent's entry is not in it, so its runs have no "
                     "agent version."),
    "files_not_read": "The lab could not read every file this run used, so the run has no agent version.",
    "setup_unreadable": "poisson.toml could not be read when this ran, so the run has no agent version.",
    "not_recorded": "This run was not started through the lab, so no agent version was recorded for it.",
    "ambiguous": "That reference matches more than one agent version: {ids}. Give more of the digest.",
    "no_reader": "This version of the lab cannot read the agent version of a folder as it stands.",
    "no_tag": "No tag of that name is on this machine.",
}


def refuse(reason: str, **slots: Any) -> wire.Refuse:
    """A refusal by one of the agent-version reason words: 409 `refused`."""
    next = slots.pop("next", None)
    return wire.Refuse("refused", reason, sentence=SENTENCES[reason].format(**slots), next=next)


def no_agent_version() -> wire.Refuse:
    """A reference that names no agent version on this machine: 404, with its own reason word."""
    return wire.Refuse("not_found", "no_agent_version", sentence=SENTENCES["no_agent_version"], next="/versions")


# --- the digest and the id ------------------------------------------------------------------------


def digest_of(identity: Any) -> str:
    """The hex SHA-256 of an identity document's canonical JSON."""
    return hashlib.sha256(canonical(identity)).hexdigest()


def canonical(identity: Any) -> bytes:
    """An identity document's canonical JSON: keys sorted, separators `,` and `:`, UTF-8 with
    non-ASCII written as itself, array order kept."""
    return json.dumps(wire.plain(identity), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def id_of(digest: str) -> str:
    """`agv_` and the first 128 bits of the digest in lowercase Crockford base 32. Nothing of the
    install is in it."""
    number, digits = int(digest[:32], 16), ""
    for _ in range(26):
        digits = wire.ALPHABET[number % 32] + digits
        number //= 32
    return f"agv_{digits}"


def read_identity(held: Any) -> tuple[str, dict[str, Any]] | None:
    """The digest and identity a run's `agent_version` entry carries, or `None` when it
    carries none this version reads. The digest is worked out from the document; an entry whose
    own `digest` is another is damaged, and is not read."""
    identity = held.get("identity") if isinstance(held, dict) else None
    if not isinstance(identity, dict) or identity.get("schema") != IDENTITY_SCHEMA:
        return None
    digest = digest_of(identity)
    said = held.get("digest")
    if said is not None and said != digest:
        return None
    return digest, identity


# --- tags, as a file ------------------------------------------------------------------------------


def tags_file(lab: Any, slug: str) -> Path:
    return lab.home / TAGS_FOLDER / f"{slug}.json"


def read_tags(lab: Any, slug: str) -> list[dict[str, Any]]:
    """The system's tags in the order they were made. A file that is not there, or that this
    version cannot read, holds none."""
    try:
        held = wire.plain(files.read_json(tags_file(lab, slug)))
    except (OSError, ValueError):
        return []
    if not isinstance(held, dict) or held.get("schema") != TAGS_SCHEMA or not isinstance(held.get("tags"), list):
        return []
    return [t for t in held["tags"] if isinstance(t, dict) and isinstance(t.get("tag"), str) and isinstance(t.get("digest"), str)
            and DIGEST.match(t["digest"]) and isinstance(t.get("id"), str)]


def write_tags(lab: Any, slug: str, tags: list[dict[str, Any]]) -> None:
    """The tags file, through a temporary file and one rename."""
    folder = lab.home / TAGS_FOLDER
    folder.mkdir(mode=0o700, exist_ok=True)
    files.write_json(tags_file(lab, slug), {"schema": TAGS_SCHEMA, "system": slug, "tags": tags})


def tag_record(lab: Any, slug: str, tag: dict[str, Any]) -> dict[str, Any]:
    """`poisson.api.tag/1`. A tag is this machine's: its record carries the install
    that made it, and who."""
    by = tag.get("by") if isinstance(tag.get("by"), dict) else lab.by()
    record = {"schema": "poisson.api.tag/1", "id": tag["id"], "name": f"{slug}-tag-{tag['tag']}", "tenant": wire.TENANT,
              "install": tag.get("install") if isinstance(tag.get("install"), str) else lab.install,
              "by": {"id": by.get("id"), "name": by.get("name")}, "created_at": tag.get("tagged_at")}
    record.update(system=slug, tag=tag["tag"], agent_version={"id": id_of(tag["digest"]), "short": tag["digest"][:SHORT]},
                  tagged_at=tag.get("tagged_at"), moved_at=tag.get("moved_at"))
    return record


# --- agent versions, read from the job files ------------------------------------------------------


class Seen:
    """One call's reading of a system: its tags, the runs Prove lists, the agent versions those
    runs name, the folder as it stands and the boards, each read once and only when asked for."""

    def __init__(self, lab: Any, slug: str, folder: Path) -> None:
        self.lab, self.slug, self.folder = lab, slug, folder
        self._exported: dict[str, bool] = {}

    @functools.cached_property
    def tags(self) -> list[dict[str, Any]]:
        return read_tags(self.lab, self.slug)

    @functools.cached_property
    def runs(self) -> list[dict[str, Any]]:
        """The system's runs as `GET /systems/{system}/runs` lists them. A folder with no setup
        file has none to read."""
        return self.lab.runs(self.slug, self.folder) if setups.read(self.folder) is not None else []

    @functools.cached_property
    def every(self) -> list[dict[str, Any]]:
        """Every agent version that exists for the system: one for each digest a job's
        `runs[]` entry carries for a run Prove lists. Newest run first, then by id. Each holds
        its digest, id, short and identity, and its runs newest first."""
        made = self.lab.run_names(self.slug)
        found: dict[str, dict[str, Any]] = {}
        for record in self.runs:
            entry = made.get(record["prove"]["run_id"])
            read = read_identity(entry.get("agent_version")) if entry else None
            if read is None:
                continue
            digest, identity = read
            version = found.setdefault(digest, {"digest": digest, "id": id_of(digest), "short": digest[:SHORT], "identity": identity, "runs": []})
            version["runs"].append({"record": record, "entry": entry})
        for version in found.values():
            version["runs"].sort(key=lambda run: (run["record"].get("created_at") or "", run["record"].get("id") or ""), reverse=True)
            version["last_run_at"] = version["runs"][0]["record"].get("created_at")
            version["first_run_at"] = version["runs"][-1]["record"].get("created_at")
        return sorted(sorted(found.values(), key=lambda v: v["id"]), key=lambda v: v["last_run_at"] or "", reverse=True)

    @functools.cached_property
    def kept(self) -> list[dict[str, Any]]:
        """The agent versions this machine keeps: the 10 that ran most recently, and
        every tagged one beside them. One outside them is not listed and not fetched."""
        tagged = {t["digest"] for t in self.tags}
        return [v for index, v in enumerate(self.every) if index < KEPT or v["digest"] in tagged]

    @functools.cached_property
    def by_run(self) -> dict[str, dict[str, Any]]:
        """Each run that names an agent version, by the run's name: the version and the run."""
        return {run["record"]["name"]: {"version": version, "run": run} for version in self.every for run in version["runs"]}

    @functools.cached_property
    def here(self) -> tuple[dict[str, Any] | None, str | None]:
        """The identity of the folder as it stands, through the identity engine: the document, or
        the one reason it has none. Nothing is written. 503 while the engine has not landed."""
        engine = engines.identity
        if engine is None:
            raise wire.Refuse("unavailable", "no_identity_reader", sentence=SENTENCES["no_reader"])
        try:
            read = engine(str(self.folder))
        except Exception as error:  # noqa: BLE001 - whatever stops the engine, the folder's identity is not known
            raise wire.Refuse("unavailable", "tool_failed") from error
        if isinstance(read, dict) and read.get("schema") == IDENTITY_SCHEMA:
            return read, None
        return None, read if isinstance(read, str) and read in NOT_VERSIONED else "setup_unreadable"

    @functools.cached_property
    def stands(self) -> dict[str, Any] | None:
        """The folder's identity where it can be read, and `None` where it cannot: for what is
        only said when it is known (`runnable`)."""
        if engines.identity is None:
            return None
        try:
            return self.here[0]
        except wire.Refuse:
            return None

    def exported(self, sha: str) -> bool:
        """Whether a commit's files can be copied out for a run as the commit holds them."""
        if sha not in self._exported:
            from poisson_labs.runs import _arms as arms

            self._exported[sha] = arms.takes(self.folder, sha)
        return self._exported[sha]

    @functools.cached_property
    def boards(self) -> list[dict[str, Any]]:
        return [board_record(self, held) for held in boards(self.lab, self.slug)]

    def chip(self, version: dict[str, Any]) -> dict[str, Any]:
        """An agent version as another record names it: `{id, short, tags}`."""
        return {"id": version["id"], "short": version["short"], "tags": [t["tag"] for t in self.tags if t["digest"] == version["digest"]]}


def resolve(seen: Seen, ref: str, among: list[dict[str, Any]], *, nothing_ran: bool = False) -> dict[str, Any]:
    """The agent version a reference names: `here`, a tag, an id, the record's
    name, or 8 or more hex characters of a digest. One that names none is 404 `no_agent_version`;
    a prefix that matches two is 409 `ambiguous_name`. `nothing_ran` is how a tag call answers
    `here` on a folder nothing has run on."""
    if ref == HERE:
        identity, _ = seen.here
        digest = digest_of(identity) if identity is not None else None
        found = next((v for v in among if v["digest"] == digest), None)
        if found is None:
            raise refuse("nothing_ran") if nothing_ran else no_agent_version()
        return found
    named = next((t["digest"] for t in seen.tags if t["tag"] == ref), None)
    if named is not None:
        found = next((v for v in among if v["digest"] == named), None)
        if found is None:
            raise no_agent_version()
        return found
    for version in among:
        if ref in (version["id"], f"{seen.slug}-version-{version['short']}"):
            return version
    if len(ref) >= SHORT and HEX.match(ref):
        matched = [v for v in among if v["digest"].startswith(ref)]
        if len(matched) > 1:
            raise wire.Refuse("ambiguous_name", sentence=SENTENCES["ambiguous"].format(ids=", ".join(v["id"] for v in matched)))
        if matched:
            return matched[0]
    raise no_agent_version()


# --- the record -----------------------------------------------------------------------------------


def at_home(run: dict[str, Any]) -> bool:
    """Whether the run's commit, read by itself with its own setup file, is the agent version that
    ran, as the run recorded it."""
    return bool((run["entry"].get("agent_version") or {}).get("at_commit") is True)


def clean_commits(version: dict[str, Any]) -> list[str]:
    """The commits that are the agent version, read by themselves, newest first. `git status`
    does not say it: it is silent of a file git ignores, and it speaks of files that are not the
    agent's."""
    found: list[str] = []
    for run in version["runs"]:
        commit = run["entry"].get("commit")
        if isinstance(commit, dict) and at_home(run) and isinstance(commit.get("sha"), str) and commit["sha"] not in found:
            found.append(commit["sha"])
    return found


def commits(version: dict[str, Any]) -> list[dict[str, Any]]:
    """Where it was seen, newest first, at most 10: `{sha, branch, dirty, first_at, last_at}`.
    `dirty` is false only for a commit that is the agent version by itself."""
    seen: dict[tuple[Any, Any, Any], dict[str, Any]] = {}
    for run in version["runs"]:
        commit = run["entry"].get("commit")
        at = run["record"].get("created_at")
        if not isinstance(commit, dict) or not isinstance(commit.get("sha"), str):
            continue
        dirty = not at_home(run)
        key = (commit["sha"], commit.get("branch"), dirty)
        held = seen.setdefault(key, {"sha": commit["sha"], "branch": commit.get("branch"), "dirty": dirty,
                                     "first_at": at, "last_at": at})
        held["first_at"] = min(filter(None, (held["first_at"], at)), default=None)
        held["last_at"] = max(filter(None, (held["last_at"], at)), default=None)
    return sorted(seen.values(), key=lambda c: c["last_at"] or "", reverse=True)[:LISTED]


def requested_at(folder: Path, sha: str) -> str | None:
    """`[model] requested` of the setup file a commit holds, or `None` when it cannot be read."""
    text = tools.git(folder, "cat-file", "blob", f"{sha}:./{files.SETUP_NAME}")
    try:
        model = tomllib.loads(text or "").get("model")
    except (tomllib.TOMLDecodeError, RecursionError):
        return None
    return model.get("requested") if isinstance(model, dict) and isinstance(model.get("requested"), str) else None


def runnable(seen: Seen, version: dict[str, Any]) -> dict[str, Any]:
    """Whether the agent version can be run again here, and from what: the folder as
    it stands when it still holds it, else a commit that is the version, that this checkout still
    holds and that can be exported, else not at all. `model` is set when the agent version's model
    is not the one that tree asks for."""
    identity = version["identity"]
    models = identity.get("models")
    wanted = models.get("agent") if isinstance(models, dict) else None
    stands = seen.stands
    if stands is not None and all(stands.get(key) == identity.get(key) for key in ("system", "code", "setup", "prompt_files")):
        asks = stands["models"].get("agent") if isinstance(stands.get("models"), dict) else None
        return {"from": "working_tree", "commit": None, "model": wanted if wanted != asks else None, "reason": None}
    clean = clean_commits(version)
    if not clean:
        return {"from": None, "commit": None, "model": None, "reason": "only_uncommitted"}
    reason = "commit_not_here"
    if tools.is_checkout(seen.folder):
        for sha in clean:
            if tools.git(seen.folder, "cat-file", "-e", f"{sha}^{{commit}}") is None:
                continue
            if seen.exported(sha):
                return {"from": "commit", "commit": sha, "model": wanted if wanted != requested_at(seen.folder, sha) else None, "reason": None}
            reason = "commit_not_exported"
    return {"from": None, "commit": None, "model": None, "reason": reason}


def measured_alike(one: dict[str, Any], other: dict[str, Any]) -> tuple[bool | None, dict[str, Any] | None]:
    """Whether two runs, each by its `runs[]` entry, were measured with the same rules and
    scenarios: `True`, or `False` with what differs, or `None` when that is not known: a run
    recorded none, or a scenario both ran has no digest in one of them."""
    held = [_measured_with(entry) for entry in (one, other)]
    if held[0] is None or held[1] is None:
        return None, None
    (rules, mine), (their_rules, theirs) = held
    if any(mine[name] is None or theirs[name] is None for name in mine if name in theirs):
        return None, None
    edited = sum(1 for name in mine if name in theirs and mine[name] != theirs[name])
    return (True, None) if rules == their_rules and not edited else (False, {"rules": rules == their_rules, "scenarios_edited": edited})


def _measured_with(entry: dict[str, Any]) -> tuple[str, dict[str, str | None]] | None:
    """The digests of the rules and of each scenario a run was measured with, or `None` when it
    recorded none of the rules or says nothing of a scenario it simulated, or of which those were. A
    scenario's digest is `None` when its files could not all be read."""
    said = (entry.get("agent_version") or {}).get("measured_with")
    rules, scenarios = (said.get("rules"), said.get("scenarios")) if isinstance(said, dict) else (None, None)
    if not isinstance(rules, str) or not isinstance(scenarios, dict) or not scenarios:
        return None
    if not entry.get("repeats") or not set(entry["repeats"]) <= set(scenarios):
        return None
    return rules, {name: digest if isinstance(digest, str) else None for name, digest in scenarios.items()}


def records_of(seen: Seen, version: dict[str, Any]) -> list[dict[str, Any]]:
    """Every comparison, experiment and board this backend lists in which the agent version is a
    side, newest first. A fix is never among them, and neither is a record that has
    left the list it comes from. `measured_differs` stands beside `measured_alike`: what differs
    when it is `False`, and `None` otherwise."""
    lab, by_run = seen.lab, seen.by_run
    out: list[tuple[str, dict[str, Any]]] = []

    def add(kind: str, name: str, at: Any, design: str, sides: list[tuple[Any, str | None]], verdict: Any) -> None:
        for index, (side, run_name) in enumerate(sides):
            mine = by_run.get(run_name or "")
            if mine is None or mine["version"]["digest"] != version["digest"]:
                continue
            other_name = next((name_ for at_, (_, name_) in enumerate(sides) if at_ != index), None)
            theirs = by_run.get(other_name or "")
            apart, alike, differs_ = None, None, None
            if theirs is not None:
                a, b = wire.parse_utc(mine["run"]["record"].get("created_at")), wire.parse_utc(theirs["run"]["record"].get("created_at"))
                apart = None if a is None or b is None else int(abs((a - b).total_seconds()))
                alike, differs_ = measured_alike(mine["run"]["entry"], theirs["run"]["entry"])
            out.append((str(at or ""), {"kind": kind, "name": name, "side": side,
                                        "other": None if theirs is None else seen.chip(theirs["version"]),
                                        "design": design, "apart_s": apart, "measured_alike": alike, "measured_differs": differs_,
                                        "verdict": verdict}))
            return              # one line a record

    for held in lab.listed(seen.slug):
        comparison = held["comparison"]
        add("comparison", held["job"]["name"], held["job"].get("created_at"), "against_stored",
            [("before", comparison.get("before")), ("after", comparison.get("after"))], lab.verdict_of(held)["verdict"])
    experiments = sorted((h for h in lab.jobs_of(seen.slug) if h["job"].get("kind") == "experiment" and h["job"].get("status") == "done"),
                         key=lab._newest_first, reverse=True)[:KEPT]
    for held in experiments:
        runs = [r for r in held.get("runs") or [] if isinstance(r, dict)]
        if len(runs) >= 2:
            add("experiment", held["job"]["name"], held["job"].get("created_at"), "side_by_side",
                [(r.get("side") or r.get("role"), r.get("name")) for r in runs], lab.verdict_of(held)["verdict"])
    for board in seen.boards:
        run_of = {side["side"]: side["run"] for side in board["sides"]}
        for one in board["gaps"]:
            add("board", board["name"], board["created_at"], "side_by_side",
                [(one["a"], run_of.get(one["a"])), (one["b"], run_of.get(one["b"]))], one["verdict"])
    return [record for _, record in sorted(out, key=lambda pair: pair[0], reverse=True)]


def run_line(run: dict[str, Any]) -> dict[str, Any]:
    """One of an agent version's runs: `{name, role, started_at, commit, scenarios, conversations,
    cost_usd}`. `scenarios` is how many scenarios the run recorded it simulated (its
    `measured_with`), `conversations` Prove's count of its conversations."""
    record, entry = run["record"], run["entry"]
    measured = (entry.get("agent_version") or {}).get("measured_with")
    scenarios = measured.get("scenarios") if isinstance(measured, dict) else None
    return {"name": record["name"], "role": record.get("role"), "started_at": record.get("created_at"), "commit": record.get("commit"),
            "scenarios": len(scenarios) if isinstance(scenarios, dict) else None, "conversations": record.get("episodes"),
            "cost_usd": record.get("cost_usd")}


def version_record(seen: Seen, version: dict[str, Any], *, against: dict[str, Any] | None = None) -> dict[str, Any]:
    """`poisson.api.agent_version/1`. No key of it holds a count of resolved
    conversations, a rate or a verdict word, but `records[].verdict`."""
    lab = seen.lab
    first, newest = version["runs"][-1], version["runs"][0]
    by = first["record"].get("by") if isinstance(first["record"].get("by"), dict) else lab.by()
    record = {"schema": "poisson.api.agent_version/1", "id": version["id"], "name": f"{seen.slug}-version-{version['short']}",
              "tenant": wire.TENANT, "install": lab.install, "by": by, "created_at": version["first_run_at"]}
    declared = (newest["entry"].get("agent_version") or {}).get("declared")
    record.update(
        system=seen.slug, digest=version["digest"], short=version["short"], identity=version["identity"],
        tags=[t["tag"] for t in seen.tags if t["digest"] == version["digest"]],
        commits=commits(version), runnable=runnable(seen, version),
        declared={"version": declared.get("version"), "parent": declared.get("parent")} if isinstance(declared, dict) else {"version": None, "parent": None},
        runs=[run_line(run) for run in version["runs"][:LISTED]],
        runs_total=len(version["runs"]), first_run_at=version["first_run_at"], last_run_at=version["last_run_at"],
        records=records_of(seen, version),
        differs=None if against is None else differs(against, version),
    )
    return record


def differs(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """What differs between two agent versions, read from the two identities and nothing else
    as facts about files, from the one asked `against` to the one asked for.
    `commits` names each side's newest clean commit, or `None`."""
    one, two = before["identity"], after["identity"]

    def model(identity: dict[str, Any]) -> Any:
        return identity["models"].get("agent") if isinstance(identity.get("models"), dict) else None

    def held(identity: dict[str, Any]) -> dict[str, Any]:
        listed = identity.get("prompt_files") if isinstance(identity.get("prompt_files"), list) else []
        return {f["path"]: f.get("content") for f in listed if isinstance(f, dict) and isinstance(f.get("path"), str)}

    old, new = held(one), held(two)
    changed = [{"path": path, "how": "added" if path not in old else "removed" if path not in new else "changed"}
               for path in sorted(set(old) | set(new)) if path not in old or path not in new or old[path] != new[path]]
    return {"code": one.get("code") != two.get("code"), "setup": one.get("setup") != two.get("setup"),
            "models": None if model(one) == model(two) else {"from": model(one), "to": model(two)},
            "prompt_files": changed,
            "commits": {"from": next(iter(clean_commits(before)), None), "to": next(iter(clean_commits(after)), None)}}


# --- what a run carries ---------------------------------------------------------------------------


def of_run(lab: Any, slug: str, entry: Any, tags: list[dict[str, Any]] | None = None) -> tuple[dict[str, Any] | None, str | None]:
    """A run's `agent_version` (`{id, short, tags}` or `None`) and `not_versioned` (a reason
    word or `None`), from the `runs[]` entry of the job that made it; `entry` is `None` for a run
    no job of the lab made. A run that recorded no identity is `not_recorded` unless its entry
    says why: it is never guessed afterwards. `tags` may be given, read once with `read_tags`,
    when many runs are asked about."""
    read = read_identity(entry.get("agent_version")) if isinstance(entry, dict) else None
    if read is None:
        reason = entry.get("not_versioned") if isinstance(entry, dict) else None
        return None, reason if reason in NOT_VERSIONED else "not_recorded"
    return named(lab, slug, read[0], tags), None


def named(lab: Any, slug: str, digest: str, tags: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """An agent version as a run's answer names it, from its digest."""
    held = read_tags(lab, slug) if tags is None else tags
    return {"id": id_of(digest), "short": digest[:SHORT], "tags": [t["tag"] for t in held if t["digest"] == digest]}


def digest_of_run(lab: Any, slug: str, record: dict[str, Any]) -> str | None:
    """The digest of the agent version a listed run recorded, or `None` for a run with none."""
    entry = lab.run_names(slug).get(record["prove"]["run_id"])
    read = read_identity(entry.get("agent_version")) if isinstance(entry, dict) else None
    return None if read is None else read[0]


def files_behind(entry: Any, reason: str | None) -> dict[str, Any] | None:
    """The files behind a run's reason, `{count, first}`, for the two reasons that have any."""
    said = entry.get("not_versioned_files") if isinstance(entry, dict) and reason in ("files_not_named", "version_changed") else None
    return said if isinstance(said, dict) else None


# --- a Break hunt's version -----------------------------------------------------------------------

NO_HUNT_VERSION = "This hunt's runs will have no agent version."
TARGET_NOT_NAMED = "This hunt's runs will have no agent version: poisson.toml does not name {file}, which holds the function the hunt calls."


def for_hunt(folder: Path, words: Sequence[str]) -> tuple[str | None, str | None]:
    """The digest of the folder's agent version, for Break to write on the runs of the command these
    words are, with its identity document kept once under the lab's home; or `None` and the line that
    says why there is none. The version is of the folder's files, so it is handed over only when it
    covers every file that Python runs on the way to a function the command calls, and never where
    such a function is not named. Raises whatever stops the lab's own part."""
    from poisson_labs.runs import _hunts as hunts
    from poisson_labs.runs import _identity as identities
    from poisson_labs.runs import _sources as sources

    from . import _measured as measured

    reading = identities.read(sources.Checkout.of(folder), **measured.checkout_of(folder))
    if reading.document is None:
        return None, f"{NO_HUNT_VERSION} {SENTENCES[str(reading.reason)]}"
    target = hunts.settings(folder).get("target")
    called = [target.get("entry") if isinstance(target, dict) else None]
    called += [word.partition("=")[2] if "=" in word else following for word, following in zip(words, [*words[1:], None], strict=True)
               if word == "--old" or word.startswith("--old=")]
    for symbol in called:
        if not isinstance(symbol, str) or not all(symbol.partition(":")):
            return None, NO_HUNT_VERSION
        file = reading.not_covered(symbol)
        if file is not None:
            return None, TARGET_NOT_NAMED.format(file=file)
    data = canonical(reading.document)
    digest, home = hashlib.sha256(data).hexdigest(), files.home_folder()
    kept = home / "versions" / f"{digest}.json"
    if files.read_text(kept) != data.decode("utf-8"):
        files.make_home(home)
        kept.parent.mkdir(mode=0o700, exist_ok=True)
        files.write_atomic(kept, data)
    return digest, None


# --- the calls: agent versions --------------------------------------------------------------------


def o60(lab: Any, req: calls.Request, system: str) -> Any:
    seen = Seen(lab, *lab.system(system))
    # Newest run first, then by id: the list's own order, so it pages by place.
    return 200, calls.paged(lab, req, "agent_version", [version_record(seen, v) for v in seen.kept], records=False)


def o61(lab: Any, req: calls.Request, system: str) -> Any:
    """The folder as it stands. Asking makes no agent version and writes nothing."""
    seen = Seen(lab, *lab.system(system))
    identity, reason = seen.here
    digest = digest_of(identity) if identity is not None else None
    ran = next((v for v in seen.every if v["digest"] == digest), None) if digest is not None else None
    return 200, {"schema": "poisson.api.agent_version_here/1", "system": seen.slug, "identity": identity, "digest": digest,
                 "short": digest[:SHORT] if digest else None, "commit": tools.commit(seen.folder),
                 "agent_version": None if ran is None else seen.chip(ran), "not_versioned": reason}


def o62(lab: Any, req: calls.Request, system: str, ref: str) -> Any:
    seen = Seen(lab, *lab.system(system))
    version = resolve(seen, ref, seen.kept)
    other = req.one("against")
    against = resolve(seen, other, seen.kept) if other is not None else None
    return 200, version_record(seen, version, against=against)


# --- the calls: tags ------------------------------------------------------------------------------


def o63(lab: Any, req: calls.Request, system: str) -> Any:
    slug, _ = lab.system(system)
    return 200, calls.paged(lab, req, "tag", [tag_record(lab, slug, t) for t in read_tags(lab, slug)])


def good_tag(name: str) -> bool:
    """The tag pattern, and never `here`, a name that would read as a short, or one
    that would read as an id."""
    return bool(TAG.match(name)) and name != HERE and not (len(name) >= SHORT and HEX.match(name)) and not name.startswith("agv_")


def o64(lab: Any, req: calls.Request, system: str, tag: str) -> Any:
    """Make a tag (201), leave it where it is (200) or move it (200). Only the tags file is
    written, and only when something changes."""
    data = req.fields(("agent_version", "move", "by"), ("agent_version",))
    slug, folder = lab.system(system)
    ref, move = data["agent_version"], data.get("move", False)
    if not isinstance(ref, str) or not ref or not isinstance(move, bool):
        raise wire.Refuse("bad_request", "bad_value")
    by = calls.by_name(data)
    if not good_tag(tag):
        raise refuse("bad_tag")
    seen = Seen(lab, slug, folder)
    tags = seen.tags
    # Among every agent version that exists, not only the ones kept: a tag is what keeps one.
    version = resolve(seen, ref, seen.every, nothing_ran=True)
    held = next((t for t in tags if t["tag"] == tag), None)
    if held is None:
        if len(tags) >= MOST_TAGS:
            raise refuse("too_many_tags", next="poisson tag --remove NAME")
        made = {"id": wire.new_id("tag", lab.clock()), "tag": tag, "digest": version["digest"], "tagged_at": lab.stamp(),
                "moved_at": None, "by": lab.by(by), "install": lab.install}
        write_tags(lab, slug, [*tags, made])
        return 201, tag_record(lab, slug, made)
    if held["digest"] == version["digest"]:
        return 200, tag_record(lab, slug, held)
    if not move:
        command = f"poisson tag {tag} --move" if ref == HERE else f"poisson tag {tag} {version['short']} --move"
        raise refuse("tag_taken", short=held["digest"][:SHORT], next=command)
    moved = {**held, "digest": version["digest"], "moved_at": lab.stamp()}
    write_tags(lab, slug, [moved if t is held else t for t in tags])
    return 200, tag_record(lab, slug, moved)


def o65(lab: Any, req: calls.Request, system: str, tag: str) -> Any:
    """Remove a tag. The agent version, its runs and its records are as they were."""
    calls.by_name(req.fields(("by",)))
    slug, _ = lab.system(system)
    tags = read_tags(lab, slug)
    held = next((t for t in tags if t["tag"] == tag), None)
    if held is None:
        raise wire.Refuse("not_found", sentence=SENTENCES["no_tag"])
    write_tags(lab, slug, [t for t in tags if t is not held])
    return 200, tag_record(lab, slug, held)


# --- boards ---------------------------------------------------------------------------------------


def boards(lab: Any, slug: str) -> list[dict[str, Any]]:
    """The 10 newest boards on this machine: each `done` board job, and each the cap stopped on a
    later side (the cap on side 1 makes no record, and a person's stop none)."""
    made = [h for h in lab.jobs_of(slug) if h["job"].get("kind") == "board"
            and (h["job"].get("status") == "done" or (h["job"].get("status") == "stopped" and h["job"].get("stop_reason") == "cap"
                                                      and len(h.get("runs") or []) > 1))]
    return sorted(made, key=lab._newest_first, reverse=True)[:KEPT]


def board_id(lab: Any, held: dict[str, Any]) -> str:
    """A board's id: made from the id of the job that made it, so it is the same after a restart."""
    return wire.derived_id(lab.install, "brd", str(held["job"].get("id")))


def gap(lab: Any, held: dict[str, Any], a: Any, b: Any, level: Any, stopped: bool) -> dict[str, Any]:
    """One gap of a board, read only as Prove judged it for this board: the checks of a Prove
    document's schema and verdict word, then the level and the pairing. A board the cap stopped
    has no verdict in any gap."""
    out: dict[str, Any] = {"a": a, "b": b, "design": "side_by_side", "verdict": None, "sentence": None, "prove": None, "not_read": None}
    kept_doc = lab.kept(held, f"diff-{a}-{b}.json")
    if kept_doc is None:
        return out
    doc = kept_doc[1]
    schema = doc.get("schema") if isinstance(doc, dict) else None
    if schema != "poisson-prove.diff/1":
        out["not_read"] = {"reason": "schema", "found": schema if isinstance(schema, str) else None}
        return out
    out["prove"] = doc
    if stopped:
        return out
    word = doc.get("verdict")
    if word not in wire.VERDICT_WORDS:
        out["not_read"] = {"reason": "verdict_word", "found": word if isinstance(word, str) else None}
        return out
    if not same_level(doc.get("q"), level):
        out["not_read"] = {"reason": "level", "found": doc.get("q")}
        return out
    if doc.get("seed_identity_match") is False or doc.get("unpaired_analysis") is True:
        out["not_read"] = {"reason": "not_paired"}
        return out
    sentence = doc.get("sentence")
    out.update(verdict=str(word), sentence=str(sentence) if isinstance(sentence, str) else None)
    return out


def same_level(q: Any, level: Any) -> bool:
    """Whether Prove judged at the board's level: the two as decimals, never as floats."""
    try:
        return q is not None and not isinstance(q, bool) and level is not None and Decimal(str(q)) == Decimal(str(level))
    except (InvalidOperation, ValueError):
        return False


def board_record(seen: Seen, held: dict[str, Any]) -> dict[str, Any]:
    """`poisson.api.board/1`, from the board job's plan (its `board` block and its
    `sides`), the job's `runs[]` (each side's entry carries `side`) and Prove's `diff/1` for each
    pair, kept as printed (`diff-<a>-<b>.json`)."""
    lab, slug, job = seen.lab, seen.slug, held["job"]
    plan = (lab.plans.get(held.get("plan") or "") or {}).get("plan") or {}
    block = plan.get("board") if isinstance(plan.get("board"), dict) else {}
    planned = {wire.plain(s.get("side")): s for s in plan.get("sides") or [] if isinstance(s, dict)}
    ran = {wire.plain(r.get("side")): r for r in held.get("runs") or [] if isinstance(r, dict) and r.get("side") is not None}
    listed = {r["prove"]["run_id"]: r for r in seen.runs}
    sides, runs_of, conversations, costs = [], {}, [], []
    for number in sorted(set(planned) | set(ran), key=lambda n: (not isinstance(n, int), n if isinstance(n, int) else 0, str(n))):
        entry, side = ran.get(number) or {}, planned.get(number) or {}
        version = of_run(lab, slug, entry, seen.tags)[0] if entry else None
        if version is None and isinstance(side.get("agent_version"), dict):
            version = wire.plain(side["agent_version"])
        run = listed.get(entry.get("prove_run")) if entry else None
        runs_of[number] = run
        if run is not None:
            conversations.append(run.get("episodes"))
            costs.append(run.get("cost_usd"))
        # `commit` is the commit the side's run ran on, as every run carries it (`{sha, branch, dirty}`).
        sides.append({"side": number, "agent_version": version, "from": side.get("from"), "run": entry.get("name") if entry else None,
                      "commit": entry.get("commit") if entry else None})
    stopped = job.get("stop_reason") == "cap"
    level = block.get("level")
    pairs = [wire.plain(p) for p in block.get("pairs") or [] if isinstance(p, list) and len(p) == 2]
    commands = []
    for a, b in pairs:
        if runs_of.get(a) is not None and runs_of.get(b) is not None and lab.kept(held, f"diff-{a}-{b}.json") is not None:
            more = ["--q", str(level)] if len(pairs) > 1 and level is not None else []
            # Each names the store it read, so it runs as printed when pasted on its own.
            commands.append(tools.shown(tools.PROVE, ["diff", runs_of[a]["prove"]["run_id"], runs_of[b]["prove"]["run_id"], "--json", *more,
                                                      "--store", tools.store_of(seen.folder)], seen.folder))
    scenarios = block.get("scenarios")
    record = lab.record("poisson.api.board/1", board_id(lab, held), job["name"], job.get("created_at"), job.get("by"))
    record.update(
        system=slug, plan=held.get("plan"), started=job.get("started"), question=block.get("question"), sides=sides,
        against=block.get("against"), scenarios=scenarios, max_mde=block.get("max_mde"), replicates=block.get("replicates"),
        comparisons=len(pairs), level=level, gaps=[gap(lab, held, a, b, level, stopped) for a, b in pairs],
        tested={"scenarios": len(scenarios) if isinstance(scenarios, list) else None,
                "conversations": sum(conversations) if conversations and all(isinstance(n, int) for n in conversations) else None,
                "cost_usd": wire.money(sum(Decimal(c) for c in costs)) if costs and all(wire.is_money(c) for c in costs) else None,
                "not_run": calls.not_run(plan.get("leaves_out"))},
        stopped="cap" if stopped else None, ran=" · ".join(commands) if commands else None,
    )
    return record


def o66(lab: Any, req: calls.Request, system: str) -> Any:
    seen = Seen(lab, *lab.system(system))
    return 200, calls.paged(lab, req, "board", seen.boards)


def o67(lab: Any, req: calls.Request, board: str) -> Any:
    """One board, by its name or its id. One past the 10 newest is not found."""
    for slug, folder in lab.folders().items():
        for held in boards(lab, slug):
            if board in (held["job"]["name"], board_id(lab, held)):
                return 200, board_record(Seen(lab, slug, folder), held)
    raise wire.Refuse("not_found")


# --- what `_new` reads ----------------------------------------------------------------------------

ROUTES: dict[tuple[str, str], tuple[Any, str | None, bool, tuple[str, ...]]] = {
    ("O60", "/systems/{system}/agent-versions"): (o60, "read", False, LIST_QUERY),
    ("O61", "/systems/{system}/agent-version"): (o61, "read", False, ()),
    ("O62", "/systems/{system}/agent-versions/{ref}"): (o62, "read", False, ("against",)),
    ("O63", "/systems/{system}/tags"): (o63, "read", False, LIST_QUERY),
    ("O64", "/systems/{system}/tags/{tag}"): (o64, "write", False, ()),
    ("O65", "/systems/{system}/tags/{tag}"): (o65, "write", False, ()),
    ("O66", "/systems/{system}/boards"): (o66, "read", False, LIST_QUERY),
    ("O67", "/boards/{board}"): (o67, "read", False, ()),
}
#: No job of these calls: a board's job is started by the plan's start, and is not run here.
JOBS: dict[str, Any] = {}
#: The two calls that change something and make no record: answered one at a time.
CHANGES: tuple[str, ...] = ("O64", "O65")


def served() -> tuple[str, ...]:
    """Every agent-version call but one answers from the lab's own files. The whole answer of
    `GET /systems/{system}/agent-version` is the identity engine's reading of the folder as it
    stands: it is served once that engine has landed."""
    return ("O60", *(("O61",) if engines.identity is not None else ()), "O62", "O63", "O64", "O65", "O66", "O67")
