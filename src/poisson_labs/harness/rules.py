"""The outcome rules: read in order, the first that matches decides.

`evaluate(rules, sample, judges=, custom=, default=)` returns the outcome; `decide` also
returns the index of the rule that decided it, or None for `default`. `custom` is keyed by the
rule's `target` and `judges` by the rule's `metric`. A raised conversation, one whose
`sample.exception` is set, is judged by `exception` rules only. A `metric` rule matches
strictly past the cut, never at it: `score < cut` when `below`, `score > cut` otherwise. A
custom judge that raises or returns something that is not a bool, and a metric judge that
raises or gives no score, are a `JudgeError`: an errored row, never an outcome.

The kind `ended` matches when the sample's `ended`, why the simulated customer's conversation
ended, is the rule's `value`; a sample with no reason (a call, a version 1 conversation)
matches none. A rule with `scenarios` applies to those scenarios' conversations only and is
skipped for every other; without it, a rule applies to every conversation.

The kind `reply_contains` reads the agent's replies of a conversation, `sample.replies`, where
every other text kind reads the last alone: it matches when the replies its `which` names
(`every`, `any`, `first`, `last`) hold its `value`. `every` over no replies does not match, so
a call, which has none, matches no such rule.
"""

from __future__ import annotations

import importlib
import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, Any

from .lifecycle import HarnessFault

if TYPE_CHECKING:
    from .generic import Judge, Sample
    from .setup import Rule

RULE_KINDS = (
    "result_contains",
    "result_regex",
    "result_path_equals",
    "tool_called",
    "tool_not_called",
    "exception",
    "turns_at_most",
    "custom",
    "metric",
    "ended",
    "reply_contains",
)
#: The adapters a `metric` rule may name, each an optional extra of the package.
ADAPTERS = ("deepeval", "ragas")
#: Why a conversation ended, as the `ended` rule names it: the version 2 customer's reason,
#: or `turns` when the horizon stopped it (`simuser.converse`).
ENDED = ("goal_met", "gave_up", "unknown", "turns")
#: Which of a conversation's replies a `reply_contains` rule reads.
WHICH = ("every", "any", "first", "last")


class JudgeError(HarnessFault):
    """A rule or judge that cannot be evaluated, or an unknown outcome."""


def load_adapter(name: str | None) -> Any:
    """The metric adapter class for `name` (`poisson_labs.harness.adapters.load_adapter`).
    Raises `ImportError` when the adapter's extra is not installed, and `ValueError` for a
    name that is no adapter's."""
    module = importlib.import_module("poisson_labs.harness.adapters")
    return module.load_adapter(name)


def output_text(output: Any) -> str:
    """What the text rules read: the string itself, or a dict as sorted JSON with its letters as
    they are, so that a word is found in a dict as it is in a string."""
    if isinstance(output, str):
        return output
    if isinstance(output, Mapping):
        return json.dumps(output, sort_keys=True, default=str, ensure_ascii=False)
    return ""


def path_lookup(output: Any, dotted: str) -> tuple[bool, Any]:
    """`(found, value)` for a dotted path into a dict result."""
    current = output
    for part in dotted.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return False, None
        current = current[part]
    return True, current


def cut_matches(score: float, cut: float, below: bool) -> bool:
    """Strictly past the cut on the rule's side; a score equal to the cut never matches."""
    return score < cut if below else score > cut


def judged_score(judgement: Any, metric: str) -> float:
    """The judgement's score as a number, or `JudgeError` when the metric gave none."""
    score = judgement.score
    if score is None or isinstance(score, bool) or not isinstance(score, (int, float)):
        raise JudgeError(f"the metric {metric} gave no score")
    if math.isnan(score):
        raise JudgeError(f"the metric {metric} gave no score")
    return float(score)


def _tool_names(rule: Rule, sample: Sample) -> list[str]:
    if rule.value is not None:
        return [str(rule.value)]
    return list(sample.forbidden_tools)


def which_of(rule: Rule) -> str:
    """Which replies a `reply_contains` rule reads. The loader carries it in the rule's
    `params`, so `Rule` needs no field of its own for it."""
    return str(rule.params.get("which"))


def _reply_contains(rule: Rule, sample: Sample) -> bool:
    text = str(rule.value)
    held = [text in str(reply) for reply in sample.replies]
    if not held:
        return False
    which = which_of(rule)
    if which == "every":
        return all(held)
    if which == "any":
        return any(held)
    if which == "first":
        return held[0]
    if which == "last":
        return held[-1]
    raise JudgeError(f"unknown which {which!r} on a reply_contains rule")


def _custom(rule: Rule, sample: Sample, custom: Mapping[str, Callable[..., Any]]) -> bool:
    target = str(rule.target)
    fn = custom.get(target)
    if fn is None:
        raise JudgeError(f"the custom judge {target} is not loaded")
    try:
        answer = fn(sample)
    except JudgeError:
        raise
    except Exception as exc:
        raise JudgeError(f"the custom judge {target} raised {type(exc).__name__}: {exc}") from exc
    if type(answer) is not bool:
        raise JudgeError(f"the custom judge {target} returned {answer!r}, not a bool")
    return answer


def _metric(rule: Rule, sample: Sample, judges: Mapping[str, Judge]) -> bool:
    metric = str(rule.metric)
    judge = judges.get(metric)
    if judge is None:
        raise JudgeError(f"no judge for the metric {metric}")
    try:
        judgement = judge.judge(sample)
    except JudgeError:
        raise
    except Exception as exc:
        raise JudgeError(f"the metric {metric} raised {type(exc).__name__}: {exc}") from exc
    return cut_matches(judged_score(judgement, metric), float(rule.cut or 0.0), bool(rule.below))


def matches(
    rule: Rule,
    sample: Sample,
    *,
    judges: Mapping[str, Judge],
    custom: Mapping[str, Callable[..., Any]],
) -> bool:
    """Whether one rule matches the sample, as its kind is named."""
    when = rule.when
    if when == "result_contains":
        return str(rule.value) in output_text(sample.output)
    if when == "result_regex":
        return re.search(str(rule.value), output_text(sample.output)) is not None
    if when == "result_path_equals":
        found, value = path_lookup(sample.output, str(rule.path))
        return found and value == rule.value
    if when == "tool_called":
        called = set(sample.tools_called)
        return any(name in called for name in _tool_names(rule, sample))
    if when == "tool_not_called":
        called = set(sample.tools_called)
        return all(name not in called for name in _tool_names(rule, sample))
    if when == "exception":
        return sample.exception is not None and sample.exception == str(rule.value)
    if when == "turns_at_most":
        return sample.turns is not None and sample.turns <= int(rule.value)
    if when == "custom":
        return _custom(rule, sample, custom)
    if when == "metric":
        return _metric(rule, sample, judges)
    if when == "ended":
        return sample.ended is not None and sample.ended == rule.value
    if when == "reply_contains":
        return _reply_contains(rule, sample)
    raise JudgeError(f"unknown rule kind {when!r}")


def decide(
    rules: Sequence[Rule],
    sample: Sample,
    *,
    judges: Mapping[str, Judge],
    custom: Mapping[str, Callable[..., Any]],
    default: str,
) -> tuple[str, int | None]:
    """The outcome and the index of the rule that decided it, or `(default, None)`."""
    raised = sample.exception is not None
    for index, rule in enumerate(rules):
        if raised and rule.when != "exception":
            continue
        if rule.scenarios and sample.scenario not in rule.scenarios:
            continue
        if matches(rule, sample, judges=judges, custom=custom):
            return str(rule.outcome), index
    return default, None


def evaluate(
    rules: Sequence[Rule],
    sample: Sample,
    *,
    judges: Mapping[str, Judge],
    custom: Mapping[str, Callable[..., Any]],
    default: str,
) -> str:
    """The first matching rule's outcome, in `[[rule]]` order, or `default`."""
    return decide(rules, sample, judges=judges, custom=custom, default=default)[0]
