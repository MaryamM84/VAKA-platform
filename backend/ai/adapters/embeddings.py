"""Dedicated embedding capability, independent of text and pricing adapters."""
from abc import ABC, abstractmethod
from collections import OrderedDict
from hashlib import sha256
from math import hypot, isfinite, isclose
import re
import unicodedata

MODEL = 'text-embedding-3-small'
DIMENSIONS = 1536
BATCH_SIZE = 32
MAX_TEXT_LENGTH = 2000


class EmbeddingError(Exception):
    """An embedding request or vector is unusable."""


def unit_vector(values, dimensions):
    if not isinstance(values, (list, tuple)) or len(values) != dimensions:
        raise EmbeddingError('Invalid embedding dimensions.')
    if any(type(x) not in (int, float) for x in values):
        raise EmbeddingError('Invalid embedding value.')
    try:
        if not all(isfinite(x) for x in values):
            raise EmbeddingError('Non-finite embedding.')
        norm = hypot(*values)
    except (OverflowError, ValueError):
        raise EmbeddingError('Invalid embedding magnitude.') from None
    if not isfinite(norm) or norm <= 0:
        raise EmbeddingError('Invalid embedding magnitude.')
    return tuple(x / norm for x in values)


class EmbeddingAdapter(ABC):
    dimensions = DIMENSIONS
    model = MODEL

    @abstractmethod
    def embed(self, texts):
        """Return one vector for each input, in input order."""


class AvalAIEmbeddingAdapter(EmbeddingAdapter):
    def __init__(self, client):
        # Inject the configured OpenAI-compatible client; no new credentials.
        self.client = client

    def embed(self, texts):
        if not 1 <= len(texts) <= BATCH_SIZE:
            raise EmbeddingError('Invalid embedding batch size.')
        try:
            response = self.client.embeddings.create(model=self.model, input=list(texts))
            rows = response.data
            indexed = {}
            for row in rows:
                i = row.index
                if type(i) is not int or not 0 <= i < len(texts) or i in indexed:
                    raise EmbeddingError('Invalid embedding response index.')
                indexed[i] = unit_vector(row.embedding, self.dimensions)
            if len(indexed) != len(texts):
                raise EmbeddingError('Incomplete embedding response.')
            return [indexed[i] for i in range(len(texts))]
        except EmbeddingError:
            raise
        except Exception:
            # Provider/SDK failures must not expose request content or credentials.
            raise EmbeddingError('Embedding provider unavailable.') from None


class MockEmbeddingAdapter(EmbeddingAdapter):
    """Stable hashed token vectors for tests only; not semantic AI evidence."""
    model = 'mock-token-hash-v1'
    dimensions = 128

    def embed(self, texts):
        result = []
        for text in texts:
            vector = [0.0] * self.dimensions
            normalized = unicodedata.normalize('NFKC', text).replace('ي', 'ی').replace('ك', 'ک')
            for token in re.findall(r'\w+', normalized.casefold()):
                i = int.from_bytes(sha256(token.encode()).digest()[:4], 'big') % self.dimensions
                vector[i] += 1
            result.append(unit_vector(vector, self.dimensions))
        return result


class EmbeddingCache:
    """Bounded, process-local cache; one instance per provider/model.

    Optional trusted shared storage is scoped by the caller. Cache failures
    are misses, never a reason to lose a usable provider response.
    """
    def __init__(self, adapter, max_entries=1024, *, store=None, namespace=None, ttl=86400):
        if type(max_entries) is not int or max_entries < 1:
            raise ValueError('Invalid cache size.')
        self.adapter = adapter
        self.max_entries = max_entries
        self._cache = OrderedDict()
        if store is not None and (not namespace or type(ttl) is not int or ttl < 1):
            raise ValueError("Invalid shared cache configuration.")
        self.store = store
        self.namespace = namespace
        self.ttl = ttl

    def _shared_key(self, key):
        return "m8-embedding:" + sha256(f"{self.namespace}:{self.adapter.model}:{self.adapter.dimensions}:{key}".encode()).hexdigest()

    def _remember(self, key, value):
        self._cache[key] = value
        self._cache.move_to_end(key)
        while len(self._cache) > self.max_entries:
            self._cache.popitem(last=False)

    def vectors(self, texts):
        texts = list(texts)
        if any(not isinstance(t, str) or not t.strip() or len(t) > MAX_TEXT_LENGTH for t in texts):
            raise EmbeddingError('Invalid embedding text.')
        keys = [sha256(t.encode('utf-8')).hexdigest() for t in texts]
        resolved, missing = {}, {}
        for key, text in zip(keys, texts):
            if key in self._cache:
                resolved[key] = self._cache[key]
                self._cache.move_to_end(key)
            else:
                missing[key] = text
        if self.store is not None and missing:
            try:
                shared = self.store.get_many([self._shared_key(k) for k in missing])
                for key in list(missing):
                    value = shared.get(self._shared_key(key))
                    if value is None:
                        continue
                    try:
                        unit_vector(value, self.adapter.dimensions)
                        # Preserve exact previously normalized floats, rather than
                        # renormalizing on each hit and perturbing tie breaks.
                        if not isclose(hypot(*value), 1.0, rel_tol=1e-12):
                            continue
                    except (EmbeddingError, TypeError, ValueError, OverflowError):
                        continue
                    resolved[key] = tuple(value)
                    self._remember(key, resolved[key])
                    del missing[key]
            except Exception:
                # A missing table or unavailable cache must not break ranking.
                pass
        entries = list(missing.items())
        for offset in range(0, len(entries), BATCH_SIZE):
            batch = entries[offset:offset+BATCH_SIZE]
            values = self.adapter.embed([t for _, t in batch])
            if not isinstance(values, (list, tuple)) or len(values) != len(batch):
                raise EmbeddingError('Incomplete embedding batch.')
            # Validate the whole batch before caching any of its values.
            validated = [unit_vector(v, self.adapter.dimensions) for v in values]
            for (key, _), value in zip(batch, validated):
                resolved[key] = value
                self._remember(key, value)
            if self.store is not None:
                try:
                    self.store.set_many({self._shared_key(key): value
                                         for (key, _), value in zip(batch, validated)},
                                        timeout=self.ttl)
                except Exception:
                    pass
        return [resolved[key] for key in keys]
