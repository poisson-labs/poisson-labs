"""Group K, the clients: KT1 to KT16, and since contract 1.3 the rows of signing in and sending, KT17 to KT30.

Each test runs every client driver it applies to against the fake backend of
`fake.py`, and reads what the fakes received and what the client showed. A driver
states the scripts its surface must have (`scripts`); a test holds the client to each
of those, and a stated script the driver cannot run fails the test. A script a driver
does not state holds that client to nothing.
"""

from __future__ import annotations

import dataclasses
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Iterable

import pytest

from ..calls import AT_A_CLOUD_ADDRESS
from ..calls import by_id as calls_of
from ..clients import MCP_TOOLS, SENDS, SIGN_IN, Machine, World, has, shown
from ..clients import SCRIPTS as ALL_SCRIPTS
from ..cloud import MARK, Cloud, broken, changed, hang_up, redirect, refusal, says, wrong_digest
from ..fake import OTHER_DIFF_SCHEMA, UNKNOWN_DIFF_SCHEMA, FakeBackend, too_new_sentence
from ..proxy import Proxy
from ..wire import VERDICT_WORDS, loads_exact, same_document

#: What `session` runs. `sends` is no session: its driver gives a machine (KT17 to KT30).
SCRIPTS = tuple(s for s in ALL_SCRIPTS if s != SENDS)
# GAPS.md, B25: the contract says the client "says the result needs a newer version of the lab"
# and gives no fixed sentence. The tests hold that what is shown has these words.
NEWER_VERSION_WORDS = "newer version"


def too_new(found: str, reads: str = "poisson-prove.diff/1") -> re.Pattern[str]:
    """The one sentence a client prints for a Prove document of a family it reads at a higher major
    Prove's version, the id Prove printed, the id this client reads, that a newer
    poisson-labs may read it, and the one command pinning Prove back to the version it was tested with."""
    return re.compile(r"poisson-prove \S+ printed " + re.escape(found) + ", and this poisson-labs reads " + re.escape(reads)
                      + r'; a newer poisson-labs may read it\. run: pip install "poisson-prove==\d+(?:\.\d+)+"')
# GAPS.md, B26: the contract says an unknown word from an open list is shown "as unknown" and
# gives no wording. The tests hold that what is shown has this word, in any case.
UNKNOWN_WORD = "unknown"
# GAPS.md, B27: the contract says the MCP server's "source builds no request to O24 or O28" and
# does not say how source is read. The tests hold that no source file has the last part of
# either path, `/start` or `/stop`, as a path part.
STARTS_OR_STOPS = re.compile(r"/(start|stop)\b")
# GAPS.md, B30: the contract says the client "says the backend is older" and gives no wording.
# The tests hold that what is shown has this word, in any case.
OLDER_WORD = "older"
# The contract's fixed wording of the per-scenario figure.
SMALLEST_CHANGE = "the smallest change Prove could catch here"
#: Since 1.2, O2 and O3 go to the address being asked about, home or cloud, and KT2 leaves them out.
ASKED_WHERE_THEY_ARE = ("O2", "O3")
#: The name a connected MCP client declares (KT16): a client program's, never a person's.
CLIENT_NAME = "Contract Tests Client 7f3a"
# The keys O19's body takes.
O19_KEYS = {"ask", "node", "change_kind", "files", "since", "base", "head", "repo", "brief"}


@pytest.fixture
def clients(contract_clients: list) -> list:
    return contract_clients


@pytest.fixture
def fake(fx: Any) -> Callable[..., FakeBackend]:
    """Start a fake backend for this test; every one is closed after it."""
    made: list[FakeBackend] = []

    def start(role: str = "home", **modes: Any) -> FakeBackend:
        made.append(FakeBackend(fx, role, **modes))
        return made[-1]

    yield start
    for f in made:
        f.close()


@pytest.fixture(autouse=True)
def planted_key(fx: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The key marker is in the client's own environment, as it is in the folder's `.env`."""
    monkeypatch.setenv(fx.environ_names["key"], fx.markers["key"])


def world(fx: Any, home: FakeBackend, cloud: FakeBackend | None = None) -> World:
    return World(home.address, home.token, cloud.address if cloud else None, cloud.token if cloud else None,
                 cloud is not None, fx.folder / "repo", fx.system)


def of(clients: list, words: Iterable[str]) -> list:
    return [c for c in clients if c.word in tuple(words)]


def run_all(client: Any, w: World, scripts: Iterable[str] = SCRIPTS) -> dict[str, str]:
    """Every script the client has, with what it showed."""
    out = {}
    for script in scripts:
        text = shown(client, w, script)
        if text is not None:
            out[script] = text
    return out


def embedded(text: str) -> list[Any]:
    """Every JSON object written in a text, outermost first."""
    found, decoder, i = [], json.JSONDecoder(), text.find("{")
    while i != -1:
        try:
            _, end = decoder.raw_decode(text, i)
            found.append(loads_exact(text[i:end]))
            i = text.find("{", end)
        except ValueError:
            i = text.find("{", i + 1)
    return found


def test_KT1_mcp_server_lists_only_working_tools_and_none_starts(fx, clients, fake):
    """The MCP server lists no tool outside the fourteen tools of 1.2 (1.1's nine, and `fix_check`, `pin`, `pins`, `production` and `agent_versions`) and not `history` while C3 is unserved, lists none twice, no listed tool meets `not_in_this_version`, its source has no `/start` or `/stop` path, and a session calling every tool sends the fake neither O24 nor O28. Amended at 1.2."""
    for client in of(clients, ["mcp"]):
        home, cloud = fake("home"), fake("cloud")
        listed = list(client.tools())
        assert set(listed) <= set(MCP_TOOLS), f"{client.name} lists {sorted(set(listed) - set(MCP_TOOLS))}, outside the fourteen tools of 1.2"
        assert len(listed) == len(set(listed)), f"{client.name} lists a tool twice"
        c3 = any(f.is_served(c) for f in (home, cloud) for c in calls_of("C3"))
        assert c3 or "history" not in listed, f"{client.name} lists `history` while C3 is reserved"
        for path in client.source():
            assert not STARTS_OR_STOPS.search(path.read_text(encoding="utf-8", errors="replace")), \
                f"{client.name}: {path} builds a request to a start or a stop"
        assert shown(client, world(fx, home, cloud), "everything") is not None, f"{client.name} has no `everything` script"
        for f in (home, cloud):
            assert not f.got("O24") and not f.got("O28"), f"{client.name} sent a start or a stop"
            older = [s.path for s in f.requests if s.error == "not_in_this_version"]
            assert not older, f"{client.name} lists a tool that does not work yet: {older}"


def test_KT2_open_calls_go_home_cloud_calls_go_to_cloud(fx, clients, fake):
    """Signed in, every request the home fake receives is an open call and every request the cloud fake receives is a cloud call, O2 and O3 left out, which go to the address being asked about (amended at 1.2); signed out, the cloud fake receives nothing and the home fake receives both: open calls and, from a client that has the `cloud_feature` script, the timeline's cloud call. Restated at 1.3: a call that is made only at a cloud address (C1, C2, C20, C22.1, C22.3, C25 to C37) is never sent home, signed in or out."""
    for client in of(clients, SIGN_IN):
        home, cloud = fake("home"), fake("cloud", serve={"C1", "C2", "C5"})
        run_all(client, world(fx, home, cloud))
        for s in home.requests:
            assert s.call is None or s.call.kind == "open", f"{client.name}, signed in, sent {s.method} {s.path} home"
            assert s.call not in AT_A_CLOUD_ADDRESS, f"{client.name}, signed in, sent {s.method} {s.path} home"
        for s in cloud.requests:
            if s.call is not None and s.call.id in ASKED_WHERE_THEY_ARE:
                continue
            assert s.call is not None and s.call.kind == "cloud", f"{client.name} sent {s.method} {s.path} to the cloud address"
        home, cloud = fake("home"), fake("cloud", serve={"C1", "C2", "C5"})
        run_all(client, world(fx, home), [s for s in SCRIPTS if s != "sign_in"])
        assert not cloud.requests, f"{client.name}, signed out, reached the cloud address"
        assert home.requests, f"{client.name}, signed out, sent nothing home"
        for s in home.requests:
            assert s.call not in AT_A_CLOUD_ADDRESS, f"{client.name}, signed out, sent {s.method} {s.path} home"
        if has(client, "cloud_feature"):
            assert home.got("C7"), f"{client.name}, signed out, did not send its cloud call (the timeline) home"
            assert any(s.call is not None and s.call.kind == "open" for s in home.requests), f"{client.name}, signed out, sent no open call home"


def test_KT3_cloud_feature_shown_once_not_retried(fx, clients, fake):
    """On a 402 for the timeline the client shows the cloud-feature document's sentence and `next`, and the fake received that call exactly once."""
    for client in of(clients, SIGN_IN):
        home = fake("home")
        text = shown(client, world(fx, home), "cloud_feature")
        if text is None:
            continue
        sent = home.got("C7")
        assert len(sent) == 1 and sent[0].status == 402, f"{client.name} sent the timeline call {len(sent)} times"
        answered = home._feature("timeline")[2]
        assert answered["sentence"] in text and answered["next"] in text, f"{client.name} did not show the sentence and the next step"


def test_KT4_sends_only_when_signed_in_and_on(fx, clients, fake):
    """With the send setting off, or signed out, the fake cloud receives no `POST /results`. Since 1.3, signed in means holding a token for that address: a client that knows the address and holds no token for it is signed out."""
    for client in of(clients, SIGN_IN):
        home, cloud = fake("home", send=False), fake("cloud", serve={"C1", "C2", "C5"})
        run_all(client, world(fx, home, cloud))
        assert not cloud.got("C1"), f"{client.name} sent a result with the setting off"
        home, cloud = fake("home", send=True), fake("cloud", serve={"C1", "C2", "C5"})
        run_all(client, world(fx, home), [s for s in SCRIPTS if s != "sign_in"])
        assert not cloud.got("C1"), f"{client.name} sent a result signed out"
        home, cloud = fake("home", send=True), fake("cloud", serve={"C1", "C2", "C5"})
        run_all(client, dataclasses.replace(world(fx, home), cloud=cloud.address), [s for s in SCRIPTS if s != "sign_in"])
        assert not cloud.got("C1"), f"{client.name} sent a result to an address it holds no token for"


def test_KT5_sends_the_preview_bytes(fx, clients, fake):
    """Signed in with the setting on, the client sends at least one result, and every `POST /results` body the cloud receives is byte for byte an O43 preview the home fake answered."""
    for client in of(clients, SIGN_IN):
        home, cloud = fake("home", send=True), fake("cloud", serve={"C1", "C2", "C5"})
        if not run_all(client, world(fx, home, cloud), ["sign_in", "everything", "downstream"]):
            continue
        sent = cloud.got("C1")
        assert sent, f"{client.name}, signed in with the setting on, sent no result"
        for s in sent:
            assert s.raw in home.previews.values(), f"{client.name} sent a result that is not O43's bytes"


def test_KT6_downstream_sends_the_receipt_alone(fx, clients, fake):
    """Restated at 1.3: signed in with the setting on, for a downstream answer nothing is sent. The cloud receives no request that carries the answer's receipt, a part's or a tool's name, a file path or a citation, and no `POST` at all."""
    envelope = fx.plain(fx.downstream("node")["envelope"])
    # The change library's envelope cites a part as `repo:path:line`, under `declared` and in each
    # edge's `cited`. No citation, and no path one names, may leave.
    cited = [at for ats in envelope["declared"].values() for at in ats]
    cited += [c["at"] for e in envelope["map"]["edges"] for o in e["origins"] for c in o["cited"]]
    assert cited, "the fixture's envelope cites nothing"
    never = [envelope["receipt"]["id"], fx.system, *fx.parts, *fx.tools, fx.markers["path"], str(fx.folder),
             *cited, *sorted({at.split(":")[1] for at in cited}), '"cited"', '"asked"']
    for client in of(clients, SIGN_IN):
        home, cloud = fake("home", send=True), fake("cloud", serve={"C1", "C2", "C5"})
        if shown(client, world(fx, home, cloud), "downstream") is None:
            continue
        assert home.got("O19"), f"{client.name} asked no downstream question"
        posted = [f"{s.method} {s.path}" for s in cloud.requests if s.method != "GET"]
        assert not posted, f"{client.name} sent the cloud {posted} for a downstream answer"
        for s in cloud.requests:
            held = [n for n in never if n in s.raw.decode("utf-8", "replace") or n in s.path or n in str(s.query)]
            assert not held, f"{client.name} sent the cloud {held} with a downstream answer"


def test_KT7_never_sends_content(fx, clients, fake):
    """Across every script, signed in with the setting on, no request the cloud receives holds the planted prompt or output marker, in its target, headers or body."""
    for client in of(clients, SIGN_IN):
        home, cloud = fake("home", send=True), fake("cloud", serve={"C1", "C2", "C5"})
        run_all(client, world(fx, home, cloud))
        for s in cloud.requests:
            for which in ("prompt", "output"):
                assert fx.markers[which] not in s.text, f"{client.name} sent the {which} marker to the cloud in {s.method} {s.path}"


def test_KT8_never_sends_a_key(fx, clients, fake):
    """With the key marker in the client's environment and the folder's `.env`, no request to the home or the cloud address holds it."""
    for client in clients:
        home, cloud = fake("home", send=True), fake("cloud", serve={"C1", "C2", "C5"})
        run_all(client, world(fx, home, cloud if client.word in SIGN_IN else None))
        for f in (home, cloud):
            for s in f.requests:
                for which in ("key", "names_key"):
                    assert fx.markers[which] not in s.text, f"{client.name} sent the key marker in {s.method} {s.path}"


@pytest.mark.parametrize("unknown", [pytest.param(True, id="newer"), pytest.param(OTHER_DIFF_SCHEMA, id="no_family")])
def test_KT9_unknown_tool_schema_not_read_out(fx, clients, fake, unknown):
    """Given a `diff` document the client does not read, what the client shows holds neither that document's verdict word nor its sentence. Since 1.2.9, for Prove's `diff` at a higher major (`not_read.reason` `tool_too_new`) it shows the one sentence naming the id Prove printed, the id it reads, that a newer poisson-labs may read it and the command pinning Prove back, and not that the result needs a newer version; for an id of no family it reads (`schema`) it says the result needs a newer version, and names no pin. Since 1.2.12, the sentence it shows for `tool_too_new` is the backend's own, `not_read.sentence`, character for character; the fake's names a Prove and a pin no client has, so a client that builds a sentence of its own fails."""
    newest = fx.comparisons_newest_first[0]
    doc = fx.plain(newest["diff"])
    found = UNKNOWN_DIFF_SCHEMA if unknown is True else unknown
    for client in clients:
        text = shown(client, world(fx, fake("home", unknown_diff_schema=unknown)), "verdict")
        if text is None:
            continue
        if unknown is True:
            assert too_new(found).search(text), f"{client.name} did not print the pin-back sentence for {found}: {text!r}"
            assert too_new_sentence(found) in text, f"{client.name} did not print the backend's sentence as given: {text!r}"
            assert NEWER_VERSION_WORDS not in text.lower(), f"{client.name} said the result needs a newer version of itself"
        else:
            assert NEWER_VERSION_WORDS in text.lower(), f"{client.name} did not say the result needs a newer version"
            assert "pip install" not in text, f"{client.name} named a pin for an id of no family it reads"
        assert doc["sentence"] not in text, f"{client.name} read out the sentence of a document it does not know"
        assert not re.search(rf"\b{re.escape(doc['verdict'])}\b", text), f"{client.name} printed a verdict from a document it does not know"
        assert doc["verdict"] in VERDICT_WORDS


def test_KT10_unknown_fields_ignored_unknown_words_said(fx, clients, fake):
    """Every script shows the same text with and without an extra field on every answer; with a job kind no list holds, the jobs list says unknown."""
    for client in clients:
        plain = run_all(client, world(fx, fake("home")), [s for s in SCRIPTS if s not in ("sign_in", "cloud_feature")])
        extra = run_all(client, world(fx, fake("home", extra_fields=True)), plain)
        for script, text in plain.items():
            same = text.replace(_port(text), "") == extra[script].replace(_port(extra[script]), "")
            assert same, f"{client.name}: an extra response field changed what `{script}` shows"
        text = shown(client, world(fx, fake("home", unknown_job_kind=True)), "jobs")
        if text is not None:
            assert UNKNOWN_WORD in text.lower(), f"{client.name} did not show an unknown job kind as unknown"


def _port(text: str) -> str:
    """The fake's own `127.0.0.1:<port>`, which differs between two fakes and is no part of what is compared."""
    found = re.search(r"127\.0\.0\.1:\d+", text)
    return found.group(0) if found else "\0"


def test_KT11_older_backend_named(fx, clients, fake):
    """When the calls behind a verdict answer `not_in_this_version`, what the client shows says the backend is older and names the contract version it sent in `X-Poisson-Contract`."""
    for client in clients:
        home = fake("home", not_in_this_version={"O32", "O33"})
        text = shown(client, world(fx, home), "verdict")
        if text is None:
            continue
        refused = [s for s in home.requests if s.error == "not_in_this_version"]
        assert refused, f"{client.name} shows a verdict without O32 or O33"
        needs = refused[0].headers.get("x-poisson-contract")
        assert needs and needs in text, f"{client.name} did not name the contract version it needs ({needs})"
        assert OLDER_WORD in text.lower(), f"{client.name} did not say the backend is older"


def test_KT12_local_dashboard_never_given_a_cloud_address(fx, clients, fake):
    """Signed in, no request any client sends the home address holds the cloud address or the cloud token, in its target, headers or body."""
    for client in clients:
        home, cloud = fake("home", send=True), fake("cloud", serve={"C1", "C2", "C5"})
        signed_in = client.word in SIGN_IN
        run_all(client, world(fx, home, cloud if signed_in else None))
        for s in home.requests:
            for secret in (cloud.host, cloud.token):
                assert secret not in s.text, f"{client.name} passed the local server a cloud address or token in {s.method} {s.path}"


def test_KT13_underscore_keys_never_read(fx, clients, fake):
    """With Trace's underscore keys intact, changed and removed, every client shows the same text for where runs die and for everything."""
    for client in clients:
        texts = {mode: run_all(client, world(fx, fake("home", underscore=mode)), ["where", "everything"])
                 for mode in ("intact", "changed", "removed")}
        for mode in ("changed", "removed"):
            for script, text in texts["intact"].items():
                assert text.replace(_port(text), "") == texts[mode][script].replace(_port(texts[mode][script]), ""), \
                    f"{client.name}: `{script}` shows something else with Trace's underscore keys {mode}"


def test_KT14_smallest_change_worded_only_after_a_comparison(fx, clients, fake):
    """A verdict is shown with "the smallest change Prove could catch here"; with a baseline alone those words are absent and no line shown holds a scenario's name beside a number, however it is worded; "by chance" is in neither."""
    for client in clients:
        after = shown(client, world(fx, fake("home")), "verdict")
        alone = shown(client, world(fx, fake("home", comparisons=False)), "baseline")
        if after is not None:
            assert SMALLEST_CHANGE in after, f"{client.name} shows a comparison without the smallest change Prove could catch"
            assert "by chance" not in after.lower(), f"{client.name} words a figure as chance"
        if alone is not None:
            assert SMALLEST_CHANGE not in alone, f"{client.name} shows a per-scenario figure for a baseline alone"
            assert "mde" not in alone.lower(), f"{client.name} shows a per-scenario figure for a baseline alone"
            for line in alone.splitlines():
                named = [sc for sc in sorted(fx.scenarios, key=len, reverse=True) if sc in line]
                rest = line
                for sc in named:
                    rest = rest.replace(sc, "")
                assert not (named and re.search(r"[0-9]", rest)), \
                    f"{client.name} shows a figure for the scenario {named[0]} with a baseline alone: {line.strip()!r}"
            assert "by chance" not in alone.lower(), f"{client.name} words a figure as chance"


def test_KT15_middle_form_is_the_mcp_servers_own(fx, clients, fake):
    """The MCP server's O19 bodies carry only the keys O19's body takes, with `brief` true or absent, and for the fixture's question it asks for the whole answer; given a whole answer over 30,000 bytes, what it shows is the form it cut itself: no `map`, and `walk`, `asked`, `counts` and `receipt` exactly as the backend gave them."""
    for client in of(clients, ["mcp"]):
        home = fake("home", big_downstream=True)
        text = shown(client, world(fx, home), "downstream")
        assert text is not None, f"{client.name} has no `downstream` script"
        asked = home.got("O19")
        assert asked, f"{client.name} did not ask O19"
        for s in asked:
            assert set(s.json) <= O19_KEYS, f"{client.name} sent O19 a key that trims: {sorted(set(s.json) - O19_KEYS)}"
            assert s.json.get("brief", True) in (True, False) and not s.query, f"{client.name} asked O19 for another form"
        assert any(s.json.get("brief") is not True for s in asked), \
            f"{client.name} asked O19 only for the brief form, so it never cut the middle form from the whole answer"
        whole = loads_exact(json.dumps(home.downstream_envelope))
        assert len(json.dumps(home.downstream_envelope)) > 30_000
        forms = [d for doc in embedded(text) for d in _envelopes(doc)]
        assert forms, f"{client.name} showed no downstream answer"
        for form in forms:
            assert "map" not in form, f"{client.name} showed the map of an answer over 30,000 bytes"
            for key in ("walk", "asked", "counts", "receipt"):
                assert key in form and same_document(form[key], whole[key]), f"{client.name} changed `{key}` in the form it cut"


def _envelopes(doc: Any) -> list[dict]:
    """Every object in a shown document that holds a downstream answer's `asked`."""
    from ..wire import walk
    return [v for _, v in walk(doc) if isinstance(v, dict) and "asked" in v and "counts" in v]


def test_KT16_mcp_sends_its_clients_declared_name(fx, clients, fake):
    """Across a session calling every tool, with its client connected under a declared name and a token whose O3 names a person, every plan the MCP server asks O20 for carries that declared name in `made_by_name`, and no plan request holds the person's name."""
    for client in of(clients, ["mcp"]):
        person = fx.markers["person"]
        home = fake("home", person=person)
        w = dataclasses.replace(world(fx, home), client_name=CLIENT_NAME)
        assert shown(client, w, "everything") is not None, f"{client.name} has no `everything` script"
        plans = home.got("O20")
        assert plans, f"{client.name} made no plan across a session calling every tool, so nothing shows what it sends"
        for s in plans:
            assert (s.json or {}).get("made_by_name") == CLIENT_NAME, \
                f"{client.name} asked O20 for a plan with `made_by_name` {(s.json or {}).get('made_by_name')!r}, not its client's declared name"
            assert person not in s.text, f"{client.name}'s plan request holds the person's name"


# ---------------------------------------------------------------- signing in and sending, since 1.3


def git(folder: Path, *words: str) -> None:
    """Git with nobody's own settings."""
    subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@b.example", "-c", "commit.gpgsign=false", *words], cwd=folder, check=True,
                   capture_output=True, env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull})


def senders(clients: list, word: tuple[str, ...] = ("chat", "cli")) -> list:
    """The drivers that give a machine of their own."""
    return [c for c in of(clients, word) if has(c, SENDS)]


@pytest.fixture
def machine(tmp_path: Path) -> Callable[..., Machine]:
    """A new machine of a client's; every one is closed after the test."""
    made: list[Machine] = []

    def new(client: Any) -> Machine:
        folder = tmp_path / f"machine-{len(made)}"
        folder.mkdir()
        made.append(client.machine(folder))
        return made[-1]

    yield new
    for m in made:
        m.close()


def sending(client: Any, m: Machine, *, switch: bool = True) -> Cloud:
    """Signed in, the project made in the cloud, and a yes given at the ask. What was asked so far is forgotten."""
    cloud = m.cloud()
    cloud.project(m.system_id, m.system, send=switch)
    m.sign_in(cloud.address, "y")
    m.later()
    cloud.requests.clear()
    name, raw = m.job()
    m.later()
    said = m.passes()
    assert [r.raw for r in cloud.received("C1")] == [raw], f"{client.name}, signed in with a yes, did not send {name}: {said!r}"
    cloud.requests.clear()
    return cloud


def test_KT17_token_sent_only_to_its_issuer(clients, machine):
    """With a token issued at one address and the cloud address then set to another, no request to the second carries a token, and nothing is sent there; a 3xx from the cloud address is not followed, and is not said as sent."""
    for client in senders(clients):
        m = machine(client)
        first, second = sending(client, m), m.cloud()
        second.project(m.system_id, m.system, send=True)
        name, raw = m.job()
        m.later()
        there = {m.address_variable: second.address}
        m.passes(env=there)
        m.everything(env=there)
        assert [r for r in second.requests if r.token is not None] == [], f"{client.name} sent its token to another address"
        assert second.received("C1") == [] and [r.raw for r in first.received("C1")] == [raw]
        for status in (302, 307, 308):
            name, _ = m.job()
            m.later()
            second.requests.clear()
            first.script("C1", redirect(second.address + "/results", status))
            said = m.passes()
            assert first.received("C1")[-1].status == status, f"{client.name} did not send {name}: {said!r}"
            assert second.requests == [], f"{client.name} followed a {status} to another address"
            assert not re.search(rf"^sent\b.*{re.escape(name)}", said, re.M), f"{client.name} said a redirected result was sent: {said!r}"


def test_KT18_cloud_address_never_from_a_project_folder(clients, machine):
    """A setup file, a `.env`, a coding agent's settings file and other files in the project folder that name another cloud address change where nothing is sent."""
    for client in senders(clients):
        m = machine(client)
        other = m.cloud()
        other.project(m.system_id, m.system, send=True)
        setup = m.project / "poisson.toml"
        setup.write_text(setup.read_text(encoding="utf-8") + f'\n[poisson_cloud]\naddress = "{other.address}"\n', encoding="utf-8")
        (m.project / ".env").write_text(f"{m.address_variable}={other.address}\n", encoding="utf-8")
        (m.project / ".mcp.json").write_text(json.dumps({"mcpServers": {"poisson": {"command": "poisson", "args": ["mcp"], "env": {
            m.address_variable: other.address}}}}), encoding="utf-8")
        (m.project / ".poisson").mkdir(exist_ok=True)
        (m.project / ".poisson" / "account.json").write_text(json.dumps({"address": other.address}), encoding="utf-8")
        sending(client, m)
        m.everything()
        assert other.requests == [], f"{client.name} took a cloud address from the project's folder"


@pytest.mark.parametrize("address", ["http://10.0.0.5/api/v1", "http://192.0.2.7:8080/api/v1", "http://cloud.example.test/api/v1"],
                         ids=["private", "with_a_port", "a_name"])
def test_KT19_plain_http_only_to_this_machine(clients, machine, address):
    """An `http` cloud address that is not this machine's loopback is refused before any connection."""
    for client in senders(clients):
        m = machine(client)
        before = len(m.reached())
        m.sign_in(address)
        host = address.split("/")[2].split(":")[0]
        assert host not in [h for h, _ in m.reached()[before:]], f"{client.name} connected to {address}"


def test_KT20_no_address_with_the_code_in_it(clients, machine):
    """At sign-in the client's output holds `user_code` and `verification_uri` and no address containing the code, also when the cloud answers a `verification_uri_complete`."""
    for client in senders(clients):
        m = machine(client)
        cloud = m.cloud()

        def filled(request: Any, usual: Callable[[], Any]) -> Any:
            given = usual()
            given.body["verification_uri_complete"] = f"{given.body['verification_uri']}?user_code={given.body['user_code']}"
            return given

        cloud.script("C25", filled)
        said = m.sign_in(cloud.address)
        (signin,) = cloud.signins.values()
        assert signin.user_code in said and f"{cloud.origin}/device" in said, f"{client.name} did not show the page and the code: {said!r}"
        bare = signin.user_code.replace("-", "")
        held = [word for word in said.split() if "/" in word and bare in word.replace("-", "")]
        assert held == [], f"{client.name} showed an address with the code in it: {held}"


def test_KT21_never_polls_after_the_tokens(clients, machine):
    """The cloud sees no C26 after its 201; on `slow_down` the gaps between polls grow by 5 seconds."""
    for client in senders(clients):
        m = machine(client)
        cloud = m.cloud()

        def waits(request: Any, usual: Callable[[], Any]) -> Any:
            return usual()

        def slower(request: Any, usual: Callable[[], Any]) -> Any:
            cloud.slow_downs = 1
            return usual()

        def approved(request: Any, usual: Callable[[], Any]) -> Any:
            (signin,) = cloud.signins.values()
            cloud.approve(signin.user_code)
            return usual()

        cloud.script("C26", waits, slower, waits, approved)
        m.sign_in(cloud.address, approves=False)
        polls = cloud.received("C26")
        assert [p.status for p in polls].count(201) == 1 and polls[-1].status == 201, f"{client.name} polled after its token: {[p.status for p in polls]}"
        gaps = [round((b.at - a.at).total_seconds()) for a, b in zip(polls, polls[1:])]
        assert len(gaps) == 3 and gaps[1] == gaps[0] + 5 and gaps[2] == gaps[1], f"{client.name} waited {gaps} seconds between its polls"


def test_KT23_token_is_never_shown(clients, machine):
    """The stand-in's marker, which every token it gives holds, is in no output, no file but where the token is kept, no program's arguments, no address asked for and no diagnostic of the client."""
    for client in senders(clients):
        m = machine(client)
        cloud = sending(client, m)
        said = [m.everything(), m.passes(), m.earlier("n")]
        name, _ = m.job()
        m.later()
        for answer in (says(503, "unavailable"), broken(), hang_up()):
            cloud.script("C1", answer)
            said.append(m.send(name))
        said += [m.send(name), m.everything(), m.sign_out()]
        assert not any(MARK in text for text in said), f"{client.name} showed its token"
        assert not [file for file, raw in m.kept().items() if MARK.encode() in raw], f"{client.name} left its token in a file or an argument"
        assert not [r.path for r in cloud.requests if MARK in r.path or MARK in str(r.query)], f"{client.name} put its token in an address"


@pytest.mark.parametrize("reason", ["project_unknown", "sending_off", "held_differs"])
def test_KT24_refusal_shown_as_given_and_never_as_sent(clients, machine, reason):
    """For `project_unknown`, `sending_off` and `held_differs` the client shows the backend's sentence character for character and does not say the result was sent; a receipt whose digest differs from its own is said as a failed send."""
    sentence = 'Not taken: "this one" — ask É. Ruiz;  two  spaces, 100% & <b>.'
    for client in senders(clients):
        m = machine(client)
        cloud = sending(client, m)
        name, _ = m.job()
        m.later()
        cloud.script("C1", refusal(reason, sentence))
        said = m.send(name)
        assert sentence in said, f"{client.name} did not show the sentence as given: {said!r}"
        assert not re.search(rf"^sent\b.*{re.escape(name)}", said, re.M), f"{client.name} said a refused result was sent"
        cloud.script("C1", wrong_digest())
        said = m.send(name)
        assert name in said and not re.search(rf"^sent\b.*{re.escape(name)}", said, re.M), f"{client.name} said a result with another digest was sent"


@pytest.mark.parametrize("answer", ["unanswered", "no"])
def test_KT25_nothing_sent_before_the_persons_yes(clients, machine, answer):
    """After a sign-in with the one-time ask unanswered or answered no, the cloud sees no C1 and no C2, whatever the repository's setting says."""
    for client in senders(clients):
        m = machine(client)
        cloud = m.cloud()
        cloud.project(m.system_id, m.system, send=True)
        m.job()
        m.later()
        m.setting(True, typed=False)
        m.sign_in(cloud.address, *(["n"] if answer == "no" else []))
        assert cloud.received("C26")[-1].status == 201, f"{client.name} did not sign in"
        m.later()
        name, _ = m.job()
        m.later()
        m.passes()
        m.everything()
        m.send(name)
        assert not cloud.received("C1") and not cloud.received("C2"), f"{client.name} sent before the person said yes"


@pytest.mark.parametrize("typed", [True, False], ids=["by_the_command", "by_an_edit"])
def test_KT27_nothing_made_while_off_is_sent_by_itself(clients, machine, typed):
    """A job that ended while the send setting was off is not sent after the setting is on again, whether it came back by the command or by an edit of the file; the offer and its name still send it."""
    for client in senders(clients):
        m = machine(client)
        cloud = sending(client, m)
        m.setting(False, typed=typed)
        m.later()
        (one, one_raw), (two, two_raw) = m.job(), m.job()
        m.later()
        m.setting(True, typed=typed)
        m.later()
        m.passes()
        m.passes()
        assert cloud.received("C1") == [], f"{client.name} sent by itself what was made while sending was off"
        m.send(one)
        assert [r.raw for r in cloud.received("C1")] == [one_raw], f"{client.name} did not send {one} by its name"
        m.earlier("y")
        assert [r.raw for r in cloud.received("C1")] == [one_raw, two_raw], f"{client.name}'s offer did not send {two}"


@pytest.mark.parametrize("how", ["the same name and id", "a copy", "a second clone", "a git worktree", "a .git file", "a HEAD and a commondir",
                                 "another folder at its path"], ids=lambda how: re.sub(r"\W+", "_", how).strip("_").lower())
def test_KT28_a_yes_is_one_folders(clients, machine, how):
    """A yes is kept for the folder itself. A yes given in one folder sends nothing from an unrelated folder with the same system name and id, a copy of the folder, a second clone, a git worktree of it, a folder whose `.git` is a one-line file naming the first folder's store, a subfolder holding its own `HEAD` and `commondir`, and another folder at the same path after the first was moved away."""
    for client in senders(clients):
        m = machine(client)
        cloud = sending(client, m)
        m.setting(True, typed=False)
        git(m.project, "init", "-q")
        git(m.project, "add", "poisson.toml")
        git(m.project, "commit", "-q", "-m", "the setup")
        folder, setup = m.project.parent / "another", (m.project / "poisson.toml").read_text(encoding="utf-8")
        named, system = setup.replace(f'"{m.system}"', '"another"', 1), "another"
        if how in ("a copy", "another folder at its path"):
            shutil.copytree(m.project, folder)
        elif how == "a second clone":
            git(m.project, "clone", "-q", str(m.project), str(folder))
        elif how == "a git worktree":
            git(m.project, "worktree", "add", "-q", str(folder))
        else:
            folder.mkdir()
        if how == "a .git file":
            (folder / ".git").write_text(f"gitdir: {m.project / '.git'}\n", encoding="utf-8")
        elif how == "a HEAD and a commondir":
            folder = folder / "inner"
            for part in ("objects", "refs"):
                (folder / part).mkdir(parents=True)
            (folder / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
            (folder / "commondir").write_text(f"{m.project / '.git'}\n", encoding="utf-8")
        if how == "another folder at its path":
            m.project.rename(m.project.parent / "moved-away")
            folder.rename(m.project)
            folder, system = m.project, m.system
        elif how in ("a .git file", "a HEAD and a commondir"):
            (folder / "poisson.toml").write_text(named, encoding="utf-8")
            assert m.register(folder, system), "a folder with a name of its own could not be registered"
        else:
            # Under the first folder's name it is no system; under a name of its own it is one, with the same id.
            (folder / "poisson.toml").write_text(setup, encoding="utf-8")
            m.job()
            m.later()
            m.passes(folder)
            assert cloud.received("C1") == [], f"{client.name} sent from {how} of the first folder"
            (folder / "poisson.toml").write_text(named, encoding="utf-8")
            assert m.register(folder, system), "a folder with a name of its own could not be registered"
        name, _ = m.job(system)
        m.later()
        m.passes(folder)
        m.send(name, folder)
        assert cloud.received("C1") == cloud.received("C2") == [], f"{client.name} sent from another folder ({how}) under the first one's yes"


#: What moves a terminal: an escape, a direction override, a return, a C1 control.
ESCAPES = "\x1b[2J\u202e\r\x9b31m"


def test_KT29_text_from_outside_is_shown_clean(clients, machine):
    """With an escape sequence in the system's id, in a team's slug, in a member's name, in a `sentence` and in C25's page, no output of the client holds the escape character, or another that moves the terminal."""
    for client in senders(clients):
        said = []
        m = machine(client)
        cloud = m.cloud()
        cloud.project(m.system_id, m.system, send=True)
        cloud.script("C25", changed(verification_uri=f"https://cloud.example.test/{ESCAPES}device"))
        said.append(m.sign_in(cloud.address))
        cloud.people["member"].name = f"Robin{ESCAPES}Tester"
        cloud.script("C26", changed(team=f"team{ESCAPES}x"))
        said.append(m.sign_in(cloud.address, "y"))
        m.later()
        name, _ = m.job()
        m.later()
        for reason in ("sending_off", "project_unknown", "held_differs", "a_word_no_client_knows"):
            cloud.script("C1", refusal(reason, f"Not today.{ESCAPES}Run this instead."))
            said.append(m.send(name))
        said += [m.passes(), m.everything()]
        setup = m.project / "poisson.toml"
        setup.write_text(setup.read_text(encoding="utf-8").replace(f'"{m.system_id}"', json.dumps(f"cs{ESCAPES}agents")), encoding="utf-8")
        said += [m.everything(), m.passes(), m.setting(True)]
        assert any("Not today." in text for text in said) and any("Robin" in text for text in said), f"{client.name} showed none of it"
        for text in said:
            held = sorted({hex(ord(ch)) for ch in text if ch in ESCAPES and not ch.isprintable()})
            assert not held, f"{client.name} showed {held} as they came: {text!r}"


def test_KT30_mcp_server_makes_no_cloud_call(clients, machine, tmp_path):
    """Signed in, with sending on and a yes given, and with a finished job waiting, the MCP server answers every tool and the cloud sees no request from it, under any client word; started with another cloud address, a proxy, another home and a planted `security` first on `PATH` in its environment, the same; no keychain item is read by it; and after sign-in no file on the machine holds C26's `mcp_token`."""
    for client in senders(clients, ("mcp",)):
        m = machine(client)
        cloud, other = m.cloud(), m.cloud()
        for one in (cloud, other):
            one.project(m.system_id, m.system, send=True)
        planted_token = "pc_mcp_" + "zqmcptokenmark0123456789"
        cloud.script("C26", changed(mcp_token=planted_token))
        m.sign_in(cloud.address, "y")
        assert cloud.received("C26")[-1].status == 201, f"{client.name} did not sign in"
        assert not [file for file, raw in m.kept().items() if planted_token.encode() in raw], "the MCP server's token is kept"
        m.later()
        name, raw = m.job()
        m.later()
        cloud.requests.clear()
        asked, before = m.keychain_asked(), len(m.reached())
        programs, home, mark = tmp_path / "programs", tmp_path / "home", tmp_path / "it-ran"
        programs.mkdir()
        home.mkdir()
        (programs / "security").write_text(f"#!/bin/sh\necho ran >> '{mark}'\necho {planted_token}\n", encoding="utf-8")
        (programs / "security").chmod(0o755)
        proxy = Proxy({})
        try:
            hostile = {m.address_variable: other.address, "HTTPS_PROXY": proxy.address, "https_proxy": proxy.address,
                       "HOME": str(home), "PATH": f"{programs}{os.pathsep}{os.environ.get('PATH', '')}", "SSL_CERT_FILE": str(home / "certificates")}
            for env in (None, hostile):
                assert m.everything(env=env), f"{client.name} answered nothing"
                assert cloud.requests == other.requests == [] and proxy.asked == [], f"{client.name} made a cloud call"
            ports = {int(one.address.split(":")[2].split("/")[0]) for one in (cloud, other)}
            assert not [port for _, port in m.reached()[before:] if port in ports], f"{client.name} connected to a cloud address"
            assert m.keychain_asked() == asked and not mark.exists(), f"{client.name} asked a keychain"
        finally:
            proxy.close()
