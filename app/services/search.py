"""Search over the local index (Step 6).

Modes: filename/metadata (DB), keyword (PostgreSQL FTS), semantic
(pgvector cosine), hybrid (Reciprocal Rank Fusion of keyword+semantic).
No LLM reranking by default, per spec 9.4.
"""

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.embeddings import EmbeddingProvider
from app.services.files import CODE_EXTENSIONS
from app.models import Document

RRF_K = 60
SNIPPET_CHARS = 320


def _hit(row: dict, score: float, source: str) -> dict:
    content = row["content"]
    return {
        "chunk_id": row["chunk_id"],
        "document_path": row["document_path"],
        "document_name": row["document_name"],
        "page_number": row["page_number"],
        "section": row["section"],
        "snippet": content[:SNIPPET_CHARS],
        "score": round(score, 6),
        "source": source,
    }


def search_by_name(session: Session, query: str, limit: int = 10) -> list[dict]:
    docs = (
        session.query(Document)
        .filter(Document.indexing_status == "indexed")
        .filter(
            (Document.name.ilike(f"%{query}%")) | (Document.path.ilike(f"%{query}%"))
        )
        .limit(limit)
        .all()
    )
    return [
        {
            "document_path": doc.path,
            "document_name": doc.name,
            "extension": doc.extension,
            "size_bytes": doc.size_bytes,
        }
        for doc in docs
    ]


def _extension_filter(extensions: list[str] | None) -> tuple[str, dict]:
    if not extensions:
        return "", {}
    return "AND d.extension = ANY(:exts)", {"exts": extensions}


def keyword_search(
    session: Session, query: str, limit: int = 10, extensions: list[str] | None = None
) -> list[dict]:
    filter_sql, filter_params = _extension_filter(extensions)
    rows = session.execute(
        text(
            f"""
            SELECT c.id AS chunk_id, c.content, c.page_number, c.section,
                   d.path AS document_path, d.name AS document_name,
                   ts_rank(to_tsvector('english', c.content),
                           plainto_tsquery('english', :q)) AS rank
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE d.indexing_status = 'indexed'
              {filter_sql}
              AND to_tsvector('english', c.content) @@ plainto_tsquery('english', :q)
            ORDER BY rank DESC
            LIMIT :limit
            """
        ),
        {"q": query, "limit": limit, **filter_params},
    ).mappings()
    return [_hit(dict(r), float(r["rank"]), "keyword") for r in rows]


def semantic_search(
    session: Session,
    query: str,
    provider: EmbeddingProvider,
    limit: int = 10,
    extensions: list[str] | None = None,
) -> list[dict]:
    vector = provider.embed_query(query)
    filter_sql, filter_params = _extension_filter(extensions)
    rows = session.execute(
        text(
            f"""
            SELECT c.id AS chunk_id, c.content, c.page_number, c.section,
                   d.path AS document_path, d.name AS document_name,
                   1 - (c.embedding <=> CAST(:vec AS vector)) AS similarity
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE d.indexing_status = 'indexed'
              {filter_sql}
            ORDER BY c.embedding <=> CAST(:vec AS vector)
            LIMIT :limit
            """
        ),
        {"vec": str(vector), "limit": limit, **filter_params},
    ).mappings()
    return [_hit(dict(r), float(r["similarity"]), "semantic") for r in rows]


def merge_results(keyword_hits: list[dict], semantic_hits: list[dict], limit: int = 10) -> list[dict]:
    """Reciprocal Rank Fusion: rank-based merge, deduplicated by chunk."""
    scores: dict[int, float] = {}
    hits: dict[int, dict] = {}
    sources: dict[int, set] = {}
    for source, ranked in (("keyword", keyword_hits), ("semantic", semantic_hits)):
        for rank, hit in enumerate(ranked, start=1):
            chunk_id = hit["chunk_id"]
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)
            hits.setdefault(chunk_id, hit)
            sources.setdefault(chunk_id, set()).add(source)

    merged = []
    for chunk_id, score in sorted(scores.items(), key=lambda item: item[1], reverse=True)[:limit]:
        hit = dict(hits[chunk_id])
        hit["score"] = round(score, 6)
        hit["source"] = "+".join(sorted(sources[chunk_id]))
        merged.append(hit)
    return merged


def hybrid_search(
    session: Session,
    query: str,
    provider: EmbeddingProvider,
    limit: int = 10,
    extensions: list[str] | None = None,
) -> list[dict]:
    candidates = max(limit * 2, limit)
    return merge_results(
        keyword_search(session, query, candidates, extensions),
        semantic_search(session, query, provider, candidates, extensions),
        limit=limit,
    )


def search_code(
    session: Session, query: str, provider: EmbeddingProvider, limit: int = 10
) -> list[dict]:
    """Hybrid search restricted to source-code and config files."""
    return hybrid_search(session, query, provider, limit, extensions=sorted(CODE_EXTENSIONS))
