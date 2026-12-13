"""A stand-in for the `deepeval` package: the part of its public interface a custom judge model
and a custom metric stand on (`models.DeepEvalBaseLLM`, `test_case.LLMTestCase`,
`metrics.BaseMetric`). It evaluates nothing, calls no model and sends no telemetry. F11.64 is
held on it and is still to be confirmed on the real package."""

STAND_IN = True
__version__ = "0.0.0+standin"
