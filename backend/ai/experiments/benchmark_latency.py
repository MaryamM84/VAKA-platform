
import json
import re
import time
import statistics
import io

from pathlib import Path
from contextlib import redirect_stdout

import test_price_suggestion as price
import test_embeddings as embeddings


RUNS = 5
DELAY_SECONDS = 1


def benchmark(name, function):
    latencies = []
    failures = 0
    runs = []

    print(f"\nBenchmark: {name}")
    print("-" * 50)

    for i in range(1, RUNS + 1):
        output = io.StringIO()

        try:
            with redirect_stdout(output):
                result = function()

            match = re.search(
                r"Latency:\s*([\d.]+)\s*seconds",
                output.getvalue()
            )

            if result == 0 and match:
                latency = float(match.group(1))
                latencies.append(latency)

                runs.append({
                    "run": i,
                    "status": "passed",
                    "latency_seconds": latency
                })

                print(
                    f"Run {i}/{RUNS}: "
                    f"{latency:.2f}s - PASSED"
                )

            else:
                failures += 1

                runs.append({
                    "run": i,
                    "status": "failed"
                })

                print(f"Run {i}/{RUNS}: FAILED")

        except Exception as error:
            failures += 1

            runs.append({
                "run": i,
                "status": "failed",
                "error_type": type(error).__name__
            })

            print(
                f"Run {i}/{RUNS}: "
                f"{type(error).__name__}"
            )

        if i < RUNS:
            time.sleep(DELAY_SECONDS)

    summary = {
        "experiment": name,
        "total_runs": RUNS,
        "successful_runs": len(latencies),
        "failed_runs": failures,
        "success_rate": len(latencies) / RUNS,
        "runs": runs
    }

    if latencies:
        summary.update({
            "mean_seconds": round(
                statistics.mean(latencies), 3
            ),
            "median_seconds": round(
                statistics.median(latencies), 3
            ),
            "min_seconds": min(latencies),
            "max_seconds": max(latencies)
        })

    print("\nBenchmark summary:")
    print(json.dumps(summary, indent=2))

    return summary


def main():
    print("Starting VAKA AI latency benchmark...")

    results = [
        benchmark(
            "AI Price Suggestion",
            price.main
        ),
        benchmark(
            "Semantic Recommendation",
            embeddings.main
        )
    ]

    report = {
        "dataset": "synthetic",
        "price_model": price.model,
        "embedding_model": embeddings.model,
        "results": results
    }

    output_path = (
        Path(__file__).resolve().parent
        / "latency_results.json"
    )

    output_path.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("\nResults saved to:")
    print(output_path)

    if any(r["failed_runs"] for r in results):
        print("\nBenchmark completed with failures.")
        return 1

    print("\nAll benchmark requests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
