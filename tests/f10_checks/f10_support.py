"""What F10's test modules share: real temporary git repositories, the stand-in GitHub on
loopback, a runner's environment for `poisson github run`, and a pseudo-terminal
for `poisson github setup`.

It shares no code with the code under test. No real GitHub call is made, no runner is registered, no
workflow is added to any repo, no model is called and nothing is spent. Every name is made up.
"""

from __future__ import annotations

import hashlib
import http.server
import json
import os
import pty
import re
import select
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import f10_backend as b
import f10_text as t
from poisson_contract_tests import fixture as fixture_module

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CHILD = HERE / "f10_child.py"
REPOSITORY = "acme/cs-agents"
FORK = "stranger/cs-agents"
SERVER_URL = "https://github.example"
TOKEN = "ghs" + "_PLANTEDTOKEN0f3a9c1e7b5d2468ace0"          # made up; never a real token
KEY_NAME = "CS_AGENTS_MODEL_KEY"                          # the fixture's `[[hosts]]` row's `env`
KEY_VALUE = "sk-PLANTED-KEY-VALUE-51c0ffee77aa"           # made up; never a real key
USER = "planted-user-q7x"
PINS = ("1" * 40, "2" * 40)                               # made-up pins of the two actions
REAL_GIT = shutil.which("git") or "git"
#: The git commands the run may use, none of which writes.
GIT_READS = ("rev-parse", "merge-base", "rev-list", "diff", "status", "show", "symbolic-ref", "log")
#: git commands that write to a checkout or its repository.
GIT_WRITES = ("add", "am", "apply", "branch", "checkout", "cherry-pick", "clean", "commit", "config", "fetch", "gc", "init", "merge",
              "mv", "pull", "push", "rebase", "reset", "restore", "revert", "rm", "stash", "submodule", "switch", "tag", "update-index",
              "update-ref", "worktree", "write-tree", "commit-tree", "notes", "remote", "prune", "repack")


# ---------------------------------------------------------------- git

def git(repo: Path, *args: str, check: bool = True, env: Mapping[str, str] | None = None) -> str:
    base = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    base.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_TERMINAL_PROMPT": "0",
                 "GIT_AUTHOR_NAME": "A Developer", "GIT_AUTHOR_EMAIL": "dev@example.test", "GIT_COMMITTER_NAME": "A Developer",
                 "GIT_COMMITTER_EMAIL": "dev@example.test", "GIT_AUTHOR_DATE": "2026-11-20T10:00:00Z",
                 "GIT_COMMITTER_DATE": "2026-11-20T10:00:00Z"})
    base.update(env or {})
    done = subprocess.run([REAL_GIT, "-C", str(repo), *args], env=base, capture_output=True, text=True)
    if check and done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {repo}: {done.stderr.strip()}")
    return done.stdout.strip()


def commit(repo: Path, message: str, files: Mapping[str, str | None], *, at: str = "2026-11-20T10:00:00Z") -> str:
    """Write (or with `None`, remove) these files, commit them, and give the commit's SHA."""
    for rel, text in files.items():
        path = repo / rel
        if text is None:
            git(repo, "rm", "-q", "--", rel)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        git(repo, "add", "--", rel)
    git(repo, "commit", "-q", "--allow-empty", "-m", message, env={"GIT_AUTHOR_DATE": at, "GIT_COMMITTER_DATE": at})
    return git(repo, "rev-parse", "HEAD")


def porcelain(repo: Path) -> str:
    return git(repo, "status", "--porcelain")


def git_verb(argv: Sequence[str]) -> str | None:
    """The command of one git command line: the first word that is no option of git's own."""
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"):
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            return a
    return None


def workflow_text(*, cap: str = "2.00", month: str = "40.00", systems: str = ".", push: bool = False, scenarios: str = "reached",
                  text: str = "no", version: str = "0.8.0") -> str:
    """The workflow file as setup writes it, with made-up pins. The tests of the run lay it
    themselves, so they stand on the template in `f10_text` and not on the setup under test."""
    out = t.workflow(version=version, systems=systems, cap=cap, month=month, push=push)
    for pin, n in zip(PINS, ("7", "7")):
        out = out.replace("@<SHA>  # v<N>", f"@{pin}  # v{n}", 1)
    out = out.replace('POISSON_SCENARIOS: "reached"', f'POISSON_SCENARIOS: "{scenarios}"').replace('POISSON_RESULT_TEXT: "no"', f'POISSON_RESULT_TEXT: "{text}"')
    if push:
        out = out.replace("  workflow_dispatch:\n", "  push: {branches: [main]}\n  workflow_dispatch:\n", 1)
    return out


# ---------------------------------------------------------------- the stand-in GitHub

class GitHub:
    """An HTTP server on loopback that answers the run's three GitHub calls and keeps every request.

    `run` is the workflow run GitHub would describe; `pulls` the pull requests by number.
    `fail_statuses` is how many status calls to refuse (500) from now; `prefix` is a path the API
    sits under, as on GitHub Enterprise Server (`/api/v3`)."""

    def __init__(self, repository: str = REPOSITORY, prefix: str = "") -> None:
        self.repository, self.prefix = repository, prefix
        self.requests: list[dict[str, Any]] = []
        self.run: dict[str, Any] | None = None
        self.pulls: dict[int, dict[str, Any]] = {}
        self.fail_statuses = 0
        self.on_status: Callable[[dict[str, Any]], None] | None = None
        self._lock = threading.Lock()
        hub = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _any(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                with hub._lock:
                    status, body = hub._handle(self.command, self.path, {k.lower(): v for k, v in self.headers.items()}, raw)
                data = json.dumps(body).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _any

            def log_message(self, *a: Any) -> None:
                pass

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._server.server_address[1]
        self.address = f"http://127.0.0.1:{self.port}{prefix}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def _handle(self, method: str, path: str, headers: dict[str, str], raw: bytes) -> tuple[int, Any]:
        seen: dict[str, Any] = {"method": method, "path": path, "headers": headers, "raw": raw, "at": time.monotonic(), "call": None,
                                "status": 404}
        self.requests.append(seen)
        root = f"{self.prefix}/repos/{self.repository}"
        answer: tuple[int, Any] = (404, {"message": "Not Found"})
        m = re.fullmatch(re.escape(root) + r"/actions/runs/(\d+)", path)
        if m and method == "GET":
            seen["call"] = "run"
            if self.run is not None and str(self.run["id"]) == m.group(1):
                answer = (200, self.run)
        m = re.fullmatch(re.escape(root) + r"/pulls/(\d+)", path)
        if m and method == "GET":
            seen["call"] = "pull"
            if int(m.group(1)) in self.pulls:
                answer = (200, self.pulls[int(m.group(1))])
        m = re.fullmatch(re.escape(root) + r"/statuses/([0-9a-f]{40})", path)
        if m and method == "POST":
            seen["call"], seen["sha"] = "status", m.group(1)
            try:
                seen["body"] = json.loads(raw)
            except ValueError:
                seen["body"] = None
            if self.fail_statuses > 0:
                self.fail_statuses -= 1
                answer = (500, {"message": "Server Error"})
            elif (isinstance(seen["body"], dict) and seen["body"].get("state") in t.STATES
                  and len(str(seen["body"].get("description") or "")) <= t.LIMIT):
                answer = (201, {"id": len(self.requests), **seen["body"]})
                if self.on_status:
                    self.on_status(seen)
            else:   # as GitHub does: 422 for a state it does not know, or a description over 140
                answer = (422, {"message": "Validation Failed"})
        seen["status"] = answer[0]
        return answer

    # ---- what was received

    def calls(self, kind: str | None = None) -> list[dict[str, Any]]:
        return [r for r in self.requests if kind is None or r["call"] == kind]

    @property
    def statuses(self) -> list[dict[str, Any]]:
        """Each status GitHub took (201), in order: `{sha, state, context, description, target_url, body}`."""
        return [{"sha": r["sha"], **{k: (r["body"] or {}).get(k) for k in ("state", "context", "description", "target_url")}, "body": r["body"]}
                for r in self.calls("status") if r["status"] == 201]

    def other(self) -> list[tuple[str, str]]:
        """Every request that is none of the three calls."""
        return [(r["method"], r["path"]) for r in self.requests if r["call"] is None]


def pull_doc(number: int, *, head: str, head_ref: str, base: str, base_ref: str = "main", head_repo: str = REPOSITORY,
             base_repo: str = REPOSITORY, draft: bool = False, title: str = "PLANTED-TITLE [x](http://x) @someone") -> dict[str, Any]:
    """A pull request as GitHub's event and its `GET /pulls/{n}` describe one. Its title and body
    are planted: the lab never reads them."""
    return {"number": number, "state": "open", "draft": draft, "title": title, "body": "PLANTED-BODY <img src=x>",
            "user": {"login": "planted-author-login"},
            "head": {"sha": head, "ref": head_ref, "repo": {"full_name": head_repo, "fork": head_repo != base_repo}},
            "base": {"sha": base, "ref": base_ref, "repo": {"full_name": base_repo, "fork": False}}}


# ---------------------------------------------------------------- one run of the command

class Done:
    """How `poisson github run` ended, and what it left."""

    def __init__(self, runner: "Runner", code: int | None, out: str, seconds: float, first: int, attempt: int) -> None:
        self.runner, self.code, self.out, self.seconds = runner, code, out, seconds
        self.requests = runner.github.requests[first:]
        self.attempt = attempt
        # What the step left, read now: the next run of this runner starts from an empty temp
        # folder and a summary file of its own, as each job of a real runner does.
        self.summary = runner.summary_file.read_text(encoding="utf-8") if runner.summary_file.is_file() else ""
        self._files: dict[str, dict[str, bytes]] = {}
        if self.result.is_dir():
            for folder in sorted(p for p in self.result.iterdir() if p.is_dir()):
                self._files[folder.name] = {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}

    @property
    def statuses(self) -> list[dict[str, Any]]:
        return [{"sha": r["sha"], **{k: (r["body"] or {}).get(k) for k in ("state", "context", "description", "target_url")}, "body": r["body"]}
                for r in self.requests if r["call"] == "status" and r["status"] == 201]

    def last(self, context: str | None = None) -> dict[str, Any]:
        found = [s for s in self.statuses if context is None or s["context"] == context]
        assert found, f"no status was posted{' under ' + context if context else ''}. The command said:\n{self.out[-2000:]}"
        return found[-1]

    @property
    def result(self) -> Path:
        return self.runner.temp / "poisson-result"

    def files(self, system: str = b.SYSTEM) -> dict[str, bytes]:
        return dict(self._files.get(system, {}))

    def manifest(self, system: str = b.SYSTEM) -> dict[str, Any]:
        return json.loads(self._files[system]["manifest.json"])


class Runner:
    """A team's runner for one test: a bare repository standing for the repo on GitHub, a clone
    standing for the runner's workspace, a lab home that names a local server, the stand-in
    GitHub, and the variables GitHub Actions sets for a step.

    The repository is the contract fixture's (`cs-agents`, its `poisson.toml` and its history),
    with setup's workflow file committed on `main`. `address` and `token` name the local server:
    lane N's stand-in, or the lab's own server through its loader. With neither, the home holds
    no `service.address`, and the command serves the home itself."""

    def __init__(self, tmp: Path, *, github: GitHub | None = None, address: str | None = None, token: str | None = None,
                 workspace: Path | None = None, home: Path | None = None, workflow: str | None = "default",
                 environ: Mapping[str, str] | None = None) -> None:
        self.tmp = tmp
        tmp.mkdir(parents=True, exist_ok=True)
        self.github = github or GitHub()
        self.owns_github = github is None
        if workspace is None:
            self.workspace = fixture_module.build("base", tmp / "fixture") / "repo"
            git(self.workspace, "checkout", "-q", "-B", "main")
        else:
            self.workspace = workspace
        self.ws = self.workspace
        if workflow is not None:
            commit(self.ws, "Add the Poisson workflow", {t.WORKFLOW_PATH: workflow_text() if workflow == "default" else workflow})
        self.origin = tmp / "origin.git"
        subprocess.run([REAL_GIT, "clone", "-q", "--bare", str(self.ws), str(self.origin)], check=True, capture_output=True)
        git(self.ws, "remote", "remove", "origin", check=False)
        git(self.ws, "remote", "add", "origin", str(self.origin))
        git(self.ws, "fetch", "-q", "origin")
        git(self.ws, "remote", "set-head", "origin", "main")
        self.main = git(self.ws, "rev-parse", "main")
        self.home = home or tmp / "runner-home"
        self.home.mkdir(parents=True, exist_ok=True)
        if address is not None:
            for name, text in (("service.address", address), ("service.token", token or ""), ("install", b.INSTALL)):
                (self.home / name).write_text(text + "\n", encoding="utf-8")
                os.chmod(self.home / name, 0o600)
        self.temp = tmp / "runner-temp"
        self.temp.mkdir(exist_ok=True)
        self.user_home = tmp / "user-home"
        self.user_home.mkdir(exist_ok=True)
        self.summary_file = tmp / "step-summary.md"
        self.event_file = tmp / "event.json"
        self.connections = tmp / "connections.jsonl"
        self.git_log = tmp / "git.jsonl"
        self.bin = tmp / "runner-bin"
        self.bin.mkdir(exist_ok=True)
        wrapper = self.bin / "git"
        wrapper.write_text(f'#!{sys.executable}\nimport json, os, sys\n'
                           f'open({str(self.git_log)!r}, "a").write(json.dumps({{"argv": sys.argv[1:], "cwd": os.getcwd()}}) + "\\n")\n'
                           f'os.execv({REAL_GIT!r}, ["git", *sys.argv[1:]])\n', encoding="utf-8")
        wrapper.chmod(0o755)
        self.run_id = 9120443
        self.attempt = 1
        self.extra = dict(environ or {})
        self.event: dict[str, Any] = {}
        self.name = "pull_request"
        self.head = self.main
        self.sha = self.main
        self.ref = "refs/heads/main"
        self.runner_environment: str | None = "self-hosted"
        self.pr: int | None = None

    def close(self) -> None:
        if self.owns_github:
            self.github.close()

    # ---- branches, as a developer makes them

    def branch(self, name: str, files: Mapping[str, str | None], *, base: str = "main", message: str | None = None) -> str:
        """A branch off `base` with one commit that writes these files; pushed to the repo. The
        workspace is left where it was."""
        was = git(self.ws, "rev-parse", "HEAD")
        git(self.ws, "checkout", "-q", "-B", name, base)
        sha = commit(self.ws, message or f"Change on {name}", files, at="2026-11-21T08:00:00Z")
        git(self.ws, "push", "-q", "-f", "origin", name)
        git(self.ws, "checkout", "-q", "--detach", was)
        return sha

    def checkout(self, sha: str) -> None:
        """What `actions/checkout` leaves: that commit, detached, and nothing else in the folder."""
        git(self.ws, "checkout", "-q", "--detach", sha)
        git(self.ws, "clean", "-q", "-ffdx")
        git(self.ws, "reset", "-q", "--hard", "HEAD")

    # ---- GitHub's events

    def _run_doc(self, event: str, head_sha: str, status: str = "in_progress") -> None:
        self.github.run = {"id": self.run_id, "run_attempt": self.attempt, "status": status, "conclusion": None, "event": event,
                           "head_sha": head_sha, "head_branch": "main", "repository": {"full_name": self.github.repository},
                           "html_url": f"{SERVER_URL}/{self.github.repository}/actions/runs/{self.run_id}"}

    def pull_request(self, branch: str, *, number: int = 7, fork: bool = False, draft: bool = False, base_ref: str = "main",
                     action: str = "opened", checkout: bool = True) -> "Runner":
        """A `pull_request` event for this branch's head commit into `base_ref`."""
        head, base = git(self.ws, "rev-parse", branch), git(self.ws, "rev-parse", base_ref)
        doc = pull_doc(number, head=head, head_ref=branch, base=base, base_ref=base_ref, head_repo=FORK if fork else self.github.repository,
                       base_repo=self.github.repository, draft=draft)
        self.github.pulls[number] = doc
        self.event = {"action": action, "number": number, "pull_request": doc,
                      "repository": {"full_name": self.github.repository, "default_branch": "main"}, "sender": {"login": "planted-sender-login"}}
        self.name, self.head, self.pr = "pull_request", head, number
        self.sha, self.ref = hashlib.sha1(f"merge of {head}".encode()).hexdigest(), f"refs/pull/{number}/merge"   # GitHub's merge commit
        self._run_doc("pull_request", head)
        if checkout:
            self.checkout(head)
        return self

    def dispatch(self, run: str = "check", *, pr: int | None = None, ref: str = "main", checkout: bool = True) -> "Runner":
        """`workflow_dispatch`: a person pressed Run workflow on `ref`, for a check of pull request
        `pr` or for a baseline of `ref`."""
        started_on = git(self.ws, "rev-parse", ref)
        inputs: dict[str, Any] = {"run": run}
        if pr is not None:
            inputs["pr"] = str(pr)
        self.event = {"inputs": inputs, "ref": f"refs/heads/{ref}", "repository": {"full_name": self.github.repository, "default_branch": "main"},
                      "sender": {"login": "planted-sender-login"}}
        self.name, self.sha, self.ref, self.pr = "workflow_dispatch", started_on, f"refs/heads/{ref}", pr
        self.head = self.github.pulls[pr]["head"]["sha"] if pr is not None else started_on
        self._run_doc("workflow_dispatch", started_on)
        if checkout:
            self.checkout(self.head)
        return self

    def push(self, ref: str = "main", checkout: bool = True) -> "Runner":
        sha = git(self.ws, "rev-parse", ref)
        self.event = {"ref": f"refs/heads/{ref}", "before": git(self.ws, "rev-parse", f"{ref}~1"), "after": sha,
                      "repository": {"full_name": self.github.repository, "default_branch": "main"}, "sender": {"login": "planted-sender-login"}}
        self.name, self.sha, self.ref, self.head, self.pr = "push", sha, f"refs/heads/{ref}", sha, None
        self._run_doc("push", sha)
        if checkout:
            self.checkout(sha)
        return self

    def other_event(self, name: str) -> "Runner":
        self.event = {"repository": {"full_name": self.github.repository, "default_branch": "main"}}
        self.name, self.sha, self.ref, self.head, self.pr = name, self.main, "refs/heads/main", self.main, None
        self._run_doc(name, self.main)
        return self

    # ---- the step

    def environ(self) -> dict[str, str]:
        """The variables a step of this job has (GitHub's, the runner's, the job's own `env`)."""
        import poisson_labs

        found = str(Path(poisson_labs.__file__).resolve().parents[1])
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GITHUB_", "RUNNER_", "POISSON_", "GIT_")) and k != "CI"}
        env["PYTHONPATH"] = os.pathsep.join([found] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p and p != found])
        env["PATH"] = str(self.bin) + os.pathsep + env.get("PATH", "")
        self.event_file.write_text(json.dumps(self.event), encoding="utf-8")
        env.update({
            "CI": "true", "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": self.github.repository, "GITHUB_RUN_ID": str(self.run_id),
            "GITHUB_RUN_ATTEMPT": str(self.attempt), "GITHUB_EVENT_NAME": self.name, "GITHUB_EVENT_PATH": str(self.event_file),
            "GITHUB_API_URL": self.github.address, "GITHUB_SERVER_URL": SERVER_URL, "GITHUB_TOKEN": TOKEN, "GITHUB_SHA": self.sha,
            "GITHUB_REF": self.ref, "GITHUB_WORKSPACE": str(self.ws), "GITHUB_STEP_SUMMARY": str(self.summary_file),
            "RUNNER_TEMP": str(self.temp), "RUNNER_OS": "Linux", "RUNNER_NAME": "planted-runner-name",
            "POISSON_LAB_HOME": str(self.home), "HOME": str(self.user_home), "USER": USER, "LOGNAME": USER, KEY_NAME: KEY_VALUE,
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_TERMINAL_PROMPT": "0",
            "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1", "NO_COLOR": "1", "TERM": "dumb",
        })
        if self.runner_environment is not None:
            env["RUNNER_ENVIRONMENT"] = self.runner_environment
        # The job's `env` comes from the copy of the workflow file GitHub ran: the head's own.
        file = self.ws / t.WORKFLOW_PATH
        if file.is_file():
            for name, values in t.settings_of(file.read_text(encoding="utf-8")).items():
                env[name] = values[-1]
        env.update(self.extra)
        return env

    def start(self, *, env: Mapping[str, str] | None = None, args: Sequence[str] = ("github", "run")) -> subprocess.Popen:
        self.summary_file.unlink(missing_ok=True)                     # each step has a summary file of its own
        shutil.rmtree(self.temp / "poisson-result", ignore_errors=True)  # and each job an empty temp folder
        full = self.environ()
        for key, value in (env or {}).items():
            if value is None:
                full.pop(key, None)
            else:
                full[key] = value
        return subprocess.Popen([sys.executable, str(CHILD), str(self.connections), *args], cwd=str(self.ws), env=full,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)

    def run(self, *, env: Mapping[str, Any] | None = None, timeout: float = 120.0, args: Sequence[str] = ("github", "run")) -> Done:
        first, began = len(self.github.requests), time.monotonic()
        child = self.start(env=env, args=args)
        try:
            out, _ = child.communicate(timeout=timeout)
            code: int | None = child.returncode
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            out, _ = child.communicate()
            code = None
        return Done(self, code, out.decode("utf-8", "replace"), time.monotonic() - began, first, self.attempt)

    # ---- what the command did

    def hosts(self) -> list[str]:
        """Every host the command connected to or looked up."""
        if not self.connections.is_file():
            return []
        return [json.loads(line)["host"] for line in self.connections.read_text(encoding="utf-8").splitlines()
                if json.loads(line)["kind"] in ("connect", "lookup")]

    def git_ran(self) -> list[list[str]]:
        if not self.git_log.is_file():
            return []
        return [json.loads(line)["argv"] for line in self.git_log.read_text(encoding="utf-8").splitlines()]

    def everything_written(self, done: Done | None = None) -> dict[str, bytes]:
        """Every file under the runner's home, its temp folder and the user's home, and the
        summary: where a secret could have been left."""
        out: dict[str, bytes] = {}
        for root in (self.home, self.temp, self.user_home):
            for p in root.rglob("*"):
                if p.is_file() and p.name not in ("service.token",):
                    out[str(p.relative_to(self.tmp))] = p.read_bytes()
        if self.summary_file.is_file():
            out["step-summary.md"] = self.summary_file.read_bytes()
        return out


def planted() -> dict[str, str]:
    """The strings that must be in nothing the run leaves (PR.68): what each is, and its text."""
    return {"the model key's value": KEY_VALUE, "the GitHub token": TOKEN, "the user's name": USER,
            "the runner's hostname": socket.gethostname()}


def holding(texts: Mapping[str, bytes | str], needle: str) -> list[str]:
    raw = needle.encode("utf-8")
    return [name for name, text in texts.items() if raw in (text if isinstance(text, bytes) else text.encode("utf-8"))]


# ---------------------------------------------------------------- setup, at a pseudo-terminal

#: Which of setup's questions a printed question is, by what it must say. Tried in this order.
QUESTIONS = (("month", re.compile(r"month", re.I)), ("push", re.compile(r"push", re.I)), ("keys", re.compile(r"secret", re.I)),
             ("labels", re.compile(r"label", re.I)), ("branch", re.compile(r"branch", re.I)),
             ("cap", re.compile(r"spend|dollar|\$|cap", re.I)))
ANSWERS = {"labels": "", "cap": "2.00", "month": "40.00", "push": "", "keys": "", "branch": "main"}


class Asked:
    """What `poisson github setup` printed and how it ended: `questions` is each question it
    asked, in order, as `(which, text printed for it, answer typed)`."""

    def __init__(self, code: int | None, out: str, questions: list[tuple[str, str, str]]) -> None:
        self.code, self.out, self.questions = code, out, questions

    @property
    def order(self) -> list[str]:
        return [which for which, _, _ in self.questions]

    def text_of(self, which: str, nth: int = 0) -> str:
        return [text for w, text, _ in self.questions if w == which][nth]


def typed(master: int, data: bytes) -> None:
    """Type at the pseudo-terminal. A command that has just ended takes nothing more: not an error."""
    try:
        os.write(master, data)
    except OSError:
        pass


def setup(folder: Path, answers: Mapping[str, Any] | None = None, *, write: str | None = "y", env: Mapping[str, str] | None = None,
          args: Sequence[str] = (), eof_at: str | None = None, child: bool = False, timeout: float = 60.0,
          at_write: Callable[[], None] | None = None) -> Asked:
    """Run `poisson github setup` in `folder` at a pseudo-terminal, in plain lines, and answer it.

    `answers` maps a question (`labels`, `cap`, `month`, `push`, `keys`, `branch`) to what is
    typed for it; a list is typed one item for each time the question is asked. Anything not
    given takes `ANSWERS` (an empty line takes the default). `write` is typed at `Write it?
    [y/N]`; `None` ends the input there. `eof_at` ends the input at that question instead. `at_write` is
    called when that question is on the screen, before anything is typed for it."""
    import poisson_labs

    given = {**ANSWERS, **(answers or {})}
    used: dict[str, int] = {}
    found = str(Path(poisson_labs.__file__).resolve().parents[1])
    full = {k: v for k, v in os.environ.items() if not k.startswith(("GITHUB_", "RUNNER_", "POISSON_", "GIT_"))}
    full.update({"PYTHONPATH": os.pathsep.join([found] + [p for p in full.get("PYTHONPATH", "").split(os.pathsep) if p and p != found]),
                 "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_TERMINAL_PROMPT": "0", "TERM": "dumb", "NO_COLOR": "1",
                 "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "POISSON_LAB_HOME": str(folder.parent / "no-such-lab-home"),
                 "HOME": str(folder.parent / "setup-user-home")})
    (folder.parent / "setup-user-home").mkdir(exist_ok=True)
    full.update(env or {})
    command = [sys.executable, str(CHILD), str(folder.parent / "setup-connections.jsonl"), "github", "setup", *args] if child \
        else [sys.executable, "-m", "poisson_labs", "github", "setup", *args]
    master, slave = pty.openpty()
    proc = subprocess.Popen(command, cwd=str(folder), env=full, stdin=slave, stdout=slave, stderr=slave, start_new_session=True, close_fds=True)
    os.close(slave)
    out = b""

    def text() -> str:
        return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", out.decode("utf-8", "replace")).replace("\r", "")

    def read(seconds: float) -> bool:
        nonlocal out
        ready, _, _ = select.select([master], [], [], seconds)
        if not ready:
            return False
        try:
            data = os.read(master, 65536)
        except OSError:
            return False
        out += data
        return bool(data)

    questions: list[tuple[str, str, str]] = []
    at, deadline, wrote = 0, time.monotonic() + timeout, False
    while time.monotonic() < deadline:
        if read(0.3):
            continue
        if proc.poll() is not None:
            break
        printed = text()[at:]
        if not printed.strip():
            continue
        last = printed.rstrip().splitlines()[-1]
        if t.WRITE_IT in last:
            if at_write is not None and not wrote:
                at_write()
            if write is None or wrote:
                typed(master, b"\x04")
            else:
                typed(master, (write + "\n").encode())
                wrote = True
            questions.append(("write", printed, "" if write is None else write))
            at = len(text())
            continue
        # A line is a question only in a question's shape, ending ":", "]" or "?", as
        # every question setup asks does. Setup's refusal ("The month's cap has no default. Nothing
        # was written.") holds the word "month" too; read before setup exits it would be answered
        # as a second month question, so the driver waits for the exit.
        asking = last.rstrip().endswith((":", "]", "?"))
        which = next((name for name, pattern in QUESTIONS if pattern.search(last)), None) if asking else None
        if which is None:
            if asking:   # a question no rule knows: an empty line, written down
                questions.append(("unknown", printed, ""))
                typed(master, b"\n")
                at = len(text())
            continue
        if which == eof_at:
            typed(master, b"\x04")
            questions.append((which, printed, "<end of input>"))
            at = len(text())
            continue
        held = given[which]
        n = used.get(which, 0)
        answer = held[min(n, len(held) - 1)] if isinstance(held, (list, tuple)) else held
        used[which] = n + 1
        questions.append((which, printed, str(answer)))
        typed(master, (str(answer) + "\n").encode())
        at = len(text())
        if n > 12:
            break
    code = None
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(10)
    else:
        code = proc.returncode
    while read(0.1):
        pass
    os.close(master)
    return Asked(code, text(), questions)


def piped(folder: Path, typed: str = "", *, args: Sequence[str] = ("github", "setup"), env: Mapping[str, str] | None = None) -> subprocess.CompletedProcess:
    """A command of `poisson` with its input on a pipe: not a terminal."""
    import poisson_labs

    found = str(Path(poisson_labs.__file__).resolve().parents[1])
    full = {k: v for k, v in os.environ.items() if not k.startswith(("GITHUB_", "RUNNER_", "POISSON_", "GIT_"))}
    full.update({"PYTHONPATH": os.pathsep.join([found] + [p for p in full.get("PYTHONPATH", "").split(os.pathsep) if p and p != found]),
                 "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "TERM": "dumb", "NO_COLOR": "1", "PYTHONUTF8": "1",
                 "PYTHONDONTWRITEBYTECODE": "1", "POISSON_LAB_HOME": str(folder.parent / "no-such-lab-home"),
                 "HOME": str(folder.parent / "setup-user-home")})
    (folder.parent / "setup-user-home").mkdir(exist_ok=True)
    full.update(env or {})
    return subprocess.run([sys.executable, "-m", "poisson_labs", *args], cwd=str(folder), env=full, input=typed, capture_output=True,
                          text=True, timeout=60)


def checkout_for_setup(tmp: Path, *, remote: bool = True, cap: bool = True) -> Path:
    """A git checkout holding the contract fixture's system, for `poisson github setup`."""
    repo = fixture_module.build("base", tmp / "fixture") / "repo"
    git(repo, "checkout", "-q", "-B", "main")
    if not cap:
        file = repo / "poisson.toml"
        # From poisson-contract-tests 1.1.7 the fixture's file gives its cap as `[cap] usd`.
        text, taken = re.subn(r"\n\[cap\]\nusd = [^\n]*\n", "\n", file.read_text(encoding="utf-8"))
        assert taken == 1 and "cap_usd" not in text, "the fixture's file still gives a cap"
        file.write_text(text, encoding="utf-8")
        git(repo, "commit", "-q", "-am", "No cap in the setup file")
    if remote:
        origin = tmp / "origin.git"
        subprocess.run([REAL_GIT, "clone", "-q", "--bare", str(repo), str(origin)], check=True, capture_output=True)
        git(repo, "remote", "add", "origin", str(origin))
        git(repo, "fetch", "-q", "origin")
        git(repo, "remote", "set-head", "origin", "main")
    return repo


def tree(root: Path) -> dict[str, str]:
    """Every file under a folder but git's own, with the digest of its bytes."""
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file() and ".git/" not in p.relative_to(root).as_posix() + "/"}


# ---------------------------------------------------------------- lane N: one check, laid

ENVELOPE = Path(fixture_module.SOURCE) / "upstream" / "downstream" / "pull_request.json"
CONTEXT = f"poisson / {b.SYSTEM}"
BASELINE_CONTEXT = f"poisson / {b.SYSTEM} / baseline"
#: Three scenarios reached, five with enough recorded runs and none reaching the change.
REACHED_3 = {name: ("reached" if i < 3 else "not_seen") for i, name in enumerate(b.SCENARIOS)}
BRANCH = "offer-compensation"


class Scene:
    """Lane N's scene: the runner, the stand-in GitHub and the stand-in local server, with a
    pull request from `offer-compensation` laid so that a run goes to a verdict: a baseline on
    `main`'s commit, DWN1's answer whole with three scenarios reached, a plan estimated inside
    both caps, a job that is done when first read, Prove's `worse`, and a check that does not
    pass. A test changes what it is about, then calls `run()`."""

    def __init__(self, tmp: Path, *, workflow: str | None = "default", prefix: str = "", event: bool = True) -> None:
        self.backend = b.Backend()
        self.github = GitHub(prefix=prefix)
        self.runner = Runner(tmp / "runner", github=self.github, address=self.backend.address, token=self.backend.token, workflow=workflow)
        r = self.runner
        self.head = r.branch(BRANCH, {"agent/tools.py": (r.ws / "agent" / "tools.py").read_text(encoding="utf-8") + "\n# offer compensation sooner\n"})
        self.backend.baseline = {"name": f"{b.SYSTEM}-base-7", "sha": r.main, "dirty": False, "replicates": b.REPLICATES}
        self.backend.ending["commit_sha"] = self.head
        self.lay(REACHED_3)
        if event:
            r.pull_request(BRANCH)

    def close(self) -> None:
        self.backend.close()
        self.github.close()

    def lay(self, outcomes: Mapping[str, str], **how: Any) -> dict[str, Any]:
        """DWN1's answer for this pull request (see `f10_backend.envelope`)."""
        self.backend.envelope = b.envelope(ENVELOPE, outcomes, base=self.runner.main, head=self.head, **how)
        return dict(self.backend.envelope)

    def verdict(self, word: str, passed: bool | None, **how: Any) -> None:
        self.backend.prove = b.diff(word, **how)
        self.backend.check = b.check(passed, verdict=word)

    def run(self, **how: Any) -> Done:
        return self.runner.run(**how)

    @property
    def planned(self) -> list[dict[str, Any]]:
        return self.backend.bodies("O20")

    @property
    def started(self) -> list[Any]:
        return self.backend.of("O24")


def this_month(day: int = 1, *, months_back: int = 0) -> str:
    """A time in the calendar month of the stand-in server's clock (`f10_backend.NOW`), or in one
    `months_back` before it, as the contract writes one. The month is the server's, never the
    machine's: PR.53 moves "the loader's clock"."""
    year, month = b.NOW.year, b.NOW.month - months_back
    while month < 1:
        year, month = year - 1, month + 12
    return f"{year:04d}-{month:02d}-{day:02d}T10:00:00Z"


def month_job(spent: str | None, *, client: str = "action", at: str | None = None, cap: str = "2.00", n: int = 1,
              kind: str = "compare", status: str = "done") -> dict[str, Any]:
    """A job already in the server's records, for the month's count."""
    at = at or this_month(1)
    trigger = "ci" if client == "action" else "manual"
    by_id = "action" if client == "action" else "local"
    return b.job_record(f"{b.SYSTEM}-{'base' if kind == 'baseline' else kind}-{n}", kind=kind, status=status, at=at,
                        started_=b.started(client=client, trigger=trigger, by_id=by_id, plan=f"{b.SYSTEM}-compare-{n}", at=at),
                        progress_=b.progress(72, 72, spent, cap))


def command(args: Sequence[str], *, cwd: Path, home: Path, log: Path, env: Mapping[str, str] | None = None, timeout: float = 120.0) -> subprocess.CompletedProcess:
    """A command of `poisson` on a developer's own machine, watched as the run is: its lab home,
    a home folder of its own, and nothing beyond loopback."""
    import poisson_labs

    found = str(Path(poisson_labs.__file__).resolve().parents[1])
    full = {k: v for k, v in os.environ.items() if not k.startswith(("GITHUB_", "RUNNER_", "POISSON_", "GIT_"))}
    user = home.parent / (home.name + "-user")
    user.mkdir(parents=True, exist_ok=True)
    full.update({"PYTHONPATH": os.pathsep.join([found] + [p for p in full.get("PYTHONPATH", "").split(os.pathsep) if p and p != found]),
                 "POISSON_LAB_HOME": str(home), "HOME": str(user), "TERM": "dumb", "NO_COLOR": "1", "PYTHONUTF8": "1",
                 "PYTHONDONTWRITEBYTECODE": "1", "BROWSER": "true"})
    full.update(env or {})
    return subprocess.run([sys.executable, str(CHILD), str(log), *args], cwd=str(cwd), env=full, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=timeout)
