"""`deepeval.metrics.BaseMetric`: what a custom metric subclasses."""

from typing import Any, Optional


class BaseMetric:
    threshold: float = 0.5
    score: Optional[float] = None
    reason: Optional[str] = None
    success: Optional[bool] = None
    async_mode: bool = False

    def measure(self, test_case: Any, *args: Any, **kwargs: Any) -> float:
        raise NotImplementedError

    async def a_measure(self, test_case: Any, *args: Any, **kwargs: Any) -> float:
        return self.measure(test_case, *args, **kwargs)

    def is_successful(self) -> bool:
        return bool(self.success)
