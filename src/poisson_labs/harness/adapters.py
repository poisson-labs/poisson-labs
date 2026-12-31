"""The metric adapters: how a `metric` rule's score is taken from an evaluation
package.

Two adapters, each an optional extra of the package: `deepeval` (`poisson-labs[deepeval]`) and
`ragas` (`poisson-labs[ragas]`). `load_adapter(name)` gives the adapter's class; a name that is
neither is a `ValueError`, and an adapter whose package is not installed is an
`AdapterMissing` (an `ImportError`) naming the extra. Nothing is installed from here.

An adapter is built for one rule (`metric`, an import path `module:name`; the judge's `model`;
the gateway's `judge` route; the placeholder key; the rule's `params`, `cut` and `below`) and
judges one `Sample`, giving a `Judgement`: `{score, passed, metric, model, raw}`.

The judge's model is the gateway's. Every metric gets a model object built here, which sends
each prompt to `<gateway>/p/<proc>/judge/v1` with the placeholder as its key and temperature
0, on the route of the judge model's provider; the package's own default client is never used,
so a judge's call is priced, capped and recorded like any other call of the conversation. A
metric that needs an embeddings endpoint cannot run: the gateway serves none.

A metric is measured directly, one sample at a time: the package's own `evaluate()` is never
run. While the package is imported and the metric measured, the working folder is the job's own
(the folder `POISSON_LABS_JOB` names, which the job sets for Prove's child), or a scratch folder
of this process where no job named one; the package's telemetry is switched off and the variables that would
send results to the package's own service are out of the environment, so nothing is written
under the person's folder and nothing is sent but the judge's calls. A metric that raises, or
gives no score, is a `JudgeError`: the row is errored and never given an outcome.
"""

from __future__ import annotations

import atexit
import contextlib
import importlib.util
import inspect
import json
import os
import shutil
import tempfile
from collections.abc import Callable, Iterator, Mapping
from typing import TYPE_CHECKING, Any

from .rules import ADAPTERS, JudgeError, output_text
from .setup import resolve_symbol

if TYPE_CHECKING:
    from .generic import Judgement, Sample

__all__ = ["ADAPTERS", "AdapterMissing", "DeepevalAdapter", "JudgeModel", "RagasAdapter", "extra_of", "installed",
           "load_adapter"]

#: The most a judge's reply may run to on the Messages route, which requires a bound.
JUDGE_MAX_TOKENS = 4096
#: The most a judge's reply may run to on the Chat Completions route, where the tokens a model
#: thinks with count too. No model of the price table gives less than this.
JUDGE_MAX_COMPLETION_TOKENS = 16384
ANTHROPIC_VERSION = "2023-06-01"
#: How long one judge call may take, in seconds.
JUDGE_TIMEOUT_S = 600.0
#: Variables that switch an evaluation package's own telemetry off, set while it runs.
QUIET = {
    "DEEPEVAL_TELEMETRY_OPT_OUT": "YES",
    "DEEPEVAL_DISABLE_DOTENV": "1",
    "RAGAS_DO_NOT_TRACK": "true",
}
#: Variables that would send a metric's results to an evaluation package's own service, taken
#: out of the environment while it runs.
NEVER_SENT = ("CONFIDENT_API_KEY", "DEEPEVAL_API_KEY", "RAGAS_APP_TOKEN", "DEEPEVAL_RESULTS_FOLDER")


class AdapterMissing(ImportError):
    """A metric adapter whose package is not installed. `adapter` is its name and `extra` the
    extra that installs it."""

    def __init__(self, adapter: str) -> None:
        self.adapter = adapter
        self.extra = extra_of(adapter)
        super().__init__(f"the metric adapter {adapter} is not installed; install {self.extra}")


def extra_of(adapter: str) -> str:
    """The extra that installs an adapter's package: `poisson-labs[<adapter>]`."""
    return f"poisson-labs[{adapter}]"


def installed(adapter: str) -> bool:
    """Whether an adapter's package can be imported here. It is looked for, not imported."""
    try:
        return importlib.util.find_spec(adapter) is not None
    except (ImportError, ValueError):
        return False


def load_adapter(name: str | None) -> type[DeepevalAdapter] | type[RagasAdapter]:
    """The adapter class for `name`. `ValueError` for a name that is no adapter's;
    `AdapterMissing` when its package is not installed."""
    if name not in ADAPTERS:
        raise ValueError(f"{name!r} is not a metric adapter; the adapters are {', '.join(ADAPTERS)}")
    if not installed(str(name)):
        raise AdapterMissing(str(name))
    return {"deepeval": DeepevalAdapter, "ragas": RagasAdapter}[str(name)]


# ---------- the judge's model, through the gateway ----------


class JudgeModel:
    """The judge's model as the gateway serves it: one prompt in, the reply's text out, on the
    route of the model's provider (Chat Completions, or Anthropic's Messages), temperature 0,
    an output limit of its own on both, the placeholder where a key would be."""

    def __init__(self, model: str, base_url: str, key: str) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.key = key

    def ask(self, prompt: str) -> str:
        """The judge model's reply to one prompt; `JudgeError` when it gives none."""
        import httpx

        from .simuser import SAID_NOTHING, messages_reply, provider_of, trust

        turn = [{"role": "user", "content": str(prompt)}]
        if provider_of(self.model) == "anthropic":
            path, headers = "/messages", {"x-api-key": self.key, "anthropic-version": ANTHROPIC_VERSION}
            body: dict[str, Any] = {"model": self.model, "max_tokens": JUDGE_MAX_TOKENS, "temperature": 0, "messages": turn}
        else:
            path, headers = "/chat/completions", {"authorization": f"Bearer {self.key}"}
            body = {"model": self.model, "max_completion_tokens": JUDGE_MAX_COMPLETION_TOKENS, "temperature": 0, "messages": turn}
        try:
            answer = httpx.post(self.base_url + path, json=body, headers=headers, timeout=JUDGE_TIMEOUT_S, trust_env=False, verify=trust())
        except httpx.HTTPError as exc:
            raise JudgeError(f"the judge's call on {self.model} was not answered: {type(exc).__name__}") from exc
        if answer.status_code != 200:
            said = " ".join(answer.text.split())[:500]
            raise JudgeError(f"the judge's call on {self.model} was answered {answer.status_code}: {said}")
        try:
            doc = answer.json()
        except ValueError as exc:
            raise JudgeError(f"the judge's call on {self.model} was answered with a body that is not JSON") from exc
        if path == "/messages":
            reply, limit = messages_reply(doc), JUDGE_MAX_TOKENS
            cut = isinstance(doc, Mapping) and doc.get("stop_reason") == "max_tokens"
        else:
            try:
                choice = doc["choices"][0]
                reply, limit = str(choice["message"]["content"] or ""), JUDGE_MAX_COMPLETION_TOKENS
                cut = choice.get("finish_reason") == "length"
            except (KeyError, IndexError, TypeError, AttributeError) as exc:
                raise JudgeError(f"the judge's call on {self.model} was answered with no reply") from exc
        if cut and not reply.strip():
            raise JudgeError(SAID_NOTHING.format(call="the judge's call", model=self.model, limit=limit))
        return reply


# ---------- where a package runs ----------

_home: str | None = None


#: The variable a job names its own folder in, for Prove's child: an evaluation package's home.
JOB_VARIABLE = "POISSON_LABS_JOB"


def _scratch() -> str:
    """Where an evaluation package's own files go: the job's folder when the job named one,
    else a scratch folder of this process, removed at exit. Never the person's folder."""
    global _home
    job = os.environ.get(JOB_VARIABLE)
    if job and os.path.isdir(job):
        return job
    if _home is None or not os.path.isdir(_home):
        _home = tempfile.mkdtemp(prefix="poisson-labs-judge-")
        atexit.register(shutil.rmtree, _home, True)
    return _home


@contextlib.contextmanager
def _apart() -> Iterator[None]:
    """Run an evaluation package apart from the person's folder: the working folder is the
    job's own (or this process's scratch folder), the package's telemetry is off and its own service's variables
    are out of the environment. Everything is put back after."""
    names = (*QUIET, *NEVER_SENT)
    before = {name: os.environ.get(name) for name in names}
    try:
        cwd: str | None = os.getcwd()
    except OSError:
        cwd = None
    os.environ.update(QUIET)
    for name in NEVER_SENT:
        os.environ.pop(name, None)
    os.chdir(_scratch())
    try:
        yield
    finally:
        if cwd is not None:
            os.chdir(cwd)
        for name, value in before.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def _text(value: Any) -> str:
    """A sample's input or output as the text a metric reads: the string, or a table as JSON."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        return output_text(value)
    return str(value)


def _named(fn: Callable[..., Any], **options: Any) -> dict[str, Any]:
    """Those of `options` that `fn` takes by name: a metric is given only what it declares."""
    try:
        parameters = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return {}
    return {name: value for name, value in options.items() if name in parameters}


def _plain(value: Any) -> Any:
    """`value` when a row can hold it as JSON, else its text."""
    try:
        json.dumps(value)
    except (TypeError, ValueError):
        return str(value)
    return value


class _Adapter:
    """What both adapters share: the rule they were built for, and the judge's model."""

    #: The adapter's name, which is its package's and its extra's.
    name = ""

    def __init__(self, metric: str | None, *, model: str | None, gateway_judge_url: str, sentinel: str,
                 params: Mapping[str, Any] | None = None, cut: float | None = None, below: bool | None = None) -> None:
        if not metric or not model:
            raise JudgeError("a metric rule names its metric and its judge model")
        self.metric = str(metric)
        self.model = str(model)
        self.params = dict(params or {})
        self.cut = cut
        self.below = below
        self.judge_model = JudgeModel(self.model, gateway_judge_url, sentinel)

    def _resolve(self) -> Any:
        """The object the rule's `metric` names, imported; `JudgeError` when it cannot be."""
        try:
            return resolve_symbol(self.metric)
        except Exception as exc:
            raise JudgeError(f"the metric {self.metric} cannot be imported: {type(exc).__name__}: {exc}") from exc

    def _judgement(self, score: Any, passed: Any, raw: Mapping[str, Any]) -> Judgement:
        from .generic import Judgement

        if score is None or isinstance(score, bool) or not isinstance(score, (int, float)):
            raise JudgeError(f"the metric {self.metric} gave no score")
        return Judgement(score=float(score), passed=passed if isinstance(passed, bool) else None, metric=self.metric,
                         model=self.model, raw={k: _plain(v) for k, v in raw.items() if v is not None})


# ---------- deepeval ----------

#: What a deepeval metric may require of a test case, as the sample's field that holds it.
_DEEPEVAL_NEEDS = {"expected_output": "expected", "context": "context", "retrieval_context": "context",
                   "tools_called": "tools_called", "expected_tools": "tools_called"}


class DeepevalAdapter(_Adapter):
    """A metric of deepeval's public interface: a `BaseMetric` class, built with the judge's
    model as its `model` and the rule's `params`, and measured on one `LLMTestCase`."""

    name = "deepeval"

    def requirements(self) -> frozenset[str]:
        """The sample's fields the metric says it needs beyond the input and the output."""
        with _apart():
            needs = getattr(self._resolve(), "_required_params", None) or ()
        found = {_DEEPEVAL_NEEDS.get(str(getattr(need, "value", need))) for need in needs}
        return frozenset(name for name in found if name)

    def _model(self) -> Any:
        """The judge's model as deepeval takes a custom one: a `DeepEvalBaseLLM` whose every
        prompt goes to the gateway. It takes a prompt alone, so a metric that asks for a typed
        answer falls back to reading the reply's JSON itself."""
        from deepeval.models import DeepEvalBaseLLM

        ask, name = self.judge_model.ask, self.model

        class GatewayJudge(DeepEvalBaseLLM):  # type: ignore[misc]
            def load_model(self) -> Any:
                return None

            def generate(self, prompt: str) -> str:
                return ask(prompt)

            async def a_generate(self, prompt: str) -> str:
                return ask(prompt)

            def get_model_name(self) -> str:
                return name

        return GatewayJudge(name)

    def _case(self, sample: Sample) -> Any:
        from deepeval import test_case as cases

        context = list(sample.context) or None
        options: dict[str, Any] = {"expected_output": sample.expected, "context": context, "retrieval_context": context}
        tool_call = getattr(cases, "ToolCall", None)
        if tool_call is not None and sample.tools_called:
            options["tools_called"] = [tool_call(name=name) for name in sample.tools_called]
        return cases.LLMTestCase(input=_text(sample.input), actual_output=_text(sample.output), **options)

    def judge(self, sample: Sample) -> Judgement:
        """Measure the metric on one sample, its judge's calls through the gateway."""
        with _apart():
            metric_class = self._resolve()
            if not callable(metric_class):
                raise JudgeError(f"the metric {self.metric} is not a metric class")
            options = {"model": self._model(), **self.params}
            options.update({k: v for k, v in _named(metric_class, async_mode=False).items() if k not in options})
            metric = metric_class(**options)
            quiet = _named(metric.measure, _show_indicator=False, _log_metric_to_confident=False)
            returned = metric.measure(self._case(sample), **quiet)
            score = getattr(metric, "score", None)
            if score is None and isinstance(returned, (int, float)):
                score = returned
            passed = metric.is_successful() if score is not None and callable(getattr(metric, "is_successful", None)) else None
            raw = {"reason": getattr(metric, "reason", None), "threshold": getattr(metric, "threshold", None)}
        return self._judgement(score, passed, raw)


# ---------- ragas ----------


class RagasAdapter(_Adapter):
    """A metric of ragas's public interface: a single-turn metric (a class, built with the
    rule's `params`, or an instance), given the judge's model as its `llm` and scored on one
    `SingleTurnSample`."""

    name = "ragas"

    def requirements(self) -> frozenset[str]:
        """The sample's fields the metric says it needs beyond the input and the output, and
        `embeddings` for a metric that needs an embeddings endpoint, which cannot run here."""
        with _apart():
            metric = self._resolve()
        needs: set[str] = set()
        columns = getattr(metric, "_required_columns", None) or {}
        for names in (columns.values() if isinstance(columns, Mapping) else ()):
            for column in names:
                column = str(column).split(":", 1)[0]
                if column == "reference":
                    needs.add("expected")
                elif column in ("retrieved_contexts", "reference_contexts"):
                    needs.add("context")
        if _wants_embeddings(metric):
            needs.add("embeddings")
        return frozenset(needs)

    def _llm(self) -> Any:
        """The judge's model as ragas takes a custom one: a `BaseRagasLLM` whose every prompt
        goes to the gateway and comes back as one generation."""
        from ragas.llms import base

        ask = self.judge_model.ask
        result, generation = base.LLMResult, base.Generation

        class GatewayJudge(base.BaseRagasLLM):  # type: ignore[misc, name-defined]
            def generate_text(self, prompt: Any, n: int = 1, temperature: Any = None, stop: Any = None,
                              callbacks: Any = None) -> Any:
                text = prompt.to_string() if hasattr(prompt, "to_string") else str(prompt)
                return result(generations=[[generation(text=ask(text)) for _ in range(max(1, int(n)))]])

            async def agenerate_text(self, prompt: Any, n: int = 1, temperature: Any = None, stop: Any = None,
                                     callbacks: Any = None) -> Any:
                return self.generate_text(prompt, n=n, temperature=temperature, stop=stop, callbacks=callbacks)

            def is_finished(self, response: Any) -> bool:
                return True

        return GatewayJudge()

    def judge(self, sample: Sample) -> Judgement:
        """Score the metric on one sample, its judge's calls through the gateway."""
        with _apart():
            from ragas.dataset_schema import SingleTurnSample

            metric = self._resolve()
            if inspect.isclass(metric):
                metric = metric(**self.params)
            if _wants_embeddings(metric):
                raise JudgeError(f"the metric {self.metric} needs an embeddings endpoint, which the gateway does not serve")
            if not hasattr(metric, "single_turn_score"):
                raise JudgeError(f"the metric {self.metric} is not a single-turn metric")
            if hasattr(metric, "llm"):
                metric.llm = self._llm()
            turn = SingleTurnSample(user_input=_text(sample.input), response=_text(sample.output), reference=sample.expected,
                                    retrieved_contexts=list(sample.context) or None)
            score = metric.single_turn_score(turn)
        return self._judgement(score, None, {})


def _wants_embeddings(metric: Any) -> bool:
    """Whether a ragas metric declares an embeddings model among what it runs on."""
    fields = getattr(metric, "__dataclass_fields__", None) or {}
    return "embeddings" in fields or hasattr(metric, "embeddings")
