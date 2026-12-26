import pytest

from app.services.chunk import Chunk
from app.services.indexing import embed_chunks


class FakeProvider:
    model = "fake"
    dim = 3

    def __init__(self):
        self.batch_sizes = []

    def embed_documents(self, texts):
        self.batch_sizes.append(len(texts))
        return [[float(len(t)), 0.0, 1.0] for t in texts]

    def embed_query(self, text):
        return [0.0, 0.0, 1.0]


def make_chunks(n):
    return [Chunk(chunk_index=i, content=f"text {i}", page_number=1, section=None, token_count=2) for i in range(n)]


def test_embed_chunks_batches_at_32():
    provider = FakeProvider()
    vectors = embed_chunks(provider, make_chunks(70))
    assert provider.batch_sizes == [32, 32, 6]
    assert len(vectors) == 70


def test_embed_chunks_empty():
    assert embed_chunks(FakeProvider(), []) == []


def test_embed_chunks_count_mismatch_rejected():
    class BadProvider(FakeProvider):
        def embed_documents(self, texts):
            return [[0.0, 0.0, 0.0]]

    with pytest.raises(ValueError):
        embed_chunks(BadProvider(), make_chunks(2))
