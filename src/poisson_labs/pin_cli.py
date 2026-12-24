"""The pin and production commands at the front door and in the chat: `poisson pin verify NAME [--path DIR]`,
`poisson production read|list|pick|forget`, and the chat's `/pin`, `/pins`, `/plan pin` and
`/production`.

Every line is the words layer's (`poisson_labs.words`) or the server's own sentence. The front
door's `pin verify` exits 0 only when the pin tells the two codes apart. Reading production
traces is the server's to allow: while its switch is off every production path answers its one
line, and that line is what is printed.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

TERMINAL = ("done", "failed", "stopped")
VERIFY_USAGE = "poisson pin verify NAME [--path DIR]"
PRODUCTION_USAGE = "poisson production read READER PATH… -- FLAGS… | list [READ] [--all] | pick READ N [--keep-customer-text] | forget NAME"
NOT_REACHED = "The lab's local server could not be reached. Run poisson up, then try again."
HOW_TO_READ = "Read your trace files with: poisson production read READER PATH… -- FLAGS…"


def production_available() -> bool:
    """Whether this version reads production traces: the lab's one switch."""
    from poisson_labs import _released

    return bool(_released.PRODUCTION_READS)


class WrongLine(Exception):
    """The command line is wrong: the message is the one line said."""


# --- an answer as lines -----------------------------------------------------------------------------


def answer_lines(answer: Any) -> list[tuple[str, str]]:
    """A words-layer answer as `(prefix, text)` pairs in the order a surface prints it: its word and
    label, its lines, its rows, then `next`, `open` and `more`."""
    out = [(str(answer.word or "").ljust(10) + "  ", str(answer.label or ""))]
    out += [("", line.text) for line in answer.lines]
    for row in answer.rows:
        for at, value in enumerate(row.values):
            out.append(((row.label if at == 0 else "").ljust(14) + "  ", value))
    for label, value in (("next", answer.next), ("", answer.open), ("", answer.more)):
        if value:
            out.append(((label).ljust(14) + "  " if label else "", value))
    return out


def refused_line(reply: Any) -> tuple[str, str]:
    body = reply.body if isinstance(getattr(reply, "body", None), dict) else {}
    word = {"not_found": "not found", "not_allowed": "not allowed"}.get(str(body.get("error")), "refused")
    out = reply.sentence() if hasattr(reply, "sentence") else NOT_REACHED
    nxt = body.get("next")
    return word.ljust(10) + "  ", out + (f" next: {nxt}" if isinstance(nxt, str) and nxt else "")


def system_name(folder: str) -> str | None:
    from poisson_labs import mcp_read

    name, _ = mcp_read._system_of(folder, None)
    return name


# --- the calls, shared --------------------------------------------------------------------------------


def wait_job(lab: Any, name: str, seconds: float = 600.0) -> dict[str, Any] | None:
    """Poll the job until it ends."""
    ends = time.monotonic() + seconds
    while time.monotonic() < ends:
        held = lab.get(f"/jobs/{quote(name, safe='')}", timeout=30.0)
        job = held.body if held.ok and isinstance(held.body, dict) else None
        if job is not None and job.get("status") in TERMINAL:
            return job
        time.sleep(0.2)
    return None


def verify(lab: Any, pin: str, path: str | None) -> tuple[int, list[tuple[str, str]]]:
    """Start the verify job and wait for it: the exit code and the lines of the check's answer."""
    from poisson_labs import words

    started = lab.post(f"/pins/{quote(pin, safe='')}/verify", {} if path is None else {"path": path})
    if started.status != 202 or not isinstance(started.body, dict):
        return 1, [refused_line(started)]
    job = wait_job(lab, str(started.body.get("name")))
    if job is None:
        return 1, [("", "The check did not end.")]
    check = job.get("check") if isinstance(job.get("check"), dict) else None
    if job.get("status") != "done" or check is None:
        return 1, [(str(job.get("status") or "failed").ljust(10) + "  ", f"{job.get('name')}: the check gave no answer.")]
    return (0 if check.get("lead") == "tells them apart" else 1), answer_lines(words.pin_check(check))


def production(lab: Any, system: str, client: str, args: Sequence[str]) -> tuple[int, list[tuple[str, str]]]:
    """`read`, `list [READ]`, `pick READ N`, `forget NAME`, as typed. The server answers each."""
    from poisson_labs import words

    if not args or args[0] == "list":
        rest = list(args[1:])
        every = "--all" in rest
        rest = [r for r in rest if r != "--all"]
        if not rest:
            reply = lab.get(f"/systems/{quote(system, safe='')}/" + "production")
            if not reply.ok or not isinstance(reply.body, dict):
                return 1, [refused_line(reply), ("", HOW_TO_READ)]
            items = reply.body.get("items") if isinstance(reply.body.get("items"), list) else []
            if not items:
                return 0, [("", "No production read has been made on this machine yet."), ("", HOW_TO_READ)]
            return 0, [line for item in items for line in answer_lines(words.production_read(item))]
        reply = lab.get(f"/production/{quote(rest[0], safe='')}")
        if not reply.ok or not isinstance(reply.body, dict):
            return 1, [refused_line(reply)]
        return 0, answer_lines(words.production_list(reply.body, all=every))
    verb, rest = args[0], list(args[1:])
    if verb == "read":
        if "--" in rest:
            at = rest.index("--")
            head, flags = rest[:at], rest[at + 1:]
        else:
            head, flags = rest, []
        if len(head) < 2:
            raise WrongLine(f"poisson production read: a reader and at least one path. usage: {PRODUCTION_USAGE}")
        made = lab.post(f"/systems/{quote(system, safe='')}/" + "production", {"reader": head[0], "paths": head[1:], "flags": flags},
                         key=_key())
        if made.status != 202 or not isinstance(made.body, dict):
            return 1, [refused_line(made)]
        job = wait_job(lab, str(made.body.get("name")))
        result = job.get("result") if isinstance(job, dict) and isinstance(job.get("result"), dict) else None
        if job is None or job.get("status") != "done" or result is None:
            return 1, [("failed".ljust(10) + "  ", f"{made.body.get('name')}: the read did not end done.")]
        read = lab.get(f"/production/{quote(str(result.get('name')), safe='')}")
        if not read.ok or not isinstance(read.body, dict):
            return 1, [refused_line(read)]
        return 0, answer_lines(words.production_read(read.body))
    if verb == "pick":
        keep = "--keep-customer-text" in rest
        rest = [r for r in rest if r != "--keep-customer-text"]
        if len(rest) != 2 or not rest[1].isdigit():
            raise WrongLine(f"poisson production pick: a read and a conversation's number. usage: {PRODUCTION_USAGE}")
        body: dict[str, Any] = {"conversation": int(rest[1])}
        if keep:
            body["keep_customer_text"] = True
        made = lab.post(f"/production/{quote(rest[0], safe='')}/cases", body, key=_key())
        if made.status != 201 or not isinstance(made.body, dict):
            return 1, [refused_line(made)]
        return 0, answer_lines(words.production_case(made.body))
    if verb == "show":
        if len(rest) != 1:
            raise WrongLine(f"poisson production show: one case. usage: {PRODUCTION_USAGE}")
        got = lab.get(f"/production-cases/{quote(rest[0], safe='')}")
        if not got.ok or not isinstance(got.body, dict):
            return 1, [refused_line(got)]
        lines = answer_lines(words.production_case(got.body))
        script = got.body.get("script")
        try:
            held = open(str(script), encoding="utf-8").read() if isinstance(script, str) else ""  # noqa: SIM115
        except OSError:
            held = ""
        if held:
            from poisson_labs.words._pinned import OWN_DISK

            lines.append(("", OWN_DISK))
            lines += [("", line) for line in held.splitlines()]
        return 0, lines
    if verb == "forget":
        if len(rest) != 1:
            raise WrongLine(f"poisson production forget: one read or case. usage: {PRODUCTION_USAGE}")
        word = "production-cases" if "-case-" in rest[0] else "production"
        gone = lab.call("DELETE", f"/{word}/{quote(rest[0], safe='')}")
        if gone.status not in (200, 204):
            return 1, [refused_line(gone)]
        return 0, [("forgot".ljust(10) + "  ", rest[0])]
    raise WrongLine(f"poisson production: read, list, pick, show or forget. usage: {PRODUCTION_USAGE}")


def _key() -> str:
    import uuid

    return uuid.uuid4().hex


# --- the front door ---------------------------------------------------------------------------------


def _say(lines: list[tuple[str, str]]) -> None:
    sys.stdout.write("".join(f"{prefix}{text}".rstrip() + "\n" for prefix, text in lines))
    sys.stdout.flush()


def main(word: str, rest: Sequence[str]) -> int:
    """`poisson pin …` and `poisson production …`."""
    import os

    from poisson_labs.server import client as lab_client

    if word == "pin":
        if not rest or rest[0] != "verify":
            raise WrongLine(f"poisson pin: verify. usage: {VERIFY_USAGE}")
        args = list(rest[1:])
        path = None
        if "--path" in args:
            at = args.index("--path")
            if at + 1 >= len(args):
                raise WrongLine(f"poisson pin verify: --path needs a value. usage: {VERIFY_USAGE}")
            path = args[at + 1]
            del args[at:at + 2]
        if len(args) != 1:
            raise WrongLine(f"poisson pin verify: one pin, by name. usage: {VERIFY_USAGE}")
        lab = lab_client.started("cli", tell=lambda line: _say([("", line)]))
        if lab is None:
            _say([("refused".ljust(10) + "  ", NOT_REACHED)])
            return 1
        code, lines = verify(lab, args[0], path)
        _say(lines)
        return code
    system = system_name(os.getcwd())
    lab = lab_client.started("cli", tell=lambda line: _say([("", line)]))
    if lab is None or system is None:
        _say([("refused".ljust(10) + "  ", NOT_REACHED)])
        return 1
    code, lines = production(lab, system, "cli", list(rest))
    _say(lines)
    return code


# --- the chat ---------------------------------------------------------------------------------------


@dataclass
class PinArgs:
    name: str | None = None
    scenario: str | None = None
    seed: int | None = None
    to: str | None = None
    finding: str | None = None
    production: str | None = None
    base: str | None = None
    cap: str | None = None
    rest: list[str] = field(default_factory=list)


def parse(args: Sequence[str], allowed: Sequence[str]) -> PinArgs:
    found = PinArgs()
    words = list(args)
    while words:
        one = words.pop(0)
        if one.startswith("--"):
            key = one[2:]
            if key not in allowed or not words:
                raise WrongLine(one)
            value = words.pop(0)
            if key == "seed":
                if not value.isdigit():
                    raise WrongLine(one)
                found.seed = int(value)
            else:
                setattr(found, key, value)
        elif found.name is None:
            found.name = one
        else:
            raise WrongLine(one)
    return found


def source_kind(name: str) -> str:
    if "-fix-" in name:
        return "fix"
    if "-compare-" in name:
        return "comparison"
    return "run"


def pin_of(parsed: PinArgs) -> dict[str, Any]:
    """The plan's `pin_of` from `/plan pin`'s words."""
    if parsed.production is not None:
        held: dict[str, Any] = {"production": parsed.production}
        if parsed.scenario is not None:
            held["scenario"] = parsed.scenario
        if parsed.base is not None:
            held["base"] = parsed.base
        return held
    if parsed.finding is not None:
        return {"finding": parsed.finding}
    if parsed.name is not None and parsed.scenario is None and parsed.seed is None:
        return {"pin": parsed.name}
    if parsed.name is None:
        raise WrongLine("/plan pin")
    return {source_kind(parsed.name): parsed.name, "scenario": parsed.scenario, "seed": parsed.seed}


def chat_pin(lab: Any, system: str, args: Sequence[str]) -> list[tuple[str, str]]:
    """`/pin SOURCE [--scenario NAME --seed N] [--to DIR]`. A fix named alone is read first:
    one resolving recording is pinned, several are listed."""
    from poisson_labs import reads, words

    parsed = parse(args, ("scenario", "seed", "to"))
    if parsed.name is None:
        raise WrongLine("/pin")
    body: dict[str, Any] = {"from": parsed.name}
    if parsed.scenario is None and parsed.seed is None:
        fix = lab.get(f"/fixes/{quote(parsed.name, safe='')}")
        if fix.ok and isinstance(fix.body, dict):
            # The setup says which outcome is the system's success; `resolved` where it names none.
            setup = lab.get(f"/systems/{quote(system, safe='')}/setup")
            success = (reads.setup_success(setup.body) if setup.ok else None) or words.RESOLVED
            recorded = [r for r in fix.body.get("recorded") or [] if isinstance(r, dict) and r.get("side") == "new"
                        and r.get("outcome") == success]
            if len(recorded) > 1:
                out = [("", f"{parsed.name} holds {len(recorded)} recordings that resolved on your change. Pin one:")]
                out += [("", f"/pin {parsed.name} --scenario {r.get('scenario')} --seed {r.get('seed')}") for r in recorded]
                return out
            if len(recorded) == 1:
                body.update(scenario=recorded[0].get("scenario"), seed=recorded[0].get("seed"))
    else:
        if parsed.scenario is not None:
            body["scenario"] = parsed.scenario
        if parsed.seed is not None:
            body["seed"] = parsed.seed
    if parsed.to is not None:
        body["to"] = parsed.to
    made = lab.post(f"/systems/{quote(system, safe='')}/pins", body, key=_key())
    if made.status != 201 or not isinstance(made.body, dict):
        return [refused_line(made)]
    return answer_lines(words.pinned(made.body))


def chat_pins(lab: Any, system: str, args: Sequence[str]) -> list[tuple[str, str]]:
    from poisson_labs import words

    if args:
        got = lab.get(f"/pins/{quote(args[0], safe='')}")
        if not got.ok or not isinstance(got.body, dict):
            return [refused_line(got)]
        return answer_lines(words.pinned(got.body))
    got = lab.get(f"/systems/{quote(system, safe='')}/pins")
    if not got.ok or not isinstance(got.body, dict):
        return [refused_line(got)]
    items = [i for i in got.body.get("items") or [] if isinstance(i, dict)]
    if not items:
        return [("", "No pinned test has been made on this system yet.")]
    return [("pin".ljust(10) + "  ", f"{i.get('name')}  {i.get('scenario')}, seed {i.get('seed')}  {i.get('to')}  "
             f"{i.get('verified') or 'not verified'}") for i in items]


def chat_plan_pin(lab: Any, system: str, args: Sequence[str]) -> tuple[dict[str, Any] | None, list[tuple[str, str]]]:
    """`/plan pin …`: one plan call, and the plan's lines."""
    from poisson_labs import words

    parsed = parse(args, ("scenario", "seed", "finding", "production", "base", "cap"))
    body: dict[str, Any] = {"kind": "pin", "pin_of": pin_of(parsed)}
    if parsed.cap is not None:
        body["cap_usd"] = parsed.cap
    made = lab.post(f"/systems/{quote(system, safe='')}/plans", body)
    if made.status != 201 or not isinstance(made.body, dict):
        return None, [refused_line(made)]
    return made.body, answer_lines(words.plan(made.body))


Say = Callable[[list[tuple[str, str]]], None]
