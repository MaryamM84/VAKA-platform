import math

from .base import AIAdapter, AIAdapterError
from .mock import MockAIAdapter


def get_ai_adapter(config=None) -> AIAdapter:
    """Return the configured AI adapter."""

    if config is None:
        from django.conf import settings
        config = settings

    provider = str(
        getattr(config, "VAKA_AI_PROVIDER", "disabled")
    ).strip().lower()

    if provider == "disabled":
        raise AIAdapterError("AI service is disabled.")

    if provider == "mock":
        if not getattr(config, "DEBUG", False):
            raise AIAdapterError(
                "Mock AI provider is restricted to debug environments."
            )
        return MockAIAdapter()

    if provider != "avalai":
        raise AIAdapterError("Unsupported AI provider.")

    api_key = getattr(
        config, "AVALAI_API_KEY", ""
    ).strip()

    base_url = getattr(
        config, "AVALAI_BASE_URL", ""
    ).strip()

    model = getattr(
        config, "AVALAI_MODEL", ""
    ).strip()

    if not api_key or not base_url or not model:
        raise AIAdapterError(
            "AI configuration is incomplete."
        )

    try:
        timeout = float(
            getattr(
                config,
                "AVALAI_TIMEOUT_SECONDS",
                8.0
            )
        )

        if not math.isfinite(timeout):
            raise ValueError

        if not 0 < timeout <= 30:
            raise ValueError

    except (ValueError, TypeError):
        raise AIAdapterError(
            "Invalid AI timeout configuration."
        ) from None

    try:
        from .avalai import AvalAIAdapter
    except ImportError:
        raise AIAdapterError(
            "AI provider dependencies are unavailable."
        ) from None

    return AvalAIAdapter(
        api_key=api_key,
        base_url=base_url,
        model=model,
        timeout=timeout,
    )
