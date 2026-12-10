
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError


load_dotenv(
    Path(__file__).resolve().parent.parent / ".env",
    override=True
)

client = OpenAI(
    api_key=os.environ["AVALAI_API_KEY"],
    base_url=os.environ["AVALAI_BASE_URL"],
    timeout=30.0,
    max_retries=0
)

PACKAGE_MODELS = [
    "gpt-6.2-astra",
    "gpt-6.2-sol",
    "gpt-6.1-sol",
    "gpt-6.1-terra",
    "gpt-6-astra",
    "gpt-6-sol",
    "gpt-6-luna",
    "gpt-5.6-sol",
    "gpt-5.6-terra",
    "gpt-5.6-luna",
    "gpt-image-2.5-sunburst",
    "gpt-image-2.5-flare",
    "gpt-image-2",
    "gpt-5.4",
    "gpt-5.4-mini",
    "gpt-5.4-nano",
    "gpt-5.3-codex",
    "text-embedding-3-large",
    "text-embedding-3-small"
]

SELECTED_MODELS = [
    "gpt-5.4-mini",
    "text-embedding-3-small"
]


def main():
    print("Starting AvalAI model availability test...")

    start = time.perf_counter()

    try:
        response = client.models.list()

        elapsed = time.perf_counter() - start

        available_models = {
            model.id for model in response
        }

        print(f"\nLatency: {elapsed:.2f} seconds")
        print(f"Total listed models: {len(available_models)}")

        print("\nOpenAI special package models:")
        print("-" * 50)

        for model in PACKAGE_MODELS:
            status = (
                "LISTED"
                if model in available_models
                else "NOT LISTED"
            )

            print(f"{model}: {status}")

        print("\nSelected VAKA models:")
        print("-" * 50)

        for model in SELECTED_MODELS:
            status = (
                "LISTED"
                if model in available_models
                else "NOT LISTED"
            )

            print(f"{model}: {status}")

        if all(
            model in available_models
            for model in SELECTED_MODELS
        ):
            print("\nModel listing test passed.")
            return 0

        print("\nSelected model missing from listing.")
        return 1

    except OpenAIError as error:
        print(f"API error: {type(error).__name__}")
        print(
            f"HTTP status: "
            f"{getattr(error, 'status_code', 'N/A')}"
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
