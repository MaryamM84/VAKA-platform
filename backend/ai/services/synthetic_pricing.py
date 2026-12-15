"""Explicitly fictional wage scenarios for demos, never market observations.

The server may opt in to these samples; an API caller must not be able to
choose the data source. No rows are inserted into tasks or payment tables.
"""

import json
import os
from pathlib import Path
from enum import StrEnum
from typing import Callable, Iterable

from .historical_pricing import (
    PriceBaseline,
    PriceDataSource,
    PricingQuery,
    WageSample,
    calculate_price_baseline,
)

DEMO_DATASET_VERSION = "vaka-pricing-demo-v2"
DEMO_DATASET_PATH = Path(__file__).resolve().parents[1] / "datasets" / "price_samples.json"


class PriceDatasetError(Exception):
    """The explicitly selected synthetic fixture cannot be read safely."""


def _load_demo_rows():
    try:
        with DEMO_DATASET_PATH.open(encoding="utf-8") as handle:
            data = json.load(handle)
        if (data["dataset_version"] != DEMO_DATASET_VERSION
                or data["synthetic"] is not True or data["currency_code"] != "IRR"
                or not isinstance(data["samples"], list)):
            raise ValueError("Invalid demo metadata.")
        for row in data["samples"]:
            if (not all(isinstance(row[key], str) and row[key].strip()
                        for key in ("parent_category_name", "category_name", "city"))
                    or type(row["duration_minutes"]) is not int
                    or not 1 <= row["duration_minutes"] <= 300
                    or type(row["wage_amount"]) is not int
                    or not 0 < row["wage_amount"] <= 2**63 - 1
                    or row["urgency"] not in ("LOW", "NORMAL", "HIGH", "URGENT")):
                raise ValueError("Invalid demo sample.")
        return data["samples"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise PriceDatasetError("Synthetic price dataset unavailable.") from None


def _key(value: str) -> str:
    return " ".join(value.translate(str.maketrans("يك", "یک")).replace("\u200c", " ").casefold().split())


def get_synthetic_wage_samples(
    *, category_id: str, category_name: str, parent_category_name: str,
) -> tuple[WageSample, ...]:
    """Return fixed synthetic scenarios for a recognized catalog category.

    Resolve catalog names on the server. Unknown categories have no demo data.
    City, duration and skills are not copied from the user's query to fabricate
    a match. Skill and urgency variation are not modeled by this demo fixture.
    """
    target = (_key(parent_category_name), _key(category_name))
    return tuple(
        WageSample(
            category_id=category_id, city=row["city"],
            duration_minutes=row["duration_minutes"],
            wage_amount=row["wage_amount"], urgency=row["urgency"],
        )
        for row in _load_demo_rows()
        if (_key(row["parent_category_name"]), _key(row["category_name"])) == target
    )


class PriceSourceMode(StrEnum):
    DISABLED = "disabled"
    SYNTHETIC = "synthetic"
    HISTORICAL = "historical"


def get_price_source_mode() -> PriceSourceMode:
    """Read server-only configuration; an unknown value fails closed."""
    value = os.getenv("VAKA_PRICE_DATA_SOURCE", "disabled").strip().lower()
    try:
        return PriceSourceMode(value)
    except ValueError:
        return PriceSourceMode.DISABLED


def select_price_baseline(
    query: PricingQuery,
    *,
    category_name: str,
    parent_category_name: str,
    historical_loader: Callable[[PricingQuery], Iterable[WageSample]] | None = None,
    mode: PriceSourceMode | None = None,
) -> PriceBaseline | None:
    """Select exactly one source; the historical loader is strictly lazy.

    Disabled returns None. Synthetic never reads historical data. Historical
    never falls back to synthetic samples, even when the database is empty.
    Mode overrides are for trusted backend code/tests, never API inputs.
    """
    selected = get_price_source_mode() if mode is None else mode
    if not isinstance(selected, PriceSourceMode):
        raise ValueError("Invalid price source mode.")
    if selected is PriceSourceMode.DISABLED:
        return None
    if selected is PriceSourceMode.SYNTHETIC:
        return calculate_price_baseline(
            query,
            get_synthetic_wage_samples(
                category_id=query.category_id,
                category_name=category_name,
                parent_category_name=parent_category_name,
            ),
            source=PriceDataSource.SYNTHETIC,
        )
    if historical_loader is None:
        # Historical support is not wired until a real loader is implemented.
        return PriceBaseline(PriceDataSource.HISTORICAL, 0, None, None)
    return calculate_price_baseline(
        query, historical_loader(query), source=PriceDataSource.HISTORICAL,
    )
