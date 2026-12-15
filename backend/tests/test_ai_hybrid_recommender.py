"""Network-free tests of M8 embedding capability and offline ranker."""
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ai.adapters.embeddings import (AvalAIEmbeddingAdapter, EmbeddingCache, EmbeddingError,
                                    MockEmbeddingAdapter, unit_vector, DIMENSIONS)
from ai.recommendations.baseline import rank_tasks as baseline_rank
from ai.recommendations.hybrid import rank_tasks, semantic_score, worker_text, task_text

AS_OF = datetime.fromisoformat('2026-12-14T07:00:00+03:30')
CATEGORIES = {'root': {'parent_category_id': None, 'name': 'اداری'},
              'leaf': {'parent_category_id': 'root', 'name': 'ورود اطلاعات'}}
SKILLS = {'S1': {'name': 'اکسل'}}
WORKER = {'worker_id': 'W1', 'user_id': 'U1', 'verification_status': 'APPROVED', 'profile_status': 'ACTIVE',
          'preferred_category_ids': ['root'], 'skills': [{'skill_id': 'S1'}], 'work_interests': ['اکسل'],
          'service_area': {'city': 'Test', 'coordinates': [35, 51], 'radius_km': 5, 'covers_entire_city': False},
          'availability': [{'weekday': 2, 'start_time': '09:00', 'end_time': '12:00'}]}
TASK = {'task_id': 'T1', 'title': 'ورود اطلاعات', 'description': 'ثبت فاکتورها', 'employer_user_id': 'E1',
        'status': 'OPEN', 'deleted_at': None, 'category_id': 'leaf', 'required_skill_ids': ['S1'],
        'estimated_duration_minutes': 60, 'location': {'city': 'Test', 'coordinates': [35,51]},
        'proposal_deadline_at': '2026-12-14T08:00:00+03:30',
        'execution_window_start_at': '2026-12-14T09:00:00+03:30',
        'execution_window_end_at': '2026-12-14T12:00:00+03:30'}


def vector(i):
    result = [0.0]*DIMENSIONS
    result[i] = 1.0
    return result


@pytest.mark.parametrize('bad', [[0,0], [1], [True,1], [float('nan'),1], [float('inf'),1], ['1',2], None])
def test_invalid_vector(bad):
    with pytest.raises(EmbeddingError):
        unit_vector(bad, 2)


def test_cosine_bounds():
    assert semantic_score(unit_vector([3,4],2),unit_vector([3,4],2)) == pytest.approx(1)
    assert semantic_score((1,0),(-1,0)) == 0
    assert semantic_score((1,0),(0,1)) == 0


def test_provider_preserves_input_order():
    client = Mock()
    client.embeddings.create.return_value = SimpleNamespace(data=[SimpleNamespace(index=1,embedding=vector(1)), SimpleNamespace(index=0,embedding=vector(0))])
    result = AvalAIEmbeddingAdapter(client).embed(['first','second'])
    assert result == [tuple(vector(0)),tuple(vector(1))]
    client.embeddings.create.assert_called_once_with(model='text-embedding-3-small',input=['first','second'])


@pytest.mark.parametrize('indices', [[0,0],[0],[0,2],[-1,0],[False,1]])
def test_provider_invalid_indices(indices):
    client = Mock()
    client.embeddings.create.return_value = SimpleNamespace(data=[SimpleNamespace(index=i,embedding=vector(0)) for i in indices])
    with pytest.raises(EmbeddingError):
        AvalAIEmbeddingAdapter(client).embed(['first','second'])


def test_provider_timeout_is_safe():
    client = Mock()
    client.embeddings.create.side_effect = TimeoutError('sensitive request')
    with pytest.raises(EmbeddingError, match='^Embedding provider unavailable.$'):
        AvalAIEmbeddingAdapter(client).embed(['text'])


def test_cache_dedup_batch_and_invalidation():
    adapter = MockEmbeddingAdapter()
    adapter.embed = Mock(wraps=adapter.embed)
    cache = EmbeddingCache(adapter)
    texts = [f'task {i}' for i in range(65)]
    first = cache.vectors(texts+[texts[0]])
    assert first[-1] == first[0]
    assert [len(c.args[0]) for c in adapter.embed.call_args_list] == [32,32,1]
    assert cache.vectors(texts) == first[:-1]
    assert adapter.embed.call_count == 3
    cache.vectors(['changed text'])
    assert adapter.embed.call_count == 4


def test_cache_lru_eviction():
    adapter = MockEmbeddingAdapter()
    adapter.embed = Mock(wraps=adapter.embed)
    cache = EmbeddingCache(adapter,max_entries=1)
    cache.vectors(['first','second','first'])
    cache.vectors(['first'])
    assert adapter.embed.call_count == 2


def test_cache_invalid_batch_not_cached():
    adapter = MockEmbeddingAdapter()
    adapter.embed = Mock(return_value=[[1.0]*128,[0.0]*128])
    cache = EmbeddingCache(adapter)
    with pytest.raises(EmbeddingError): cache.vectors(['first','second'])
    adapter.embed.return_value = [[1.0]*128]
    cache.vectors(['first'])
    assert adapter.embed.call_count == 2


def test_text_whitelist():
    w = dict(WORKER, phone='secret-phone', full_name='secret-name', bio='secret-bio')
    t = dict(TASK, exact_address='secret-address', wage_budget_amount=987654321)
    text = worker_text(w,CATEGORIES,SKILLS) + task_text(t,CATEGORIES,SKILLS)
    assert 'اکسل' in text and 'ثبت فاکتورها' in text
    assert all(x not in text for x in ('secret','987654321','U1','E1','35, 51'))


def rank(tasks, cache, worker=WORKER):
    return rank_tasks(worker,tasks,[],CATEGORIES,SKILLS,AS_OF,cache)


def test_hybrid_weights_and_eligibility():
    cache = EmbeddingCache(MockEmbeddingAdapter())
    rows, excluded, method = rank([TASK,dict(TASK,task_id='T2',status='CANCELLED')],cache)
    assert method == 'hybrid' and excluded == {'T2':'not_open'}
    assert len(rows)==1
    c=rows[0]['components']
    assert rows[0]['score'] == pytest.approx(.3*c['category']+.25*c['distance']+.2*c['availability']+.15*c['history']+.1*c['semantic'])
    assert rows[0]['match_reasons']
    assert c['history']==.5


def test_no_embedding_for_ineligible_tasks():
    adapter=MockEmbeddingAdapter()
    adapter.embed=Mock(wraps=adapter.embed)
    rows, excluded, method=rank([dict(TASK,status='CANCELLED')],EmbeddingCache(adapter))
    assert not rows and excluded and method=='baseline'
    adapter.embed.assert_not_called()


@pytest.mark.parametrize('failure', ['disabled','timeout','bad_vector'])
def test_fallback_preserves_exact_baseline(failure):
    tasks=[TASK,dict(TASK,task_id='T2')]
    adapter=MockEmbeddingAdapter()
    if failure=='timeout': adapter.embed=Mock(side_effect=EmbeddingError('timeout'))
    if failure=='bad_vector': adapter.embed=Mock(return_value=[[0.0]*128]*2)
    rows, excluded, method=rank(tasks,None if failure=='disabled' else EmbeddingCache(adapter))
    base, base_excluded=baseline_rank(WORKER,tasks,[],CATEGORIES,AS_OF)
    assert [{k:v for k,v in r.items() if k!='match_reasons'} for r in rows]==base
    assert excluded==base_excluded and method=='baseline'


def test_ties_and_semantic_reordering():
    class TestAdapter(MockEmbeddingAdapter):
        dimensions=2
        def embed(self,texts):
            return [[0,1] if 'نامرتبط' in t else [1,0] for t in texts]
    tasks=[dict(TASK,task_id='T1',description='نامرتبط'),dict(TASK,task_id='T3'),dict(TASK,task_id='T2')]
    cache=EmbeddingCache(TestAdapter())
    first=rank(tasks,cache)
    assert [r['task_id'] for r in first[0]]==['T2','T3','T1']
    assert first==rank(list(reversed(tasks)),cache)


def test_frozen_dataset_accepts_crlf_but_rejects_content_change(tmp_path, monkeypatch):
    import hashlib
    from ai.experiments import evaluate_hybrid

    frozen = b'{"value": 1}\n'
    monkeypatch.setattr(evaluate_hybrid, 'HASHES', {'metadata.json': hashlib.sha256(frozen).hexdigest()})
    fixture = tmp_path / 'metadata.json'
    fixture.write_bytes(frozen)
    evaluate_hybrid.verify_dataset(tmp_path)
    fixture.write_bytes(frozen.replace(b'\n', b'\r\n'))
    evaluate_hybrid.verify_dataset(tmp_path)
    fixture.write_bytes(b'{"value": 2}\r\n')
    with pytest.raises(ValueError, match='metadata.json'):
        evaluate_hybrid.verify_dataset(tmp_path)


def test_multi_interest_texts_deduplicate_bound_and_fallback():
    from ai.recommendations.hybrid import worker_interest_texts, MAX_INTEREST_VECTORS
    from ai.adapters.embeddings import MAX_TEXT_LENGTH
    worker = dict(WORKER, work_interests=['  اکسل ', 'اکسل', '', None, 'الف'*3000] + [f'علاقه {i}' for i in range(30)])
    texts = worker_interest_texts(worker, CATEGORIES, SKILLS)
    assert len(texts) == MAX_INTEREST_VECTORS
    assert texts[:2] == ['اکسل', ('الف'*3000)[:MAX_TEXT_LENGTH]]
    worker = dict(WORKER, work_interests=[])
    assert worker_interest_texts(worker, CATEGORIES, SKILLS) == [worker_text(worker, CATEGORIES, SKILLS)]
    assert worker_interest_texts(dict(worker, preferred_category_ids=[], skills=[]), CATEGORIES, SKILLS) == []


def test_multi_interest_uses_best_match_not_mean():
    class InterestAdapter(MockEmbeddingAdapter):
        dimensions = 2
        def embed(self, texts):
            return [[1,0] if ('اکسل' in t and 'ثبت فاکتورها' in t) or t == 'اکسل'
                    else [0,1] if t == 'خرید گل' else [-1,0] for t in texts]
    worker = dict(WORKER, work_interests=['اکسل', 'خرید گل'])
    tasks = [TASK, dict(TASK, task_id='T2', status='CANCELLED'),
             dict(TASK, task_id='T3', title='نامرتبط', description='نامرتبط', required_skill_ids=[])]
    adapter = InterestAdapter()
    adapter.embed = Mock(wraps=adapter.embed)
    args = (worker, tasks, [], CATEGORIES, SKILLS, AS_OF)
    rows, excluded, method = rank_tasks(*args, EmbeddingCache(adapter))
    assert method == 'hybrid' and excluded == {'T2':'not_open'}
    assert adapter.embed.call_args_list[0].args[0][:2] == ['اکسل', 'خرید گل']
    assert len(adapter.embed.call_args_list[0].args[0]) == 4
    by_id = {r['task_id']: r for r in rows}
    assert by_id['T1']['components']['semantic'] == 1
    assert by_id['T3']['components']['semantic'] == 0
    c = by_id['T1']['components']
    assert by_id['T1']['score'] == pytest.approx(.30*c['category']+.25*c['distance']+.20*c['availability']+.15*c['history']+.10*c['semantic'])


def test_multi_interest_failure_preserves_baseline():
    worker = dict(WORKER, work_interests=['اکسل', 'خرید گل'])
    args = (worker, [TASK, dict(TASK, task_id='T2', status='CANCELLED')], [], CATEGORIES, SKILLS, AS_OF)
    adapter = MockEmbeddingAdapter()
    adapter.embed = Mock(side_effect=EmbeddingError('unavailable'))
    assert rank_tasks(*args, EmbeddingCache(adapter)) == rank_tasks(*args)


def test_multi_interest_no_profile_is_baseline():
    worker = dict(WORKER, work_interests=[], preferred_category_ids=[], skills=[])
    args = (worker, [TASK], [], CATEGORIES, SKILLS, AS_OF)
    adapter = MockEmbeddingAdapter()
    adapter.embed = Mock(wraps=adapter.embed)
    assert rank_tasks(*args, EmbeddingCache(adapter)) == rank_tasks(*args)
    adapter.embed.assert_not_called()


def test_seen_evaluation_requires_opt_in(tmp_path):
    from ai.experiments.evaluate_hybrid import evaluate
    with pytest.raises(ValueError, match='explicit opt-in'):
        evaluate(tmp_path, 'evaluation')
    with pytest.raises(ValueError, match='requires the evaluation split'):
        evaluate(tmp_path, 'development', allow_seen_evaluation=True)
    with pytest.raises(FileNotFoundError):
        evaluate(tmp_path, 'evaluation', allow_seen_evaluation=True)


def test_report_paths(tmp_path, monkeypatch):
    from pathlib import Path
    from ai.experiments import evaluate_hybrid as evaluator
    monkeypatch.setattr(evaluator, 'RESULTS', tmp_path)
    assert evaluator.report_path(None, 'mock', 'development') == tmp_path / 'm8-mock-development.json'
    assert evaluator.report_path(Path('custom.json'), 'mock', 'development') == tmp_path / 'custom.json'
    explicit = tmp_path / 'subfolder' / 'custom.json'
    assert evaluator.report_path(explicit, 'mock', 'development') == explicit


def test_cli_does_not_overwrite_report(tmp_path, monkeypatch):
    import sys
    from ai.experiments import evaluate_hybrid as evaluator
    monkeypatch.setattr(evaluator, 'RESULTS', tmp_path)
    report = tmp_path / 'm8-mock-development.json'
    report.write_text('original evidence', encoding='utf-8')
    monkeypatch.setattr(sys, 'argv', ['evaluate_hybrid', '--provider', 'mock'])
    with pytest.raises(SystemExit) as exc:
        evaluator.main()
    assert exc.value.code == 2
    assert report.read_text(encoding='utf-8') == 'original evidence'
