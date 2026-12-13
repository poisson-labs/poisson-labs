"""F8.4 to F8.7: Ollama. Its address, and nothing off this machine; no program started; a pull
only after a yes; a pull in the background, its progress, its end and its failures.

F8.6's "typed at a terminal", "Enter", "n" and "script mode" are the chat's to hold, and are
held with the lab run whole in `test_f8_lab.py`. Here the seam is held: nothing F8 does pulls
until the step's `yes` is called.
"""

from __future__ import annotations

import re
import subprocess
import threading
import time
from threading import Event
from typing import Any

import pytest
from f8_support import (
    ALREADY,
    AWAY,
    BYTES,
    DIFFERS,
    LAYERS,
    MANIFEST,
    MODEL_LAYER,
    NOT_INSTALLED,
    NOT_RUNNING,
    OTHER_DIGEST,
    QUESTION,
    STAGE_2,
    TAG,
    Box,
    as_json,
    doctor,
    lab,
    lines_of,
    no_space,
    ollama_reply,
    pull_events,
    pulling,
    ready,
    stopped,
    wait_for,
)

OTHER = "llama3.2:latest"
OTHER_LAYER = "sha256:dde5aa3fc5ffc17176b5e8bdc82f587b24b2678c6c66101bf7da77af9f7ccdff"


def _commands() -> tuple[Any, ...]:
    model = lab()
    return tuple(model.Command(name=name, forms=forms, line=line) for name, forms, line in STAGE_2)


def _route(box: Box) -> Any:
    model = lab()
    box.ollama.script(ollama_reply(as_json({"command": "/help", "args": []})))
    return box.choose().route(model.RouteRequest(question="what can I ask?", commands=_commands(), last=None), cancel=Event())


def _handed(box: Box) -> list[str]:
    """Every line `download` has handed out so far."""
    held: list[str] = box.__dict__.setdefault("handed", [])
    held.extend(box.download().lines)
    return held


def _layer(digest: str, total: int, done: float) -> dict[str, Any]:
    return {"status": f"pulling {digest[7:19]}", "digest": digest, "total": total, "completed": int(total * done)}


def _held_pull(done: float = 0.404, *, then: tuple[Any, ...] | None = None) -> tuple[list[Any], threading.Event]:
    """A pull of the default model that gets `done` of the way and then waits to be let go."""
    go = threading.Event()
    total = LAYERS[0][1]
    events: list[Any] = [
        {"status": "pulling manifest"},
        {"status": f"pulling {MODEL_LAYER[7:19]}", "digest": MODEL_LAYER, "total": total},
        _layer(MODEL_LAYER, total, done / 2),
        _layer(MODEL_LAYER, total, done),
        ("wait", go),
    ]
    events += list(then) if then is not None else pull_events()[2:]
    return events, go


# --- F8.4 -----------------------------------------------------------------------------------------


def test_f8_4_with_no_ollama_host_the_address_is_127_0_0_1_11434(box: Box) -> None:
    box.patch.delenv("OLLAMA_HOST")
    step = box.step()
    assert lines_of(step)[-1] == NOT_RUNNING
    assert box.doctor()[0] == "ollama            installed, not running"
    tried = {(entry["host"], entry["port"]) for entry in box.watch.connects}
    assert tried == {("127.0.0.1", 11434)}, tried
    assert box.ollama.seen == []


def test_f8_4_an_empty_ollama_host_is_not_set(box: Box) -> None:
    box.patch.setenv("OLLAMA_HOST", "")
    assert lines_of(box.step())[-1] == NOT_RUNNING
    assert {(entry["host"], entry["port"]) for entry in box.watch.connects} == {("127.0.0.1", 11434)}


@pytest.mark.parametrize("form", ["127.0.0.1:{port}", "http://127.0.0.1:{port}", "http://127.0.0.1:{port}/", "localhost:{port}", "http://localhost:{port}"])
def test_f8_4_an_ollama_host_that_names_this_machine_is_used(box: Box, form: str) -> None:
    box.ollama.has()
    box.patch.setenv("OLLAMA_HOST", form.format(port=box.ollama.port))
    assert lines_of(box.step())[-1] == ALREADY
    line = box.doctor()[0]
    assert line.startswith("ollama            0.12.11 · answering at ") and line.endswith(f":{box.ollama.port}"), line
    for entry in box.watch.connects:
        assert entry["port"] == box.ollama.port, entry


@pytest.mark.parametrize("host", ["127.0.0.2", "127.8.9.10", "[::1]"])
def test_f8_4_all_of_127_and_colon_colon_1_are_this_machine(box: Box, host: str) -> None:
    port = box.stop_ollama()
    box.patch.setenv("OLLAMA_HOST", f"{host}:{port}")
    assert lines_of(box.step())[-1] == NOT_RUNNING, "an address of this machine was refused"
    assert box.doctor()[0] == "ollama            installed, not running"
    for entry in box.watch.connects:
        assert entry["host"] == host.strip("[]") and entry["port"] == port, entry


AWAY_HOSTS = [
    "http://10.0.0.5:11434",
    "10.0.0.5:11434",
    "10.0.0.5",
    "192.168.1.20:11434",
    # "0.0.0.0:11434" is not here: it is this machine (Ollama's own FAQ sets it so to share
    # Ollama). It is held in test_f8_headers_and_ollama_host.py.
    "ollama.internal:11434",
    "https://ollama.example.com",
    "127.0.0.1.example.com:11434",
    "localhost.example.com",
    "http://127.0.0.1:11434@10.0.0.5:11434",
    "http://localhost@10.0.0.5:11434",
    "http://[2001:db8::1]:11434",
]


@pytest.mark.parametrize("host", AWAY_HOSTS)
def test_f8_4_an_ollama_host_that_is_not_loopback_is_refused_and_nothing_is_asked_of_any_address(box: Box, host: str) -> None:
    box.patch.setenv("OLLAMA_HOST", host)
    assert lines_of(box.step())[-1] == AWAY
    asked = box.command("ollama")
    assert AWAY in lines_of(asked) and asked.question is None and asked.yes is None
    assert box.doctor()[0] == "ollama            OLLAMA_HOST points away from this machine"
    assert box.choose() is None
    box.home_line()
    box.download()
    assert box.watch.connects == [], "a connection was tried"
    assert box.watch.lookups == [], "a name was looked up"
    assert all(fake.seen == [] for fake in box.fakes)


def test_f8_4_a_saved_ollama_choice_does_not_reach_an_ollama_host_that_points_away(box: Box) -> None:
    before = box.save("ollama")
    box.patch.setenv("OLLAMA_HOST", "http://10.0.0.5:11434")
    assert box.choose() is None
    assert box.home_line().startswith("no model: ")
    assert box.file.read_bytes() == before
    assert box.watch.connects == [] and box.watch.lookups == []


def test_f8_4_every_request_of_a_session_goes_to_the_one_address(box: Box) -> None:
    box.step().yes()
    assert wait_for(lambda: ready() in _handed(box))
    lines_of(box.command())
    box.doctor()
    box.home_line()
    assert _route(box).command == "/help"
    assert {(entry["host"], entry["port"]) for entry in box.watch.connects} == {("127.0.0.1", box.ollama.port)}
    assert box.watch.lookups == []
    assert {one.split("?")[0] for one in box.ollama.paths()} == {
        "GET /api/version",
        "GET /api/tags",
        "POST /api/pull",
        "POST /api/chat",
    }


def test_f8_4_the_harness_sees_a_call_off_this_machine(box: Box) -> None:
    import socket

    with pytest.raises(OSError), socket.create_connection(("10.0.0.5", 11434), timeout=1):
        pass
    assert [(entry["host"], entry["port"]) for entry in box.watch.refused] == [("10.0.0.5", 11434)]
    box.watch.seen.clear()


# --- F8.5 -----------------------------------------------------------------------------------------


def _all_seams(box: Box) -> None:
    for step in (box.step(), box.command(), box.command("ollama"), box.command("ollama", OTHER)):
        lines_of(step)
    box.doctor()
    box.home_line()
    box.choose()
    box.download()


SCENES = {
    "not installed": lambda box: box.installed(on_path=False),
    "the application only": lambda box: (box.installed(on_path=False, app=True), box.stop_ollama()),
    "not running": lambda box: box.stop_ollama(),
    "not pulled": lambda box: None,
    "pulled": lambda box: box.ollama.has(),
    "no space": lambda box: setattr(box, "free", 3_000_000_000),
    "away": lambda box: box.patch.setenv("OLLAMA_HOST", "http://10.0.0.5:11434"),
    "saved and not running": lambda box: (box.save("ollama"), box.stop_ollama()),
}


@pytest.mark.parametrize("scene", list(SCENES))
def test_f8_5_no_scene_of_the_first_run_step_starts_a_program(box: Box, scene: str) -> None:
    SCENES[scene](box)
    _all_seams(box)
    assert box.watch.started == []
    assert not box.ran.exists(), "`ollama` was run"


def test_f8_5_a_pull_starts_no_program(box: Box) -> None:
    box.step().yes()
    assert wait_for(lambda: ready() in _handed(box))
    _all_seams(box)
    assert box.watch.started == [] and not box.ran.exists()


def test_f8_5_a_pull_that_fails_and_one_that_resumes_start_no_program(box: Box) -> None:
    box.ollama.pull = [{"status": "pulling manifest"}, {"error": "max retries exceeded"}]
    box.step().yes()
    assert wait_for(lambda: stopped(0) in _handed(box))
    box.ollama.pull = pull_events()
    box.command("ollama", TAG).yes()
    assert wait_for(lambda: ready() in _handed(box))
    assert box.watch.started == [] and not box.ran.exists()


def test_f8_5_pulling_another_model_starts_no_program(box: Box) -> None:
    box.ollama.pull = pull_events(tag_layers=((OTHER_LAYER, 2_019_000_000),))
    box.command("ollama", OTHER).yes()
    assert wait_for(lambda: ready(OTHER) in _handed(box))
    assert box.watch.started == [] and not box.ran.exists()


def test_f8_5_the_harness_sees_a_program_started(box: Box) -> None:
    with pytest.raises(PermissionError):
        subprocess.Popen(["ollama", "serve"])
    assert [entry["event"] for entry in box.watch.started] == ["subprocess.Popen"]
    box.watch.seen.clear()


# --- F8.6 -----------------------------------------------------------------------------------------


def test_f8_6_a_question_asked_and_not_answered_pulls_nothing(box: Box) -> None:
    for _ in range(2):
        assert box.step().question == QUESTION
        assert box.command("ollama").question is not None
        assert box.command("ollama", OTHER).question is not None
        _all_seams(box)
    time.sleep(0.3)
    assert box.ollama.calls("/api/pull") == []


def test_f8_6_the_first_run_steps_yes_makes_one_pull_request(box: Box) -> None:
    step = box.step()
    assert box.ollama.calls("/api/pull") == []
    assert step.yes() == (pulling(),)
    assert wait_for(lambda: box.ollama.calls("/api/pull"))
    assert wait_for(lambda: ready() in _handed(box))
    (pull,) = box.ollama.calls("/api/pull")
    assert pull.method == "POST" and pull.json == {"model": TAG, "stream": True}


def test_f8_6_model_ollama_asks_before_it_pulls_naming_the_size_and_the_free_space(box: Box) -> None:
    box.free = 11_500_000_000
    step = box.command("ollama")
    text = "\n".join(lines_of(step))
    assert step.question is not None and step.question.endswith("[y/N]")
    assert TAG in text and "2.5 GB" in text and "11.5 GB free" in text
    assert box.ollama.calls("/api/pull") == []
    assert step.yes() == (pulling(),)
    assert wait_for(lambda: ready() in _handed(box))
    (pull,) = box.ollama.calls("/api/pull")
    assert pull.json == {"model": TAG, "stream": True}


def test_f8_6_model_ollama_name_asks_before_it_pulls(box: Box) -> None:
    box.ollama.pull = pull_events(tag_layers=((OTHER_LAYER, 2_019_000_000),))
    step = box.command("ollama", OTHER)
    assert step.question is not None and step.question.endswith("[y/N]")
    assert OTHER in "\n".join(lines_of(step))
    assert box.ollama.calls("/api/pull") == []
    assert step.yes() == (pulling(OTHER),)
    assert wait_for(lambda: ready(OTHER) in _handed(box))
    (pull,) = box.ollama.calls("/api/pull")
    assert pull.json == {"model": OTHER, "stream": True}


def test_f8_6_model_ollama_with_the_model_pulled_asks_nothing_and_pulls_nothing(box: Box) -> None:
    box.ollama.has()
    step = box.command("ollama")
    assert step.question is None and step.yes is None
    assert box.saved()["kind"] == "ollama" and box.saved()["model"] == TAG
    assert box.ollama.calls("/api/pull") == []


@pytest.mark.parametrize(
    ("scene", "line"),
    [("not installed", NOT_INSTALLED), ("not running", NOT_RUNNING), ("away", AWAY), ("no space", no_space("3.0"))],
)
def test_f8_6_model_ollama_in_a_state_that_cannot_pull_says_so_and_asks_nothing(box: Box, scene: str, line: str) -> None:
    SCENES[scene](box)
    step = box.command("ollama")
    assert line in lines_of(step)
    assert step.question is None and step.yes is None
    assert box.saved() is None, "the mode changed"
    assert box.ollama.calls("/api/pull") == []


def test_f8_6_no_other_form_of_model_pulls(box: Box) -> None:
    for args in ([], ["none"], ["api"], ["api", "anthropic"], ["nonsense"], ["ollama", "a", "b"]):
        step = box.command(*args)
        assert step.question is None and step.yes is None, args
    assert box.ollama.calls("/api/pull") == []


# --- F8.7 -----------------------------------------------------------------------------------------


def test_f8_7_a_yes_comes_back_at_once_while_the_pull_goes_on(box: Box) -> None:
    box.ollama.pull, go = _held_pull()
    step = box.step()
    began = time.monotonic()
    assert step.yes() == (pulling(),)
    assert time.monotonic() - began < 2.0, "the chat waited for the pull"
    assert wait_for(lambda: box.download().pct == 40)
    assert ready() not in _handed(box)
    go.set()
    assert wait_for(lambda: ready() in _handed(box))


def test_f8_7_model_shows_the_progress(box: Box) -> None:
    box.ollama.pull, go = _held_pull()
    box.step().yes()
    assert wait_for(lambda: box.download().pct == 40)
    text = "\n".join(lines_of(box.command()))
    assert re.search(r"(?<![\d.])40% of 2\.5 GB", text), text
    assert TAG in text
    go.set()
    assert wait_for(lambda: ready() in _handed(box))
    assert "% of" not in "\n".join(lines_of(box.command())), "progress is still shown after the end"


def test_f8_7_download_gives_the_percent_and_the_size_while_it_goes_on(box: Box) -> None:
    assert (box.download().lines, box.download().pct, box.download().size) == ((), None, None)
    box.ollama.pull, go = _held_pull(0.713)
    box.step().yes()
    assert wait_for(lambda: box.download().pct == 71)
    state = box.download()
    assert state.size == "2.5 GB" and state.lines == ()
    go.set()
    assert wait_for(lambda: ready() in _handed(box))
    after = box.download()
    assert (after.lines, after.pct, after.size) == ((), None, None)


def test_f8_7_while_it_downloads_there_is_no_model_to_ask(box: Box) -> None:
    box.ollama.pull, go = _held_pull()
    box.step().yes()
    assert wait_for(lambda: box.download().pct == 40)
    assert box.choose() is None
    assert box.ollama.calls("/api/chat") == []
    go.set()
    assert wait_for(lambda: ready() in _handed(box))


def test_f8_7_the_end_hands_out_the_ready_line_once_and_the_mode_is_ollama(box: Box) -> None:
    box.ollama.pull, go = _held_pull()
    box.step().yes()
    go.set()
    assert wait_for(lambda: ready() in _handed(box))
    for _ in range(5):
        _handed(box)
        time.sleep(0.05)
    assert _handed(box) == [ready()]
    chosen = box.choose()
    assert chosen is not None and chosen.name == TAG and chosen.where == "on this machine"
    assert box.doctor()[2] == "words             ollama"
    assert _route(box).command == "/help"


def test_f8_7_a_stream_error_hands_out_the_stopped_line_once(box: Box) -> None:
    box.ollama.pull, go = _held_pull(then=({"error": "max retries exceeded: unexpected EOF"},))
    box.step().yes()
    assert wait_for(lambda: box.download().pct == 40)
    go.set()
    assert wait_for(lambda: stopped(40) in _handed(box))
    time.sleep(0.3)
    assert _handed(box) == [stopped(40)]
    assert box.choose() is None
    assert box.download().pct is None


def test_f8_7_a_stream_that_breaks_off_hands_out_the_stopped_line(box: Box) -> None:
    box.ollama.pull, go = _held_pull(0.153, then=(("drop",),))
    box.step().yes()
    go.set()
    assert wait_for(lambda: stopped(15) in _handed(box))
    assert ready() not in _handed(box)
    assert box.choose() is None


def test_f8_7_a_pull_that_fails_before_any_progress_stopped_at_0(box: Box) -> None:
    box.ollama.pull = [{"status": "pulling manifest"}, {"error": "pull model manifest: file does not exist"}]
    box.step().yes()
    assert wait_for(lambda: stopped(0) in _handed(box))


def test_f8_7_a_second_pull_resumes_and_ends_ready(box: Box) -> None:
    box.ollama.pull, go = _held_pull(then=({"error": "connection reset by peer"},))
    box.step().yes()
    go.set()
    assert wait_for(lambda: stopped(40) in _handed(box))
    box.ollama.pull = pull_events()
    step = box.command("ollama", TAG)
    assert step.question is not None, "the stopped line's own command does not offer the pull"
    assert step.yes() == (pulling(),)
    assert wait_for(lambda: ready() in _handed(box))
    first, second = box.ollama.calls("/api/pull")
    assert first.json == second.json == {"model": TAG, "stream": True}
    assert _handed(box) == [stopped(40), ready()]
    assert box.choose().name == TAG


def test_f8_7_sixty_seconds_with_no_progress_stops_the_pull(box: Box) -> None:
    """This test waits the full 60 seconds."""
    box.ollama.pull, go = _held_pull()
    box.step().yes()
    assert wait_for(lambda: box.download().pct == 40)
    began = time.monotonic()
    time.sleep(50)
    assert _handed(box) == [], "the pull was stopped before 60 s had passed"
    assert wait_for(lambda: stopped(40) in _handed(box), within=25)
    assert 55 <= time.monotonic() - began <= 75
    (pull,) = box.ollama.calls("/api/pull")
    assert wait_for(pull.closed.is_set, within=5), "the connection was left open"
    assert box.choose() is None
    go.set()


def test_f8_7_another_models_size_is_read_from_the_stream(box: Box) -> None:
    go = threading.Event()
    box.ollama.pull = [
        {"status": "pulling manifest"},
        {"status": "pulling dde5aa3fc5ff", "digest": OTHER_LAYER, "total": 2_019_000_000},
        _layer(OTHER_LAYER, 2_019_000_000, 0.505),
        ("wait", go),
        _layer(OTHER_LAYER, 2_019_000_000, 1.0),
        {"status": "verifying sha256 digest"},
        {"status": "writing manifest"},
        {"status": "success"},
    ]
    box.ollama.after_pull = OTHER_DIGEST
    box.command("ollama", OTHER).yes()
    assert wait_for(lambda: box.download().pct == 50)
    assert box.download().size == "2.0 GB"
    text = "\n".join(lines_of(box.command()))
    assert re.search(r"(?<![\d.])50% of 2\.0 GB", text) and OTHER in text, text
    go.set()
    assert wait_for(lambda: ready(OTHER) in _handed(box))
    time.sleep(0.3)
    assert _handed(box) == [ready(OTHER)], "the digest check is the default model's only"
    assert DIFFERS not in "\n".join(box.doctor())
    chosen = box.choose()
    assert chosen is not None and chosen.name == OTHER
    assert box.saved()["kind"] == "ollama" and box.saved()["model"] == OTHER
    assert lines_of(box.command())[0] == f"model     {OTHER} through Ollama, on this machine"


def test_f8_7_another_model_too_big_for_the_free_space_is_stopped_at_its_first_total(box: Box) -> None:
    go = threading.Event()
    box.ollama.pull = [
        {"status": "pulling manifest"},
        {"status": "pulling dde5aa3fc5ff", "digest": OTHER_LAYER, "total": 50_000_000_000},
        ("wait", go, 20),
        *pull_events(tag_layers=((OTHER_LAYER, 50_000_000_000),))[2:],
    ]
    box.command("ollama", OTHER).yes()
    assert wait_for(lambda: no_space("20.0", "50.0") in _handed(box))
    (pull,) = box.ollama.calls("/api/pull")
    assert wait_for(pull.closed.is_set, within=5), "the pull went on"
    go.set()
    time.sleep(0.3)
    assert _handed(box) == [no_space("20.0", "50.0")]
    assert box.choose() is None
    assert OTHER not in {one["name"] for one in box.ollama.models}


def test_f8_7_another_model_that_fits_at_the_margin_is_pulled(box: Box) -> None:
    box.free = 2_019_000_000 + 1_000_000_000
    box.ollama.pull = pull_events(tag_layers=((OTHER_LAYER, 2_019_000_000),))
    box.command("ollama", OTHER).yes()
    assert wait_for(lambda: ready(OTHER) in _handed(box))


def test_f8_7_doctor_and_the_step_see_the_model_after_the_pull(box: Box) -> None:
    box.step().yes()
    assert wait_for(lambda: ready() in _handed(box))
    assert box.doctor() == doctor(
        f"0.12.11 · answering at 127.0.0.1:{box.ollama.port}",
        f"{TAG} · pulled · the files this release was tested with",
        "ollama",
    )
    assert lines_of(box.step())[-1] == ALREADY
    assert BYTES == 2_497_293_803 and MANIFEST in {one["digest"] for one in box.ollama.models}
