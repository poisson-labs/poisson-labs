"""O41 words with an API model only when asked, once a record; the chat's cost line prices what
it is told.

MPT.40 to MPT.47: O41's `ask`, `offer` and `kept`; the `mcp` client gets the tool's lines
only; a failed wording is logged; the keyless demo's system calls no model. MPT.50 to MPT.52: a
URL provider's listed model is priced, and cache reads are priced at the row's cache-read rate.

The server is the contract fixture's, served in this process through its loader (F0's tests'
`Lab`), with no stand-in wording model in place: the lab's own model access (F8) reads the
choice from `$XDG_STATE_HOME/poisson-labs/model.json`, as `/model api URL MODEL` writes it, and
the URL is F8's tests' stand-in provider on loopback. No key of anyone's is read: a URL choice
names no key variable, and the one test that sets one sets a planted word.
"""

from __future__ import annotations

import importlib
import json
import os
import re
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "f8_model"))

import f8_support as f8  # noqa: E402
from f0_support import Lab  # noqa: E402

#: A model the price table has a row of (openai, 2.00 in and 10.00 out per million tokens).
LISTED = "gpt-6.2-sol"
#: A model no row of the price table names.
UNLISTED = "mpt-standin-unpriced"
#: What the stand-in model says: no number, so F5's guard lets it through whole.
SAID = "The verdict is higher."
#: A planted word in the place of a key, which no log line may repeat.
PLANTED_KEY = "MPTPLANT-not-a-key-7f3a9c1e5b"
KEY_VARIABLE = "MPT_WORDING_KEY"
MONEY = re.compile(r"^(0|[1-9][0-9]*)(\.[0-9]+)?$")


# ---------------------------------------------------------------- the lab, in API mode

def state_folder() -> Path:
    return Path(os.environ["XDG_STATE_HOME"]) / "poisson-labs"


def choose_api(url: str, model: str, key_env: str | None = None) -> None:
    """The choice `/model api URL MODEL` saves, as if made in an earlier session."""
    folder = state_folder()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / "model.json"
    path.write_text(json.dumps({"schema": "poisson.chat.model/1", "kind": "api", "provider": "url", "model": model,
                                "url": url, "key_env": key_env, "chosen_at": "2026-12-09T00:00:00Z"}), encoding="utf-8")
    path.chmod(0o600)


def worded(sentence: str = SAID, tokens: tuple[int, int] = (900, 30)) -> dict[str, Any]:
    return f8.openai_reply(json.dumps({"sentences": [sentence]}), tokens=tokens)


@pytest.fixture
def provider() -> Iterator[Any]:
    """F8's stand-in provider on loopback: chat completions, answered as the test scripts."""
    fake = f8.Fake()
    fake.script(worded())
    yield fake
    fake.close()


@pytest.fixture
def labs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    made: list[Lab] = []
    # The fixture's comparison carries Prove's whole document, longer than a WORD request may be
    # (model access's limit of 16,000 characters, and Prove's document is no list that can be
    # cut), so as built no request would leave at all. The limit is raised here so that a call
    # O41 makes reaches the stand-in and is counted.
    monkeypatch.setattr(importlib.import_module("poisson_labs.model._text"), "WORD_CHARACTERS", 1_000_000)

    def make(url: str, model: str = LISTED, key_env: str | None = None) -> Lab:
        choose_api(url, model, key_env)
        lab = Lab(tmp_path / f"lab{len(made)}", "base", wording=None)
        made.append(lab)
        # The loader puts a stand-in chooser in F8's place; here the lab's own chooser answers,
        # so O41 reaches the model the saved choice names. The loader puts its own back at close.
        chooser = importlib.import_module("poisson_labs.model")
        chooser.choose = importlib.import_module("poisson_labs.model._lab").choose
        return lab

    yield make
    for lab in reversed(made):
        lab.close()


def url_of(fake: Any) -> str:
    return f"{fake.address}/v1"


def ask_o41(api: Any, record: str, **more: Any) -> Any:
    return api.post("/wording", {"record": record, "part": "verdict", **more})


def calls(fake: Any) -> int:
    return len(fake.calls())


def read_comparisons(lab: Lab) -> list[str]:
    """The read comparisons among the ten newest, the ones the local server lists (F0.40)."""
    return [one["name"] for one in lab.fx.comparisons_newest_first[:10] if one["read"]]


# ---------------------------------------------------------------- MPT.40, MPT.41: no ask, no call; an offer

def test_mpt_40_without_ask_o41_calls_no_api_model_and_offers_one(labs: Any, provider: Any) -> None:
    """MPT.40: with an API wording model, O41 without `ask` calls
    no model; it answers the tool's lines, `sentence` `null`, and `offer` `{model, provider,
    about_usd}`, `about_usd` a money string for a model the price table lists (a URL provider's
    listed model is priced)."""
    lab = labs(url_of(provider))
    reply = ask_o41(lab.api, lab.swap["name"])
    assert calls(provider) == 0, f"O41 with no `ask` sent {calls(provider)} request(s) to the API model"
    body = reply.must_be(200).json
    assert body["lines"], "the tool's own lines are not in the answer"
    assert body["sentence"] is None
    offer = body.get("offer")
    assert isinstance(offer, dict) and set(offer) == {"model", "provider", "about_usd"}, f"offer is {offer!r}"
    assert offer["model"] == LISTED and isinstance(offer["provider"], str) and offer["provider"]
    assert isinstance(offer["about_usd"], str) and MONEY.match(offer["about_usd"]), offer
    # At the least the call's output limit at the row's output rate: 1,024 tokens at $10 a million.
    assert Decimal(offer["about_usd"]) >= Decimal("0.01"), offer


def test_mpt_41_the_offer_of_a_model_with_no_price_row_has_no_cost(labs: Any, provider: Any) -> None:
    """MPT.41: `about_usd` is `null` when the price table has no
    row for the model; the offer still names it, and no model is called."""
    lab = labs(url_of(provider), model=UNLISTED)
    reply = ask_o41(lab.api, lab.swap["name"])
    assert calls(provider) == 0, f"O41 with no `ask` sent {calls(provider)} request(s) to the API model"
    body = reply.must_be(200).json
    assert body["lines"] and body["sentence"] is None
    assert body.get("offer") == {"model": UNLISTED, "provider": body["offer"]["provider"], "about_usd": None}, body.get("offer")


# ---------------------------------------------------------------- MPT.42 to MPT.44: ask once, kept

def test_mpt_42_ask_calls_the_model_once_and_the_sentence_is_kept(labs: Any, provider: Any) -> None:
    """MPT.42: `ask: true` asks the model once; a second
    identical request, a request without `ask`, and a request after the server restarts each
    answer the kept sentence and call no model; `kept` is `true` when the answer came from what
    was kept, and `offer` is `null` once a sentence is kept."""
    lab = labs(url_of(provider))
    record = lab.swap["name"]
    first = ask_o41(lab.api, record, ask=True).must_be(200).json
    assert calls(provider) == 1, f"`ask: true` sent {calls(provider)} request(s), not one"
    assert first["sentence"] == SAID and first["checked"] is True, first
    assert first.get("kept") is False, f"a fresh wording says kept={first.get('kept')!r}"
    again = ask_o41(lab.api, record, ask=True).must_be(200).json
    assert calls(provider) == 1, "a second `ask: true` called the model again: a retry pays twice"
    assert again["sentence"] == SAID and again.get("kept") is True, again
    shown = ask_o41(lab.api, record).must_be(200).json
    assert shown["sentence"] == SAID and shown.get("kept") is True and shown.get("offer") is None, shown
    lab.backend.restart()
    after = ask_o41(lab.api, record, ask=True).must_be(200).json
    assert calls(provider) == 1, "after a restart the model was asked again: the sentence is not kept in the lab's home"
    assert after["sentence"] == SAID and after.get("kept") is True, after


def test_mpt_43_what_is_kept_is_kept_per_record(labs: Any, provider: Any) -> None:
    """MPT.43: a sentence is kept per record and part: a second
    comparison still has nothing kept (an offer, no sentence) and its own `ask` calls the model
    once more."""
    lab = labs(url_of(provider))
    names = read_comparisons(lab)
    assert len(names) >= 2, "the fixture has two comparisons that are read"
    one, other = names[0], names[1]
    ask_o41(lab.api, one, ask=True).must_be(200)
    assert calls(provider) == 1, f"`ask: true` sent {calls(provider)} request(s), not one"
    plain = ask_o41(lab.api, other).must_be(200).json
    assert calls(provider) == 1, "O41 with no `ask` on another record called the model"
    assert plain["sentence"] is None and plain.get("offer") is not None and plain.get("kept") is not True, plain
    ask_o41(lab.api, other, ask=True).must_be(200)
    assert calls(provider) == 2, "the other record's `ask` did not ask the model for its own sentence"
    ask_o41(lab.api, one, ask=True).must_be(200)
    ask_o41(lab.api, other, ask=True).must_be(200)
    assert calls(provider) == 2, "a record's kept sentence was asked for again"


def test_mpt_44_the_guards_null_is_kept_too(labs: Any, provider: Any) -> None:
    """MPT.44: what is kept is the model's answer as the guard
    left it: a sentence with a number is dropped (`sentence` `null`, `checked` `false`) and the
    model is not asked again for that record."""
    provider.script(worded("The verdict moved by 12 points."))
    lab = labs(url_of(provider))
    record = lab.swap["name"]
    first = ask_o41(lab.api, record, ask=True).must_be(200).json
    assert calls(provider) == 1, f"`ask: true` sent {calls(provider)} request(s), not one"
    assert first["sentence"] is None and first["checked"] is False, first
    again = ask_o41(lab.api, record, ask=True).must_be(200).json
    assert calls(provider) == 1, "a dropped sentence was asked for again: the guard's null is not kept"
    assert again["sentence"] is None and again.get("kept") is True and again.get("offer") is None, again


# ---------------------------------------------------------------- MPT.45: the mcp client

def test_mpt_45_the_mcp_client_gets_the_lines_only(labs: Any, provider: Any) -> None:
    """MPT.45: the `mcp` client gets the tool's lines only, in
    every mode: `sentence` `null`, `offer` `null`, and `ask: true` from `mcp` calls no model."""
    lab = labs(url_of(provider))
    mcp = lab.api.with_(client="mcp")
    record = lab.swap["name"]
    for more in ({}, {"ask": True}):
        reply = ask_o41(mcp, record, **more)
        assert calls(provider) == 0, f"O41 from the mcp client ({more or 'no ask'}) sent a request to the API model"
        body = reply.must_be(200).json
        assert body["lines"], "the mcp client was not given the tool's lines"
        assert body["sentence"] is None and body.get("offer", "missing") is None, body


# ---------------------------------------------------------------- MPT.46: a failed wording is logged

def test_mpt_46_a_wording_that_fails_is_logged_without_the_key(labs: Any, provider: Any, monkeypatch: pytest.MonkeyPatch,
                                                              capfd: pytest.CaptureFixture[str]) -> None:
    """MPT.46: a wording that fails with any exception is written
    to the local server's log with its type and message, every key's value removed, and the
    answer is the tool's lines. The log is `server.log` in the lab's home, or the server's own
    error output; either is read here."""
    monkeypatch.setenv(KEY_VARIABLE, PLANTED_KEY)
    lab = labs(url_of(provider), key_env=KEY_VARIABLE)
    api_model = importlib.import_module("poisson_labs.model._lab")._ApiModel

    def fails(self: Any, request: Any, *, cancel: Any = None) -> Any:
        raise RuntimeError(f"the provider refused the wording for key {PLANTED_KEY}")

    monkeypatch.setattr(api_model, "word", fails)
    capfd.readouterr()
    reply = ask_o41(lab.api, lab.swap["name"], ask=True)
    out, err = capfd.readouterr()
    log = lab.home / "server.log"
    logged = (log.read_text(encoding="utf-8") if log.exists() else "") + "\n" + out + "\n" + err
    lines = [line for line in logged.splitlines() if "RuntimeError" in line and "the provider refused the wording" in line]
    assert lines, "a wording that failed left no line with its type and message in the server's log (server.log or its output)"
    assert PLANTED_KEY not in logged, "the server's log repeats a key's value"
    assert any("O41" in line or "wording" in line.lower() for line in lines), lines
    body = reply.must_be(200).json
    assert body["lines"] and body["sentence"] is None, body


# ---------------------------------------------------------------- MPT.47: the keyless demo calls no model

def test_mpt_47_the_demos_system_never_calls_a_model_at_o41(labs: Any, provider: Any) -> None:
    """MPT.47: on the keyless demo's system O41 is the tool's lines, `offer` `null`, and calls
    no model, with or without `ask`, whatever `model.json` holds. The fixture's folder is made
    the demo's system by the demo's own record (`poisson_labs.demo.record_path`) naming the demo
    installed here."""
    demo = importlib.import_module("poisson_labs.demo")
    found = demo.installed()
    assert found is not None, "the keyless demo is installed in this environment"
    lab = labs(url_of(provider))
    path = demo.record_path(lab.folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": demo.RECORD_SCHEMA, "demo": found.system, "version": found.version,
                                "change_applied_at": None}) + "\n", encoding="utf-8")
    assert demo.of(lab.folder) is not None, "the fixture's folder did not become the demo's system"
    record = lab.swap["name"]
    for more in ({}, {"ask": True}):
        reply = ask_o41(lab.api, record, **more)
        assert calls(provider) == 0, f"O41 on the demo's system ({more or 'no ask'}) sent a request to a model"
        body = reply.must_be(200).json
        assert body["lines"] and body["sentence"] is None and body.get("offer", "missing") is None, body


# ---------------------------------------------------------------- MPT.50 to MPT.52: the chat's cost line

def model_package() -> Any:
    return importlib.import_module("poisson_labs.model")


def url_choice(model: str, url: str = "http://127.0.0.1:9/v1") -> Any:
    return model_package().Choice(kind="api", provider="url", model=model, url=url, key_env=None)


def test_mpt_50_a_url_providers_listed_model_is_priced(provider: Any) -> None:
    """MPT.50: a model named through a URL is priced from the table
    when the table has a row of that model's name, as for `anthropic` and `openai`; only a model
    with no row says `price not known for this model`. The row is OpenAI's, so its uncached
    prompt tokens bill at the row's 30-minute cache-write rate, as OpenAI bills them: 1,000,000
    at $2.50 and 100,000 out at $10.00."""
    m = model_package()
    usage = m.Usage(input_tokens=1_000_000, output_tokens=100_000)
    line = m.cost_line(usage, url_choice(LISTED, url_of(provider)))
    assert line is not None and "price not known" not in line, f"a URL provider's listed model is not priced: {line!r}"
    assert "$3.50" in line and "for this question" in line, line
    unknown = m.cost_line(usage, url_choice(UNLISTED, url_of(provider)))
    assert unknown == "1,000,000 in, 100,000 out tokens · price not known for this model", unknown


def word_through(fake: Any, model: str) -> Any:
    """One WORD call of the lab's own API model, at the stand-in, as the chat makes it."""
    m = model_package()
    choose_api(url_of(fake), model)
    chosen = m.choose(environ=os.environ, state_dir=state_folder())
    assert chosen is not None, "the saved URL choice gave no model"
    request = m.WordRequest(question="What does this comparison's verdict say?", tool="poisson-prove",
                            lines=("resolved was higher.",), fields={"verdict": "higher"})
    return chosen.word(request, cancel=None)


def test_mpt_51_cache_reads_a_reply_reports_are_priced_at_the_cache_read_rate(provider: Any) -> None:
    """MPT.51: the chat's cost line counts
    the cache tokens a reply reports at the row's cache rates. A chat completions reply of
    1,000,000 prompt tokens, 800,000 of them read from the cache, and 100,000 completion tokens,
    on a row of $2.00 in, $0.20 a cached read and $10.00 out, costs $0.40 + $0.16 + $1.00."""
    reply = worded(tokens=(1_000_000, 100_000))
    reply["usage"]["prompt_tokens_details"] = {"cached_tokens": 800_000}
    provider.script(reply)
    said = word_through(provider, LISTED)
    assert calls(provider) == 1 and said.usage is not None, said
    m = model_package()
    row = {"provider": "openai", "model": LISTED, "input_usd_per_mtok": Decimal("2.00"), "output_usd_per_mtok": Decimal("10.00"),
           "cache_read_usd_per_mtok": Decimal("0.20"), "as_of": "2026-11-25"}
    choice = m.Choice(kind="api", provider="openai", model=LISTED, url=None, key_env=None)
    line = m.cost_line(said.usage, choice, [row])
    assert line == "$1.56 for this question · OpenAI's prices of 2026-11-25", f"the cached reads were not priced at the cache-read rate: {line!r}"
    plain = {key: value for key, value in row.items() if key != "cache_read_usd_per_mtok"}
    assert m.cost_line(said.usage, choice, [plain]) == "$3.00 for this question · OpenAI's prices of 2026-11-25"


def test_mpt_52_a_url_providers_reply_is_priced_end_to_end(provider: Any) -> None:
    """MPT.52: the cost line under an answer worded through a URL provider whose
    model the table lists is a dollar figure from the tokens the reply reported, never `price not
    known`. The row is OpenAI's: 500,000 uncached prompt tokens at its 30-minute cache-write rate,
    $2.50, and 50,000 out at $10.00."""
    provider.script(worded(tokens=(500_000, 50_000)))
    said = word_through(provider, LISTED)
    assert calls(provider) == 1 and said.usage is not None, said
    m = model_package()
    line = m.cost_line(said.usage, m.choice(environ=os.environ, state_dir=state_folder()))
    assert line is not None and "price not known" not in line, f"a URL provider's listed model is not priced: {line!r}"
    assert line.startswith("$1.75 for this question"), line
