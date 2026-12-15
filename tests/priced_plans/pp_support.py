"""What the priced-plan tests share: measuring smokes, a job's conversation lines and Prove rows
as files a test may rewrite, and the price arithmetic worked out here, apart from the lab's."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

import f11_support as s
import f11_system as system

A, B, C = "order-status", "sc-costly", "address-change"        # one model call, three, one
LINE_KEYS = ("agent_model", "user_model", "judge_model", "scenario_sha256", "commit", "at")
OLD_KEYS = ("side", "scenario", "config_hash", "seed", "calls")
AT = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
BASIS = re.compile(r"^measured: costliest of (\d+) conversations, (\d{4}-\d\d-\d\d), commit ([0-9a-f]{7}|none), job (\S+); prices of table (\S+)$")
NOT_MEASURED = ("Not priced: {u} of its {k} scenarios have no measured conversation on these models. "
                "A smoke of {u} conversations measures them first.")
NO_CAP = "No cap is set: setup asks you for one."
OVER_CAP = re.compile(r"^The estimate (\$\S+) is above the cap \$(\S+)\. Nothing was started\.$")
SIX = Decimal("0.000001")
CONVERSATION = {"conversation": {"turn_target": "agent.app:turn", "horizon": 2, "simuser_model": system.CUSTOMER_MODEL},
                "t_unit": "turns", "horizon": 2}


def scenarios(*ids: str) -> list[dict]:
    return [{"id": i, "input": system.INPUTS[i]} for i in ids]


# ---- money, worked out here

def call_usd(call: Mapping[str, Any], prices: Iterable[Mapping[str, Any]] | None = None) -> Decimal:
    """One call's cost: every input token at the row's input price, output at its output price,
    per million, rounded up to six places. A local call costs nothing."""
    if call.get("local") is True:
        return Decimal(0)
    rows = list(prices) if prices is not None else list(s.lab("poisson_labs.model").prices())
    row = next(r for r in rows if r["model"] == call["model"])
    usage = call["usage"]
    if "prompt_tokens" in usage:
        billed, out = usage["prompt_tokens"], usage.get("completion_tokens", 0)
    else:
        billed = usage["input_tokens"] + usage.get("cache_read_input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
        out = usage.get("output_tokens", 0)
    exact = (Decimal(billed) * Decimal(str(row["input_usd_per_mtok"])) + Decimal(out) * Decimal(str(row["output_usd_per_mtok"]))) / Decimal(1_000_000)
    return exact.quantize(SIX, rounding=ROUND_CEILING)


def line_usd(line: Mapping[str, Any], prices: Iterable[Mapping[str, Any]] | None = None) -> Decimal:
    return sum((call_usd(call, prices) for call in line["calls"]), Decimal(0))


def no_known_maximum(monkeypatch: Any) -> None:
    """Every model as one whose maximum output is not known (F11's helper)."""
    s.no_known_maximum(monkeypatch)


def usage(tokens_in: int, tokens_out: int) -> dict:
    return {"prompt_tokens": tokens_in, "completion_tokens": tokens_out, "total_tokens": tokens_in + tokens_out}


# ---- jobs

def ended(world: Any, plan: Mapping[str, Any], seconds: float = 120.0) -> dict:
    return world.wait(world.start(plan["name"]).must_be(202).json["name"], seconds)


def smoke(world: Any, *ids: str, **body: Any) -> dict:
    """A smoke of the named scenarios (the setup's first with none), run to its end."""
    plan = world.planned(kind="smoke", **({"scenarios": list(ids)} if ids else {}), **body)
    assert plan["ready"] is True, plan["not_ready"]
    job = ended(world, plan)
    assert job["status"] == "done", (job, world.log(job["name"]))
    return job


def started_jobs(world: Any) -> list[str]:
    folder = world.home / "jobs"
    return sorted(p.name for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []


# ---- a job's conversation lines

def lines_file(world: Any, job: str) -> Path:
    return world.job_folder(job) / "conversations.jsonl"


def lines(world: Any, job: str) -> list[dict]:
    file = lines_file(world, job)
    return [json.loads(text) for text in file.read_text(encoding="utf-8").splitlines() if text.strip()] if file.is_file() else []


def put_lines(world: Any, job: str, held: Iterable[Mapping[str, Any]]) -> None:
    lines_file(world, job).write_text("".join(json.dumps(dict(line)) + "\n" for line in held), encoding="utf-8")


def edit(world: Any, job: str, change: Callable[[dict], Any]) -> list[dict]:
    """Rewrite each line of a job through `change`, which may alter the line in place, give
    another, a list of lines, or `False` to drop it."""
    out: list[dict] = []
    for line in lines(world, job):
        got = change(line)
        if got is False:
            continue
        out.extend(got if isinstance(got, list) else [line if got is None else got])
    put_lines(world, job, out)
    return out


def the_line(world: Any, job: str, scenario: str | None = None) -> dict:
    held = [line for line in lines(world, job) if scenario is None or line["scenario"] == scenario]
    assert len(held) == 1, held
    return held[0]


# ---- the rows Prove holds for a job's run

def rows_file(world: Any, job: str, side: int = 0) -> Path:
    return world.tools.store / world.prove_runs(job)[side] / "rows.jsonl"


def edit_rows(world: Any, job: str, change: Callable[[dict], Any], side: int = 0) -> None:
    file = rows_file(world, job, side)
    out = []
    for text in file.read_text(encoding="utf-8").splitlines():
        if not text.strip():
            continue
        row = json.loads(text)
        if change(row) is not False:
            out.append(row)
    file.write_text("".join(json.dumps(row) + "\n" for row in out), encoding="utf-8")


def set_outcome(world: Any, job: str, outcome: Any, scenario: str | None = None) -> None:
    """Give the rows of a job's run another outcome (`None`: the harness's fault)."""
    def change(row: dict) -> None:
        if scenario is None or row["config"].get("scenario") == scenario:
            row["outcome"] = outcome

    edit_rows(world, job, change)


# ---- time

def stamp(when: datetime) -> str:
    return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def before(text: str, **delta: Any) -> str:
    return stamp(parse(text) - timedelta(**delta))


# ---- what a plan says

def cost_table(world: Any, job: str) -> dict | None:
    return world.spec(job).get("cost")


def per_rollout(plan: Mapping[str, Any], side: str | None = None) -> Decimal | None:
    block = plan["measure"] if side is None else plan["measure"][side]
    return None if block["usd_per_rollout"] is None else Decimal(block["usd_per_rollout"])


def is_not_measured(plan: Mapping[str, Any], names: list[str]) -> None:
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "not_measured", plan["not_ready"]
    assert plan["not_ready"]["names"] == names, plan["not_ready"]
    assert plan["estimate_usd"] is None and plan["estimate_source"] is None


def is_priced(plan: Mapping[str, Any], per: Decimal, rollouts: int) -> None:
    assert plan["ready"] is True, plan["not_ready"]
    assert per_rollout(plan) == per, plan["measure"]
    assert Decimal(plan["estimate_usd"]) == per * rollouts, plan["estimate_usd"]
