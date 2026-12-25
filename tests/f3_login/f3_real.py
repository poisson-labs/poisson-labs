"""The lab's real local server beside a machine of the tests of signing in, with the helpers the local
server's own tests have for it (`tests/f0_server`)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "f0_server"))

from f0_support import Lab, run_to_end  # noqa: E402
from f3_support import Box, StandIn  # noqa: E402


class Real:
    """The real local server on the contract's fixture, telling the time by the tests' clock, and the
    commands typed in its system's folder."""

    def __init__(self, box: Box) -> None:
        self.box = box
        self.lab = Lab(box.root / "real", measured_at=box.clock.now())
        self.lab.backend.clock = box.clock.now
        self.lab.backend.restart()
        self.found()
        setup = json.loads(json.dumps(self.lab.api.get(f"/systems/{self.lab.s}").must_be(200).json))
        self.name = self.lab.fx.system
        self.id = setup.get("system_id") or self.setup_id()

    def found(self) -> None:
        """What `poisson up` writes for its clients to find it by. The address file is as old as the tests'
        clock says: a client takes the server for this home's where it started before that."""
        for name, text in {"service.address": self.lab.backend.address, "service.token": self.lab.backend.token, "install": self.install}.items():
            (self.lab.home / name).write_text(text + "\n", encoding="utf-8")
        written = self.box.clock.now().timestamp() + 1
        os.utime(self.lab.home / "service.address", (written, written))

    @property
    def install(self) -> str:
        return (self.lab.home / "install").read_text(encoding="utf-8").strip()

    def setup_id(self) -> str:
        import tomllib

        return tomllib.loads((self.lab.folder / "poisson.toml").read_text(encoding="utf-8"))["system"]["id"]

    @property
    def env(self) -> dict[str, str]:
        return {"POISSON_LAB_HOME": str(self.lab.home), self.lab.fx.environ_names["names_key"]: self.lab.fx.markers["names_key"]}

    def typed(self, *args: str, typed: tuple[str, ...] = ()) -> Any:
        return self.box.at_terminal(*args, typed=typed, cwd=self.lab.folder, env=self.env)

    def turned_on(self, cloud: StandIn) -> None:
        cloud.project(self.id, self.name, send=True)
        self.box.signed_in(cloud, cwd=self.lab.folder, env=self.env)
        self.box.clock.advance(5)
        ran = self.typed("cloud", "send", "on")
        assert ran.code == 0, ran.out
        self.box.clock.advance(5)
        cloud.requests.clear()

    def job(self, name: str) -> dict[str, Any]:
        return self.lab.api.get(f"/jobs/{name}").must_be(200).json

    def record(self, name: str) -> bytes:
        return self.lab.api.get(f"/results/{self.job(name)['record']['id']}/preview", query={"system": self.name}).must_be(200).raw


def ran(real: Real, kind: str = "baseline") -> str:
    """A job of this kind, run to its end now."""
    return run_to_end(real.lab.api, real.lab.fx, kind)[1]["name"]
