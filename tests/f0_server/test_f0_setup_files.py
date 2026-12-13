"""What setup (F9) asks of the local server, beyond the frozen tests of this folder, which are
left as they are.

1. Two more kinds of file beside a system's registration: `.poisson/lab/basis.json` and
   `.poisson/lab/accepted.toml`. O12 writes both, after the setup file's rename, and each is one
   of the loader's listed kinds (F0.20, LT11).
2. O8 is allowed from the `mcp` client; O11, O12, O14 and O15 stay `not_allowed` to it (OT22).
3. A plan reads its cap from `[cap] usd`. `[sweep] cap_usd` does not count as a cap, so a file
   that holds only that has none.
4. O10 takes a system that is not yet registered: the text is checked against the name given.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
from pathlib import Path

from f0_support import Lab, q


def _plain_cap(text: str, cap: str) -> str:
    """The fixture's setup file with its cap given by `[cap] usd` alone, set to `cap`.

    The fixture's file (poisson-contract-tests 1.1.7 and later) already gives its cap as
    `[cap] usd`, so that table is taken out before it is written again, and any `cap_usd` line goes."""
    kept = re.sub(r"\n\[cap\]\nusd = [^\n]*\n", "\n", text)
    lines = [line for line in kept.splitlines(keepends=True) if not line.strip().startswith("cap_usd")]
    return "".join(lines).rstrip("\n") + f"\n\n[cap]\nusd = {cap}\n"


def _sweep_cap(text: str, cap: str) -> str:
    """The fixture's setup file with its cap given by `[sweep] cap_usd` alone, as the file before
    1.1.7 gave it: no `[cap]` table."""
    kept, taken = re.subn(r"\n\[cap\]\nusd = [^\n]*\n", "\n", text)
    assert taken == 1, "the fixture's file gives no [cap] usd"
    kept, put = re.subn(r"(\[sweep\]\n(?:[^\[\n][^\n]*\n)*)", lambda m: m.group(1) + f'cap_usd = "{cap}"\n', kept, count=1)
    assert put == 1, "the fixture's file has no [sweep] table"
    return kept


# ---------------------------------------------------------------- 1. the two new file kinds


def test_o12_writes_the_basis_and_the_accepted_text_after_the_setup_file(lab: Lab) -> None:
    text = lab.fx.setup_text + "\n# accepted again\n"
    lab.api.put(f"/systems/{lab.s}/setup", {"text": text}).must_be(200)
    own = lab.folder / ".poisson" / "lab"
    assert (own / "accepted.toml").read_text(encoding="utf-8") == text
    basis = json.loads((own / "basis.json").read_text(encoding="utf-8"))
    assert basis["schema"] == "poisson.lab.basis/1" and isinstance(basis["keys"], dict)
    assert os.stat(lab.folder / "poisson.toml").st_mtime_ns <= os.stat(own / "basis.json").st_mtime_ns


def test_the_two_new_files_are_listed_kinds_of_the_registration(lab: Lab) -> None:
    lab.api.put(f"/systems/{lab.s}/setup", {"text": lab.fx.setup_text}).must_be(200)
    patterns = lab.backend.written["registration"]
    for name in ("basis.json", "accepted.toml"):
        rel = (lab.folder / ".poisson" / "lab" / name).relative_to(lab.root).as_posix()
        assert (lab.root / rel).is_file(), rel
        assert any(fnmatch.fnmatch(rel, p) for p in patterns), f"{rel} is in no listed kind: {patterns}"
        assert any(p.endswith(f".poisson/lab/{name}") for p in patterns), patterns


# ---------------------------------------------------------------- 2. O8 from the mcp client


def test_o8_is_allowed_from_the_mcp_client(lab: Lab) -> None:
    second = lab.root / "second"
    mcp = lab.api.with_(client="mcp")
    made = mcp.post("/systems", {"dir": str(second)})
    assert made.status == 201, made.text
    assert (lab.home / "systems" / f"{made.json['name']}.json").is_file()
    assert not (second / ".poisson" / "lab" / "registration.json").exists(), "registering accepted something"


def test_the_other_writes_stay_not_allowed_from_the_mcp_client(labs) -> None:
    lab = labs("setup_pending")
    mcp = lab.api.with_(client="mcp")
    change = lab.api.items(f"/systems/{lab.s}/setup/changes")[0]
    for reply in (mcp.post(f"/systems/{lab.s}/setup/proposals"),
                  mcp.call("PUT", f"/systems/{lab.s}/setup", json_body={"text": lab.fx.setup_text}),
                  mcp.post(f"/systems/{lab.s}/setup/changes/{q(change['name'])}/accept"),
                  mcp.post(f"/systems/{lab.s}/setup/changes/{q(change['name'])}/skip")):
        assert reply.status == 403 and reply.json["error"] == "not_allowed", reply.text


# ---------------------------------------------------------------- 3. the cap from [cap] usd


def test_a_plan_reads_its_cap_from_cap_usd(lab: Lab) -> None:
    text = _plain_cap(lab.fx.setup_text, "7.50")
    assert "cap_usd" not in text
    lab.api.put(f"/systems/{lab.s}/setup", {"text": text}).must_be(200)
    plan = lab.api.post(f"/systems/{lab.s}/plans", {"kind": "smoke"}).must_be(201).json
    assert plan["cap_usd"] == "7.50"
    assert (plan.get("not_ready") or {}).get("reason") != "setup_unaccepted", plan.get("not_ready")


def test_a_file_that_holds_its_cap_only_as_sweep_cap_usd_has_no_cap(lab: Lab) -> None:
    """Accepting a file runs the loader check the setup check runs,
    and the loader has never read `[sweep] cap_usd`, so such a file is no longer accepted through
    `PUT .../setup`. One already on disk and accepted as it stands, as an earlier accept left it
    (laid with its registration's digest), now counts as having no cap: the plan has none and is
    not ready, `no_cap`, so approve asks for `[cap] usd`, and no run is refused later by the
    loader."""
    import hashlib

    text = _sweep_cap(lab.fx.setup_text, "60.00")
    assert "[cap]" not in text and 'cap_usd = "60.00"' in text
    refused = lab.api.put(f"/systems/{lab.s}/setup", {"text": text})
    assert refused.status == 400 and refused.json["reason"] == "invalid_setup", refused.json
    (lab.folder / "poisson.toml").write_text(text, encoding="utf-8")
    registration = lab.folder / ".poisson" / "lab" / "registration.json"
    record = json.loads(registration.read_text(encoding="utf-8"))
    record.update(setup_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(), accepted_at="2026-11-21T00:00:00Z")
    registration.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    held = lab.api.get(f"/systems/{lab.s}/setup").must_be(200).json
    assert held["parsed"]["cap"]["cap_usd"] is None, held["parsed"]["cap"]
    plan = lab.api.post(f"/systems/{lab.s}/plans", {"kind": "smoke"}).must_be(201).json
    assert plan["cap_usd"] is None and plan["ready"] is False, (plan["cap_usd"], plan["ready"])
    assert plan["not_ready"]["reason"] == "no_cap", plan["not_ready"]
    assert plan["not_ready"]["next"] == f"poisson approve {plan['name']}", plan["not_ready"]


def test_a_cap_usd_that_is_no_amount_is_a_problem(lab: Lab) -> None:
    text = _plain_cap(lab.fx.setup_text, "0")
    problems = lab.api.post("/setup/check", {"system": lab.fx.system, "text": text}).must_be(200).json["problems"]
    assert [p["key"] for p in problems] == ["cap.usd"], problems


# ---------------------------------------------------------------- 4. O10 on a folder not yet registered


def test_o10_checks_a_text_for_a_system_not_yet_registered(lab: Lab) -> None:
    """The check holds a text to the loader a run uses, so the text is
    a whole setup file: the fixture's, its system renamed `not-yet` throughout, not its
    `[system]` alone."""
    text = lab.fx.setup_text.replace(lab.fx.system, "not-yet")
    assert text.count('name = "not-yet"') == 1 and lab.fx.system not in text
    reply = lab.api.post("/setup/check", {"system": "not-yet", "text": text}).must_be(200).json
    assert reply["problems"] == [], reply
    other = lab.api.post("/setup/check", {"system": "not-yet", "text": text.replace('name = "not-yet"', 'name = "elsewhere"', 1)}).must_be(200).json
    # The whole file names its agent's table as the system is, so that table is named too.
    assert [p["key"] for p in other["problems"]] == ["system.name", "depends.not-yet"], other
    assert not (lab.home / "systems" / "not-yet.json").exists(), "a check registered the system"


def test_o10_still_refuses_a_name_that_is_no_system_name(lab: Lab) -> None:
    reply = lab.api.post("/setup/check", {"system": "Not A Name", "text": '[system]\nname = "x"\n'})
    assert reply.status == 404, reply.text
