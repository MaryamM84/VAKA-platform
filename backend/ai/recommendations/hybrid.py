"""M8 offline hybrid ranker. Baseline eligibility and scoring stay frozen."""
from math import fsum, isfinite
from ai.adapters.embeddings import EmbeddingError, MAX_TEXT_LENGTH
from .baseline import rank_tasks as baseline_rank

VERSION = 'm8-hybrid-multi-interest'
MAX_INTEREST_VECTORS = 12
WEIGHTS = {'category': 30, 'distance': 25, 'availability': 20, 'history': 15, 'semantic': 10}


def _names(ids, catalog):
    return [catalog[i]['name'] for i in sorted(set(ids)) if i in catalog]


def _text(parts):
    return '\n'.join(p.strip() for p in parts if isinstance(p, str) and p.strip())[:MAX_TEXT_LENGTH].strip()


def worker_text(worker, categories, skills):
    # Explicit whitelist: no name, phone, account ID, coordinates, wages, ratings.
    # Free-text interests are synthetic here; production needs privacy review.
    return _text([*worker['work_interests'],
                  *_names(worker['preferred_category_ids'], categories),
                  *_names([s['skill_id'] for s in worker['skills']], skills)])


def worker_interest_texts(worker, categories, skills):
    """One vector per distinct declared interest, falling back to category and skill names.

    Only the offline fixture is approved for this implementation. Category and
    skill scores are still calculated by the frozen baseline.
    """
    interests = []
    for raw in worker['work_interests']:
        text = _text([raw])
        if text and text not in interests:
            interests.append(text)
        if len(interests) == MAX_INTEREST_VECTORS:
            break
    if interests:
        return interests
    profile = worker_text(worker, categories, skills)
    return [profile] if profile else []


def task_text(task, categories, skills):
    return _text([task['title'], task['description'],
                  *_names([task['category_id']], categories),
                  *_names(task['required_skill_ids'], skills)])


def semantic_score(a, b):
    if len(a) != len(b) or not a:
        raise EmbeddingError('Incompatible embeddings.')
    # Cache returns unit vectors. Negative cosine contributes zero; not a probability.
    score = fsum(x*y for x, y in zip(a, b))
    if not isfinite(score):
        raise EmbeddingError('Invalid similarity.')
    return max(0.0, min(1.0, score))


def reasons(row):
    c = row['components']
    result = []
    if c['category'] >= 0.5:
        result.append('تناسب دسته‌بندی یا مهارت با پروفایل شما')
    result.append(f"فاصله تقریبی: {row['distance_km']:.1f} کیلومتر")
    result.append('زمان اجرای کار با زمان آزاد شما سازگار است')
    if c['history'] > 0.5:
        result.append('امتیاز مثبت سوابق کاری مرتبط')
    if c.get('semantic', 0) >= 0.5:
        result.append('شباهت معنایی با علایق یا ترجیحات پروفایل شما')
    return result


def rank_tasks(worker, tasks, history, categories, skills, as_of, cache=None):
    """Return (ranked, excluded, method). All-or-nothing semantic enrichment."""
    tasks = list(tasks)
    history = list(history)
    ranked, excluded = baseline_rank(worker, tasks, history, categories, as_of)
    method = 'baseline'
    if cache is not None and ranked:
        try:
            by_id = {t['task_id']: t for t in tasks}
            profiles = worker_interest_texts(worker, categories, skills)
            if not profiles:
                raise EmbeddingError('No semantic profile.')
            vectors = cache.vectors(profiles + [task_text(by_id[r['task_id']], categories, skills) for r in ranked])
            profile_vectors = vectors[:len(profiles)]
            enriched = []
            for row, vector in zip(ranked, vectors[len(profiles):]):
                semantic = max(semantic_score(p, vector) for p in profile_vectors)
                parts = dict(row['components'], semantic=semantic)
                score = sum(WEIGHTS[k]*parts[k] for k in WEIGHTS)/100
                enriched.append(dict(row, components=parts, score=score))
            ranked = sorted(enriched, key=lambda r: (-r['score'], r['task_id']))
            method = 'hybrid'
        except EmbeddingError:
            # Never mix hybrid and baseline scores within a single ranking.
            pass
    return [dict(row, match_reasons=reasons(row)) for row in ranked], excluded, method
