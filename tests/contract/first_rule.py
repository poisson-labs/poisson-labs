"""A fixture's setup file with the outcomes and the rule `poisson init` starts one with."""

from __future__ import annotations

import hashlib
import json
import tomllib
from pathlib import Path

import lab_hosts

from poisson_labs import _first_rule as first


def outcomes(phrase: str = "") -> tuple[str, str]:
    """The outcome that is a success under that start, and one that is not."""
    held = tomllib.loads(first.begun("[outcomes]\n", phrase))["outcomes"]
    return held["success"], held["failure"][0]


def write(folder: Path, phrase: str = "") -> Path:
    """Put that block in the place of the file's own. With no phrase any answer at all is a success."""
    file = Path(folder) / "poisson.toml"
    whole, kept = [], True
    for line in file.read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            kept = line.strip("[] ").split()[0] not in ("outcomes", "rule")
        if kept:
            whole.append(line)
    file.write_text("\n".join(whole) + "\n\n" + first.begun("[outcomes]\n", phrase) + "\n", encoding="utf-8")
    return file


def lay(home: Path, folder: Path, phrase: str = "") -> None:
    """Write it, and accept the file as a person would."""
    file = write(folder, phrase)
    registration = Path(folder) / ".poisson" / "lab" / "registration.json"
    accepted = json.loads(registration.read_text(encoding="utf-8"))
    accepted["setup_sha256"] = hashlib.sha256(file.read_bytes()).hexdigest()
    registration.write_text(json.dumps(accepted, indent=2) + "\n", encoding="utf-8")
    lab_hosts.accept(home, folder)
