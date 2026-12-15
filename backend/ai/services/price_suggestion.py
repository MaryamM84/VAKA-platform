"""Advisory price orchestration. No ORM queries, writes or payment changes."""

import logging
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Callable, Iterable

from ai.adapters.base import AIAdapter, AIAdapterError
from ai.adapters.mock import MockAIAdapter
from ai.adapters.price_analysis import (
    ComparablePriceSample,
    PriceAnalysisInput,
    PriceAnalysisResult,
    validate_price_analysis,
)
from .historical_pricing import PricingQuery, WageSample
from .synthetic_pricing import (
    DEMO_DATASET_VERSION,
    PriceDatasetError,
    PriceSourceMode,
    get_price_source_mode,
    select_price_baseline,
)

logger = logging.getLogger(__name__)
BASELINE_VERSION = "vaka-price-baseline-v1"
DEMO_NOTICE = "این تخمین بر اساس داده‌های مصنوعی دمو است و قیمت واقعی بازار نیست."


class PriceSuggestionStatus(StrEnum):
    AVAILABLE = "available"
    INSUFFICIENT_DATA = "insufficient_data"
    DISABLED = "disabled"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class PriceSuggestionOutcome:
    status: PriceSuggestionStatus
    data_source: str | None = None
    sample_count: int = 0
    historical_sample_count: int = 0
    ai_min_amount: int | None = None
    ai_max_amount: int | None = None
    baseline_min_amount: int | None = None
    baseline_max_amount: int | None = None
    difficulty_level: int | None = None
    ai_available: bool = False
    estimation_method: str | None = None
    model_version: str | None = None
    dataset_version: str | None = None
    reason: str = ""
    currency_code: str = "IRR"
    is_advisory: bool = True

    @property
    def selected_min_amount(self) -> int | None:
        return self.ai_min_amount if self.ai_available else self.baseline_min_amount

    @property
    def selected_max_amount(self) -> int | None:
        return self.ai_max_amount if self.ai_available else self.baseline_max_amount

    def to_dict(self) -> dict:
        return {**asdict(self), "status": self.status.value}


def get_ai_adapter() -> AIAdapter:
    """Resolve the shared factory only when grounded data permits AI calls."""
    from ai.adapters.factory import get_ai_adapter as factory

    return factory()


class PriceSuggestionService:
    """Use one configured source; prefer independent AI, otherwise the baseline.

    Source mode and loader overrides are trusted backend dependencies, not
    request fields. No real history loader is configured by default.
    """

    def __init__(
        self,
        adapter: AIAdapter | None = None,
        *,
        mode: PriceSourceMode | None = None,
        historical_loader: Callable[[PricingQuery], Iterable[WageSample]] | None = None,
    ):
        self.adapter = adapter
        self.mode = mode
        self.historical_loader = historical_loader

    def suggest(
        self,
        *,
        query: PricingQuery,
        title: str,
        description: str,
        category_name: str,
        parent_category_name: str,
        skill_names: tuple[str, ...] = (),
    ) -> PriceSuggestionOutcome:
        self._validate_text(title, description, category_name, parent_category_name, skill_names)
        mode = get_price_source_mode() if self.mode is None else self.mode
        if not isinstance(mode, PriceSourceMode):
            raise ValueError("Invalid price source mode.")
        if mode is PriceSourceMode.DISABLED:
            return PriceSuggestionOutcome(
                PriceSuggestionStatus.DISABLED,
                reason="پیشنهاد قیمت غیرفعال است؛ دستمزد را دستی تعیین کنید.",
            )
        if mode is PriceSourceMode.HISTORICAL and self.historical_loader is None:
            return PriceSuggestionOutcome(
                PriceSuggestionStatus.UNAVAILABLE,
                data_source=mode.value,
                reason="منبع داده تاریخی هنوز در دسترس نیست؛ دستمزد را دستی تعیین کنید.",
            )
        try:
            baseline = select_price_baseline(
                query,
                category_name=category_name,
                parent_category_name=parent_category_name,
                historical_loader=self.historical_loader,
                mode=mode,
            )
        except PriceDatasetError:
            logger.warning("Synthetic price dataset unavailable.")
            return PriceSuggestionOutcome(
                PriceSuggestionStatus.UNAVAILABLE, data_source=mode.value,
                reason=DEMO_NOTICE + " فایل نمونه‌ها در دسترس نیست؛ دستمزد را دستی تعیین کنید.",
            )
        # Both active modes return a baseline, even for empty samples.
        assert baseline is not None
        source = baseline.source.value
        demo = source == PriceSourceMode.SYNTHETIC.value
        common = {
            "data_source": source,
            "sample_count": baseline.sample_count,
            "historical_sample_count": baseline.sample_count if not demo else 0,
            "dataset_version": DEMO_DATASET_VERSION if demo else None,
        }
        if not baseline.available:
            return PriceSuggestionOutcome(
                PriceSuggestionStatus.INSUFFICIENT_DATA,
                **common,
                reason=(DEMO_NOTICE + " " if demo else "")
                + "نمونه مشابه کافی برای تخمین معتبر وجود ندارد؛ دستمزد را دستی تعیین کنید.",
            )

        task = PriceAnalysisInput(
            title=title.strip(), description=description.strip(),
            category_name=category_name.strip(), city=query.city.strip(),
            estimated_duration_minutes=query.duration_minutes, urgency=query.urgency,
            skill_names=tuple(name.strip() for name in skill_names),
            data_source=source,
            samples=tuple(ComparablePriceSample(
                wage_amount=sample.wage_amount,
                duration_minutes=sample.duration_minutes,
                urgency=sample.urgency,
                matching_skill_count=len(query.skill_ids & sample.skill_ids),
            ) for sample in baseline.samples),
        )
        common.update(
            baseline_min_amount=baseline.suggested_min_amount,
            baseline_max_amount=baseline.suggested_max_amount,
        )
        try:
            adapter = self.adapter if self.adapter is not None else get_ai_adapter()
            if isinstance(adapter, MockAIAdapter):
                raise AIAdapterError("Mock is not live AI.")
            result = adapter.analyze_price(task)
            if not isinstance(result, PriceAnalysisResult):
                raise AIAdapterError("Invalid price analysis result.")
            # Validate again at the service boundary, even for custom providers.
            result = validate_price_analysis(asdict(result), task)
        except AIAdapterError:
            logger.warning("AI price analysis unavailable; using grounded baseline.")
            return PriceSuggestionOutcome(
                PriceSuggestionStatus.AVAILABLE,
                **common,
                estimation_method="baseline",
                model_version=BASELINE_VERSION,
                reason=(DEMO_NOTICE + " " if demo else "")
                + "بازه پایه از دستمزد نمونه‌های مشابه محاسبه شده؛ تحلیل AI در دسترس نیست.",
            )
        model = getattr(adapter, "model", None)
        version = model.strip() if isinstance(model, str) and model.strip() else "ai-independent-v1"
        return PriceSuggestionOutcome(
            PriceSuggestionStatus.AVAILABLE,
            **common,
            ai_min_amount=result.ai_min_amount,
            ai_max_amount=result.ai_max_amount,
            difficulty_level=result.difficulty_level,
            ai_available=True,
            estimation_method="ai",
            model_version=version[:80],
            reason=(DEMO_NOTICE + " " if demo else "") + result.reason,
        )

    @staticmethod
    def _validate_text(title, description, category_name, parent_category_name, skill_names):
        for text, maximum in ((title, 180), (description, 4000), (category_name, 120)):
            if not isinstance(text, str) or not text.strip() or len(text) > maximum:
                raise ValueError("Invalid price suggestion text.")
        if not isinstance(parent_category_name, str) or len(parent_category_name) > 120:
            raise ValueError("Invalid parent category name.")
        if not isinstance(skill_names, tuple) or len(skill_names) > 50 or any(
            not isinstance(name, str) or not name.strip() or len(name) > 120
            for name in skill_names
        ):
            raise ValueError("Invalid price suggestion skills.")
