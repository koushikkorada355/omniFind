"""Chunking of extracted segments (Step 4B).

Token counts are approximated by word count (no tokenizer dependency);
limits are configurable so retrieval tests can tune them later.
"""

from dataclasses import dataclass

from app.services.extract import Segment

MAX_TOKENS = 500
OVERLAP_TOKENS = 50


@dataclass
class Chunk:
    chunk_index: int
    content: str
    page_number: int | None
    section: str | None
    token_count: int


def chunk_segments(
    segments: list[Segment],
    max_tokens: int = MAX_TOKENS,
    overlap_tokens: int = OVERLAP_TOKENS,
) -> list[Chunk]:
    if overlap_tokens >= max_tokens:
        raise ValueError("overlap_tokens must be smaller than max_tokens")

    chunks: list[Chunk] = []
    for segment in segments:
        words = segment.text.split()
        if not words:
            continue
        start = 0
        while start < len(words):
            window = words[start : start + max_tokens]
            chunks.append(
                Chunk(
                    chunk_index=len(chunks),
                    content=" ".join(window),
                    page_number=segment.page_number,
                    section=segment.section,
                    token_count=len(window),
                )
            )
            if start + max_tokens >= len(words):
                break
            start += max_tokens - overlap_tokens
    return chunks
