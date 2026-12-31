"""Temporary: what the image lane's contract comparison saw, call by call.

    python .github/lanes/lane_reason.py TRACE_FOLDER PYTEST_TEMP

Reads the records `tests/f14_team/container_loader.py` keeps where F14_TRACE names a folder, the inner
runs' reports under PYTEST_TEMP, Docker's events and the engine's log. Prints one summary of every call,
and for each test that failed in the container its reason, its calls, and the events and log lines of
those seconds. It decides nothing: it ends 0 whatever it reads.
"""

from __future__ import annotations

import collections
import json
import re
import sys
import traceback
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

SLOW = 5.0
MOST_LINES = 400


def lines_of(path: Path) -> list[dict]:
    found = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines() if path.exists() else []:
        try:
            found.append(json.loads(line))
        except ValueError:
            pass
    return found


def failures(temp: Path) -> dict[str, str]:
    said: dict[str, str] = {}
    for report in sorted(temp.glob("pytest-of-*/**/container_loader_loader.xml")):
        for case in ET.parse(report).getroot().iter("testcase"):
            for child in case:
                if child.tag in ("failure", "error"):
                    said[case.get("name", "")] = said.get(case.get("name", ""), "") + f"{child.tag} after {case.get('time')} s:\n{(child.text or child.get('message') or '')[-8000:]}\n"
    return said


def when(line: str) -> float | None:
    m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d+)?Z", line)
    return datetime.fromisoformat(m.group(1) + "+00:00").timestamp() + float(m.group(2) or 0) if m else None


def odd(call: dict) -> bool:
    return (call.get("exit") != 0 or not call.get("out") or not call.get("in") or call.get("first_out", 0) > SLOW or bool(call.get("stderr"))
            or not call.get("reader_ended", True) or any(k.endswith("_error") for k in call))


def main(trace: Path, temp: Path) -> None:
    said = failures(temp)
    records = {p: lines_of(p) for p in sorted(trace.glob("*.jsonl"))}
    ended = [r for rs in records.values() for r in rs if r["what"] == "ended"]
    began = sum(r["what"] == "began" for rs in records.values() for r in rs)
    print(f"containers: {len(records)}; calls begun: {began}; ended: {len(ended)}; exit codes: {dict(collections.Counter(str(r.get('exit')) for r in ended))}")
    took = sorted(r["first_out"] for r in ended if "first_out" in r)
    if took:
        print(f"first byte back after: median {took[len(took) // 2]} s, 99% {took[int(len(took) * 0.99)]} s, most {took[-1]} s")
    strange = [r for r in ended if odd(r)]
    print(f"calls that were odd (an exit code, an error line, nothing carried one way, or over {SLOW:g} s): {len(strange)}")
    for r in strange[:60]:
        print("   ", json.dumps(r)[:1500])
    for path, rs in records.items():
        whats = collections.Counter(r["what"] for r in rs)
        if whats["began"] != whats["ended"] or whats["container ended"] != 1 or whats["not started"]:
            print("   not whole:", path.name, dict(whats))
    print(f"tests that failed in the container: {sorted(said) or 'none'}")
    events = lines_of(trace / "events.txt")
    engine = (trace / "engine.txt").read_text(encoding="utf-8", errors="replace").splitlines() if (trace / "engine.txt").exists() else []
    print(f"docker events kept: {len(events)}; engine log lines: {len(engine)}")
    for test, reason in said.items():
        print(f"\n======== {test}\n{reason}")
        for path, rs in records.items():
            if not rs or rs[0].get("test") != test:
                continue
            start, stop = rs[0]["at"] - 1, rs[-1]["at"] + 1
            name = next((r["container"] for r in rs if r.get("container")), "")
            print(f"-------- {path.name}: container {name}, {start:.3f} to {stop:.3f}")
            for r in rs[-MOST_LINES:]:
                looked = r.get("out") if r["what"] == "looked" else None
                print(f"  {r['at'] - start - 1:9.3f}", json.dumps({k: v for k, v in r.items() if k not in ("at", "test") and not (looked and k == "out")}))
                if looked:
                    print("\n".join("            | " + x for x in looked.splitlines()))
            lab = path.with_name(path.name[: -len(".jsonl")] + ".lab.err")
            if lab.exists():
                print("-------- the lab's own standard error, and its stacks if it was asked")
                print(lab.read_text(encoding="utf-8", errors="replace")[-12000:])
            print("-------- docker events of those seconds")
            near = [e for e in events if start <= e.get("timeNano", 0) / 1e9 <= stop]
            for e in near[-MOST_LINES:]:
                about = e.get("Actor", {}).get("Attributes", {})
                print(f"  {e['timeNano'] / 1e9 - start - 1:9.3f} {e.get('Type')} {str(e.get('Action')).split(':')[0]} {about.get('name', '')} exec {str(about.get('execID', ''))[:12]} exit {about.get('exitCode', '')}")
            print("-------- the engine's log of those seconds, then its last lines")
            print("\n".join("  " + x[:600] for x in engine if (at := when(x)) is not None and start <= at <= stop))
            print("  ...\n" + "\n".join("  " + x[:600] for x in engine[-40:]))


if __name__ == "__main__":
    try:
        main(Path(sys.argv[1]), Path(sys.argv[2]))
    except Exception:  # the records are kept beside this whatever it could not read
        traceback.print_exc()
