"""PR.1 to PR.18, lanes W, G and U: `poisson github setup` and the workflow file it writes.

Setup runs at a pseudo-terminal in a real git checkout of the contract fixture's system. The
driver answers a question by what the question says, so nothing here stands on its exact words.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

import f10_support as s
import f10_text as t

pytestmark = pytest.mark.workflow
FIVE = ["labels", "cap", "month", "push", "keys"]


def version() -> str:
    import poisson_labs

    return poisson_labs.__version__


def workflow_file(repo: Path) -> Path:
    return repo / t.WORKFLOW_PATH


def written(repo: Path) -> str:
    file = workflow_file(repo)
    assert file.is_file(), "setup wrote no workflow file"
    return file.read_text(encoding="utf-8")


def under_github(repo: Path) -> list[str]:
    return sorted(p.relative_to(repo).as_posix() for p in (repo / ".github").rglob("*")) if (repo / ".github").exists() else []


def parsed(text: str) -> dict[str, Any]:
    doc = yaml.safe_load(text)
    assert isinstance(doc, dict), "the workflow file is not a YAML mapping"
    if True in doc:          # YAML 1.1 reads the key `on` as a truth value
        doc["on"] = doc.pop(True)
    return doc


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return s.checkout_for_setup(tmp_path)


def made(tmp_path: Path, answers: dict[str, Any] | None = None, **how: Any) -> tuple[Path, s.Asked, str]:
    repo = s.checkout_for_setup(tmp_path / f"r{len(list(tmp_path.iterdir()))}")
    asked = s.setup(repo, answers, **how)
    return repo, asked, written(repo)


# ---------------------------------------------------------------- PR.1

def test_pr_1_a_folder_with_no_setup_file_writes_nothing_and_says_so(repo: Path) -> None:
    s.git(repo, "rm", "-q", "poisson.toml")
    s.git(repo, "commit", "-q", "-m", "no setup file")
    asked = s.setup(repo)
    assert under_github(repo) == []
    assert "poisson.toml" in asked.out
    assert "write" not in asked.order, "setup asked to write with no setup file to read"


def test_pr_1_outside_a_git_checkout_writes_nothing_and_says_so(tmp_path: Path, repo: Path) -> None:
    bare = tmp_path / "not-a-checkout"
    bare.mkdir()
    shutil.copyfile(repo / "poisson.toml", bare / "poisson.toml")
    before = s.tree(bare)
    asked = s.setup(bare)
    assert s.tree(bare) == before and not (bare / ".github").exists()
    assert re.search(r"\bgit\b", asked.out), asked.out
    assert "write" not in asked.order


def test_pr_1_a_subfolder_with_no_setup_file_of_its_own_writes_nothing(repo: Path) -> None:
    sub = repo / "policies"
    asked = s.setup(sub)
    assert under_github(repo) == [] and not (sub / ".github").exists()
    assert "poisson.toml" in asked.out


# ---------------------------------------------------------------- PR.2

def test_pr_2_with_every_socket_call_refused_setup_reaches_its_question(tmp_path: Path) -> None:
    """No server, no key, no login state, no git remote, and every socket call raising."""
    repo = s.checkout_for_setup(tmp_path, remote=False)
    asked = s.setup(repo, write="", child=True, env={"F10_NO_SOCKETS": "1"})
    assert "write" in asked.order, f"setup did not reach `{t.WRITE_IT}`:\n{asked.out[-1500:]}"
    log = repo.parent / "setup-connections.jsonl"       # where the driver has the child write each socket call it tries
    assert not log.exists() or log.read_text() == "", f"setup tried a socket: {log.read_text()}"
    assert under_github(repo) == []


def test_pr_2_with_no_remote_the_default_branch_is_asked(tmp_path: Path) -> None:
    repo = s.checkout_for_setup(tmp_path, remote=False)
    asked = s.setup(repo, {"push": "y", "branch": "trunk"})
    assert "branch" in asked.order
    assert parsed(written(repo))["on"]["push"] == {"branches": ["trunk"]}


def test_pr_2_setup_starts_nothing_and_leaves_no_lab_home(tmp_path: Path) -> None:
    repo = s.checkout_for_setup(tmp_path)
    s.setup(repo)
    assert not (tmp_path / "no-such-lab-home").exists(), "setup made a lab home: it needs no server"
    assert list((tmp_path / "setup-user-home").rglob("*")) == [], "setup wrote under the user's home"


# ---------------------------------------------------------------- PR.3

def test_pr_3_the_five_questions_in_order(repo: Path) -> None:
    asked = s.setup(repo)
    assert [q for q in asked.order if q not in ("write",)] == FIVE, asked.order
    assert "self-hosted, poisson" in asked.text_of("labels")
    assert "[y/N]" in asked.text_of("push") and "main" in asked.text_of("push")
    assert s.KEY_NAME in asked.text_of("keys")
    assert asked.order[-1] == "write"


def test_pr_3_the_cap_question_offers_the_setup_files_cap(repo: Path) -> None:
    asked = s.setup(repo, {"cap": "", "month": "100.00"})
    assert "60.00" in asked.text_of("cap")
    assert t.settings_of(written(repo))["POISSON_CAP_USD"] == ["60.00"]


@pytest.mark.parametrize("labels", ["poisson", "linux, gpu", "ubuntu-latest", "self-hosted, ubuntu-latest", "self-hosted, windows-2022",
                                    "self-hosted, macos-14", "self-hosted, poisson, ubuntu-24.04", "self-hosted, macos-latest"])
def test_pr_3_a_label_list_without_self_hosted_or_with_a_hosted_label_is_refused_and_asked_again(repo: Path, labels: str) -> None:
    asked = s.setup(repo, {"labels": [labels, "self-hosted, poisson"]})
    assert asked.order.count("labels") == 2, f"`{labels}` was not asked again: {asked.order}"
    assert asked.order[:3] == ["labels", "labels", "cap"]
    assert parsed(written(repo))["jobs"]["simulate"]["runs-on"] == ["self-hosted", "poisson"]


def test_pr_3_a_refused_label_list_is_never_written(repo: Path) -> None:
    s.setup(repo, {"labels": ["ubuntu-latest", "self-hosted, ubuntu-latest", "self-hosted, poisson"]})
    assert "ubuntu" not in written(repo)


def test_pr_3_a_hosted_label_is_matched_whole(repo: Path) -> None:
    asked = s.setup(repo, {"labels": "self-hosted, my-ubuntu-box, gpu"})
    assert asked.order.count("labels") == 1
    assert parsed(written(repo))["jobs"]["simulate"]["runs-on"] == ["self-hosted", "my-ubuntu-box", "gpu"]


# ---------------------------------------------------------------- PR.4

def test_pr_4_the_month_cap_has_no_default_an_empty_answer_is_asked_again(repo: Path) -> None:
    """PR.4: the month cap's question shows no default, and an empty answer is not taken for one:
    setup asks again, and writes the amount that is typed.

    The test's driver (`f10_support.setup`) takes only a line in a question's shape for a
    question, so setup's refusal line, which names the month, is not read as a second month
    question."""
    asked = s.setup(repo, {"month": ["", "40.00"]})
    assert asked.order.count("month") == 2, f"an empty answer was taken as a month cap: {asked.order}"
    assert t.settings_of(written(repo))["POISSON_MONTH_CAP_USD"] == ["40.00"]
    assert not re.search(r"\[\s*\$?\d", asked.text_of("month").splitlines()[-1]), "the month cap's question shows a default"


@pytest.mark.parametrize("month", ["1.99", "0", "0.00", "forty", "$40", "40.1234567", "-5", "4e1", "40,00"])
def test_pr_4_a_month_cap_below_the_run_cap_zero_or_no_money_string_is_refused(repo: Path, month: str) -> None:
    asked = s.setup(repo, {"cap": "2.00", "month": [month, "40.00"]})
    assert asked.order.count("month") == 2, f"`{month}` was taken as a month cap: {asked.order}"
    assert t.settings_of(written(repo))["POISSON_MONTH_CAP_USD"] == ["40.00"]


def test_pr_4_a_month_cap_equal_to_the_run_cap_is_taken(repo: Path) -> None:
    asked = s.setup(repo, {"cap": "2.00", "month": "2.00"})
    assert asked.order.count("month") == 1
    assert t.settings_of(written(repo))["POISSON_MONTH_CAP_USD"] == ["2.00"]


@pytest.mark.parametrize("cap", ["0", "0.0", "two", "$2", "2.1234567", "-1"])
def test_pr_4_a_run_cap_of_zero_or_no_money_string_is_refused(repo: Path, cap: str) -> None:
    asked = s.setup(repo, {"cap": [cap, "2.00"]})
    assert asked.order.count("cap") == 2, f"`{cap}` was taken as a cap: {asked.order}"
    assert t.settings_of(written(repo))["POISSON_CAP_USD"] == ["2.00"]


def test_pr_4_with_no_cap_in_the_setup_file_an_empty_answer_ends_setup(tmp_path: Path) -> None:
    repo = s.checkout_for_setup(tmp_path, cap=False)
    asked = s.setup(repo, {"cap": ""})
    assert under_github(repo) == [] and "write" not in asked.order


# ---------------------------------------------------------------- PR.5

def test_pr_5_before_the_y_no_file_exists_under_github(repo: Path) -> None:
    seen: list[list[str]] = []
    asked = s.setup(repo, at_write=lambda: seen.append(under_github(repo)))
    assert seen == [[]], f"a file was there while `{t.WRITE_IT}` was still unanswered: {seen}"
    assert workflow_file(repo).is_file() and asked.code == 0


@pytest.mark.parametrize("typed", ["", "n", "N", "yes", "Y", "YES", "ok", "1", "true"])
def test_pr_5_only_y_writes(repo: Path, typed: str) -> None:
    asked = s.setup(repo, write=typed)
    assert "write" in asked.order
    assert under_github(repo) == [], f"`{typed}` wrote the file"


def test_pr_5_end_of_input_at_the_question_writes_nothing(repo: Path) -> None:
    asked = s.setup(repo, write=None)
    assert "write" in asked.order and under_github(repo) == []


def test_pr_5_end_of_input_at_any_question_writes_nothing(repo: Path) -> None:
    for which in FIVE:
        s.setup(repo, eof_at=which)
        assert under_github(repo) == [], f"end of input at `{which}` left a file"


def test_pr_5_y_writes_the_file(repo: Path) -> None:
    asked = s.setup(repo, write="y")
    assert under_github(repo) == [".github/workflows", t.WORKFLOW_PATH]
    assert asked.code == 0


def test_pr_5_what_is_shown_before_the_question(repo: Path) -> None:
    asked = s.setup(repo, write="")
    shown = asked.text_of("write")
    assert t.WORKFLOW_PATH in shown
    for line in ("+name: Poisson", '+      POISSON_CAP_USD: "2.00"', '+      POISSON_MONTH_CAP_USD: "40.00"', "+    runs-on: [self-hosted, poisson]"):
        assert line in shown, f"the diff does not show `{line}`"
    assert t.CAP_LINES.replace("${cap}", "$2.00").replace("${month}", "$40.00") in re.sub(r"\s+", " ", shown)
    assert shown.rstrip().endswith(t.WRITE_IT)


# ---------------------------------------------------------------- PR.6

PIPED = "\n2.00\n40.00\n\n\ny\n"


def test_pr_6_with_input_not_a_terminal_it_prints_the_file_writes_nothing_and_exits_2(repo: Path) -> None:
    done = s.piped(repo, PIPED)
    assert done.returncode == 2, done.stdout + done.stderr
    assert under_github(repo) == []
    assert "name: Poisson" in done.stdout and 'POISSON_MONTH_CAP_USD: "40.00"' in done.stdout


@pytest.mark.parametrize("flag", ["--yes", "-y", "--write", "--force", "--no-input", "--assume-yes"])
def test_pr_6_no_flag_makes_it_write_on_a_pipe(repo: Path, flag: str) -> None:
    done = s.piped(repo, PIPED, args=("github", "setup", flag))
    assert under_github(repo) == [], f"`{flag}` wrote the file with no terminal"
    assert done.returncode != 0


@pytest.mark.parametrize("flag", ["--yes", "-y"])
def test_pr_6_no_flag_stands_in_for_the_typed_y_at_a_terminal(repo: Path, flag: str) -> None:
    s.setup(repo, write="", args=(flag,))
    assert under_github(repo) == [], f"`{flag}` wrote the file with Enter at the question"


@pytest.mark.parametrize("name", ["POISSON_YES", "POISSON_ASSUME_YES", "CI", "POISSON_GITHUB_YES"])
def test_pr_6_no_variable_makes_it_write(repo: Path, name: str) -> None:
    s.piped(repo, PIPED, env={name: "1"})
    s.setup(repo, write="", env={name: "true"})
    assert under_github(repo) == []


# ---------------------------------------------------------------- PR.7

@pytest.mark.git
def test_pr_7_after_y_exactly_one_path_differs_and_nothing_is_staged_or_committed(repo: Path) -> None:
    before, head, status = s.tree(repo), s.git(repo, "rev-parse", "HEAD"), s.porcelain(repo).splitlines()
    refs = s.git(repo, "for-each-ref")
    s.setup(repo)
    after = s.tree(repo)
    assert sorted(set(after) - set(before)) == [t.WORKFLOW_PATH]
    assert {k: v for k, v in after.items() if k != t.WORKFLOW_PATH} == before, "setup changed another file"
    assert s.git(repo, "rev-parse", "HEAD") == head and s.git(repo, "for-each-ref") == refs
    assert s.git(repo, "diff", "--cached", "--name-only") == ""
    assert sorted(set(s.porcelain(repo).splitlines()) - set(status)) == ["?? .github/"]
    assert s.git(repo, "stash", "list") == ""


@pytest.mark.git
def test_pr_7_the_setup_file_and_the_labs_folder_are_untouched(repo: Path) -> None:
    setup_file = repo / "poisson.toml"
    stamp = (setup_file.read_bytes(), setup_file.stat().st_mtime_ns, setup_file.stat().st_ino)
    lab = {k: v for k, v in s.tree(repo).items() if k.startswith(".poisson/")}
    ignore = (repo / ".gitignore").read_bytes() if (repo / ".gitignore").exists() else None
    s.setup(repo)
    assert (setup_file.read_bytes(), setup_file.stat().st_mtime_ns, setup_file.stat().st_ino) == stamp
    assert {k: v for k, v in s.tree(repo).items() if k.startswith(".poisson/")} == lab
    assert ((repo / ".gitignore").read_bytes() if (repo / ".gitignore").exists() else None) == ignore


def test_pr_7_no_temporary_file_is_left_beside_it(repo: Path) -> None:
    s.setup(repo)
    assert under_github(repo) == [".github/workflows", t.WORKFLOW_PATH]


def test_pr_7_what_it_says_after_the_y(repo: Path) -> None:
    asked = s.setup(repo, {"keys": "secrets"}, env={s.KEY_NAME: s.KEY_VALUE})
    said = re.sub(r"\s+", " ", asked.out.split(t.WRITE_IT)[-1])
    assert t.BRANCH_RULE.format(slug="cs-agents") in said
    assert t.BASELINE_COMMAND in said
    assert re.search(r"\bcommit", said), "it does not say the file is not committed"
    assert s.KEY_NAME in said and s.KEY_VALUE not in asked.out


# ---------------------------------------------------------------- PR.8

def test_pr_8_again_with_the_same_answers_it_is_already_set_up_and_nothing_is_written(repo: Path) -> None:
    s.setup(repo)
    file = workflow_file(repo)
    stamp = (file.read_bytes(), file.stat().st_mtime_ns, file.stat().st_ino)
    asked = s.setup(repo)
    assert t.ALREADY in asked.out and asked.code == 0
    assert "write" not in asked.order
    assert (file.read_bytes(), file.stat().st_mtime_ns, file.stat().st_ino) == stamp


def test_pr_8_a_hand_edit_is_shown_as_a_diff_and_not_replaced_without_y(repo: Path) -> None:
    s.setup(repo)
    file = workflow_file(repo)
    original = file.read_text(encoding="utf-8")
    edited = original.replace("timeout-minutes: 120", "timeout-minutes: 45") + "# a line of my own\n"
    file.write_text(edited, encoding="utf-8")
    asked = s.setup(repo, write="")
    shown = asked.text_of("write")
    assert "-    timeout-minutes: 45" in shown and "+    timeout-minutes: 120" in shown and "-# a line of my own" in shown
    assert file.read_text(encoding="utf-8") == edited
    assert t.ALREADY not in asked.out


def test_pr_8_y_replaces_a_hand_edited_file_whole(repo: Path) -> None:
    s.setup(repo)
    file = workflow_file(repo)
    original = file.read_text(encoding="utf-8")
    file.write_text(original + "# a line of my own\n", encoding="utf-8")
    s.setup(repo, write="y")
    assert file.read_text(encoding="utf-8") == original


@pytest.mark.git
def test_pr_8_in_a_second_systems_folder_only_poisson_systems_changes(repo: Path) -> None:
    second = repo / "billing"
    second.mkdir()
    (second / "poisson.toml").write_text((repo / "poisson.toml").read_text(encoding="utf-8").replace('"cs-agents"', '"cs-billing"'), encoding="utf-8")
    s.git(repo, "add", "billing/poisson.toml")
    s.git(repo, "commit", "-q", "-m", "A second system")
    s.setup(repo)
    first = written(repo)
    s.setup(second, {"cap": "9.00", "month": "90.00", "labels": "self-hosted, other", "push": "y"})
    both = written(repo)
    assert not (second / ".github").exists()
    changed = [(a, z) for a, z in zip(first.splitlines(), both.splitlines()) if a != z]
    assert len(first.splitlines()) == len(both.splitlines()) and len(changed) == 1, changed
    assert changed[0][0].strip() == 'POISSON_SYSTEMS: "."'
    assert t.settings_of(both)["POISSON_SYSTEMS"] == [".:billing"]


# ---------------------------------------------------------------- PR.9

def test_pr_9_the_file_is_the_template_byte_for_byte(repo: Path) -> None:
    s.setup(repo)
    text = written(repo)
    assert t.plain_workflow(text) == t.workflow(version=version())
    assert len(t.USES_LINE.findall(text)) == 2
    assert text.endswith("\n") and "\r" not in text and "\t" not in text


def test_pr_9_the_template_for_other_answers(tmp_path: Path) -> None:
    _, _, text = made(tmp_path, {"labels": "self-hosted, linux, gpu", "cap": "0.50", "month": "12.5", "push": "y", "keys": "secrets"})
    assert t.plain_workflow(text) == t.workflow(version=version(), labels="self-hosted, linux, gpu", cap="0.50", month="12.5", push=True)


def test_pr_9_the_file_parses_as_yaml(repo: Path) -> None:
    s.setup(repo)
    doc = parsed(written(repo))
    assert doc["name"] == "Poisson"
    assert list(doc["jobs"]) == ["simulate"]
    assert doc["on"]["pull_request"] == {"types": ["opened", "synchronize", "reopened", "ready_for_review"]}
    assert doc["on"]["workflow_dispatch"]["inputs"]["run"]["options"] == ["check", "baseline"]
    assert doc["jobs"]["simulate"]["timeout-minutes"] == 120
    steps = doc["jobs"]["simulate"]["steps"]
    assert [sorted(step) for step in steps] == [["uses", "with"], ["env", "run"], ["if", "uses", "with"]]
    assert steps[1]["run"] == "poisson github run" and steps[1]["env"] == {"GITHUB_TOKEN": "${{ github.token }}"}
    assert steps[2]["with"] == {"name": "poisson-result", "path": "${{ runner.temp }}/poisson-result/", "if-no-files-found": "ignore"}
    assert steps[2]["if"] == "always()"


# ---------------------------------------------------------------- PR.10

@pytest.mark.parametrize("labels", ["", "self-hosted", "self-hosted, poisson, gpu", "poisson, self-hosted", "self-hosted, my-ubuntu-box"])
def test_pr_10_runs_on_is_a_list_holding_self_hosted_for_every_accepted_answer(tmp_path: Path, labels: str) -> None:
    _, _, text = made(tmp_path, {"labels": labels})
    runs_on = parsed(text)["jobs"]["simulate"]["runs-on"]
    assert isinstance(runs_on, list) and "self-hosted" in runs_on
    assert runs_on == [one.strip() for one in (labels or "self-hosted, poisson").split(",")]


@pytest.mark.parametrize("answers", [{}, {"labels": ["ubuntu-latest", "self-hosted"]}, {"push": "y", "keys": "secrets"}])
def test_pr_10_no_github_hosted_label_is_anywhere_in_the_file(tmp_path: Path, answers: dict[str, Any]) -> None:
    _, _, text = made(tmp_path, answers)
    assert not re.search(r"(?<![A-Za-z0-9_-])(ubuntu|windows|macos)-[A-Za-z0-9.]+", text), "a GitHub-hosted label is in the file"


# ---------------------------------------------------------------- PR.11

@pytest.mark.parametrize("answers", [{}, {"push": "y", "keys": "secrets"}])
def test_pr_11_the_permissions_are_exactly_the_four(tmp_path: Path, answers: dict[str, Any]) -> None:
    _, _, text = made(tmp_path, answers)
    doc = parsed(text)
    assert doc["permissions"] == t.PERMISSIONS
    assert "permissions" not in doc["jobs"]["simulate"], "the job widens the permissions"
    assert re.findall(r"^\s*([a-z-]+): write\s*$", text, re.M) == ["statuses"]
    assert "write-all" not in text and "id-token" not in text


# ---------------------------------------------------------------- PR.12

def test_pr_12_every_action_is_pinned_to_a_full_commit_sha(repo: Path) -> None:
    s.setup(repo)
    text = written(repo)
    uses = re.findall(r"^\s*-?\s*uses:\s*(\S+)", text, re.M)
    assert len(uses) == 2
    for one in uses:
        assert re.fullmatch(r"actions/(checkout|upload-artifact)@[0-9a-f]{40}", one), f"not pinned to a commit: {one}"
    assert [m[0].strip() for m in t.USES_LINE.findall(text)] == ["- uses: actions/checkout", "- uses: actions/upload-artifact"]


def test_pr_12_the_checkout_keeps_no_token_and_takes_the_whole_history(repo: Path) -> None:
    s.setup(repo)
    with_ = parsed(written(repo))["jobs"]["simulate"]["steps"][0]["with"]
    assert with_["persist-credentials"] is False and with_["fetch-depth"] == 0
    assert sorted(with_) == ["fetch-depth", "persist-credentials", "ref"]


# ---------------------------------------------------------------- PR.13

REF = ("${{ github.event.pull_request.head.sha || (github.event.inputs.pr && format('refs/pull/{0}/head', github.event.inputs.pr)) "
       "|| github.sha }}")


@pytest.mark.parametrize("answers", [{}, {"push": "y"}])
def test_pr_13_the_checkout_is_the_pull_requests_head_never_the_merge_commit(tmp_path: Path, answers: dict[str, Any]) -> None:
    _, _, text = made(tmp_path, answers)
    assert parsed(text)["jobs"]["simulate"]["steps"][0]["with"]["ref"] == REF
    assert "/merge" not in text and "merge_commit" not in text and "github.ref }}" not in text.split("steps:")[1]
    assert text.count("actions/checkout@") == 1


# ---------------------------------------------------------------- PR.14

def test_pr_14_push_is_in_on_exactly_when_the_answer_was_yes(tmp_path: Path) -> None:
    _, _, yes = made(tmp_path, {"push": "y"})
    _, _, no = made(tmp_path, {"push": ""})
    _, _, said_no = made(tmp_path, {"push": "n"})
    assert parsed(yes)["on"]["push"] == {"branches": ["main"]}
    assert t.PUSH_LINE.findall(yes) == ["main"]
    assert t.settings_of(yes)["POISSON_BASELINE_ON_PUSH"] == ["yes"]
    for text in (no, said_no):
        assert "push" not in parsed(text)["on"] and "push:" not in text
        assert t.settings_of(text)["POISSON_BASELINE_ON_PUSH"] == ["no"]
    assert sorted(parsed(yes)["on"]) == ["pull_request", "push", "workflow_dispatch"]
    assert sorted(parsed(no)["on"]) == ["pull_request", "workflow_dispatch"]


# ---------------------------------------------------------------- PR.15

def test_pr_15_the_six_settings_are_each_one_line_and_read_back_as_typed(tmp_path: Path) -> None:
    _, _, text = made(tmp_path, {"cap": "3.25", "month": "65.5", "push": "y"})
    found = t.settings_of(text)
    assert sorted(found) == sorted(t.SETTINGS)
    assert found == {"POISSON_SYSTEMS": ["."], "POISSON_CAP_USD": ["3.25"], "POISSON_MONTH_CAP_USD": ["65.5"],
                     "POISSON_BASELINE_ON_PUSH": ["yes"], "POISSON_SCENARIOS": ["all"], "POISSON_RESULT_TEXT": ["no"]}
    assert parsed(text)["jobs"]["simulate"]["env"] == {name: values[0] for name, values in found.items()}
    assert len(re.findall(r"POISSON_[A-Z_]+:", text)) == 6


def test_pr_15_in_a_systems_subfolder_the_setting_is_its_path_from_the_repos_root(tmp_path: Path) -> None:
    repo = s.checkout_for_setup(tmp_path)
    sub = repo / "services" / "support"
    sub.mkdir(parents=True)
    s.git(repo, "mv", "poisson.toml", "services/support/poisson.toml")
    s.git(repo, "commit", "-q", "-m", "The system lives in a subfolder")
    s.setup(sub)
    assert t.settings_of(written(repo))["POISSON_SYSTEMS"] == ["services/support"]
    assert not (sub / ".github").exists()


def test_pr_15_with_the_runners_environment_no_key_is_named(tmp_path: Path) -> None:
    repo = s.checkout_for_setup(tmp_path)
    s.setup(repo, {"keys": ""}, env={s.KEY_NAME: s.KEY_VALUE})
    text = written(repo)
    assert s.KEY_NAME not in text and "secrets." not in text and s.KEY_VALUE not in text


def test_pr_15_with_secrets_each_key_is_its_name_from_secrets_and_never_a_value(tmp_path: Path) -> None:
    repo = s.checkout_for_setup(tmp_path)
    asked = s.setup(repo, {"keys": "secrets"}, env={s.KEY_NAME: s.KEY_VALUE})
    text = written(repo)
    assert t.SECRET_LINE.findall(text) == [(s.KEY_NAME, s.KEY_NAME)]
    assert parsed(text)["jobs"]["simulate"]["steps"][1]["env"] == {"GITHUB_TOKEN": "${{ github.token }}",
                                                                 s.KEY_NAME: "${{ secrets." + s.KEY_NAME + " }}"}
    assert re.findall(r"secrets\.([A-Za-z0-9_]+)", text) == [s.KEY_NAME]
    assert s.KEY_VALUE not in text and s.KEY_VALUE not in asked.out
    assert "env" not in parsed(text)["jobs"]["simulate"]["steps"][0] and "env" not in parsed(text)["jobs"]["simulate"]["steps"][2]


# ---------------------------------------------------------------- PR.16

@pytest.mark.parametrize("answers", [{}, {"push": "y", "keys": "secrets"}])
def test_pr_16_no_poisson_address_no_poisson_secret_and_no_yes_flag(tmp_path: Path, answers: dict[str, Any]) -> None:
    _, _, text = made(tmp_path, answers)
    assert "--yes" not in text and " -y" not in text
    assert not re.search(r"https?://", text), "the file holds an address"
    assert not re.search(r"poisson[a-z-]*\.(dev|com|ai|io|cloud|app|sh)", text, re.I), "the file holds a Poisson address"
    assert not re.search(r"secrets\.POISSON|POISSON_(TOKEN|API_KEY|CLOUD|KEY|SECRET|LOGIN)", text), "the file names a Poisson secret"
    assert "pull-requests: write" not in text and "curl" not in text and "poisson login" not in text
    assert [line.strip() for line in text.splitlines() if line.strip().startswith("- run:")] == ["- run: poisson github run"]


# ---------------------------------------------------------------- PR.17

@pytest.mark.parametrize("answers", [{}, {"push": "y"}])
def test_pr_17_a_draft_starts_no_job_and_only_a_pull_request_cancels_a_running_one(tmp_path: Path, answers: dict[str, Any]) -> None:
    _, _, text = made(tmp_path, answers)
    doc = parsed(text)
    assert doc["jobs"]["simulate"]["if"] == "github.event.pull_request.draft != true"
    assert doc["concurrency"] == {
        "group": "poisson-${{ github.event.pull_request.number || github.event.inputs.pr || github.ref }}",
        "cancel-in-progress": "${{ github.event_name == 'pull_request' }}"}
    assert "cancel-in-progress: true" not in text
    assert "concurrency" not in doc["jobs"]["simulate"]


# ---------------------------------------------------------------- PR.18

def is_the_check_workflow(file: Path) -> bool:
    """Whether a file is the workflow `poisson github setup` writes: named `poisson.yml`, or
    holding the template's own `name: Poisson` line or its `poisson github run` step."""
    if file.name in ("poisson.yml", "poisson.yaml"):
        return True
    text = file.read_text(encoding="utf-8", errors="replace")
    return "poisson github run" in text or any(line.strip() == "name: Poisson" for line in text.splitlines())


@pytest.mark.unit
def test_pr_18_the_labs_repo_holds_no_check_workflow_under_github() -> None:
    """The lab's own repo runs no Poisson check: no file under a `.github/` folder, on disk at
    the top or tracked anywhere, is the check workflow. The repo's own CI workflow may sit under
    `.github/workflows/`; the template is package data (the next test)."""
    tracked = subprocess.run([s.REAL_GIT, "-C", str(s.REPO), "ls-files", "-z", "--", ".github", ":(glob)**/.github/**"],
                             capture_output=True, text=True)
    files = {s.REPO / name for name in tracked.stdout.split("\0") if name}
    top = s.REPO / ".github"
    if top.is_dir():
        files |= {p for p in top.rglob("*") if p.is_file()}
    checks = sorted(p.relative_to(s.REPO).as_posix() for p in files if p.is_file() and is_the_check_workflow(p))
    assert checks == [], f"the check workflow is under .github: {checks}"


@pytest.mark.unit
def test_pr_18_the_template_is_package_data_under_the_github_package() -> None:
    import poisson_labs.github as module

    folder = Path(os.path.dirname(module.__file__))
    assert folder.name == "github" and folder.parent.name == "poisson_labs"
    data = [p for p in folder.rglob("*") if p.is_file() and p.suffix not in (".py", ".pyc")]
    holding = [p for p in data if "name: Poisson" in p.read_text(encoding="utf-8", errors="replace")]
    assert len(holding) == 1, f"the workflow template is not one data file of the package: {[p.name for p in data]}"
    text = holding[0].read_text(encoding="utf-8")
    assert "runs-on: [" in text and "poisson github run" in text and "statuses: write" in text


@pytest.mark.unit
def test_pr_18_no_yaml_library_is_imported_by_the_package() -> None:
    import poisson_labs

    root = Path(os.path.dirname(poisson_labs.__file__))
    for file in list((root / "github").rglob("*.py")) + [root / "result_file.py"] + list((root / "result_file").rglob("*.py")):
        if file.is_file():
            assert not re.search(r"^\s*(import|from)\s+(yaml|ruamel|strictyaml)\b", file.read_text(encoding="utf-8"), re.M), file.name
