
import time
from pathlib import Path

from dotenv import dotenv_values

from ai.adapters.base import (
    TaskAnalysisInput,
    AIAdapterError,
)
from ai.adapters.avalai import AvalAIAdapter


def main():
    env_path = (
        Path(__file__).resolve().parents[1] / ".env"
    )

    config = dotenv_values(env_path)

    required_keys = [
        "AVALAI_API_KEY",
        "AVALAI_BASE_URL",
        "AVALAI_MODEL",
    ]

    for key in required_keys:
        if not config.get(key):
            print(f"Missing configuration: {key}")
            return 1

    adapter = AvalAIAdapter(
        api_key=config["AVALAI_API_KEY"],
        base_url=config["AVALAI_BASE_URL"],
        model=config["AVALAI_MODEL"],
    )

    test_cases = [
        (
            "Consistent task",
            TaskAnalysisInput(
                title="خرید و تحویل دسته گل",
                description=(
                    "خرید یک دسته گل از گل فروشی "
                    "نزدیک دانشگاه و تحویل آن"
                ),
                estimated_duration_minutes=60,
            ),
        ),
        (
            "Title-description mismatch",
            TaskAnalysisInput(
                title="خرید دسته گل",
                description=(
                    "طراحی و آماده سازی یک ارائه "
                    "پاورپوینت بیست اسلایدی"
                ),
                estimated_duration_minutes=90,
            ),
        ),
        (
            "Unreasonable duration",
            TaskAnalysisInput(
                title="مرتب سازی انبار فروشگاه",
                description=(
                    "شمارش و مرتب سازی 200 محصول "
                    "و ثبت مشخصات آنها در فایل اکسل"
                ),
                estimated_duration_minutes=5,
            ),
        ),
    ]

    failures = 0

    print("Starting AvalAI adapter smoke test...")
    print(f"Model: {adapter.model}")

    for name, task in test_cases:
        print("\n" + "=" * 50)
        print(f"Scenario: {name}")
        print(f"Title: {task.title}")
        print(
            f"Estimated duration: "
            f"{task.estimated_duration_minutes}"
        )

        start = time.perf_counter()

        try:
            result = adapter.analyze_task(task)

            elapsed = time.perf_counter() - start

            print(f"Latency: {elapsed:.2f} seconds")

            print(
                "Title-description consistent:",
                result.title_description_consistent
            )

            print(
                "Duration reasonable:",
                result.duration_is_reasonable
            )

            print(
                "Suggested duration:",
                result.suggested_duration_minutes
            )

            print("Needs review:", result.needs_review)
            print("Reason:", result.reason)

        except AIAdapterError as error:
            failures += 1
            print(f"Adapter error: {error}")

    print("\nSmoke test completed.")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
