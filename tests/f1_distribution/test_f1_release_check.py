"""The release workflow's checks of what an index serves (`.github/release/release_check.py`).

Just after an upload an index's JSON can list a version some minutes before the page pip reads
does. The two check jobs wait for both, for a bounded time, and say so when the time runs out.
Each test runs the script against a stand-in index on this machine that lists the version late,
or never, and the pip in it is the real one. Nothing here reaches PyPI or TestPyPI.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType
from typing import Iterator

import f1_support as s
import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / ".github" / "release" / "release_check.py"
WORKFLOW = REPO / ".github" / "workflows" / "release.yml"
VERSION = s.PLACEHOLDER_VERSION
#: The jobs that install what was just uploaded.
CHECKS = ("testpypi-check", "pypi-check")


class Index:
    """A stand-in index with one file of one version, on this machine alone. Its JSON lists the
    file from ask `json_from` on, and the page pip reads from ask `page_from` on."""

    def __init__(self, wheel: Path, json_from: int = 1, page_from: int = 1) -> None:
        self.wheel, self.json_from, self.page_from = wheel, json_from, page_from
        self.sha256 = hashlib.sha256(wheel.read_bytes()).hexdigest()
        self.asked = {"json": 0, "page": 0}
        index = self

        class Answer(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                code, kind, body = index.answer(self.path)
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Answer)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def answer(self, path: str) -> tuple[int, str, bytes]:
        name = self.wheel.name
        if path == f"/pypi/{s.NAME}/{VERSION}/json":
            self.asked["json"] += 1
            if self.asked["json"] < self.json_from:
                return 404, "application/json", b'{"message": "Not Found"}'
            urls = [{"filename": name, "digests": {"sha256": self.sha256}}]
            return 200, "application/json", json.dumps({"urls": urls}).encode()
        if path == f"/simple/{s.NAME}/":
            self.asked["page"] += 1
            files = [] if self.asked["page"] < self.page_from else [
                {"filename": name, "url": f"{self.url}/files/{name}", "hashes": {"sha256": self.sha256}}]
            page = {"meta": {"api-version": "1.0"}, "name": s.NAME, "files": files}
            return 200, "application/vnd.pypi.simple.v1+json", json.dumps(page).encode()
        if path == f"/files/{name}":
            return 200, "application/octet-stream", self.wheel.read_bytes()
        return 404, "text/plain", b"not here"


@pytest.fixture
def check(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The script as a module, with waits a test can sit through, and a pip that reads no setting
    of this machine's."""
    spec = importlib.util.spec_from_file_location("release_check", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "PAUSE_SECONDS", 0.05)
    for name in [n for n in os.environ if n.startswith("PIP_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("PIP_CONFIG_FILE", os.devnull)
    monkeypatch.setenv("PIP_DISABLE_PIP_VERSION_CHECK", "1")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    return module


@pytest.fixture
def serve(check: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[object]:
    """Start a stand-in index and have the script read it as PyPI."""
    running: list[Index] = []

    def start(**late: int) -> Index:
        index = Index(s.placeholder(tmp_path / "built"), **late)
        running.append(index)
        monkeypatch.setitem(check.INDEXES, "pypi", index.url)
        return index

    yield start
    for index in running:
        index.server.shutdown()
        index.server.server_close()


def download(index: Index, into: Path, wanted: str = f"{s.NAME}=={VERSION}") -> list[str]:
    return [sys.executable, "-m", "pip", "download", "--quiet", "--no-deps", "--no-cache-dir", "--dest", str(into),
            "--index-url", f"{index.url}/simple/", wanted]


# --- the page pip reads ---------------------------------------------------------------------------


def test_pip_is_run_again_until_the_index_shows_it_the_version(check: ModuleType, serve, tmp_path: Path, capfd) -> None:
    index = serve(page_from=3)
    assert check.main(["pip", "pypi", VERSION, *download(index, tmp_path / "got")]) == 0
    assert [p.name for p in (tmp_path / "got").iterdir()] == [index.wheel.name]
    assert index.asked["page"] == 3
    out = capfd.readouterr().out
    assert out.count(f"pypi does not show pip {s.NAME} {VERSION} yet") == 2, out
    assert "::error::" not in out


def test_a_version_listed_at_once_is_asked_for_once_and_nothing_is_said(check: ModuleType, serve, tmp_path: Path, capfd) -> None:
    index = serve()
    assert check.main(["pip", "pypi", VERSION, *download(index, tmp_path / "got")]) == 0
    assert index.asked["page"] == 1
    assert capfd.readouterr().out == ""


def test_a_version_never_listed_fails_at_the_limit_and_the_line_says_so(check: ModuleType, serve, tmp_path: Path, capfd,
                                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    index = serve(page_from=10**9)
    monkeypatch.setattr(check, "PIP_LIMIT_SECONDS", 3)
    assert check.main(["pip", "pypi", VERSION, *download(index, tmp_path / "got")]) == 1
    assert index.asked["page"] > 1, "it gave up without asking again"
    said = capfd.readouterr()
    [line] = [x for x in said.out.splitlines() if x.startswith("::error::")]
    assert f"pypi still does not show pip {s.NAME} {VERSION}" in line
    assert f"asked {index.asked['page']} times" in line and f"{index.url}/simple/{s.NAME}/" in line
    assert "No matching distribution found" in said.err, "pip's own words are not in the log"


@pytest.mark.parametrize("wanted", [f"{s.NAME}-other=={VERSION}", f"{s.NAME}=={VERSION}1", f"{s.NAME}=={VERSION}.1"])
def test_another_package_or_version_that_is_missing_is_not_waited_for(check: ModuleType, serve, tmp_path: Path, capfd, wanted: str) -> None:
    index = serve()
    assert check.main(["pip", "pypi", VERSION, *download(index, tmp_path / "got", wanted)]) == 1
    assert index.asked["page"] <= 1
    said = capfd.readouterr()
    assert "yet" not in said.out and "No matching distribution found" in said.err


def test_a_file_that_is_not_the_one_the_index_lists_fails_at_once(check: ModuleType, serve, tmp_path: Path, capfd) -> None:
    index = serve()
    index.sha256 = "0" * 64
    assert check.main(["pip", "pypi", VERSION, *download(index, tmp_path / "got")]) != 0
    assert index.asked["page"] == 1
    assert "yet" not in capfd.readouterr().out


def test_a_command_that_fails_for_its_own_reason_ends_with_its_own_exit_code(check: ModuleType, serve, tmp_path: Path) -> None:
    serve()
    ran = tmp_path / "ran"
    code = f"open({str(ran)!r}, 'a').write('once '); raise SystemExit(7)"
    assert check.main(["pip", "pypi", VERSION, sys.executable, "-c", code]) == 7
    assert ran.read_text() == "once "


# --- the index's JSON -----------------------------------------------------------------------------


def test_the_files_are_waited_for_and_held_to_the_built_ones(check: ModuleType, serve, capfd) -> None:
    index = serve(json_from=3)
    assert check.main(["index", "pypi", str(index.wheel.parent), VERSION]) == 0
    assert index.asked["json"] == 3
    assert f"pypi: {index.wheel.name} sha256 {index.sha256}" in capfd.readouterr().out


def test_files_never_listed_fail_at_the_limit_and_the_line_says_so(check: ModuleType, serve, capfd, monkeypatch: pytest.MonkeyPatch) -> None:
    index = serve(json_from=10**9)
    monkeypatch.setattr(check, "INDEX_LIMIT_SECONDS", 0.5)
    assert check.main(["index", "pypi", str(index.wheel.parent), VERSION]) == 1
    assert index.asked["json"] > 1
    out = capfd.readouterr().out
    assert f"pypi still does not list {index.wheel.name}" in out and f"asked {index.asked['json']} times" in out


def test_a_file_with_other_bytes_fails_at_once(check: ModuleType, serve, capfd) -> None:
    index = serve()
    index.sha256 = "0" * 64
    assert check.main(["index", "pypi", str(index.wheel.parent), VERSION]) == 1
    assert index.asked["json"] == 1
    assert "0" * 64 in capfd.readouterr().out


# --- the workflow ---------------------------------------------------------------------------------


def test_the_check_jobs_ask_pip_for_the_new_version_only_through_the_wait() -> None:
    import yaml

    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    for name in CHECKS:
        lines = " ".join(step.get("run", "") for step in jobs[name]["steps"]).replace("\\\n", " ").splitlines()
        asks = [" ".join(line.split()) for line in lines if '"poisson-labs==$version"' in line]
        index = name.removesuffix("-check")
        assert len(asks) == 1, f"{name} asks pip {len(asks)} times"
        assert asks[0].startswith(f'python .github/release/release_check.py pip {index} "$version" '), asks[0]


def test_the_check_jobs_have_time_for_both_waits(check: ModuleType) -> None:
    import yaml

    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    waits = (check.INDEX_LIMIT_SECONDS + check.PIP_LIMIT_SECONDS) / 60
    for name in CHECKS:
        assert jobs[name]["timeout-minutes"] >= waits + 10, f"{name} is stopped before it can say what it waited for"
