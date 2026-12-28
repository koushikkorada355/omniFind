"""Drive search — per-user, keyword/semantic/hybrid with citations."""

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.embeddings import EmbeddingProvider

RRF_K = 60
SNIPPET = 320


def _hit(row: dict, score: float, source: str) -> dict:
    content = row["content"]
    return {
        "chunk_id": row["chunk_id"],
        "drive_id": row["drive_id"],
        "document_name": row["document_name"],
        "mime_type": row["mime_type"],
        "web_view_link": row.get("web_view_link"),
        "page_number": row["page_number"],
        "section": row["section"],
        "snippet": content[:SNIPPET],
        "score": round(score, 6),
        "source": source,
    }


def search_drive_by_name(session: Session, user_id: str, query: str, limit: int = 10) -> list[dict]:
    from app.models.drive import DriveDocument

    docs = (
        session.query(DriveDocument)
        .filter(DriveDocument.user_id == user_id)
        .filter(DriveDocument.indexing_status == "indexed")
        .filter((DriveDocument.name.ilike(f"%{query}%")) | (DriveDocument.drive_id.ilike(f"%{query}%")))
        .limit(limit)
        .all()
    )
    return [
        {"drive_id": d.drive_id, "document_name": d.name, "mime_type": d.mime_type, "web_view_link": d.web_view_link}
        for d in docs
    ]


def keyword_search_drive(session: Session, user_id: str, query: str, limit: int = 10) -> list[dict]:
    rows = session.execute(
        text(
            """
            SELECT c.id AS chunk_id, c.content, c.page_number, c.section,
                   d.drive_id AS drive_id, d.name AS document_name, d.mime_type, d.web_view_link,
                   ts_rank(to_tsvector('english', c.content), plainto_tsquery('english', :q)) AS rank
            FROM drive_document_chunks c
            JOIN drive_documents d ON d.id = c.document_id
            WHERE d.user_id = :uid AND d.indexing_status = 'indexed'
              AND to_tsvector('english', c.content) @@ plainto_tsquery('english', :q)
            ORDER BY rank DESC
            LIMIT :limit
            """
        ),
        {"q": query, "uid": user_id, "limit": limit},
    ).mappings()
    return [_hit(dict(r), float(r["rank"]), "keyword") for r in rows]


def semantic_search_drive(session: Session, user_id: str, query: str, provider: EmbeddingProvider, limit: int = 10) -> list[dict]:
    vec = provider.embed_query(query)
    rows = session.execute(
        text(
            """
            SELECT c.id AS chunk_id, c.content, c.page_number, c.section,
                   d.drive_id AS drive_id, d.name AS document_name, d.mime_type, d.web_view_link,
                   1 - (c.embedding <=> CAST(:vec AS vector)) AS similarity
            FROM drive_document_chunks c
            JOIN drive_documents d ON d.id = c.document_id
            WHERE d.user_id = :uid AND d.indexing_status = 'indexed'
            ORDER BY c.embedding <=> CAST(:vec AS vector)
            LIMIT :limit
            """
        ),
        {"vec": str(vec), "uid": user_id, "limit": limit},
    ).mappings()
    return [_hit(dict(r), float(r["similarity"]), "semantic") for r in rows]


def merge_results(kw, sem, limit=10):
    scores: dict[int, float] = {}
    hits: dict[int, dict] = {}
    sources: dict[int, set] = {}
    for source, ranked in (("keyword", kw), ("semantic", sem)):
        for rank, hit in enumerate(ranked, start=1):
            cid = hit["chunk_id"]
            scores[cid] = scores.get(cid, 0) + 1.0 / (RRF_K + rank)
            hits.setdefault(cid, hit)
            sources.setdefault(cid, set()).add(source)
    merged = []
    for cid, sc in sorted(scores.items(), key=lambda x: x[1], reverse=True)[:limit]:
        h = dict(hits[cid])
        h["score"] = round(sc, 6)
        h["source"] = "+".join(sorted(sources[cid]))
        merged.append(h)
    return merged


def hybrid_search_drive(session: Session, user_id: str, query: str, provider: EmbeddingProvider, limit: int = 10) -> list[dict]:
    cand = max(limit * 2, limit)
    return merge_results(
        keyword_search_drive(session, user_id, query, cand),
        semantic_search_drive(session, user_id, query, provider, cand),
        limit,
    )
