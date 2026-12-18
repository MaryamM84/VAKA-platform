"""Runtime source selection and advisory M8 recommendations."""
from datetime import datetime
import json
from pathlib import Path

from ai.adapters.embeddings import (
    AvalAIEmbeddingAdapter, EmbeddingCache, EmbeddingError, MockEmbeddingAdapter,
)
from .hybrid import VERSION, rank_tasks

DATASET = Path(__file__).resolve().parents[1] / 'datasets'
MAX_SEMANTIC_CANDIDATES = 192


def source_mode(config):
    mode = str(getattr(config, 'VAKA_RECOMMENDER_DATA_SOURCE', 'disabled')).strip().lower()
    # Source selection is an explicit server setting, independent of DEBUG.
    return mode if mode in {'synthetic', 'historical'} else 'disabled'


def demo_inputs(worker_id, path=DATASET):
    """Read only the frozen fixture; never use relevance labels for ranking."""
    from ai.experiments.evaluate_hybrid import verify_dataset
    verify_dataset(path)
    def read(name):
        return json.loads((path / name).read_text(encoding='utf-8-sig'))
    worker = next((w for w in read('workers.json') if w['worker_id'] == worker_id), None)
    if worker is None:
        raise ValueError('Unknown synthetic worker.')
    categories = {c['category_id']: c for c in read('categories.json')}
    skills = {s['skill_id']: s for s in read('skills.json')}
    return worker, read('tasks.json'), read('work_history.json'), categories, skills, datetime.fromisoformat(read('metadata.json')['as_of'])


def load_history(worker_id, as_of):
    """Accepted bids and actual terminal transitions; no payment or text data."""
    from django.db.models import OuterRef, Subquery
    from offers.models import Bid, BidStatus
    from reviews.models import Rating, RatingReviewerRole
    from tasks.models import TaskStatusHistory

    terminal = TaskStatusHistory.objects.filter(
        task_id=OuterRef('task_id'),
        to_status=OuterRef('task__status'),
        created_at__lt=as_of,
    ).order_by('-created_at', '-pk')
    visible_worker_rating = Rating.objects.filter(
        task_id=OuterRef('task_id'),
        reviewee_id=OuterRef('executor_profile__user_id'),
        reviewer_role=RatingReviewerRole.EMPLOYER,
        is_visible=True,
        created_at__lt=as_of,
    ).order_by('-created_at', '-rating_id').values('score')[:1]
    rows = (
        Bid.objects.filter(
            executor_profile_id=worker_id,
            status=BidStatus.ACCEPTED,
            task__status__in=['COMPLETED', 'CANCELLED'],
        )
        .annotate(
            finished_at=Subquery(terminal.values('created_at')[:1]),
            rating=Subquery(visible_worker_rating),
        )
        .filter(finished_at__isnull=False)
        .values('task__category_id', 'task__status', 'finished_at', 'rating')
    )
    # Only a visible employer-to-executor score is used. Missing or hidden
    # feedback remains None and is treated as neutral by the frozen scorer.
    return [{
        'worker_id': str(worker_id),
        'category_id': str(r['task__category_id']),
        'status': r['task__status'],
        'finished_at': r['finished_at'].isoformat(),
        'rating': r['rating'],
    } for r in rows]


def shared_embedding_store(config, source):
    # Only synthetic text vectors may persist by default. A live AI opt-in
    # authorizes transmission, not retention of personal embeddings.
    if source != 'synthetic' or not getattr(config, 'VAKA_RECOMMENDER_PERSIST_CACHE', False):
        return None
    try:
        from django.core.cache import caches
        return caches['m8_embeddings']
    except Exception:
        return None


def embedding_cache(config, source, candidate_count):
    if candidate_count == 0 or (source == 'historical' and candidate_count > MAX_SEMANTIC_CANDIDATES):
        return None
    provider = str(getattr(config, 'VAKA_AI_PROVIDER', 'disabled')).strip().lower()
    if provider == 'mock' and getattr(config, 'DEBUG', False):
        return EmbeddingCache(MockEmbeddingAdapter())
    if provider != 'avalai':
        return None
    # Real free-text content is not sent by default. Explicit deployment
    # approval must follow a privacy review before enabling this opt-in.
    if source == 'historical' and not getattr(config, 'VAKA_RECOMMENDER_ALLOW_LIVE_AI', False):
        return None
    from ai.adapters.base import AIAdapterError
    from ai.adapters.factory import get_ai_adapter
    try:
        adapter = AvalAIEmbeddingAdapter(get_ai_adapter(config).client)
        store = shared_embedding_store(config, source)
        # Distinguish provider endpoint, model, source and format revisions.
        # Never include the API key in the namespace.
        namespace = f"m8-vector-v1:avalai:{source}:{getattr(config, 'AVALAI_BASE_URL', '')}"
        return EmbeddingCache(adapter, store=store, namespace=namespace)
    except (AIAdapterError, EmbeddingError):
        return None


def result_for(worker, tasks, history, categories, skills, as_of, source, cache=None):
    ranked, _, method = rank_tasks(worker, tasks, history, categories, skills, as_of, cache)
    return {'status': 'available', 'data_source': source, 'is_demo': source == 'synthetic',
            'ranker_version': VERSION, 'ranking_method': method, 'ai_available': method == 'hybrid',
            'as_of': as_of.isoformat(), 'eligible_count': len(ranked), 'recommendations': ranked[:5]}


def recommend(user, config, as_of, demo_worker_id=None):
    mode = source_mode(config)
    if mode == 'disabled':
        return {'status': 'disabled', 'data_source': 'disabled', 'is_demo': False,
                'ranker_version': VERSION, 'ranking_method': 'baseline', 'ai_available': False,
                'as_of': as_of.isoformat(), 'eligible_count': 0, 'recommendations': []}
    if mode == 'synthetic':
        if not demo_worker_id:
            raise ValueError('demo_worker_id is required in synthetic mode.')
        worker, tasks, history, categories, skills, as_of = demo_inputs(demo_worker_id)
    else:
        if demo_worker_id is not None:
            raise ValueError('demo_worker_id is only supported in synthetic mode.')
        from .live_inputs import load_live_inputs
        worker, tasks, categories, skills = load_live_inputs(user, as_of)
        if worker is None:
            raise PermissionError('An approved active executor profile is required.')
        history = load_history(worker['worker_id'], as_of)
    # Bound paid work without silently dropping candidates. Use the full
    # baseline ranking whenever the semantic budget cannot cover the full set.
    from .baseline import eligibility
    count = sum(eligibility(worker, t, as_of) is None for t in tasks)
    cache = embedding_cache(config, mode, count)
    return result_for(worker, tasks, history, categories, skills, as_of, mode, cache)
