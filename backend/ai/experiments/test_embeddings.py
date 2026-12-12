
import os
import math
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError


# Load AvalAI configuration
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

model = os.environ["AVALAI_EMBEDDING_MODEL"]


# Synthetic worker profile
worker = {
    "id": "W001",
    "interests": [
        "خرید",
        "گل و گیاه",
        "خرید هدیه",
        "تحویل بسته"
    ],
    "skills": [
        "خرید",
        "مسیریابی شهری",
        "تحویل کالا"
    ],
    "completed_tasks": [
        "خرید هدیه تولد",
        "دریافت بسته پستی",
        "خرید گل"
    ]
}


# Synthetic candidate tasks
tasks = [
    {
        "id": "T001",
        "title": "خرید و تحویل دسته گل",
        "description": "خرید گل و تحویل به گیرنده",
        "relevant": True
    },
    {
        "id": "T002",
        "title": "دریافت بسته پستی",
        "description": "دریافت بسته از اداره پست و تحویل آن",
        "relevant": True
    },
    {
        "id": "T003",
        "title": "تهیه هدیه تولد",
        "description": "انتخاب و خرید هدیه مناسب جشن تولد",
        "relevant": True
    },
    {
        "id": "T004",
        "title": "خرید اقلام فروشگاهی",
        "description": "خرید چند قلم کالا از فروشگاه",
        "relevant": True
    },
    {
        "id": "T005",
        "title": "شست‌وشوی خودرو",
        "description": "تمیز کردن و شستن خودرو در محل",
        "relevant": False
    },
    {
        "id": "T006",
        "title": "مرتب‌سازی و نظافت منزل",
        "description": "نظافت و مرتب کردن اتاق‌ها",
        "relevant": False
    }
]


def build_worker_text(worker):
    return (
        "علایق: " + "، ".join(worker["interests"])
        + "\nمهارت‌ها: " + "، ".join(worker["skills"])
        + "\nکارهای قبلی: "
        + "، ".join(worker["completed_tasks"])
    )


def build_task_text(task):
    return (
        task["title"]
        + "\n"
        + task["description"]
    )


def cosine_similarity(vector_a, vector_b):
    if not vector_a or len(vector_a) != len(vector_b):
        raise ValueError("Invalid vector dimensions.")

    dot_product = sum(
        a * b for a, b in zip(vector_a, vector_b)
    )

    norm_a = math.sqrt(
        sum(a * a for a in vector_a)
    )

    norm_b = math.sqrt(
        sum(b * b for b in vector_b)
    )

    if norm_a == 0 or norm_b == 0:
        raise ValueError("Zero-length vector.")

    score = dot_product / (norm_a * norm_b)

    if not math.isfinite(score):
        raise ValueError("Invalid similarity score.")

    return max(-1.0, min(1.0, score))


def main():
    print("Starting AvalAI embedding test...")
    print(f"Model: {model}")
    print(f"Worker: {worker['id']}")
    print(f"Candidate tasks: {len(tasks)}")

    texts = [build_worker_text(worker)]

    texts.extend(
        build_task_text(task)
        for task in tasks
    )

    start = time.perf_counter()

    try:
        response = client.embeddings.create(
            model=model,
            input=texts,
            encoding_format="float"
        )

        elapsed = time.perf_counter() - start

        # Match embeddings to their input index
        vectors = {
            item.index: item.embedding
            for item in response.data
        }

        if set(vectors) != set(range(len(texts))):
            raise ValueError("Missing embeddings.")

        worker_vector = vectors[0]

        if not worker_vector:
            raise ValueError("Empty worker embedding.")

        rankings = []

        for index, task in enumerate(tasks, start=1):
            similarity = cosine_similarity(
                worker_vector,
                vectors[index]
            )

            rankings.append({
                "id": task["id"],
                "title": task["title"],
                "similarity": similarity,
                "relevant": task["relevant"]
            })

        rankings.sort(
            key=lambda item: (
                -item["similarity"],
                item["id"]
            )
        )

        print(f"\nLatency: {elapsed:.2f} seconds")
        print(f"Embedding dimensions: {len(worker_vector)}")

        print("\nSemantic ranking results:")
        print("-" * 50)

        for rank, item in enumerate(rankings, start=1):
            print(f"Rank: {rank}")
            print(f"Task: {item['id']} - {item['title']}")
            print(f"Similarity: {item['similarity']:.4f}")
            print(f"Expected relevant: {item['relevant']}")
            print("-" * 50)

        # Small semantic-ranking evaluation
        top_five = rankings[:5]

        relevant_count = sum(
            item["relevant"]
            for item in top_five
        )

        precision_at_5 = relevant_count / 5

        print(f"\nRelevant tasks in top 5: {relevant_count}")
        print(f"Precision@5: {precision_at_5:.2%}")

        if response.usage:
            print(f"Total tokens: {response.usage.total_tokens}")

        print("\nEmbedding API test passed.")
        return 0

    except OpenAIError as error:
        print(f"API error: {type(error).__name__}")
        print(
            f"HTTP status: "
            f"{getattr(error, 'status_code', 'N/A')}"
        )
        print("Fallback: Use non-AI recommendation.")
        return 1

    except (ValueError, KeyError) as error:
        print(f"Validation error: {error}")
        print("Fallback: Use non-AI recommendation.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
