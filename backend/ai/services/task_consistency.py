
"""Advisory task consistency analysis with graceful fallback."""

import logging
from dataclasses import dataclass
from enum import StrEnum

from ai.adapters.base import (
    AIAdapter,
    AIAdapterError,
    TaskAnalysisInput,
    TaskAnalysisResult,
)
from ai.adapters.factory import get_ai_adapter


logger = logging.getLogger(__name__)


class TaskConsistencyStatus(StrEnum):
    CONSISTENT = "consistent"
    NEEDS_REVIEW = "needs_review"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class TaskConsistencyOutcome:
    """Provider-independent outcome returned to the application."""

    status: TaskConsistencyStatus
    analysis: TaskAnalysisResult | None
    message: str

    @property
    def ai_available(self) -> bool:
        return self.status != TaskConsistencyStatus.UNAVAILABLE

    @property
    def needs_review(self) -> bool:
        return self.status == TaskConsistencyStatus.NEEDS_REVIEW

    @property
    def is_advisory(self) -> bool:
        return True

    def to_dict(self) -> dict:
        return {
            "status": self.status.value,
            "ai_available": self.ai_available,
            "needs_review": self.needs_review,
            "is_advisory": self.is_advisory,
            "message": self.message,
            "title_description_consistent": (
                self.analysis.title_description_consistent
                if self.analysis is not None
                else None
            ),
            "duration_is_reasonable": (
                self.analysis.duration_is_reasonable
                if self.analysis is not None
                else None
            ),
            "suggested_duration_minutes": (
                self.analysis.suggested_duration_minutes
                if self.analysis is not None
                else None
            ),
            "reason": (
                self.analysis.reason
                if self.analysis is not None
                else None
            ),
        }


class TaskConsistencyService:
    """Analyze tasks without making AI a mandatory dependency."""

    def __init__(
        self,
        adapter: AIAdapter | None = None,
    ):
        self.adapter = adapter

    def analyze(
        self,
        *,
        title: str,
        description: str,
        estimated_duration_minutes: int,
    ) -> TaskConsistencyOutcome:

        self._validate_input(
            title,
            description,
            estimated_duration_minutes,
        )

        task = TaskAnalysisInput(
            title=title.strip(),
            description=description.strip(),
            estimated_duration_minutes=estimated_duration_minutes,
        )

        try:
            adapter = (
                self.adapter
                if self.adapter is not None
                else get_ai_adapter()
            )

            result = adapter.analyze_task(task)

        except AIAdapterError:
            logger.warning(
                "AI task consistency analysis unavailable."
            )

            return TaskConsistencyOutcome(
                status=TaskConsistencyStatus.UNAVAILABLE,
                analysis=None,
                message=(
                    "بررسی هوشمند در حال حاضر در دسترس نیست. "
                    "می‌توانید ثبت کار را ادامه دهید."
                ),
            )

        if result.needs_review:
            return TaskConsistencyOutcome(
                status=TaskConsistencyStatus.NEEDS_REVIEW,
                analysis=result,
                message=(
                    "لطفاً عنوان، توضیحات یا مدت زمان "
                    "کار را بازبینی کنید."
                ),
            )

        return TaskConsistencyOutcome(
            status=TaskConsistencyStatus.CONSISTENT,
            analysis=result,
            message=(
                "عنوان، توضیحات و مدت زمان کار "
                "سازگار به نظر می‌رسند."
            ),
        )

    @staticmethod
    def _validate_input(
        title: str,
        description: str,
        estimated_duration_minutes: int,
    ) -> None:

        if not isinstance(title, str) or not title.strip():
            raise ValueError("Task title is required.")

        if (
            not isinstance(description, str)
            or not description.strip()
        ):
            raise ValueError("Task description is required.")

        if (
            type(estimated_duration_minutes) is not int
            or not 1 <= estimated_duration_minutes <= 300
        ):
            raise ValueError(
                "Task duration must be between 1 and 300 minutes."
            )
