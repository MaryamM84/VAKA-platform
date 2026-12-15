"""Shared synthetic embedding cache: no network or Django dependency."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from ai.adapters.embeddings import EmbeddingCache, EmbeddingError, MockEmbeddingAdapter
from ai.recommendations import service


class Store:
    def __init__(self):
        self.data = {}
        self.timeouts = []

    def get_many(self, keys):
        return {k: self.data[k] for k in keys if k in self.data}

    def set_many(self, values, timeout):
        self.data.update(values)
        self.timeouts.append(timeout)


class CountingAdapter(MockEmbeddingAdapter):
    def __init__(self):
        self.calls = []

    def embed(self, texts):
        self.calls.append(list(texts))
        return super().embed(texts)


def cache(adapter, store, namespace='synthetic:v1'):
    return EmbeddingCache(adapter, store=store, namespace=namespace)


def test_shared_hit_across_instances_is_exact_and_deduplicated():
    store = Store()
    first, second = CountingAdapter(), CountingAdapter()
    texts = ['آموزش اکسل', 'تایپ متن', 'آموزش اکسل']
    expected = cache(first, store).vectors(texts)
    assert first.calls == [texts[:2]]
    assert cache(second, store).vectors(texts) == expected
    assert second.calls == []
    assert store.timeouts == [86400]
    assert all('آموزش' not in k and 'تایپ' not in k for k in store.data)


def test_changed_text_only_embeds_miss():
    store = Store()
    cache(CountingAdapter(), store).vectors(['first', 'second'])
    adapter = CountingAdapter()
    cache(adapter, store).vectors(['first', 'edited'])
    assert adapter.calls == [['edited']]


def test_namespace_isolation():
    store = Store()
    cache(CountingAdapter(), store).vectors(['first'])
    adapter = CountingAdapter()
    cache(adapter, store, 'synthetic:v2').vectors(['first'])
    assert adapter.calls == [['first']]


def test_model_isolation():
    store = Store()
    cache(CountingAdapter(), store).vectors(['first'])
    adapter = CountingAdapter()
    adapter.model = 'changed-model'
    cache(adapter, store).vectors(['first'])
    assert adapter.calls == [['first']]


@pytest.mark.parametrize('bad', [[0]*128, [float('nan')]*128, [1], [1]*128, 'bad'])
def test_invalid_shared_vectors_are_misses(bad):
    store = Store()
    expected = cache(CountingAdapter(), store).vectors(['first'])
    store.data[next(iter(store.data))] = bad
    adapter = CountingAdapter()
    assert cache(adapter, store).vectors(['first']) == expected
    assert adapter.calls == [['first']]


def test_shared_backend_failure_does_not_disable_provider():
    store = Store()
    adapter = CountingAdapter()
    with patch.object(store, 'get_many', side_effect=RuntimeError), patch.object(store, 'set_many', side_effect=RuntimeError):
        assert cache(adapter, store).vectors(['first']) == EmbeddingCache(CountingAdapter()).vectors(['first'])
    assert adapter.calls == [['first']]


def test_provider_failure_does_not_cache_invalid_batch():
    store = Store()
    adapter = CountingAdapter()
    with patch.object(adapter, 'embed', side_effect=EmbeddingError):
        with pytest.raises(EmbeddingError):
            cache(adapter, store).vectors(['first'])
    assert store.data == {}


def test_live_data_never_persists_even_with_cache_enabled():
    assert service.shared_embedding_store(SimpleNamespace(VAKA_RECOMMENDER_PERSIST_CACHE=True), 'historical') is None
    assert service.shared_embedding_store(SimpleNamespace(), 'synthetic') is None


def test_full_ranking_warm_cache_equals_cold_and_failure_falls_back():
    store = Store()
    inputs = service.demo_inputs('W001')
    worker, tasks, history, categories, skills, as_of = inputs
    def result(c):
        return service.result_for(worker, tasks, history, categories, skills, as_of, 'synthetic', c)
    first, second = CountingAdapter(), CountingAdapter()
    cold = result(cache(first, store))
    assert cold['ranking_method'] == 'hybrid'
    assert result(cache(second, store)) == cold
    assert second.calls == []
    with patch.object(second, 'embed', side_effect=EmbeddingError):
        assert result(cache(second, Store())) == result(None)
