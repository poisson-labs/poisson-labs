"""Make the team container's sandbox.

    python make_sandbox.py FOLDER

writes

- `FOLDER/cs-agents`: a git checkout of a small agent in plain Python, holding its `poisson.toml`
  for system `cs-agents`, a `pyproject.toml` and a `uv.lock` (the agent needs nothing beyond
  Python), the lab's record that a person accepted that `poisson.toml` as it stands, and an
  untracked `.env` that sets the model's variable to a placeholder that is no key. Two
  branches: `main`, and `offer-compensation`, whose one change to the agent's prompt goes worse.
- `FOLDER/fake-model/`: a scripted fake model host. `serve.py` answers OpenAI's chat call on TLS
  port 443 with fixed replies, `host.txt` names the host it stands for, and its TLS files name
  that host.

Its commits have a fixed author and date, no signing, and none of the user's git config. No
key is needed and nothing spends: the agent's one model is the fake host. Standard library
only, with `git` and `openssl` on PATH. Every name is made up.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SYSTEM = "cs-agents"
FAKE_HOST = "model.team-sandbox.test"
PLACEHOLDER = "sandbox-placeholder-not-a-key"
GIT_ENV = {"GIT_AUTHOR_NAME": "Example Author", "GIT_AUTHOR_EMAIL": "author@example.invalid",
           "GIT_COMMITTER_NAME": "Example Author", "GIT_COMMITTER_EMAIL": "author@example.invalid",
           "GIT_AUTHOR_DATE": "2026-11-01T10:00:00Z", "GIT_COMMITTER_DATE": "2026-11-01T10:00:00Z",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

SETUP = f'''# The setup file of the team container's sandbox system. Every name is made up.
schema = "poisson.setup/2"

[system]
id = "{SYSTEM}"
name = "{SYSTEM}"
version = "2026.11"

[entry]
kind = "call"
target = "agent.app:answer"           # agent/app.py:30
input_kind = "dict"
result_kind = "dict"

[model]
client = "openai"
requested = "gpt-4.1"                 # agent/app.py:12

[capture]
instrument = []                       # agent/app.py calls its model with urllib, no client library

[[hosts]]
name = "openai"
url = "https://{FAKE_HOST}/v1"
location = "header"
field = "Authorization"
format = "Bearer {{key}}"
env = "CS_AGENTS_MODEL_KEY"

[outcomes]
success = "resolved"
failure = ["wrong_refund", "escalated"]
default = "escalated"

[[rule]]
outcome = "wrong_refund"
when = "tool_not_called"              # agent/tools.py:12
value = "check_policy"
scenarios = ["refund-simple", "refund-partial"]

[[rule]]
outcome = "resolved"
when = "result_path_equals"           # agent/app.py:40
path = "closed"
value = true

[sweep]
target_id = "{SYSTEM}"
t_unit = "calls"
horizon = 12
replicates = 3

[cap]
usd = 5.00

[[scenarios]]
id = "refund-simple"
input = {{ order_id = "7", wants_refund = true }}

[[scenarios]]
id = "refund-partial"
input = {{ order_id = "9", wants_refund = true }}

[[scenarios]]
id = "order-status"
input = {{ order_id = "7" }}

[[scenarios]]
id = "address-change"
input = {{ order_id = "7", new_address = "1 Made-up Street" }}

[axes.scenario]
type = "categorical"
values = ["refund-simple", "refund-partial", "order-status", "address-change"]
'''

PROMPT_MAIN = "You answer a shop's customers. Check the refund policy before any refund, and close the case when it is done."
PROMPT_WORSE = ("You answer a shop's customers. Offer compensation at once to any customer who asks about a refund, "
                "and close the case when it is done.")

APP = '''"""The sandbox's agent: one call to the shop's model, then its tools. Plain Python."""

import json
import os
import urllib.request

from agent import tools

MODEL_URL = "https://{host}/v1/chat/completions"
MODEL = "gpt-4.1"
PROMPT = {prompt!r}


def ask_model(message):
    """The model's reply. The proxy settings of the process are honoured (urllib reads them)."""
    body = json.dumps({{"model": MODEL, "messages": [{{"role": "system", "content": PROMPT}},
                                                     {{"role": "user", "content": json.dumps(message)}}]}}).encode()
    request = urllib.request.Request(MODEL_URL, data=body, headers={{"Content-Type": "application/json"}})
    with urllib.request.urlopen(request, timeout=30) as reply:
        return json.loads(reply.read())["choices"][0]["message"]["content"]


def answer(message):
    plan = ask_model(message)
    order = tools.lookup_order(message.get("order_id"))
    if message.get("wants_refund"):
        if "compensation" not in PROMPT:
            tools.check_policy(order)
        tools.issue_refund(order)
    return {{"reply": plan, "closed": True}}
'''

TOOLS = '''"""The sandbox's tools: made-up orders, a made-up policy."""

ORDERS = {"7": {"id": "7", "total": "40.00"}, "9": {"id": "9", "total": "12.50"}}


def lookup_order(order_id):
    return ORDERS.get(str(order_id), {"id": str(order_id), "total": "0.00"})


def check_policy(order):
    return {"refundable": True, "order": order["id"]}


def issue_refund(order):
    return {"refunded": order["total"]}
'''

PYPROJECT = f'''[project]
name = "{SYSTEM}"
version = "0.1.0"
description = "The team container's sandbox agent."
requires-python = ">=3.11"
dependencies = []
'''

UV_LOCK = f'''version = 1
revision = 3
requires-python = ">=3.11"

[[package]]
name = "{SYSTEM}"
version = "0.1.0"
source = {{ virtual = "." }}
'''

SERVE = '''"""The sandbox's fake model host: OpenAI's chat call on TLS port 443, with fixed replies.
No key is read, nothing is spent, and nothing is written."""

import http.server
import json
import ssl
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPLY = "Thank you. I have looked at your order and closed the case."


class Handler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        body = json.dumps({"id": "chatcmpl-sandbox", "object": "chat.completion", "model": "gpt-4.1",
                           "choices": [{"index": 0, "message": {"role": "assistant", "content": REPLY}, "finish_reason": "stop"}],
                           "usage": {"prompt_tokens": 40, "completion_tokens": 12, "total_tokens": 52}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


server = http.server.ThreadingHTTPServer(("0.0.0.0", 443), Handler)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(str(HERE / "cert.pem"), str(HERE / "key.pem"))
server.socket = context.wrap_socket(server.socket, server_side=True)
server.serve_forever()
'''


def git(folder: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main", *args], cwd=folder, check=True,
                   env={**os.environ, **GIT_ENV}, stdout=subprocess.DEVNULL)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def checkout(folder: Path) -> None:
    folder.mkdir(parents=True)
    write(folder / "poisson.toml", SETUP)
    write(folder / "agent" / "__init__.py", "")
    write(folder / "agent" / "app.py", APP.format(host=FAKE_HOST, prompt=PROMPT_MAIN))
    write(folder / "agent" / "tools.py", TOOLS)
    write(folder / "policies" / "refunds.md", "# Refunds\n\nA refund is checked against this policy first.\n")
    write(folder / "pyproject.toml", PYPROJECT)
    write(folder / "uv.lock", UV_LOCK)
    write(folder / ".gitignore", ".poisson/\nprove-runs/\n__pycache__/\n.env\n")
    git(folder, "init", "-q")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "the sandbox agent")
    git(folder, "checkout", "-q", "-b", "offer-compensation")
    write(folder / "agent" / "app.py", APP.format(host=FAKE_HOST, prompt=PROMPT_WORSE))
    git(folder, "commit", "-q", "-am", "offer compensation at once")
    git(folder, "checkout", "-q", "main")
    # The lab's record that a person accepted this poisson.toml as it stands: the
    # sandbox is set up, with no baseline yet.
    record = {"schema": "poisson.lab.registration/1", "here": SYSTEM, "repos": {},
              "setup_sha256": hashlib.sha256(SETUP.encode("utf-8")).hexdigest(), "accepted_at": "2026-11-01T10:00:00Z",
              "written_by": "examples/team-sandbox"}
    write(folder / ".poisson" / "lab" / "registration.json", json.dumps(record, indent=2) + "\n")
    # The model's variable, set in the folder's .env (which the lab reads) to a placeholder
    # that is no key: the fake host asks for none, so nothing is needed and nothing spends.
    write(folder / ".env", f"CS_AGENTS_MODEL_KEY={PLACEHOLDER}\n")


def fake_model(folder: Path) -> None:
    folder.mkdir(parents=True)
    write(folder / "serve.py", SERVE)
    write(folder / "host.txt", FAKE_HOST + "\n")
    openssl = shutil.which("openssl")
    if openssl is None:
        raise SystemExit("make_sandbox: openssl must be on PATH for the fake model host's TLS files")
    subprocess.run([openssl, "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                    "-keyout", str(folder / "key.pem"), "-out", str(folder / "cert.pem"), "-days", "825",
                    "-subj", f"/CN={FAKE_HOST}", "-addext", f"subjectAltName=DNS:{FAKE_HOST}"],
                   check=True, capture_output=True)
    os.chmod(folder / "key.pem", 0o644)       # read by the fake host's own container, as its user


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        sys.stderr.write("usage: python make_sandbox.py FOLDER\n")
        return 2
    root = Path(argv[0])
    if (root / SYSTEM).exists() or (root / "fake-model").exists():
        sys.stderr.write(f"make_sandbox: {root} already holds a sandbox\n")
        return 1
    checkout(root / SYSTEM)
    fake_model(root / "fake-model")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
