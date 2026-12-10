
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError


# Load AI configuration
env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(env_path, override=True)

api_key = os.getenv("AVALAI_API_KEY")
base_url = os.getenv("AVALAI_BASE_URL")
model = os.getenv("AVALAI_MODEL")


def main():
    if not api_key or not base_url or not model:
        print("ERROR: Missing AvalAI configuration.")
        return 1

    client = OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=30.0,
        max_retries=0,
    )

    print("Starting AvalAI connection test...")
    print(f"Model: {model}")

    start_time = time.perf_counter()

    try:
        response = client.responses.create(
            model=model,
            input="فقط بنویس: اتصال به هوش مصنوعی واکا موفق بود.",
            max_output_tokens=256,
            store=False,
        )

        elapsed = time.perf_counter() - start_time

        print(f"Status: {response.status}")
        print(f"Latency: {elapsed:.2f} seconds")
        print(f"Response: {response.output_text}")

        if response.usage:
            print(f"Input tokens: {response.usage.input_tokens}")
            print(f"Output tokens: {response.usage.output_tokens}")
            print(f"Total tokens: {response.usage.total_tokens}")

        if response.status != "completed" or not response.output_text:
            print("Connection test incomplete.")
            return 1

        print("Connection test passed.")
        return 0

    except OpenAIError as error:
        print("Connection test failed.")
        print(f"Error type: {type(error).__name__}")
        print(f"HTTP status: {getattr(error, 'status_code', 'N/A')}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
