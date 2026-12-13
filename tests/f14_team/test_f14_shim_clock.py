"""The Prove shim (TC.21's shim half) and the clock moved three years on (TC.55's half in this
process).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import f14_support as s

YEARS_3 = 3 * 365 * 24 * 3600 + 24 * 3600


def envs(tmp: Path, systems: dict[str, Path]) -> Path:
    data = tmp / "data"
    (data / "envs").mkdir(parents=True)
    rows = []
    for slug, folder in systems.items():
        bin_dir = data / "envs" / slug / "bin"
        bin_dir.mkdir(parents=True)
        prove = bin_dir / "poisson-prove"
        prove.write_text(f"#!{sys.executable}\nimport json, os, sys\n"
                         f"print(json.dumps({{'env': {slug!r}, 'argv': sys.argv[1:], 'cwd': os.getcwd(), 'stdin': sys.stdin.read()}}))\n"
                         "sys.exit(7)\n")
        prove.chmod(0o755)
        rows.append({"folder": str(folder), "slug": slug, "env": str(data / "envs" / slug)})
    (data / "envs" / "index.json").write_text(json.dumps({"schema": s.ENVS_SCHEMA, "systems": rows}))
    return data


def test_tc21_the_shim_runs_the_systems_own_poisson_prove_in_its_folder(tmp_path: Path) -> None:
    one = s.checkout(tmp_path / "home" / "ops" / s.SYSTEM)
    two = s.checkout(tmp_path / "home" / "ops" / "shop-agent", name="shop-agent")
    data = envs(tmp_path, {s.SYSTEM: one, "shop-agent": two})
    env = {**os.environ, "POISSON_TEAM_DATA": str(data),
           "PYTHONPATH": os.pathsep.join([str(s.TEAM_SRC), str(s.SRC), os.environ.get("PYTHONPATH", "")])}
    for folder, slug in ((one, s.SYSTEM), (two, "shop-agent"), (one / "agent", s.SYSTEM)):
        done = subprocess.run([sys.executable, "-m", "poisson_team.shim", "sweep", "--json", "--name", "x y"], cwd=folder, env=env,
                              input="from stdin", capture_output=True, text=True, timeout=60)
        assert done.returncode == 7, done.stderr
        got = json.loads(done.stdout)
        assert got == {"env": slug, "argv": ["sweep", "--json", "--name", "x y"], "cwd": str(folder.resolve()), "stdin": "from stdin"} \
            or got == {"env": slug, "argv": ["sweep", "--json", "--name", "x y"], "cwd": str(folder), "stdin": "from stdin"}, got


def test_tc55_the_gate_and_f0_serve_unchanged_three_years_on_with_no_poisson_host_reached(labs: Any, teams: Any) -> None:
    lab = labs()
    lab.advance(YEARS_3)
    team = teams(lab=lab, month_cap="40.00")
    assert team.clock() - datetime(2026, 11, 16, tzinfo=UTC) > timedelta(days=3 * 365)
    c = team.signed_in()
    assert c.get(f"/{s.SYSTEM}/changes", api=False).status == 200
    plan = c.post(f"/api/v1/systems/{s.SYSTEM}/plans", json_body={"kind": "smoke", "cap_usd": "1.00"})
    assert plan.status == 201, plan
    started = c.post(f"/api/v1/plans/{plan.json['name']}/start", json_body={})
    assert started.status == 202, started
    job = s.poll(lambda: (lambda j: j if j["status"] in ("done", "failed", "stopped") else None)(
        c.get(f"/api/v1/jobs/{started.json['name']}").json), 60)
    assert job and job["status"] == "done", job
    team.lab.advance(s.SESSION_SECONDS + 60)
    assert c.get("/api/v1/systems").status == 401, "sessions still end after seven days"
    assert team.signed_in().get("/api/v1/systems").status == 200, "the passphrase has no expiry"
    reached = [h for h in lab.backend.outbound() if "poisson" in h.lower()]
    assert reached == [], f"a Poisson host was reached: {reached}"


def test_tc55_the_made_certificate_is_good_until_deploy_makes_a_new_one(made_template: Any) -> None:
    """The made certificate is checked at its renewal date (30 days before it ends), where
    re-running deploy makes a new one (test_f14_deploy's renewal test)."""
    cert = made_template() / "data" / "tls" / "cert.pem"
    end = datetime.strptime(s.openssl("x509", "-in", str(cert), "-noout", "-enddate").split("=", 1)[1].strip(), "%b %d %H:%M:%S %Y %Z")
    renewal = end.replace(tzinfo=UTC) - timedelta(days=s.RENEW_DAYS + 1)
    out = s.openssl("verify", "-attime", str(int(renewal.timestamp())), "-partial_chain", "-CAfile", str(cert), str(cert))
    assert out.strip().endswith("OK"), out
