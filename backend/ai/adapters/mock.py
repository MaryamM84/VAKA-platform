
from .base import (
    AIAdapter,
    AIAdapterError,
    TaskAnalysisInput,
    TaskAnalysisResult,
)


class MockAIAdapter(AIAdapter):
    """Deterministic AI adapter for automated tests."""

    def __init__(
        self,
        result: TaskAnalysisResult | None = None,
        *,
        should_fail: bool = False,
    ):
        self.result = result
        self.should_fail = should_fail

    def analyze_price(self, task):
        from .price_analysis import PriceAnalysisResult

        if self.should_fail:
            raise AIAdapterError("Simulated AI price analysis failure.")
        # Mock never represents live AI. The service uses the baseline fallback.
        return PriceAnalysisResult(None, None, None, "Mock price analysis.")

    def analyze_task(
        self,
        task: TaskAnalysisInput,
    ) -> TaskAnalysisResult:

        if self.should_fail:
            raise AIAdapterError(
                "Simulated AI service failure."
            )

        if self.result is not None:
            return self.result

        return TaskAnalysisResult(
            title_description_consistent=True,
            duration_is_reasonable=True,
            suggested_duration_minutes=(
                task.estimated_duration_minutes
            ),
            reason="Mock analysis: task is consistent.",
        )
