
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .price_analysis import PriceAnalysisInput, PriceAnalysisResult


class AIAdapterError(Exception):
    """Raised when an external AI operation fails."""


@dataclass(frozen=True)
class TaskAnalysisInput:
    """Input required for AT-01 task consistency analysis."""

    title: str
    description: str
    estimated_duration_minutes: int


@dataclass(frozen=True)
class TaskAnalysisResult:
    """Provider-independent AI analysis result."""

    title_description_consistent: bool | None
    duration_is_reasonable: bool | None
    suggested_duration_minutes: int | None
    reason: str

    @property
    def needs_review(self) -> bool:
        return (
            self.title_description_consistent is not True
            or self.duration_is_reasonable is not True
        )


class AIAdapter(ABC):
    """Common interface for replaceable AI providers."""

    @abstractmethod
    def analyze_task(
        self,
        task: TaskAnalysisInput,
    ) -> TaskAnalysisResult:
        """Analyze task title, description, and duration."""
        raise NotImplementedError

    def analyze_price(self, task: "PriceAnalysisInput") -> "PriceAnalysisResult":
        """Optional price capability; unsupported providers fail safely."""
        raise AIAdapterError("AI price analysis is unavailable.")
