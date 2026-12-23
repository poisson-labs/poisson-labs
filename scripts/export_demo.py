"""Export one run of `poisson demo`, for a replay of it elsewhere.

    python scripts/export_demo.py OUT

Run it in the folder `poisson demo` has just run in, with that run's server still up, on the
Python the lab is installed in. It writes five files into OUT:

- `terminal.json`: `{columns, lines, steps}`: the lines the run printed, in order, and for each
  of the six steps its number and when it began and ended (seconds);
- `change.json`: `{comparison, rows, diff, content: {before, after}, path}`: what the change's
  page reads from the local server, and the text of the one conversation the result quotes;
- `conversation.json`: `{before, after, content: {before, after}}`: that pair's two rows;
- `setup.json`: the server's answer for the system's setup;
- `manifest.json`: `{lab, tools, demo: {version, tapes}, commit}`: what was installed.

It starts no run, calls no model, reads no key and writes nothing outside OUT. A path under the
home folder is written from `~`, and a file that would still hold the user's name or a
key-shaped string is not written: the script stops, and writes nothing.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from importlib import metadata
from pathlib import Path
from typing import Any
from urllib.parse import quote

TOOLS = ("poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break", "poisson-graph")
KEY_SHAPED = re.compile(r"sk-[A-Za-z0-9_-]{16,}|Bearer [A-Za-z0-9._-]{16,}")
USAGE = "usage: python scripts/export_demo.py OUT"
RUN_IT_THERE = "export_demo: run it in the folder poisson demo has just run in, with its server still up (poisson up)."


class Stop(Exception):
    """The export cannot be made: the message says why."""


def q(name: object) -> str:
    return quote(str(name), safe="")


def collect() -> dict[str, Any]:
    """The five pieces, read from the demo's folder, the local server and what is installed."""
    import poisson_labs
    from poisson_labs import demo as demos
    from poisson_labs import demo_story as story
    from poisson_labs import words
    from poisson_labs.server import client

    here = Path(os.getcwd())
    folders = [here] if demos.record(here) else [one for one in sorted(here.iterdir()) if one.is_dir() and demos.record(one)]
    found = demos.installed()
    lab = client.find("cli")
    if len(folders) != 1 or found is None or lab is None:
        raise Stop(RUN_IT_THERE)
    folder = folders[0]
    screen = story.screen_record(folder)
    if screen is None:
        raise Stop("export_demo: this folder holds no record of what poisson demo printed. Delete it and run poisson demo again.")

    def get(path: str, **headers: str) -> Any:
        reply = lab.get(path, headers=headers or None)
        if reply.status != 200:
            raise Stop(f"export_demo: GET {path} answered {reply.status}.")
        return reply.body

    system = (demos.record(folder) or {}).get("demo") or found.system
    listed = story.all_items(lab, f"/systems/{q(system)}/comparisons")
    if not listed:
        raise Stop("export_demo: the demo has no comparison yet. Run poisson demo to its end first.")
    name = listed[0]["name"]
    comparison = get(f"/comparisons/{q(name)}")
    rows = {"items": story.all_items(lab, f"/comparisons/{q(name)}/rows")}
    setup, _ = story.setup_of(folder)
    event, panel = words.event_of(comparison.get("prove"))
    cells = [cell for cell in (panel.get("cells") or []) if isinstance(cell, dict)]
    _, pair = story.pick_pair(cells, rows["items"], event or story.success_of(setup))
    content: dict[str, Any] = {"before": None, "after": None}
    conversation: dict[str, Any] = {"before": None, "after": None}
    if pair is not None:
        for side in ("before", "after"):
            run, row = comparison["runs"][side]["name"], pair[side]["row"]
            content[side] = get(f"/runs/{q(run)}/rows/{q(row)}/content", **{"X-Poisson-Content": "yes"})
            conversation[side] = get(f"/runs/{q(run)}/rows/{q(row)}")
    conversation["content"] = content
    path = lab.get(f"/systems/{q(system)}/map")
    tapes = {side: [{"file": tape.name, "sha256": hashlib.sha256(tape.read_bytes()).hexdigest()}
                    for tape in sorted(found.tapes(side).glob("*.jsonl.gz"))] for side in ("base", "change")}
    versions: dict[str, str | None] = {}
    for tool in TOOLS:
        try:
            versions[tool] = metadata.version(tool)
        except metadata.PackageNotFoundError:
            versions[tool] = None
    checkout = Path(__file__).resolve().parent.parent
    head = subprocess.run(["git", "-C", str(checkout), "rev-parse", "HEAD"], capture_output=True, text=True, check=False)  # noqa: S603, S607
    return {
        "terminal.json": {key: screen.get(key) for key in ("columns", "lines", "steps")},
        "change.json": {"comparison": comparison, "rows": rows, "diff": get(f"/comparisons/{q(name)}/diff"), "content": content,
                        "path": path.body if path.status == 200 else None},
        "conversation.json": conversation,
        "setup.json": get(f"/systems/{q(system)}/setup"),
        "manifest.json": {"lab": poisson_labs.__version__, "tools": versions, "demo": {"version": found.version, "tapes": tapes},
                          "commit": head.stdout.strip() if head.returncode == 0 else None},
    }


def scrubbed(pieces: dict[str, Any]) -> dict[str, str]:
    """Each piece as the text of its file, with the home folder written as `~`."""
    home = os.path.expanduser("~")
    homes = sorted({home, os.path.realpath(home)}, key=len, reverse=True)
    names = {word for word in (os.environ.get("USER"), os.environ.get("LOGNAME"), Path(home).name) if word and len(word) > 2}
    texts: dict[str, str] = {}
    for file, document in pieces.items():
        text = json.dumps(document, indent=1, ensure_ascii=False)
        for one in homes:
            text = text.replace(one, "~")
        if any(word in text for word in names):
            raise Stop(f"export_demo: {file} would hold the user's name. Nothing was written.")
        if KEY_SHAPED.search(text):
            raise Stop(f"export_demo: {file} would hold a key-shaped string. Nothing was written.")
        texts[file] = text
    return texts


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0].startswith("-"):
        sys.stderr.write(USAGE + "\n")
        return 2
    try:
        texts = scrubbed(collect())
    except Stop as stop:
        sys.stderr.write(f"{stop}\n")
        return 1
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    for file, text in texts.items():
        (out / file).write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
