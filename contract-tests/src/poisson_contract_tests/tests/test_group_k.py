"""Group K, the clients (contract 1.1): KT1 to KT15.

Each test runs every client driver it applies to against the fake backend of
`fake.py`, and reads what the fakes received and what the client showed. A driver
states the scripts its surface must have (`scripts`); a test holds the client to each
of those, and a stated script the driver cannot run fails the test. A script a driver
does not state holds that client to nothing.
"""

from __future__ import annotations

import dataclasses
import json
import re
from typing import Any, Callable, Iterable

import pytest

from ..calls import by_id as calls_of
from ..clients import MCP_TOOLS, SCRIPTS, SIGN_IN, World, has, shown
from ..fake import OTHER_DIFF_SCHEMA, UNKNOWN_DIFF_SCHEMA, FakeBackend, too_new_sentence
from ..wire import VERDICT_WORDS, loads_exact, same_document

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
    """Signed in, every request the home fake receives is an open call and every request the cloud fake receives is a cloud call, O2 and O3 left out, which go to the address being asked about (amended at 1.2); signed out, the cloud fake receives nothing and the home fake receives both: open calls and, from a client that has the `cloud_feature` script, the timeline's cloud call."""
    for client in of(clients, SIGN_IN):
        home, cloud = fake("home"), fake("cloud", serve={"C1", "C2", "C5"})
        run_all(client, world(fx, home, cloud))
        for s in home.requests:
            assert s.call is None or s.call.kind == "open", f"{client.name}, signed in, sent {s.method} {s.path} home"
        for s in cloud.requests:
            if s.call is not None and s.call.id in ASKED_WHERE_THEY_ARE:
                continue
            assert s.call is not None and s.call.kind == "cloud", f"{client.name} sent {s.method} {s.path} to the cloud address"
        home, cloud = fake("home"), fake("cloud", serve={"C1", "C2", "C5"})
        run_all(client, world(fx, home), [s for s in SCRIPTS if s != "sign_in"])
        assert not cloud.requests, f"{client.name}, signed out, reached the cloud address"
        assert home.requests, f"{client.name}, signed out, sent nothing home"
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
    """With the send setting off, or signed out, the fake cloud receives no `POST /results`."""
    for client in of(clients, SIGN_IN):
        home, cloud = fake("home", send=False), fake("cloud", serve={"C1", "C2", "C5"})
        run_all(client, world(fx, home, cloud))
        assert not cloud.got("C1"), f"{client.name} sent a result with the setting off"
        home, cloud = fake("home", send=True), fake("cloud", serve={"C1", "C2", "C5"})
        run_all(client, world(fx, home), [s for s in SCRIPTS if s != "sign_in"])
        assert not cloud.got("C1"), f"{client.name} sent a result signed out"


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
    """For a downstream answer the cloud receives the fixture's walk receipt, and nothing it receives holds the system's or a part's name, a tool's name, a file path or a citation."""
    envelope = fx.plain(fx.downstream("node")["envelope"])
    # The receipt has a key of its own named `walk` (the walk's id), so the envelope's `walk` is looked
    # for by what it holds, its parts' names and its citations, and not by that key's name.
    assert "walk" in envelope["receipt"]
    # The change library's envelope cites a part as `repo:path:line`, under `declared` and in each
    # edge's `cited`. No citation, and no path one names, may leave.
    cited = [at for ats in envelope["declared"].values() for at in ats]
    cited += [c["at"] for e in envelope["map"]["edges"] for o in e["origins"] for c in o["cited"]]
    assert cited, "the fixture's envelope cites nothing"
    never = [fx.system, *fx.parts, *fx.tools, fx.markers["path"], str(fx.folder),
             *cited, *sorted({at.split(":")[1] for at in cited}), '"cited"', '"asked"']
    for client in of(clients, SIGN_IN):
        home, cloud = fake("home", send=True), fake("cloud", serve={"C1", "C2", "C5"})
        if shown(client, world(fx, home, cloud), "downstream") is None:
            continue
        carried = [s for s in cloud.requests if s.raw and envelope["receipt"]["id"] in s.text]
        assert carried, f"{client.name} sent the cloud no receipt for its downstream answer"
        for s in carried:
            body = s.json
            receipt = body.get("receipt") if isinstance(body, dict) else None
            assert receipt == envelope["receipt"], f"{client.name} sent a receipt that is not the envelope's"
            if s.call is not None and s.call.id == "C5":
                assert set(body) == {"receipt"}, f"{client.name} sent C5 the keys {sorted(body)}"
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
