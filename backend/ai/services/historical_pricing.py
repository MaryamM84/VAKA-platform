"""Deterministic, advisory wage baseline; independent of Django and AI.

Callers must supply eligible, authorized, deduplicated historical transactions
(or explicitly synthetic demo samples). No market rates are invented here.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from fractions import Fraction
from math import ceil, floor
from typing import Iterable


MIN_SAMPLES = 5
MAX_SAMPLES = 30
MAX_AMOUNT = 2**63 - 1
URGENCIES = frozenset({"LOW", "NORMAL", "HIGH", "URGENT"})


class PriceDataSource(StrEnum):
    HISTORICAL = "historical"
    SYNTHETIC = "synthetic"


def _city_key(city: str) -> str:
    return " ".join(city.translate(str.maketrans("يك", "یک")).casefold().split())


def _valid_duration(value: int) -> bool:
    return type(value) is int and 1 <= value <= 300


@dataclass(frozen=True)
class PricingQuery:
    category_id: str
    city: str
    duration_minutes: int
    urgency: str = "NORMAL"
    skill_ids: frozenset[str] = frozenset()


@dataclass(frozen=True)
class WageSample:
    category_id: str
    city: str
    duration_minutes: int
    wage_amount: int
    urgency: str = "NORMAL"
    skill_ids: frozenset[str] = frozenset()


@dataclass(frozen=True)
class PriceBaseline:
    source: PriceDataSource
    sample_count: int
    suggested_min_amount: int | None
    suggested_max_amount: int | None
    currency_code: str = "IRR"
    samples: tuple[WageSample, ...] = field(default=(), repr=False)

    @property
    def available(self) -> bool:
        return self.suggested_min_amount is not None


def _percentile(values: list[Fraction], fraction: Fraction) -> Fraction:
    """Linear interpolation of sorted values, using exact arithmetic."""
    position = (len(values) - 1) * fraction
    lower = floor(position)
    upper = ceil(position)
    return values[lower] + (values[upper] - values[lower]) * (position - lower)


def calculate_price_baseline(
    query: PricingQuery,
    samples: Iterable[WageSample],
    *,
    source: PriceDataSource,
) -> PriceBaseline:
    """Estimate from similar jobs, using the middle 50% of normalized wages.

    Samples must be in IRR and ordered most recent first when recency matters.
    Match exact category and normalized city, and durations within a factor of
    two. Prefer skill coverage, matching urgency, then closest duration.
    Do not mix synthetic and historical rows; source is supplied explicitly.
    """
    if not isinstance(source, PriceDataSource):
        raise ValueError("An explicit price data source is required.")
    if (
        not isinstance(query.category_id, str) or not query.category_id.strip()
        or not isinstance(query.city, str) or not _city_key(query.city)
        or not _valid_duration(query.duration_minutes)
        or query.urgency not in URGENCIES
    ):
        raise ValueError("Invalid pricing query.")

    city = _city_key(query.city)
    duration = query.duration_minutes
    comparable = [
        sample for sample in samples
        if sample.category_id == query.category_id
        and isinstance(sample.city, str)
        and _city_key(sample.city) == city
        and _valid_duration(sample.duration_minutes)
        and duration <= 2 * sample.duration_minutes
        and sample.duration_minutes <= 2 * duration
        and type(sample.wage_amount) is int
        and 0 < sample.wage_amount <= MAX_AMOUNT
        and sample.urgency in URGENCIES
    ]
    comparable.sort(key=lambda s: (
        -len(query.skill_ids & s.skill_ids),
        s.urgency != query.urgency,
        abs(s.duration_minutes - duration),
    ))
    selected = tuple(comparable[:MAX_SAMPLES])
    count = len(selected)
    if count < MIN_SAMPLES:
        return PriceBaseline(source, count, None, None, samples=selected)

    normalized = sorted(
        Fraction(sample.wage_amount * duration, sample.duration_minutes)
        for sample in selected
    )
    lower = max(1, floor(_percentile(normalized, Fraction(1, 4))))
    upper = ceil(_percentile(normalized, Fraction(3, 4)))
    if upper > MAX_AMOUNT:
        return PriceBaseline(source, count, None, None, samples=selected)
    return PriceBaseline(source, count, lower, upper, samples=selected)
