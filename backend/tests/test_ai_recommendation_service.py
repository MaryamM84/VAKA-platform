from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from tests.test_ai_live_inputs import WORKER, TASK, AS_OF
from ai.recommendations import service
from ai.recommendations.live_inputs import prepare_candidate

NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)


def config(source='disabled', provider='disabled', debug=False, **extra):
    return SimpleNamespace(VAKA_RECOMMENDER_DATA_SOURCE=source, VAKA_AI_PROVIDER=provider, DEBUG=debug, **extra)


@pytest.mark.parametrize('source,debug,expected', [
    ('synthetic', True, 'synthetic'), ('synthetic', False, 'synthetic'),
    ('historical', False, 'historical'), ('unknown', True, 'disabled'),
    ('disabled', True, 'disabled'), (' HISTORICAL ', True, 'historical'),
])
def test_source_mode(source, debug, expected):
    assert service.source_mode(config(source, debug=debug)) == expected


def test_disabled_does_not_load_any_source():
    with patch.object(service, 'demo_inputs', side_effect=AssertionError), patch.object(service, 'load_history', side_effect=AssertionError):
        result = service.recommend(None, config(), NOW)
    assert result['status'] == 'disabled' and result['recommendations'] == []


@pytest.mark.parametrize('debug', [True, False])
def test_demo_only_uses_fixture(debug):
    with patch('ai.recommendations.live_inputs.load_live_inputs', side_effect=AssertionError), patch.object(service, 'load_history', side_effect=AssertionError):
        result = service.recommend(None, config('synthetic', debug=debug), NOW, 'W001')
    assert result['is_demo'] and result['data_source'] == 'synthetic'
    assert result['ranking_method'] == 'baseline'
    assert len(result['recommendations']) == 5
    assert result['as_of'] != NOW.isoformat()


def test_demo_unknown_id_and_missing_id():
    for worker_id in (None, 'invalid'):
        with pytest.raises(ValueError):
            service.recommend(None, config('synthetic', debug=True), NOW, worker_id)


def test_live_does_not_read_fixture():
    worker, tasks, history, categories, skills, _ = service.demo_inputs('W001')
    with patch.object(service, 'demo_inputs', side_effect=AssertionError), patch('ai.recommendations.live_inputs.load_live_inputs', return_value=(worker, tasks, categories, skills)), patch.object(service, 'load_history', return_value=history) as loader:
        result = service.recommend(None, config('historical'), NOW)
    loader.assert_called_once_with(worker['worker_id'], NOW)
    assert result['data_source'] == 'historical' and not result['is_demo']
    assert result['as_of'] == NOW.isoformat()


def test_live_refuses_fixture_id():
    with pytest.raises(ValueError):
        service.recommend(None, config('historical'), NOW, 'W001')


def test_live_without_profile():
    with patch('ai.recommendations.live_inputs.load_live_inputs', return_value=(None, [], {}, {})):
        with pytest.raises(PermissionError):
            service.recommend(None, config('historical'), NOW)


def test_live_external_ai_off_by_default():
    assert service.embedding_cache(config('historical', 'avalai'), 'historical', 10) is None


def test_candidate_budget_does_not_truncate_ranking():
    assert service.embedding_cache(config('historical', 'avalai', VAKA_RECOMMENDER_ALLOW_LIVE_AI=True), 'historical', 193) is None
    assert service.embedding_cache(config('synthetic', 'mock', debug=True), 'synthetic', 330) is not None


def test_mock_requires_debug():
    assert service.embedding_cache(config('historical', 'mock'), 'historical', 10) is None
    assert service.embedding_cache(config('synthetic', 'mock'), 'synthetic', 10) is None
    assert service.embedding_cache(config('synthetic', 'mock', debug=True), 'synthetic', 10) is not None


def test_demo_mock_returns_ranked_explanations():
    r = service.recommend(None, config('synthetic', 'mock', True), NOW, 'W001')
    assert r['ranking_method'] == 'hybrid'
    assert len(r['recommendations']) == 5
    assert all(row['match_reasons'] for row in r['recommendations'])
    assert all('semantic' in row['components'] for row in r['recommendations'])


def test_busy_window_blocks_entire_slot():
    worker = dict(WORKER, busy_windows=[(datetime.fromisoformat('2026-12-14T09:00:00+03:30'), datetime.fromisoformat('2026-12-14T12:00:00+03:30'))])
    assert prepare_candidate(worker, TASK, AS_OF) is None


def test_busy_window_selects_contiguous_remaining_interval():
    worker = dict(WORKER, busy_windows=[(datetime.fromisoformat('2026-12-14T09:30:00+03:30'), datetime.fromisoformat('2026-12-14T10:30:00+03:30'))])
    candidate = prepare_candidate(worker, TASK, AS_OF)
    assert candidate['execution_window_start_at'] == '2026-12-14T10:30:00+03:30'
    assert candidate['execution_window_end_at'] == '2026-12-14T12:00:00+03:30'
