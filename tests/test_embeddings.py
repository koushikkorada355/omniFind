import pytest

from app.core.config import settings
from app.services.embeddings import EmbeddingError, GeminiEmbeddingProvider


class FakeEmbedding:
    def __init__(self, values):
        self.values = values


class FakeModels:
    def __init__(self, failures=0, dim=None):
        self.calls = 0
        self.failures = failures
        self.dim = dim or settings.embedding_dim

    def embed_content(self, model, contents, config):
        self.calls += 1
        if self.calls <= self.failures:
            raise RuntimeError("transient")
        assert config.output_dimensionality == settings.embedding_dim
        return type("R", (), {"embeddings": [FakeEmbedding([0.1] * self.dim) for _ in contents]})()


class FakeClient:
    def __init__(self, models):
        self.models = models


def provider(models):
    return GeminiEmbeddingProvider(api_key="test", client=FakeClient(models))


def test_embed_documents_and_query():
    p = provider(FakeModels())
    vectors = p.embed_documents(["a", "b"])
    assert len(vectors) == 2 and len(vectors[0]) == 768
    assert len(p.embed_query("q")) == 768


def test_embed_empty_list():
    assert provider(FakeModels()).embed_documents([]) == []


def test_retry_then_success():
    models = FakeModels(failures=2)
    assert len(provider(models).embed_query("q")) == 768
    assert models.calls == 3


def test_retry_exhausted_raises():
    with pytest.raises(EmbeddingError):
        provider(FakeModels(failures=99)).embed_query("q")


def test_dimension_mismatch_rejected():
    with pytest.raises(EmbeddingError):
        provider(FakeModels(dim=10)).embed_query("q")
