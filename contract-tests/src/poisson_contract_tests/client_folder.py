"""The folder the client's way in loads (LOADER.md, "The client's way in"), and how one is made.

The change attribution client's tests hand a backend's loader a small folder of their own layout:
the files of `loader.CLIENT_FILES`. `client_fixture/` in this package is one such folder, with the
same layout and made-up values. `build` copies it with other caps, another alert setting, further
ledger lines or another project name, as the client's own `make_fixture` does: a different cap is a
different folder. `ClientFolder` reads one: it is what the loader checks compare a backend to.

Nothing here is the contract's fixture (`fixture/`, FIXTURE.md), and no contract test reads it.
"""

from __future__ import annotations

import json
import shutil
import tomllib
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Sequence

from .fixture import parse_utc
from .loader import CLIENT_CLOCK, CLIENT_FILES

SOURCE = Path(__file__).resolve().parent / "client_fixture"
#: When a further ledger line of `build(ledger=...)` is timed: within the clock's month, before its start.
LINE_AT = "2026-11-12T10:00:00Z"


def build(dest: Path, *, change_cap: str | None = "23.00", tenant_cap: str | None = "500.00",
          sweep_cap: str | None = "200.00", lease_hours: int = 12, alerts: Sequence[str] = ("change",),
          ledger: Sequence[tuple[str, str]] = (), project: str | None = None) -> Path:
    """Make the folder at `dest` and return it: these caps (None: not set), this lease term, this
    alert setting, these further ledger lines (`(run, cost_usd)`) and, when given, another name for
    its one project."""
    dest = Path(dest)
    shutil.copytree(SOURCE, dest)
    settings = json.loads((dest / "change" / "settings.json").read_text("utf-8"))
    settings["lease_hours"] = lease_hours
    if project is not None:
        (dest / "repo" / "poisson.toml").write_text(f'[system]\nname = "{project}"\n', "utf-8")
        settings["project"] = project
    (dest / "change" / "settings.json").write_text(json.dumps(settings, indent=2) + "\n", "utf-8")
    lines = ["# The caps of the one tenant, in US dollars, as text. A cap left out is not set.", ""]
    if tenant_cap is not None:
        lines += ["[tenant]", f'cap_usd = "{tenant_cap}"', ""]
    if sweep_cap is not None:
        lines += ["[setup]", f'sweep_cap_usd = "{sweep_cap}"', ""]
    lines += ["[triggers.change]"]
    if change_cap is not None:
        lines += [f'cap_usd = "{change_cap}"']
    lines += [f"lease_hours = {lease_hours}", ""]
    (dest / "caps.toml").write_text("\n".join(lines), "utf-8")
    (dest / "alerts.toml").write_text(f"on_triggers = {json.dumps(list(alerts))}\n", "utf-8")
    with (dest / "ledger.jsonl").open("a", encoding="utf-8") as fh:
        for run, cost in ledger:
            fh.write(json.dumps({"ts": LINE_AT, "run": run, "model": "made-up-small", "cost_usd": cost}) + "\n")
    return dest


class ClientFolder:
    """A folder of the client's layout, read."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        missing = [rel for rel in CLIENT_FILES if not (self.folder / rel).is_file()]
        assert not missing, f"{self.folder} is not a folder of the client's layout: it lacks {missing}"
        self.install: str = (self.folder / "install").read_text("utf-8").strip()
        self.project: str = tomllib.loads((self.folder / "repo" / "poisson.toml").read_text("utf-8"))["system"]["name"]
        self.now: datetime = parse_utc(CLIENT_CLOCK)
        self.caps: dict = tomllib.loads((self.folder / "caps.toml").read_text("utf-8"))
        self.alerts: list[str] = list(tomllib.loads((self.folder / "alerts.toml").read_text("utf-8")).get("on_triggers", []))
        self.settings: dict = json.loads((self.folder / "change" / "settings.json").read_text("utf-8"))
        self.clones: list[dict] = json.loads((self.folder / "change" / "clones.json").read_text("utf-8"))

    @property
    def ledger(self) -> list[dict]:
        return [json.loads(line) for line in (self.folder / "ledger.jsonl").read_text("utf-8").splitlines() if line.strip()]

    def cap(self, which: str) -> Decimal | None:
        """`tenant`, `sweep_cap` or `change`, or None where the folder sets none."""
        found: Any = {"tenant": self.caps.get("tenant", {}).get("cap_usd"),
                      "sweep_cap": self.caps.get("setup", {}).get("sweep_cap_usd"),
                      "change": self.caps.get("triggers", {}).get("change", {}).get("cap_usd")}[which]
        return Decimal(found) if found is not None else None

    @property
    def lease_hours(self) -> int:
        return int(self.caps.get("triggers", {}).get("change", {}).get("lease_hours", self.settings.get("lease_hours") or 12))

    def ledger_total(self) -> Decimal:
        """Every line of the folder's ledger: all are timed within the clock's calendar month."""
        return sum((Decimal(line["cost_usd"]) for line in self.ledger), Decimal(0))

    def tenant_left(self) -> Decimal | None:
        caps = [c for c in (self.cap("tenant"), self.cap("sweep_cap")) if c is not None]
        return max(min(caps) - self.ledger_total(), Decimal(0)) if caps else None
