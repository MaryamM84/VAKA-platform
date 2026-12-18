"""Django/PostGIS integration checks; no external provider calls."""
from datetime import time, timedelta
from types import SimpleNamespace

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import ExecutorProfile, Role, User, UserRole, WorkerAvailability
from offers.models import Bid, BidStatus
from reviews.models import Rating, RatingReviewerRole
from tasks.models import Task, TaskCategory, TaskLocation, TaskStatusHistory
from ai.recommendations.service import load_history

pytestmark = pytest.mark.django_db


@pytest.fixture
def executor():
    user = User.objects.create(phone='09120007891', full_name='M8 worker', phone_verified_at=timezone.now())
    role, _ = Role.objects.get_or_create(code='EXECUTOR', defaults={'name': 'Executor'})
    UserRole.objects.create(user=user, role=role)
    profile = ExecutorProfile.objects.create(user=user, verification_status='APPROVED', profile_status='ACTIVE',
        service_area_city='Tehran', service_area_latitude=35, service_area_longitude=51,
        service_area_radius_km=5, availability_timezone='UTC', work_interests=['اکسل'])
    for day in range(7):
        WorkerAvailability.objects.create(executor_profile=profile, weekday=day,
            start_time=time(8), end_time=time(18))
    return user, profile


@pytest.fixture
def client(executor):
    c = APIClient()
    c.force_authenticate(user=executor[0])
    return c


@pytest.mark.parametrize('debug', [True, False])
def test_demo_and_disabled(client, settings, debug):
    settings.DEBUG = debug
    settings.VAKA_AI_PROVIDER = 'disabled'
    settings.VAKA_RECOMMENDER_DATA_SOURCE = 'synthetic'
    url = reverse('task-recommendations')
    response = client.get(url, {'demo_worker_id': 'W001'})
    assert response.status_code == 200, response.data
    assert response.data['is_demo'] and len(response.data['recommendations']) == 5
    assert client.get(url, {'demo_worker_id': 'missing'}).status_code == 400
    settings.VAKA_RECOMMENDER_DATA_SOURCE = 'disabled'
    response = client.get(url)
    assert response.status_code == 200 and response.data['status'] == 'disabled'


@pytest.mark.parametrize('debug', [True, False])
def test_demo_avalai_independent_of_debug(client, settings, monkeypatch, debug):
    settings.DEBUG = debug
    settings.VAKA_AI_PROVIDER = 'avalai'
    settings.VAKA_RECOMMENDER_DATA_SOURCE = 'synthetic'
    settings.VAKA_RECOMMENDER_ALLOW_LIVE_AI = False
    settings.VAKA_RECOMMENDER_PERSIST_CACHE = False
    calls = []

    def fake_create(*, model, input):
        calls.append(model)
        return SimpleNamespace(data=[
            SimpleNamespace(index=i, embedding=[1.0] + [0.0] * 1535)
            for i, _ in enumerate(input)
        ])

    # Exercise the real adapter and ranking pipeline without spending credit.
    from ai.adapters import factory
    fake_client = SimpleNamespace(embeddings=SimpleNamespace(create=fake_create))
    monkeypatch.setattr(factory, 'get_ai_adapter', lambda config: SimpleNamespace(client=fake_client))
    response = client.get(reverse('task-recommendations'), {'demo_worker_id': 'W001'})
    assert response.status_code == 200, response.data
    assert response.data['status'] == 'available'
    assert response.data['data_source'] == 'synthetic'
    assert response.data['is_demo'] is True
    assert response.data['ranking_method'] == 'hybrid'
    assert response.data['ai_available'] is True
    assert len(response.data['recommendations']) == 5
    assert calls and set(calls) == {'text-embedding-3-small'}
    assert response['Cache-Control'] == 'private, no-store'


def test_unauthenticated_or_no_executor_role(settings):
    settings.VAKA_RECOMMENDER_DATA_SOURCE = 'disabled'
    url = reverse('task-recommendations')
    c = APIClient()
    assert c.get(url).status_code == 401
    user = User.objects.create(phone='09120007892', phone_verified_at=timezone.now())
    c.force_authenticate(user=user)
    assert c.get(url).status_code == 403


def test_live_data_and_history(client, executor, settings):
    settings.VAKA_RECOMMENDER_DATA_SOURCE = 'historical'
    settings.VAKA_AI_PROVIDER = 'disabled'
    user, profile = executor
    now = timezone.now()
    start = (now + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    employer = User.objects.create(phone='09120007893', phone_verified_at=now)
    category = TaskCategory.objects.create(name='M8 test category')
    profile.preferred_categories.add(category)
    def create_task(title, city='Tehran', status='OPEN'):
        task = Task.objects.create(employer_user=employer, category=category, title=title,
            description='ثبت اطلاعات در اکسل', status=status, estimated_duration_minutes=60,
            wage_budget_amount=1000000, execution_window_start_at=start,
            execution_window_end_at=start + timedelta(hours=2), proposal_deadline_at=start-timedelta(minutes=5),
            published_at=now, delivery_criteria='done')
        TaskLocation.objects.create(task=task, city=city, region='test', stop_order=1,
            location_type='PRIMARY', approximate_point='SRID=4326;POINT(51 35)')
        return task
    valid = create_task('Valid')
    create_task('Outside city', city='Karaj')
    prior = create_task('Prior', status='COMPLETED')
    Bid.objects.create(task=prior, executor_profile=profile, proposed_wage_amount=1000000,
        proposed_duration_minutes=60, message='done', status=BidStatus.ACCEPTED)
    TaskStatusHistory.objects.create(task=prior, to_status='COMPLETED')
    Rating.objects.create(
        task=prior,
        reviewer=employer,
        reviewee=user,
        reviewer_role=RatingReviewerRole.EMPLOYER,
        score=4,
        comment='Good work.',
    )
    history = load_history(str(profile.pk), timezone.now()+timedelta(seconds=1))
    assert len(history) == 1 and history[0]['rating'] == 4
    response = client.get(reverse('task-recommendations'))
    assert response.status_code == 200, response.data
    assert response.data['ranking_method'] == 'baseline'
    assert not response.data['is_demo']
    assert [r['task_id'] for r in response.data['recommendations']] == [str(valid.pk)]
    assert response.data['recommendations'][0]['components']['history'] == pytest.approx(.94)


def test_provider_failure_returns_exact_baseline(client, settings, monkeypatch):
    settings.DEBUG = False
    settings.VAKA_RECOMMENDER_DATA_SOURCE = 'synthetic'
    settings.VAKA_RECOMMENDER_PERSIST_CACHE = False
    settings.VAKA_AI_PROVIDER = 'disabled'
    url = reverse('task-recommendations')
    baseline = client.get(url, {'demo_worker_id': 'W001'})
    assert baseline.status_code == 200
    settings.VAKA_AI_PROVIDER = 'avalai'
    from ai.adapters import factory
    def unavailable(**kwargs):
        raise RuntimeError('simulated provider outage')
    fake_client = SimpleNamespace(embeddings=SimpleNamespace(create=unavailable))
    monkeypatch.setattr(factory, 'get_ai_adapter', lambda config: SimpleNamespace(client=fake_client))
    response = client.get(url, {'demo_worker_id': 'W001'})
    assert response.status_code == 200
    assert response.data == baseline.data
    assert response.data['ranking_method'] == 'baseline'
    assert response.data['ai_available'] is False


def test_postgres_cache_survives_new_request(client, settings, monkeypatch):
    from uuid import uuid4
    from django.core.cache import caches
    from django.core.management import call_command
    from ai.adapters import factory

    # A unique table in pytest's test DB, rolled back with the test transaction.
    # Never create/drop the deployment cache table from a test.
    table = 'm8_cache_test_' + uuid4().hex
    settings.CACHES = {**settings.CACHES, 'm8_embeddings': {
        'BACKEND': 'django.core.cache.backends.db.DatabaseCache',
        'LOCATION': table, 'TIMEOUT': 86400,
        'OPTIONS': {'MAX_ENTRIES': 4096, 'CULL_FREQUENCY': 3},
    }}
    call_command('createcachetable', table, verbosity=0)
    settings.DEBUG = False
    settings.VAKA_RECOMMENDER_DATA_SOURCE = 'synthetic'
    settings.VAKA_RECOMMENDER_PERSIST_CACHE = True
    settings.VAKA_AI_PROVIDER = 'avalai'
    calls = []
    def create(*, model, input):
        calls.append(len(input))
        return SimpleNamespace(data=[SimpleNamespace(index=i, embedding=[1.] + [0.] * 1535)
                                     for i, _ in enumerate(input)])
    fake_client = SimpleNamespace(embeddings=SimpleNamespace(create=create))
    monkeypatch.setattr(factory, 'get_ai_adapter', lambda config: SimpleNamespace(client=fake_client))
    url = reverse('task-recommendations')
    cold = client.get(url, {'demo_worker_id': 'W001'})
    assert cold.status_code == 200 and cold.data['ranking_method'] == 'hybrid'
    assert calls
    calls.clear()
    caches.close_all()
    warm = client.get(url, {'demo_worker_id': 'W001'})
    assert warm.status_code == 200
    assert warm.data == cold.data
    assert not calls
