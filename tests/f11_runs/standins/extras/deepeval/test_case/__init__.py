"""`deepeval.test_case.LLMTestCase`: the sample a metric measures."""

from dataclasses import dataclass
from typing import Any, List, Optional


@dataclass
class LLMTestCase:
    input: str
    actual_output: str
    expected_output: Optional[str] = None
    context: Optional[List[str]] = None
    retrieval_context: Optional[List[str]] = None
    tools_called: Optional[List[Any]] = None
    expected_tools: Optional[List[Any]] = None
