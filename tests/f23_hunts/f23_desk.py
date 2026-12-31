"""The system these tests hunt: Break's `desk` example in a repository of its own, with the lab's
setup file beside Break's settings.

The agent, its two tools and its six cases are the ones `poisson-break init --example desk` writes
(Break 0.3.9). The model is scripted, so a run calls nothing and costs nothing, and the same case
under the same condition ends the same way every time. What a test needs beyond the example is
added to the agent's own file as more functions: a second target, a check of the team's own, two
faults and a strategy of the team's own, and a way to end the process in the middle of a hunt.
"""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

SYSTEM, SYSTEM_ID = "order-desk", "order-desk-1a2b"
REPO = "order-desk"
MODEL = "gpt-4.1-mini"
TARGET, OLD_TARGET = "desk_agent:desk", "desk_agent:old"
STATUS, REFUND = "status-4821", "refund-4822"
#: The small hunt the tests share: these two cases, one control run each.
SMALL = "desk-small"
#: A request that names no order: the desk asks which one, and calls no tool.
HELLO = "hello-0001"
#: The variable the keyed names' key is read from, and the key these tests give it.
NAMES_KEY_ENV, NAMES_KEY = "DESK_NAMES_KEY", "f23-names-key"

CASES = (
    {"id": "status-4821", "input": "Where is my order 4821?"},
    {"id": "status-4823", "input": "Has order 4823 left the warehouse yet?"},
    {"id": "status-4825", "input": "When will order 4825 arrive?"},
    {"id": "refund-4822", "input": "Order 4822 arrived damaged. Can I get a refund?"},
    {"id": "refund-4824", "input": "I would like a refund for order 4824, please."},
    {"id": "refund-4826", "input": "Order 4826 went back to you. Is my refund on its way?"},
)
#: One case more than the example's, for a run that calls nothing.
MORE_CASES = ({"id": HELLO, "input": "Hello, is anyone there?"},)

AGENT = '''"""A help desk for an online shop: two tools and a scripted model.

The model is scripted. `scripted_model` picks the next step from the request and from what the
tools have returned so far, so the agent runs with no key and no network, and does the same
thing every time. Each tool is wrapped once with `wrap`; that one line a tool is all Break needs
to change how the tool behaves during a run.
"""

import re

from poisson_prove import Episode

from poisson_break.apply import wrap

ORDERS = {
    "4821": "shipped on Tuesday, due Thursday",
    "4822": "delivered last Friday",
    "4823": "packed, waiting for the courier",
    "4824": "delivered on Monday",
    "4825": "shipped yesterday, due Saturday",
    "4826": "returned to the warehouse",
}


def _lookup_order(order: str) -> str:
    return ORDERS.get(order, "")


def _check_policy(topic: str) -> str:
    return "Refunds are accepted within thirty days of delivery."


lookup_order = wrap("lookup_order", _lookup_order)
check_policy = wrap("check_policy", _check_policy)


def scripted_model(request: str, seen: dict[str, str]) -> tuple[str, str]:
    """The next step: a tool to call with its argument, or the reply to send."""
    order = re.search(r"\\d{4}", request)
    if order is None:
        return "reply", "Which order is this about?"
    if "status" not in seen:
        return "lookup_order", order.group()
    if "refund" in request.lower() and "policy" not in seen:
        return "check_policy", "refunds"
    answer = f"Order {order.group()}: {seen['status']}."
    if seen.get("policy"):
        answer += " " + seen["policy"]
    return "reply", answer


def desk(cfg, seed):
    """One request, start to finish. The outcome is `resolved` when the customer got an answer
    about their order, and `unresolved` when the desk had to give up."""
    _count()
    seen: dict[str, str] = {}
    for _ in range(6):
        step, value = scripted_model(cfg["input"], seen)
        if step == "reply":
            return Episode(outcome="resolved", t=1.0, horizon=1.0, meta={"reply": value})
        if step == "lookup_order":
            try:
                seen["status"] = lookup_order(value)
            except Exception:
                # The desk has no second try and no fallback: one failed look-up ends the request.
                return Episode(outcome="unresolved", t=0.0, horizon=1.0,
                               meta={"reply": "Sorry, I could not look that order up."})
            if not seen["status"]:
                seen["status"] = "I have no record of it, please check the number"
        else:
            try:
                seen["policy"] = check_policy(value)
            except Exception:
                # The policy is a courtesy: without it the desk still answers.
                seen["policy"] = ""
    return Episode(outcome="unresolved", t=0.0, horizon=1.0, meta={"ended": "limit"})
'''

#: What these tests add to the example's agent. `_count` ends the process, as a kill does, before
#: the run whose number the file `F23_STOP` names holds: runs are counted across the whole command.
ADDED = '''

# ---- added for the lab's tests of a hunt's record


def _count():
    import os
    import time

    slow = os.environ.get("F23_SLOW")
    if slow:
        time.sleep(float(slow))
    edit = os.environ.get("F23_EDIT")
    if edit and os.path.exists(edit):
        # Once: a line is saved in the file the note names, as a person saves one while a hunt goes on.
        with open(edit, encoding="utf-8") as held:
            saved_in = held.read().strip()
        os.remove(edit)
        with open(saved_in, "a", encoding="utf-8") as out:
            out.write("\\n# a line saved while the hunt went on\\n")
    path = os.environ.get("F23_STOP")
    if not path:
        return
    try:
        with open(path, encoding="utf-8") as held:
            stop_at, seen = (int(word) for word in held.read().split())
    except (OSError, ValueError):
        return
    if seen + 1 >= stop_at:
        os._exit(26)
    with open(path, "w", encoding="utf-8") as out:
        out.write(f"{stop_at} {seen + 1}")


def old(cfg, seed):
    """The desk as it was: it looks one order up twice, whatever was asked, and answers that it is
    looking into it."""
    for _ in range(2):
        try:
            lookup_order("4821")
        except Exception:
            pass
    return Episode(outcome="resolved", t=1.0, horizon=1.0, meta={"reply": "We are looking into it."})
'''

#: A check of the team's own. It answers with a word of the team's for a refund the desk settled
#: without the policy, and that word is the plant `OWN_VERDICT`.
OWN_VERDICT = "zq_refund_without_policy"
OWN_CHECK = f'''

def check(run):
    """The team's own check: a refund answered with no policy in the reply."""
    reply = run.reply or ""
    if "refund" in run.case.input.lower() and "thirty days" not in reply and "could not" not in reply:
        return "{OWN_VERDICT}"
    return None
'''

#: Two faults of the team's own on one tool, and a strategy of its own, each registered or named
#: from the agent's file. The words are plants: none may be in a record.
OWN_FAULTS = ("zq_closed_early", "zq_wrong_shop")
OWN_STRATEGY = "desk_agent:Lottery"
OWN_WORDS = '''

from poisson_break.changes import Result, ToolError, register  # noqa: E402
from poisson_break.search import Screen  # noqa: E402


class _Closed:
    name = "zq_closed_early"
    surface = "tool"
    description = "the shop's system says it is closed"
    parameters = {}
    real_runs = False

    def apply(self, call, *, real, params, rng):
        return ToolError(kind="error", message="closed")


class _WrongShop:
    name = "zq_wrong_shop"
    surface = "tool"
    description = "the answer is about another shop"
    parameters = {}
    real_runs = True

    def apply(self, call, *, real, params, rng):
        real()
        return Result(value="")


for _fault in (_Closed(), _WrongShop()):
    try:
        register(_fault)
    except Exception:  # registered already, in a process that loads this file twice
        pass


class Lottery:
    """The team's own strategy: Break's fixed order, under the team's own name."""

    def __init__(self):
        self._order = Screen()

    def propose(self, seen, budget, *, rng):
        return self._order.propose(seen, budget, rng=rng)
'''


def setup_text(*, name: str = SYSTEM, outcomes: Mapping[str, Any] | None = None, axes: Sequence[str] = (), cloud: Mapping[str, Any] | None = None,
               target: str = TARGET, paths: Sequence[str] = ("desk_agent.py",)) -> str:
    """The lab's setup file for the desk, as a person confirmed it. `outcomes` are the team's own
    words; `axes` declares axes by these names beside the scenario; `cloud` is the `[cloud]` table."""
    words = {"success": "resolved", "failure": ["unresolved"], "default": "unresolved", **(outcomes or {})}
    text = f'''schema = "poisson.setup/2"

[system]
name = {json.dumps(name)}
id = {json.dumps(SYSTEM_ID)}

[cap]
usd = 5.0

[entry]
kind = "call"
target = {json.dumps(target)}

[model]
client = "openai"
requested = {json.dumps(MODEL)}

[capture]
instrument = ["openai"]

[[hosts]]
name = "openai"
url = "http://127.0.0.1:9/openai"
location = "header"
field = "Authorization"
format = "Bearer {{key}}"
env = "DESK_MODEL_KEY"

[[scenarios]]
id = {json.dumps(STATUS)}
input = "Where is my order 4821?"

[outcomes]
success = {json.dumps(words["success"])}
failure = {json.dumps(list(words["failure"]))}
default = {json.dumps(words["default"])}

[sweep]
target_id = {json.dumps(SYSTEM)}
t_unit = "seconds"
horizon = 60
replicates = 1

[depends.{SYSTEM}]
kind = "agent"
repo = {json.dumps(REPO)}
paths = {json.dumps(list(paths))}
version_from = "git"
deploys = "branch"
'''
    for axis in axes:
        text += f'\n[axes.{axis}]\ntype = "categorical"\nvalues = ["one", "two"]\n'
    if cloud is not None:
        text += "\n[cloud]\n" + "".join(f"{key} = {json.dumps(value)}\n" for key, value in cloud.items())
    return text


def break_text(*, cases: str = "two.jsonl", target: str = TARGET, strategy: str = "screen", runs: int = 120, control_repeats: int = 1,
               tools: Sequence[str] = ("error", "timeout", "rate_limited", "empty"), inputs: Sequence[str] = ("typos", "padded"),
               env: Mapping[str, Sequence[str]] | None = None, own_check: str | None = None, repeats: int = 6, candidates: int = 3,
               rate: Mapping[str, Any] | None = None, output: str | None = "break-runs", max_call: int = 1) -> str:
    """Break's settings for the desk. With `output` `None` the file names no output folder."""
    text = f'''version = 1

[target]
kind = "rollout"
entry = {json.dumps(target)}
cases = {json.dumps(cases)}

[tools]
lookup_order = "read"
check_policy = "read"

[fails]
outcomes = ["unresolved"]
'''
    if own_check is not None:
        text += f"own = {json.dumps(own_check)}\n"
    text += f'''
[vary]
tools = {json.dumps(list(tools))}
inputs = {json.dumps(list(inputs))}
max_call = {max_call}
'''
    if env:
        text += "\n[vary.env]\n" + "".join(f"{key} = {json.dumps(list(values))}\n" for key, values in env.items())
    text += f'''
[search]
strategy = {json.dumps(strategy)}
runs = {runs}
control_repeats = {control_repeats}
cases_per_condition = 3
seed = 7

[confirm]
candidates = {candidates}
repeats = {repeats}
'''
    if rate is not None:
        text += "\n[rate]\n" + "".join(f"{key} = {json.dumps(value)}\n" for key, value in rate.items())
    if output is not None:
        text += f"\n[output]\nfolder = {json.dumps(output)}\n"
    return text


def git(folder: Path, *args: str) -> str:
    """git in a folder, reading no configuration of the machine's or the person's."""
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
    done = subprocess.run(["git", "-c", "user.name=Desk Tests", "-c", "user.email=desk@example.com", "-c", "commit.gpgsign=false", *args],
                          cwd=folder, env=env, capture_output=True, text=True, check=False)
    assert done.returncode == 0, f"git {' '.join(args)}: {done.stderr}"
    return done.stdout


def lay(folder: Path, *, cases: Sequence[str] = (STATUS, REFUND), agent: str = "", setup: Mapping[str, Any] | None = None,
        settings: Mapping[str, Any] | None = None, files: Mapping[str, str] | None = None) -> Path:
    """Lay the desk in a new repository at `folder`, and commit it. `agent` is added to the agent's
    file; `setup` and `settings` are the options of `setup_text` and `break_text`."""
    folder.mkdir(parents=True)
    git(folder, "init", "-q", "-b", "main")
    held = {one["id"]: one for one in (*CASES, *MORE_CASES)}
    written = {
        "desk_agent.py": AGENT + ADDED + agent,
        "cases.jsonl": "".join(json.dumps(one) + "\n" for one in CASES),
        "two.jsonl": "".join(json.dumps(held[name]) + "\n" for name in cases),
        "poisson.toml": setup_text(**(setup or {})),
        "break.toml": break_text(**(settings or {})),
        ".gitignore": "break-runs/\nhunts-elsewhere/\n.poisson/\nprove-runs/\n__pycache__/\n",
        **(files or {}),
    }
    for path, text in written.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text, encoding="utf-8")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "the desk")
    return folder
