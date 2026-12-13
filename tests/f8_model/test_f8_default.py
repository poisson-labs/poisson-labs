"""F8.1 to F8.3: the default model. Its name, size and digests; the check of the files on this
machine; the first-run step and its five states.
"""

from __future__ import annotations

import sys
from threading import Event

import pytest
from f8_support import (
    ALREADY,
    AWAY,
    BARE_TAG,
    BYTES,
    DIFFERS,
    LAYERS,
    MANIFEST,
    MARGIN,
    MODEL_LAYER,
    NOT_INSTALLED,
    NOT_RUNNING,
    OTHER_DIGEST,
    QUESTION,
    STAGE_2,
    TAG,
    TESTED,
    Box,
    as_json,
    call_of,
    doctor,
    lab,
    lines_of,
    no_space,
    ollama_reply,
    pulling,
    ready,
    step_lines,
    wait_for,
)

# --- F8.1 -----------------------------------------------------------------------------------------


def test_f8_1_the_four_constants_are_section_4_1s_values() -> None:
    model = lab()
    assert model.DEFAULT_TAG == "qwen3:4b-instruct-2507-q4_K_M"
    assert model.DEFAULT_BYTES == 2_497_293_803
    assert model.DEFAULT_MODEL_LAYER == "sha256:85e4a5b7b8ef0e48af0e8658f5aaab9c2324c76c1641493f4d1e25fce54b18b9"
    assert model.DEFAULT_MANIFEST == "0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0"


def test_f8_1_the_size_is_the_sum_of_the_five_parts_the_registry_lists() -> None:
    assert lab().DEFAULT_BYTES == sum(size for _, size in LAYERS) == BYTES
    assert LAYERS[0] == (MODEL_LAYER, 2_497_280_480)


def test_f8_1_the_other_constants_are_section_11s() -> None:
    model = lab()
    assert model.OLLAMA_ADDRESS == "http://127.0.0.1:11434"
    assert model.PULL_MARGIN_BYTES == 1_000_000_000
    assert model.ROUTE_SECONDS == 20
    assert model.WORD_SECONDS == 30
    assert dict(model.KEY_VARIABLES) == {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}


def _scene(box: Box, scene: str) -> None:
    if scene == "not installed":
        box.installed(on_path=False)
    elif scene == "not running":
        box.stop_ollama()
    elif scene == "pulled":
        box.ollama.has(TAG, MANIFEST)
    elif scene == "pulled, other files":
        box.ollama.has(TAG, OTHER_DIGEST)
    elif scene == "away":
        box.patch.setenv("OLLAMA_HOST", "http://10.0.0.5:11434")
    elif scene == "no space":
        box.free = 3_000_000_000
    elif scene == "another model too":
        box.ollama.has("qwen3:4b", OTHER_DIGEST)
        box.ollama.has(TAG, MANIFEST)
    else:
        assert scene == "not pulled"


SCENES = ["not pulled", "not installed", "not running", "pulled", "pulled, other files", "away", "no space", "another model too"]


def _every_line(box: Box) -> list[str]:
    lines = [*lines_of(box.step()), *lines_of(box.command()), *lines_of(box.command("ollama")), *box.doctor(), box.home_line()]
    lines += lines_of(box.command("none"))
    lines += [*lines_of(box.command()), *box.doctor(), box.home_line(), *box.download().lines]
    return lines


@pytest.mark.parametrize("scene", SCENES)
def test_f8_1_every_line_that_names_the_default_model_names_its_whole_tag(box: Box, scene: str) -> None:
    _scene(box, scene)
    for line in _every_line(box):
        assert not BARE_TAG.search(line), f"qwen3:4b named alone: {line!r}"
        if "qwen3" in line:
            assert TAG in line, f"the default model is not named by its tag: {line!r}"


def test_f8_1_the_first_run_step_doctor_and_model_name_the_tag(box: Box) -> None:
    assert any(TAG in line for line in lines_of(box.step()))
    box.ollama.has()
    assert TAG in box.doctor()[1]
    assert TAG in lines_of(box.command())[0]
    assert TAG in box.home_line()
    assert box.choose().name == TAG, "the worded-by line's model is not the tag"


def test_f8_1_the_pull_request_names_the_whole_tag(box: Box) -> None:
    step = box.step()
    assert step.yes() == (pulling(),)
    assert wait_for(lambda: ready() in _drain(box))
    (pull,) = box.ollama.calls("/api/pull")
    assert pull.json == {"model": TAG, "stream": True}


def test_f8_1_the_chat_requests_name_the_whole_tag(box: Box) -> None:
    box.ollama.has()
    box.ollama.script(ollama_reply(as_json({"command": "none", "args": []})))
    chosen = box.choose()
    model = lab()
    chosen.route(
        model.RouteRequest(question="did that make it worse?", commands=_commands(), last=None),
        cancel=Event(),
    )
    (call,) = box.ollama.calls()
    assert call_of(call).model == TAG


def test_f8_1_no_file_the_lab_writes_names_qwen3_4b_alone(box: Box) -> None:
    box.ollama.has()
    lines_of(box.command("ollama"))
    assert box.saved() is not None and box.saved()["model"] == TAG
    for name, data in box.written().items():
        assert not BARE_TAG.search(data.decode()), name


def _drain(box: Box) -> list[str]:
    """The lines `download` has handed out so far, kept on the box."""
    held: list[str] = box.__dict__.setdefault("handed", [])
    held.extend(box.download().lines)
    return held


def _commands() -> tuple[object, ...]:
    model = lab()
    return tuple(model.Command(name=name, forms=forms, line=line) for name, forms, line in STAGE_2)


# --- F8.2 -----------------------------------------------------------------------------------------


def test_f8_2_doctor_says_the_files_are_the_ones_this_release_was_tested_with(box: Box) -> None:
    box.ollama.has(TAG, MANIFEST)
    assert box.doctor() == doctor(
        f"0.12.11 · answering at 127.0.0.1:{box.ollama.port}",
        f"{TAG} · pulled · {TESTED}",
        "ollama",
    )


def test_f8_2_doctor_with_another_digest_prints_section_4_1s_line(box: Box) -> None:
    box.ollama.has(TAG, OTHER_DIGEST)
    lines = box.doctor()
    assert len(lines) == 3
    assert lines[1].startswith("model             ")
    assert DIFFERS in lines[1]
    assert TESTED not in "\n".join(lines)
    assert lines[2] == "words             ollama", "the model is no longer used"


def test_f8_2_doctor_reads_the_digest_from_api_tags_each_time(box: Box) -> None:
    box.ollama.has(TAG, MANIFEST)
    assert TESTED in box.doctor()[1]
    box.ollama.has(TAG, OTHER_DIGEST)
    assert DIFFERS in box.doctor()[1]
    assert len(box.ollama.calls("/api/tags")) >= 2


def test_f8_2_a_model_with_another_digest_is_still_used(box: Box) -> None:
    box.ollama.has(TAG, OTHER_DIGEST)
    chosen = box.choose()
    assert chosen is not None and chosen.name == TAG
    box.ollama.script(ollama_reply(as_json({"command": "/help", "args": []})))
    model = lab()
    result = chosen.route(model.RouteRequest(question="what can I ask?", commands=_commands(), last=None), cancel=Event())
    assert result.command == "/help"


def test_f8_2_after_a_pull_another_digest_gives_the_line_once(box: Box) -> None:
    box.ollama.after_pull = OTHER_DIGEST
    box.step().yes()
    assert wait_for(lambda: ready() in _drain(box))
    wait_for(lambda: DIFFERS in _drain(box), within=3)
    assert _drain(box).count(DIFFERS) == 1, _drain(box)
    assert box.choose().name == TAG, "the model is not used"
    assert box.download().lines == ()


def test_f8_2_after_a_pull_the_same_digest_gives_no_line(box: Box) -> None:
    box.step().yes()
    assert wait_for(lambda: ready() in _drain(box))
    wait_for(lambda: False, within=0.5)
    assert DIFFERS not in _drain(box)
    assert box.ollama.calls("/api/tags")[-1].at > box.ollama.calls("/api/pull")[0].at, "the digest was not read after the pull"


# --- F8.3 -----------------------------------------------------------------------------------------


def test_f8_3_the_step_prints_section_4_2s_three_lines_and_its_question(box: Box) -> None:
    box.free = 11_500_000_000
    step = box.step()
    assert lines_of(step) == step_lines("11.5")
    assert step.question == QUESTION
    assert callable(step.yes)


def test_f8_3_the_step_says_2_5_gb_and_never_2_6(box: Box) -> None:
    text = "\n".join(lines_of(box.step()))
    assert "a 2.5 GB download" in text
    assert "2.6" not in text


@pytest.mark.parametrize(("free", "shown"), [(20_020_000_000, "20.0"), (3_530_000_000, "3.5"), (118_240_000_000, "118.2")])
def test_f8_3_the_free_space_is_in_gb_to_one_decimal(box: Box, free: int, shown: str) -> None:
    box.free = free
    assert lines_of(box.step())[1] == step_lines(shown)[1]


def _on_the_models_filesystem(box: Box, models: str) -> None:
    """Free space differs by filesystem: 44.4 GB where the models folder is, 7.7 GB elsewhere."""

    def free(path: str) -> int:
        near = path == models or path.startswith(models + "/") or models.startswith(path.rstrip("/") + "/")
        return 44_400_000_000 if near else 7_700_000_000

    box.free = free


def test_f8_3_the_free_space_is_of_the_filesystem_holding_ollama_models(box: Box) -> None:
    models = box.tmp / "volume" / "models"
    models.mkdir(parents=True)
    box.patch.setenv("OLLAMA_MODELS", str(models))
    _on_the_models_filesystem(box, str(models))
    assert lines_of(box.step())[1] == step_lines("44.4")[1]
    assert box.watch.space, "free space was not asked for"
    for path in box.watch.space:
        assert path == str(models) or str(models).startswith(path.rstrip("/") + "/"), f"asked of {path}"


def test_f8_3_without_ollama_models_it_is_the_folder_under_the_home_folder(box: Box) -> None:
    models = box.home / ".ollama" / "models"
    models.mkdir(parents=True)
    _on_the_models_filesystem(box, str(models))
    assert lines_of(box.step())[1] == step_lines("44.4")[1]


def test_f8_3_a_models_folder_that_is_not_there_yet_is_measured_where_it_will_be(box: Box) -> None:
    models = box.home / ".ollama" / "models"
    assert not models.exists()
    _on_the_models_filesystem(box, str(models))
    assert lines_of(box.step())[1] == step_lines("44.4")[1]
    assert not models.exists(), "the lab made Ollama's folder"


def _state(box: Box, line: str, free: str = "20.0") -> None:
    step = box.step()
    assert lines_of(step) == (*step_lines(free), line)
    assert step.question is None
    assert step.yes is None
    assert box.ollama.calls("/api/pull") == []


def test_f8_3_ollama_not_installed(box: Box) -> None:
    box.installed(on_path=False)
    _state(box, NOT_INSTALLED)
    assert box.ollama.seen == [], "an Ollama that is not installed was asked"


def test_f8_3_on_macos_the_application_counts_as_installed(box: Box) -> None:
    box.installed(on_path=False, app=True)
    box.stop_ollama()
    _state(box, NOT_RUNNING if sys.platform == "darwin" else NOT_INSTALLED)


def test_f8_3_ollama_installed_and_not_answering(box: Box) -> None:
    port = box.stop_ollama()
    _state(box, NOT_RUNNING)
    assert {(entry["host"], entry["port"]) for entry in box.watch.connects} == {("127.0.0.1", port)}


def test_f8_3_an_ollama_that_holds_the_connection_and_never_answers_is_not_running(box: Box) -> None:
    box.ollama.stalls = {"/api/version", "/api/tags"}
    _state(box, NOT_RUNNING)


def test_f8_3_the_model_already_pulled(box: Box) -> None:
    box.ollama.has()
    _state(box, ALREADY)


def test_f8_3_a_pulled_model_under_ollamas_alias_is_not_the_default(box: Box) -> None:
    box.ollama.has("qwen3:4b-instruct", MANIFEST)
    box.ollama.has("qwen3:4b", OTHER_DIGEST)
    assert box.step().question == QUESTION


def test_f8_3_not_enough_free_space(box: Box) -> None:
    box.free = 3_440_000_000
    _state(box, no_space("3.4"), free="3.4")


def test_f8_3_the_question_is_asked_at_the_size_plus_1_gb_and_not_one_byte_below(box: Box) -> None:
    box.free = BYTES + MARGIN
    assert BYTES + MARGIN == 3_497_293_803
    assert box.step().question == QUESTION
    box.free = BYTES + MARGIN - 1
    step = box.step()
    assert step.question is None and step.yes is None
    assert lines_of(step)[-1].startswith("Not enough free space: 2.5 GB to download and ")
    assert lines_of(step)[-1].endswith(" GB free. Nothing was pulled.")
    assert box.ollama.calls("/api/pull") == []


def test_f8_3_ollama_host_pointing_away(box: Box) -> None:
    box.patch.setenv("OLLAMA_HOST", "http://10.0.0.5:11434")
    _state(box, AWAY)
    assert box.watch.connects == [] and box.watch.lookups == []


def test_f8_3_asking_the_step_pulls_nothing(box: Box) -> None:
    for _ in range(3):
        assert box.step().question == QUESTION
    assert box.ollama.calls("/api/pull") == []
    assert box.saved() is None, "the step saved a choice before it was answered"
