from pydantic import BaseModel


class IndexingStartOut(BaseModel):
    job_id: int
    task_id: str
    status: str


class IndexingJobOut(BaseModel):
    job_id: int
    status: str
    total_files: int
    processed_files: int
    indexed_files: int
    skipped_files: int
    failed_files: int
    moved_files: int = 0
    deleted_files: int = 0
    error_message: str | None = None
