"""The keyless demo's two-sided recording: an internal job kind of the local server,
`demo_recording`.

It records the airline agent at its source commit (`base`) and with the one planted change
(`change`), on one Prove salt, through the lab's own harness and gateway, sealed as the fix job
seals its sides; replays them at $0; has Prove compare them; and writes the `demo.json` the demo
wheel ships. The recording is paid once and then shipped, so the module's job is to make those
runs faithfully, refuse to make them twice, and say what they were. Nothing about the result is the
lab's: the verdict, the counts and the limit are Prove's.

    make_plan(lab, req, slug, folder, spec)   the plan for `kind: "demo_recording"`, nothing started
    run(worker, name, held)                   the `demo_recording` job, in the server's one job thread
    write_demo(folder, …)                     `demo.json`, written from the job's documents and read back
    check_demo(folder)                        what of a job's `demo.json` does not hold of its documents

    python -m poisson_labs.demo_recording plan <folder> …     asks the running server for a plan
    python -m poisson_labs.demo_recording status <job>        says how a job of the kind ended

A person starts a plan with `poisson approve NAME` and `y`. The kind is the lab's internal tool:
it is refused to the `mcp` and `action` clients, and no tool, chat command, page or `poisson` word
names it.

Importing this module starts nothing: no thread, no socket, no file, no tool.
"""

from __future__ import annotations

from ._job import run
from ._manifest import check_demo, write_demo
from ._plan import FIELDS, KIND, make_plan, revised

__all__ = ["FIELDS", "KIND", "check_demo", "make_plan", "revised", "run", "write_demo"]
