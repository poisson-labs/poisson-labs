"""The planted checks: for each test the contract-tests fix changed, a wrong behaviour the test as
it stood passed and the test as it stands fails.

Each `Proof` names the problem it proves fixed, a test, a loader of the throwaway backend and a
*plant* (`proof_backend.plants`). It states what the old test and the new test must each say of it:

  wrong   the plant is a wrong behaviour:   old `passed`, new `failed`
  right   the plant is a right behaviour the old test refused: old `failed`, new `passed`
  wait    the plant is a backend that does not serve something yet: old `failed`, new `skipped`
  added   the plant is a wrong behaviour and the test is new: old has no such test (`unknown`),
          new `failed`
  check   the plant is a wrong behaviour the new test fails; the test as it stood is not judged
          (it failed the throwaway backend for another reason, or passed)
  kept    the plant is a right behaviour both tests take: old `passed`, new `passed`

With no plant the new test must pass: `good()` lists one such run for every test proved.

    python harness/prove.py --old <a checkout of the package before the fix>/contract-tests

runs both sides and prints the table. `test_proofs.py` runs the new side alone, in the harness's
own tests, where no older checkout is at hand.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass, replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
NEW = HERE.parent / "src"


@dataclass(frozen=True)
class Proof:
    finding: str            #: the row's label: problem numbers, a version or a short label
    test: str               #: the contract test's id, for example OT50
    plant: str = ""         #: the plant's name, or names joined by a comma; empty: the backend as it should be
    what: str = ""          #: the planted behaviour, in words
    kind: str = "wrong"     #: wrong, right or wait (see above)
    loader: str = "proof_backend:local"
    client: str = ""        #: a client driver, for group K
    serve: str = ""         #: PCT_SERVE: the cloud calls a full backend says it serves; empty: all it has
    env: tuple = ()         #: further variables, as (name, value) pairs
    plugin: str = ""        #: a pytest plugin of the harness that stands for something of the machine's, not the backend's

    @property
    def old(self) -> str | None:
        return {"wrong": "passed", "right": "failed", "wait": "failed", "good": "passed", "added": "unknown", "check": None, "kept": "passed"}[self.kind]

    @property
    def new(self) -> str:
        return {"wrong": "failed", "right": "passed", "wait": "skipped", "good": "passed", "added": "failed", "check": "failed", "kept": "passed"}[self.kind]


def W(finding, test, plant, what, **kw) -> Proof:
    return Proof(str(finding), test, plant, what, "wrong", **kw)


def R(finding, test, plant, what, **kw) -> Proof:
    return Proof(str(finding), test, plant, what, "right", **kw)


TWO = {"loader": "proof_backend:two_tenants"}

OPEN_AND_LOCAL = [
    # ---- problem 1: O45 answers 201
    W(1, "LT10", "o45_200", "O45 answers 200, not 201"),
    W(1, "LT12", "o45_200", "O45 answers 200, not 201"),
    W(1, "LT15", "o45_200", "O45 answers 200, not 201"),
    # ---- problem 4: under `keyed`, `runs[].where` is null
    W(4, "OT87", "keyed_sends_where", "under `keyed` the preview still carries Trace's `where` document, with no tool's name in it"),
    # ---- problem 8: only `schema`'s place is fixed
    R(8, "OT7", "shuffle_keys", "every object's keys in another order, `schema` first"),
    R(8, "OT9", "shuffle_keys", "every object's keys in another order, `schema` first"),
    R(8, "OT11", "shuffle_keys", "every object's keys in another order, `schema` first"),
    R(8, "OT27", "shuffle_keys", "every object's keys in another order, `schema` first"),
    R(8, "LT2", "shuffle_keys", "every object's keys in another order, `schema` first"),
    R(8, "LT4", "shuffle_keys", "every object's keys in another order, `schema` first"),
    # ---- problem 9: a later minor passes; `max_bytes` is null where a call has no limit
    R(9, "OT3", "contract_1_4", "the backend says contract 1.4"),
    W(9, "OT3", "max_bytes_everywhere", "every call states a `max_bytes`, C1's and C22.15's limit or not"),
    # ---- problem 10: a short page, and a field that moves between walks
    R(10, "OT15", "short_pages,live_age", "pages of one at limit 2, and O6's latest comparison with an age in milliseconds"),
    # ---- problem 11: OT46 waits on `tools`
    Proof("11", "OT46", "no_trace_tools", "`tools` does not name Trace's two ids yet", "wait"),
    # ---- problem 13: a link to a Poisson page is not a cloud address
    R(13, "LT9", "dash_links_cloud", "the dashboard's page links to the Poisson Cloud web app"),
    # ---- problem 15: failures counted exactly
    W(15, "OT34", "one_failure_counted", "one failure is counted apart and the other is given a declared outcome"),
    # ---- problem 16: wording
    W(16, "OT70", "never_words", "the backend never words a sentence"),
    W(16, "OT70", "checks_numbers_only", "the wording check looks at numbers and not at verdict words"),
    W(16, "OT70", "checks_words_only", "the wording check looks at verdict words and not at numbers"),
    # ---- problem 17: O14 writes exactly its hunk
    W(17, "OT56", "accept_writes_half", "O14 writes the first line of the hunk and not the second"),
    # ---- problem 18: the log is oldest first
    W(18, "OT33", "log_newest_first", "O27 gives the newest line first"),
    # ---- problem 19: the key's value is somewhere to be found
    W(19, "OT26", "not_ready_echoes_env", "the `not_ready` answer quotes the folder's `.env`"),
    # ---- problem 20: `truncated` says what happened
    W(20, "OT50", "always_truncated", "`truncated` is true on every string"),
    # ---- problem 21: every creating POST needs an install
    W(21, "OT72", "install_only_o20", "only O20 refuses a call with no X-Poisson-Install"),
    # ---- problem 22: what `outbound()` gives
    W(22, "LT8", "outbound_unrecorded", "the loader's `outbound()` records nothing"),
    W(22, "LT8", "connects_poisson_as_address", "a connection is reported as an address, 203.0.113.7, not a name"),
    # ---- problem 23: LT6 on a machine with no other address
    W(23, "LT6", "", "the machine has no address but loopback, so nothing can be tried", plugin="proof_only_loopback"),
    # ---- problem 34: a field is named as a word of its own
    W(34, "OT89", "format_omits_short", "the published format leaves out `t`, `x` and `id`"),
    # ---- problem 39: another tenant's token
    W(39, "OT10", "tenant_leak", "a second tenant's token is answered the first tenant's records", **TWO),
    # ---- problem 47: the headers every call carries
    W(47, "OT7", "headers_optional", "a call with no X-Poisson-Client or X-Poisson-Contract is answered"),
    W(47, "OT74", "key_optional", "a creating POST with no Idempotency-Key makes a plan"),
    # ---- problem 48: a record made during a walk
    W(48, "OT15", "offset_cursor", "the cursor is a count of records passed, so a plan made mid-walk repeats one"),
    # ---- problem 51: the snapshot sees new files
    W(51, "OT54", "check_writes_new_file", "O10 writes the draft to a new file under `.poisson/lab/`"),
    W(51, "OT56", "o14_stray_file", "O14 also writes a new file in the system's folder"),
    # ---- problem 54: what the backend passed DWN1
    W(54, "OT61", "downstream_canned", "the downstream command is passed only the question"),
    W(54, "OT62", "downstream_canned", "the downstream command is passed the relative path as sent"),
    W(54, "LT14", "downstream_canned", "the downstream command is passed only the question"),
    # ---- problem 56: O14 and O15 are in the sweeps, and LT11's patterns are bounded
    W(56, "OT75", "o14_number_money", "O14's answer holds a `_usd` field that is a number"),
    W(56, "LT5", "o14_other_tenant", "O14's answer is a record of another tenant"),
    W(56, "LT8", "o14_connects_poisson", "O14 opens a connection to api.poisson.example"),
    W(56, "LT9", "o14_writes_cloud_address", "O14 writes a file that holds a cloud address"),
    W(56, "LT11", "o14_stray_file", "O14 writes a file of no listed kind"),
    W(56, "LT11", "wide_globs,plan_stray_file", "the loader's `jobs` pattern is `*`, and O20 writes a stray file"),
    W(56, "LT11", "plan_writes_outside_root", "O20 writes a file outside the server's root"),
    W(56, "LT13", "o14_other_install", "O14's answer carries another install"),
]

PROOFS: list[Proof] = list(OPEN_AND_LOCAL)
for _module in ("proofs_full", "proofs_clients", "proofs_additions", "proofs_local_server", "proofs_final", "proofs_real_documents", "proofs_follow_up",
                "proofs_tool_too_new", "proofs_link_and_reasons", "proofs_money_paths", "proofs_compare_not_read", "proofs_cloud", "proofs_answers", "proofs_sending"):
    try:
        PROOFS += __import__(_module).PROOFS
    except ImportError:
        pass


def good() -> list[Proof]:
    """One run of every proved test against the backend as it should be: the new test passes."""
    seen, out = set(), []
    for p in PROOFS:
        key = (p.test, p.loader, p.client, p.serve, p.env)
        if key not in seen and p.kind not in ("right", "kept") and (p.kind != "wait" or p.plant):
            seen.add(key)
            out.append(replace(p, plant="", plugin="", what="the backend as it should be", kind="good"))
    return out


def run(proof: Proof, src: Path, timeout: float = 600.0) -> tuple[str, str]:
    """Run the proof's test from the package at `src` and give (its outcome word, the report)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PCT_") and k != "POISSON_CONTRACT_LOADER"}
    env.update(PYTHONPATH=os.pathsep.join([str(src), str(HERE)]), PCT_PLANT=proof.plant, PCT_SERVE=proof.serve, **dict(proof.env))
    args = [sys.executable, "-m", "pytest", "--pyargs", "poisson_contract_tests.tests", "-p", "no:cacheprovider", "-p", "no:randomly",
            "-o", "addopts=", "--rootdir", str(src), "-c", os.devnull, "-q", "-rs", "-x", "-k", f"test_{proof.test}_"]
    args += [f"--contract-client={proof.client}", "--contract-groups=K"] if proof.client else [f"--contract-loader={proof.loader}"]
    args += ["-p", proof.plugin] if proof.plugin else []
    done = subprocess.run(args, capture_output=True, text=True, env=env, cwd=HERE, timeout=timeout)
    text = done.stdout + done.stderr
    lines = text.strip().splitlines()
    summary = lines[-1] if lines else ""
    # A test with several cases is one outcome: failed if any case failed, then passed, then skipped.
    for word in ("failed", "error", "passed", "skipped"):
        if re.search(rf"\b\d+ {word}", summary):
            return ("failed" if word == "error" else word), text
    return "unknown", text
