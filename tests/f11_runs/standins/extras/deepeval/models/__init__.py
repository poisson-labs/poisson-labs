"""`deepeval.models.DeepEvalBaseLLM`: what a custom judge model subclasses."""

from abc import ABC, abstractmethod
from typing import Any, Optional


class DeepEvalBaseLLM(ABC):
    def __init__(self, model_name: Optional[str] = None, *args: Any, **kwargs: Any):
        self.model_name = model_name
        self.model = self.load_model(*args, **kwargs)

    @abstractmethod
    def load_model(self, *args: Any, **kwargs: Any) -> Any: ...

    @abstractmethod
    def generate(self, *args: Any, **kwargs: Any) -> str: ...

    @abstractmethod
    async def a_generate(self, *args: Any, **kwargs: Any) -> str: ...

    @abstractmethod
    def get_model_name(self, *args: Any, **kwargs: Any) -> str: ...
