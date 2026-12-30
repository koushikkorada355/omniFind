"""Gmail indexed search — keyword/semantic/hybrid over GmailChunk (mirrors drive_search)."""

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.embeddings import EmbeddingProvider

RRF_K, SNIPPET = 60, 320


def _hit(row, score, source):
    return {"chunk_id": row["chunk_id"], "message_id": row["message_id"], "thread_id": row["thread_id"],
            "subject": row["subject"], "sender": row["sender"], "snippet": row["content"][:SNIPPET],
            "score": round(score, 6), "source": source}


def keyword_search_gmail(session: Session, user_id: str, query: str, limit: int = 10,
                         sender: str | None = None, after: str | None = None, before: str | None = None) -> list[dict]:
    where = "m.user_id=:uid AND m.indexing_status='indexed' AND to_tsvector('english', c.content) @@ plainto_tsquery('english', :q)"
    params: dict = {"q": query, "uid": user_id, "limit": limit}
    if sender:
        where += " AND m.sender ILIKE :sender"; params["sender"] = f"%{sender}%"
    if after:
        where += " AND m.received_at >= :after"; params["after"] = after
    if before:
        where += " AND m.received_at <= :before"; params["before"] = before
    rows = session.execute(text(f"""
        SELECT c.id AS chunk_id, c.content, m.message_id, m.thread_id, m.subject, m.sender,
               ts_rank(to_tsvector('english', c.content), plainto_tsquery('english', :q)) AS rank
        FROM gmail_chunks c JOIN gmail_messages m ON m.id=c.message_pk
        WHERE {where} ORDER BY rank DESC LIMIT :limit"""), params).mappings()
    return [_hit(dict(r), float(r["rank"]), "keyword") for r in rows]


def semantic_search_gmail(session: Session, user_id: str, query: str, provider: EmbeddingProvider, limit: int = 10) -> list[dict]:
    vec = provider.embed_query(query)
    rows = session.execute(text("""
        SELECT c.id AS chunk_id, c.content, m.message_id, m.thread_id, m.subject, m.sender,
               1-(c.embedding <=> CAST(:vec AS vector)) AS similarity
        FROM gmail_chunks c JOIN gmail_messages m ON m.id=c.message_pk
        WHERE m.user_id=:uid AND m.indexing_status='indexed'
        ORDER BY c.embedding <=> CAST(:vec AS vector) LIMIT :limit"""),
        {"vec": str(vec), "uid": user_id, "limit": limit}).mappings()
    return [_hit(dict(r), float(r["similarity"]), "semantic") for r in rows]


def hybrid_search_gmail(session: Session, user_id: str, query: str, provider: EmbeddingProvider, limit: int = 10, **kw) -> list[dict]:
    cand = max(limit * 2, limit)
    kwr = keyword_search_gmail(session, user_id, query, cand, **kw)
    sem = semantic_search_gmail(session, user_id, query, provider, cand)
    scores, hits, sources = {}, {}, {}
    for src, ranked in (("keyword", kwr), ("semantic", sem)):
        for rank, h in enumerate(ranked, 1):
            cid = h["chunk_id"]
            scores[cid] = scores.get(cid, 0) + 1.0 / (RRF_K + rank)
            hits.setdefault(cid, h); sources.setdefault(cid, set()).add(src)
    out = []
    for cid, sc in sorted(scores.items(), key=lambda x: x[1], reverse=True)[:limit]:
        h = dict(hits[cid]); h["score"] = round(sc, 6); h["source"] = "+".join(sorted(sources[cid])); out.append(h)
    return out
