"""The test file of a pin: its text, its function's name and its file's name.

No text from a file reaches the test file but a scenario name that is a plain name."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
PIN_NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*-pin-([0-9]+)$")


def pin_number(pin: Mapping[str, Any]) -> int:
    """The pin's own number, from the lab's name for it (`<system>-pin-<n>`)."""
    found = PIN_NAME.match(str(pin.get("name")))
    if found is None:
        raise ValueError("a pin's name is the lab's own: <system>-pin-<n>")
    return int(found.group(1))


def function_name(pin: Mapping[str, Any]) -> str:
    """`test_` + the scenario's name lowercased with every run of characters outside
    `a` to `z` and `0` to `9` made one `_`, trimmed, cut at 60, + `_seed_<seed>`. When that
    leaves nothing, or starts with a digit, `test_pin_<n>_seed_<seed>`."""
    seed = int(pin["seed"])
    word = re.sub(r"[^a-z0-9]+", "_", str(pin.get("scenario") or "").lower()).strip("_")[:60]
    if not word or word[0].isdigit():
        return f"test_pin_{pin_number(pin)}_seed_{seed}"
    return f"test_{word}_seed_{seed}"


def file_name(pin: Mapping[str, Any]) -> str:
    return f"test_pinned_{function_name(pin).removeprefix('test_')}.py"


def scenario_shown(pin: Mapping[str, Any]) -> str:
    """The scenario's name when it is a plain name, else the first 12 of its config's hash."""
    scenario = pin.get("scenario")
    if isinstance(scenario, str) and SAFE_NAME.match(scenario):
        return scenario
    return re.sub(r"[^A-Za-z0-9]", "", str(pin.get("config_hash") or ""))[:12]


def commit_shown(pin: Mapping[str, Any]) -> str:
    recorded = pin.get("recorded") if isinstance(pin.get("recorded"), Mapping) else {}
    commit = recorded.get("commit") if isinstance(recorded.get("commit"), Mapping) else {}
    sha = commit.get("sha")
    return sha[:7] if isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{7,64}", sha) else "no commit"


def source(pin: Mapping[str, Any]) -> str:
    """The test file's text for a `pin.json` document, in its fixed shape."""
    pin_number(pin)
    name, function = str(pin["name"]), function_name(pin)
    return (f"# A pinned test made by poisson: {name}, scenario {scenario_shown(pin)}, seed {int(pin['seed'])},\n"
            f"# as it resolved on {commit_shown(pin)} with your change. It replays its recording with no network and\n"
            "# no key. If your code now asks something the recording does not hold, the test fails and cannot\n"
            "# say whether the conversation still resolves. Run /plan compare to find out what the change did;\n"
            f"# if the change is what you want, record it again after that with /plan pin {name}.\n"
            "from pathlib import Path\n"
            "\n"
            "from poisson_labs.pinned import check\n"
            "\n"
            "\n"
            f"def {function}() -> None:\n"
            f'    check(Path(__file__).parent / "pinned" / "{name}")\n')
