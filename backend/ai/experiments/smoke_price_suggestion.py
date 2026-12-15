"""Explicit opt-in paid smoke; synthetic inputs, no ORM or payment writes.

Run from backend with VAKA_RUN_LIVE_PRICE_SMOKE=1 and configured AvalAI.
"""

import os


def main():
    if os.getenv("VAKA_RUN_LIVE_PRICE_SMOKE") != "1":
        raise SystemExit("Set VAKA_RUN_LIVE_PRICE_SMOKE=1 to permit one paid request.")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()
    from django.conf import settings
    from ai.services.historical_pricing import PricingQuery
    from ai.services.price_suggestion import PriceSuggestionService
    from ai.services.synthetic_pricing import PriceSourceMode
    import json
    if settings.VAKA_AI_PROVIDER != "avalai":
        raise SystemExit("Set VAKA_AI_PROVIDER=avalai for this smoke test.")
    outcome = PriceSuggestionService(mode=PriceSourceMode.SYNTHETIC).suggest(
        query=PricingQuery("demo-flowers", "تهران", 60), title="خرید گل",
        description="خرید و تحویل یک دسته گل", category_name="خرید گل و هدیه",
        parent_category_name="خرید و تهیه اقلام",
    )
    print(json.dumps(outcome.to_dict(), ensure_ascii=True, indent=2))
    if not outcome.ai_available or outcome.estimation_method != "ai":
        raise SystemExit("Live provider did not return a valid independent AI estimate.")


if __name__ == "__main__":
    main()
