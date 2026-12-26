from pydantic import BaseModel


class SearchHitOut(BaseModel):
    chunk_id: int
    document_path: str
    document_name: str
    page_number: int | None = None
    section: str | None = None
    snippet: str
    score: float
    source: str


class NameHitOut(BaseModel):
    document_path: str
    document_name: str
    extension: str
    size_bytes: int
