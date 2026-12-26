from app.services.search import merge_results


def hit(chunk_id, score=0.5):
    return {
        "chunk_id": chunk_id,
        "document_path": f"doc{chunk_id}.txt",
        "document_name": f"doc{chunk_id}.txt",
        "page_number": 1,
        "section": None,
        "snippet": "text",
        "score": score,
        "source": "x",
    }


def test_merge_deduplicates_and_marks_both_sources():
    merged = merge_results([hit(1), hit(2)], [hit(2), hit(3)], limit=10)
    ids = [h["chunk_id"] for h in merged]
    assert sorted(ids) == [1, 2, 3]
    both = next(h for h in merged if h["chunk_id"] == 2)
    assert both["source"] == "keyword+semantic"


def test_merge_rrf_rewards_agreement_and_rank():
    # Chunk 2 is ranked in both lists, so RRF puts it first.
    merged = merge_results([hit(1), hit(2)], [hit(2), hit(3)], limit=10)
    assert merged[0]["chunk_id"] == 2


def test_merge_respects_limit():
    merged = merge_results([hit(i) for i in range(10)], [], limit=3)
    assert len(merged) == 3


def test_merge_empty():
    assert merge_results([], []) == []
