"""The stand-in system F11's tests run: a made-up support agent and its `poisson.setup/2` file.

`lay(folder, …)` writes the agent's code and a setup file the open harness's loader accepts
(every table the setup format has), with its model host rows pointing at the loopback
stand-in provider and its tool row at the stand-in tool host. Every name is made up.

The agent is driven by its scenario's `input`, a list of steps separated by `;`:

    ask TEXT          one model call through the OpenAI client (reads OPENAI_BASE_URL, OPENAI_API_KEY)
    twice TEXT        the same model call, two times
    raw TEXT          one model call by hand, keeping the exact bytes that came back
    rawstream TEXT    the same, asking for a streamed answer
    tool NAME         a tool that runs as code inside the process: a span that names it
    orders ID         a REST tool over HTTP, called by its hard-coded address, key in the query
    notify TEXT       a REST tool over HTTP, key in the body
    mcp NAME JSON     an MCP `tools/call` over HTTP
    rest NAME JSON    a REST tool over HTTP at `/tools/NAME`, its body the JSON text as written
    odd               a tool request whose body is not JSON
    escape            a call to a host no `[[hosts]]` row names, its failure swallowed
    sleep MS          a pause
    raise NAME        raise the built-in exception of that name
    say TEXT          the reply, without a call

It writes what it saw (the variables it holds, the bytes it got back) to the file `F11_SEEN`
names, one JSON line each, so a test can read what the app's own process held.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

NAME = "cs-agents"
SYSTEM_ID = "cs-agents-7f3a"
MODEL = "gpt-4.1-mini"
CUSTOMER_MODEL = "gpt-4.1"
CUSTOMER_MODEL_ANTHROPIC = "claude-fable-5-2"
UNPRICED_MODEL = "made-up-model-9"
KEY_ENV = "CS_AGENTS_MODEL_KEY"                   # the contract fixture's own key variable
ANTHROPIC_ENV = "F11_ANTHROPIC_KEY"
ORDERS_ENV = "F11_ORDERS_KEY"
MODEL_ENV = "CS_AGENTS_MODEL"
HEADER_MARKER = "PLANTED-HEADER-MARKER-4d1e"
PROMPT = "You are the support agent of a made-up shop. Answer in one line."
ESCAPE_HOST = "203.0.113.7"                       # TEST-NET-3: a host no row names, that nothing answers
SCENARIOS = ("refund-simple", "refund-partial", "order-status", "address-change", "sc-slow", "sc-flaky",
             "sc-flaky-2", "sc-costly")
INPUTS = {
    "refund-simple": "ask I want a refund for order 7; tool check_policy; tool issue_refund",
    "refund-partial": "ask Refund half of order 9; tool issue_refund",
    "order-status": "ask Where is order 7?; tool lookup_order",
    "address-change": "ask Please change my address",
    "sc-slow": "sleep 400; ask Are you there?",
    "sc-flaky": "ask Hello",
    "sc-flaky-2": "ask Hello again",
    "sc-costly": "ask Tell me everything; ask And more; ask And more still",
}
GIT_ENV = {"GIT_AUTHOR_NAME": "F11 Tests", "GIT_AUTHOR_EMAIL": "f11@example.test", "GIT_COMMITTER_NAME": "F11 Tests",
           "GIT_COMMITTER_EMAIL": "f11@example.test", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
           "GIT_AUTHOR_DATE": "2026-11-20T10:00:00Z", "GIT_COMMITTER_DATE": "2026-11-20T10:00:00Z"}

_APP = '''"""A made-up support agent: the stand-in system of F11's tests. Every name is made up."""

import base64
import json
import os
import time
import urllib.request

import requests
from openai import OpenAI
from opentelemetry import trace

PROMPT = {prompt!r}
TOOLS = {tools!r}
KEY_VARS = {key_vars!r}
ORDERS = {orders!r}
ORDERS_ENV = {orders_env!r}
ESCAPE = {escape!r}
HEADER = {header!r}


def note(**what):
    path = os.environ.get("F11_SEEN")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({{"pid": os.getpid(), **what}}) + "\\n")


def held():
    names = ("OPENAI_BASE_URL", "ANTHROPIC_BASE_URL", "POISSON_LABS_GATEWAY", "POISSON_LABS_MODE", {model_env!r}, *KEY_VARS)
    here = sorted(os.path.relpath(os.path.join(d, f)) for d, _, fs in os.walk(".") for f in fs
                  if "__pycache__" not in d and ".git" not in d.split(os.sep))[:300]
    note(what="env", env={{name: os.environ.get(name) for name in names}}, cwd=os.getcwd(), files=here)


def model():
    return os.environ.get({model_env!r}, {model!r})


def ask(text):
    client = OpenAI(max_retries=0, default_headers={{"X-Shop-Session": HEADER}}){client_args}
    out = client.chat.completions.create(
        model=model(), messages=[{{"role": "system", "content": PROMPT}}, {{"role": "user", "content": text}}], tools=TOOLS)
    return out.choices[0].message.content or ""


def raw(text, stream=False):
    body = {{"model": model(), "messages": [{{"role": "user", "content": text}}]}}
    if stream:
        body.update(stream=True, stream_options={{"include_usage": True}})
    request = urllib.request.Request(
        os.environ["OPENAI_BASE_URL"].rstrip("/") + "/chat/completions", data=json.dumps(body).encode(), method="POST",
        headers={{"Content-Type": "application/json", "Authorization": "Bearer " + os.environ.get({key_env!r}, ""),
                 "X-Shop-Session": HEADER}})
    with urllib.request.build_opener(urllib.request.ProxyHandler({{}})).open(request, timeout=30) as answer:
        got = answer.read()
        note(what="raw", status=answer.status, content_type=answer.headers.get("Content-Type"),
             body=base64.b64encode(got).decode())
    return "raw"


def tool(name):
    with trace.get_tracer("cs_agents").start_as_current_span(name, attributes={{"tool.name": name}}):
        pass


def over_http(kind, method, path, headers_more=None, **more):
    answer = requests.request(method, ORDERS + path, headers={{"X-Shop-Session": HEADER, **(headers_more or {{}})}}, timeout=30, **more)
    note(what=kind, status=answer.status_code, content_type=answer.headers.get("Content-Type"), body=answer.text)
    return answer.text


def act(message):
    said = ""
    for step in str(message).split(";"):
        word, _, rest = step.strip().partition(" ")
        if word == "ask":
            said = ask(rest)
        elif word == "twice":
            said = ask(rest) + ask(rest)
        elif word == "raw":
            said = raw(rest)
        elif word == "rawstream":
            said = raw(rest, stream=True)
        elif word == "tool":
            tool(rest)
        elif word == "orders":
            said = over_http("orders", "GET", "/orders/" + rest, params={{"api_key": os.environ.get(ORDERS_ENV, "")}})
        elif word == "notify":
            said = over_http("notify", "POST", "/notify", json={{"token": os.environ.get(ORDERS_ENV, ""), "text": rest}})
        elif word == "mcp":
            name, _, arguments = rest.partition(" ")
            said = over_http("mcp", "POST", "/mcp", json={{"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                                         "params": {{"name": name, "arguments": json.loads(arguments or "{{}}")}}}})
        elif word == "rest":
            name, _, arguments = rest.partition(" ")
            said = over_http("rest", "POST", "/tools/" + name, data=(arguments or "{{}}").encode(),
                             headers_more={{"Content-Type": "application/json"}})
        elif word == "odd":
            said = over_http("odd", "POST", "/odd", data=b"not json at all \\xff")
        elif word == "escape":
            try:
                requests.get(ESCAPE, timeout=0.5)
            except Exception:
                pass
        elif word == "sleep":
            time.sleep(int(rest) / 1000)
        elif word == "raise":
            raise {{"ValueError": ValueError, "KeyError": KeyError, "ImportError": ImportError}}[rest]("the agent raised " + rest)
        elif word == "say":
            said = rest
        elif word:
            said = ask(step.strip())
    return said


def answer(message):
    """The entry of a call."""
    held()
    out = act(message)
    return {result}


def turn(history, message):
    """The entry of a conversation: one turn."""
    held()
    if "refund" in message.lower():
        tool("issue_refund")
    if message.split(" ", 1)[0] in ("mcp", "rest", "orders", "odd", "tool", "raw", "say", "escape", "raise"):
        return act(message)
    return ask(message)


def no_refund(sample):
    """A custom judge: true when the agent called no refund tool."""
    return "issue_refund" not in sample.tools_called
'''

_METRIC = '''"""A made-up metric a `metric` rule names: it asks the judge model for a number."""

from deepeval.metrics import BaseMetric

ASK = "Score this answer from 0 to 1: "


class Scored(BaseMetric):
    def __init__(self, model=None, threshold=0.5, **params):
        self.model, self.threshold, self.score = model, threshold, None

    def measure(self, test_case, *args, **kwargs):
        said = self.model.generate(ASK + str(test_case.actual_output))
        text = said if isinstance(said, str) else str(said[0])
        self.score = None if "no score" in text else float(text.strip())
        self.success = self.score is not None and self.score >= self.threshold
        return self.score

    def is_successful(self):
        return bool(self.success)
'''

_TOOLS = [{"type": "function", "function": {"name": "lookup_order", "description": "Look an order up.",
                                             "parameters": {"type": "object", "properties": {"order": {"type": "string"}}}}}]


def _value(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, Mapping):
        return "{ " + ", ".join(f"{k} = {_value(x)}" for k, x in v.items()) + " }"
    return "[" + ", ".join(_value(x) for x in v) + "]"


def _table(head: str, body: Mapping[str, Any]) -> str:
    return head + "\n" + "".join(f"{k} = {_value(v)}\n" for k, v in body.items() if v is not None) + "\n"


def default_rules() -> list[dict]:
    return [{"outcome": "resolved", "when": "tool_called", "value": "check_policy"},
            {"outcome": "wrong_refund", "when": "tool_called", "value": "issue_refund"},
            {"outcome": "resolved", "when": "result_contains", "value": "reply to:"}]


def setup_text(*, provider: str, orders: str, name: str = NAME, system_id: str | None = SYSTEM_ID, cap: float = 5.0,
               conversation: Mapping[str, Any] | None = None, model: str = MODEL, client: str = "openai",
               scenarios: Sequence[Mapping[str, Any]] | None = None, rules: Sequence[Mapping[str, Any]] | None = None,
               outcomes: Mapping[str, Any] | None = None, t_unit: str = "calls", horizon: int = 8, replicates: int = 2,
               credential: str = "query", hosts: Sequence[Mapping[str, Any]] | None = None, instrument: Sequence[str] = ("openai",),
               extra: str = "", comment: str = "", reverse: bool = False, cited: str = "cs-agents:agent/app.py:12",
               result_kind: str | None = None, pin: Mapping[str, Any] | None = None, axes: Mapping[str, Any] | None = None,
               env: Mapping[str, str] | None = None, drop: Sequence[str] = (), core: bool = True,
               capture: Mapping[str, Any] | None = None) -> str:
    """The setup file's text. `comment`, `reverse` and `cited` change nothing that reaches a
    request; `extra` is appended as given (a `[cloud]` table, an unknown name)."""
    if scenarios is None:
        scenarios = [{"id": s, "input": INPUTS[s]} for s in SCENARIOS]
    if hosts is None:
        field = {"query": {"location": "query", "field": "api_key"}, "body": {"location": "body", "field": "token"}}[credential]
        hosts = [{"name": "openai", "url": provider + "/openai", "location": "header", "field": "Authorization",
                  "format": "Bearer {key}", "env": KEY_ENV},
                 {"name": "anthropic", "url": provider + "/anthropic", "location": "header", "field": "x-api-key",
                  "format": "{key}", "env": ANTHROPIC_ENV},
                 {"name": "orders", "url": orders, **field, "format": "{key}", "env": ORDERS_ENV}]
    entry = {"kind": "conversation"} if conversation else {"kind": "call", "target": "agent.app:answer", "result_kind": result_kind}
    blocks: list[tuple[str, str]] = [
        ("system", _table("[system]", {"name": name, "id": system_id})),
        ("cap", _table("[cap]", {"usd": cap})),
        ("entry", _table("[entry]", entry)),
        ("model", _table("[model]", {"client": client, "requested": model, "model_env": MODEL_ENV})),
        ("capture", _table("[capture]", {"instrument": list(instrument), **(capture or {})})),
        ("hosts", "".join(_table("[[hosts]]", h) for h in hosts)),
        ("scenarios", "".join(_table("[[scenarios]]", s) for s in scenarios)),
        ("outcomes", _table("[outcomes]", outcomes or {"success": "resolved", "failure": ["wrong_refund", "escalated"], "default": "escalated"})),
        ("rule", "".join(_table("[[rule]]", r) for r in (default_rules() if rules is None else rules))),
        ("axes", _table("[axes.scenario]", {"type": "categorical", "values": [s["id"] for s in scenarios]})
         + "".join(_table(f"[axes.{k}]", v) for k, v in (axes or {}).items())),
        ("sweep", _table("[sweep]", {"target_id": name, "t_unit": t_unit, "horizon": horizon, "replicates": replicates})),
    ]
    if conversation:
        blocks.append(("conversation", _table("[conversation]", conversation)))
    if pin:
        blocks.append(("pin", _table("[pin]", pin)))
    if env:
        blocks.append(("env", _table("[env]", env)))
    blocks.append(("depends", _table("[depends.cs-agents]", {
        "kind": "agent", "repo": "cs-agents", "paths": ["agent/app.py"], "version_from": "git", "deploys": "branch",
        "calls": ["orders-api", "policy-store"], "cited": [cited]}) + _table("[depends.orders-api]", {
            "kind": "service", "repo": "cs-agents", "paths": ["agent/tools.py"], "tools": ["lookup_order", "issue_refund"],
            "version_from": "git", "deploys": "branch", "core": True if core else None, "cited": ["cs-agents:agent/tools.py:4"]})
        + _table("[depends.policy-store]", {
            "kind": "service", "repo": "cs-agents", "paths": ["policies/refunds.md"], "tools": ["check_policy"],
            "version_from": "git", "deploys": "branch", "cited": ["cs-agents:policies/refunds.md:1"]})))
    blocks = [b for b in blocks if b[0] not in drop]
    if reverse:
        blocks.reverse()
    head = (f"# {comment}\n" if comment else "") + 'schema = "poisson.setup/2"\n\n'
    return head + "".join(text for _, text in blocks) + extra


def app_text(*, orders: str, prompt: str = PROMPT, tools: Any = None, model: str = MODEL, fixed_address: str | None = None,
             result: str = "out", address: str | None = None) -> str:
    """The agent's code. `fixed_address` builds its model client on that address and not from
    the environment: a system that cannot be recorded. `address` builds it on that expression,
    written into the code as given."""
    if address is not None:
        args = f"\n    client = OpenAI(base_url={address}, max_retries=0)"
    else:
        args = "" if fixed_address is None else f"\n    client = OpenAI(base_url={fixed_address!r}, max_retries=0)"
    return _APP.format(prompt=prompt, tools=_TOOLS if tools is None else tools, key_vars=("OPENAI_API_KEY", "ANTHROPIC_API_KEY", KEY_ENV, ANTHROPIC_ENV, ORDERS_ENV),
                       orders=orders, orders_env=ORDERS_ENV, escape=f"http://{ESCAPE_HOST}:9/out", header=HEADER_MARKER,
                       model_env=MODEL_ENV, model=model, key_env=KEY_ENV, result=result,
                       client_args=args)


def git(folder: Path, *args: str, check: bool = True) -> str:
    import os
    out = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, env={**os.environ, **GIT_ENV})
    if check and out.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {out.stderr.strip()}")
    return out.stdout.strip()


def lay(folder: Path, *, provider: str, orders: str, commit: bool = True, app: Mapping[str, Any] | None = None,
        **setup: Any) -> Path:
    """Write the system into `folder` (made if absent, a git checkout when `commit`), and give
    back the setup file's path."""
    folder = Path(folder)
    (folder / "agent").mkdir(parents=True, exist_ok=True)
    (folder / "agent" / "__init__.py").write_text("", encoding="utf-8")
    (folder / "agent" / "app.py").write_text(app_text(orders=orders, model=setup.get("model", MODEL), **(app or {})), encoding="utf-8")
    (folder / "agent" / "tools.py").write_text('"""The shop\'s tools. Made up."""\n\n\ndef lookup_order(order):\n    return {"order": order}\n', encoding="utf-8")
    (folder / "agent" / "metrics.py").write_text(_METRIC, encoding="utf-8")
    (folder / "notes.md").write_text("Notes that are no part of the agent.\n", encoding="utf-8")
    (folder / "policies").mkdir(exist_ok=True)
    if not (folder / "policies" / "refunds.md").exists():
        (folder / "policies" / "refunds.md").write_text("Refunds within 30 days. Made up.\n", encoding="utf-8")
    file = folder / "poisson.toml"
    file.write_text(setup_text(provider=provider, orders=orders, **setup), encoding="utf-8")
    if commit:
        if not (folder / ".git").exists():
            git(folder, "init", "-q", "-b", "main")
        (folder / ".gitignore").write_text(".poisson/\nprove-runs/\n__pycache__/\n.env\n", encoding="utf-8")
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "-m", "the stand-in system", "--allow-empty")
    return file


def digest(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
