from pydantic import BaseModel


class WorkspaceOut(BaseModel):
    root: str
    exists: bool
    permissions: list[str]


class FileMetaOut(BaseModel):
    name: str
    path: str
    extension: str
    size_bytes: int
    modified_at: str
    content_hash: str


class FileListOut(BaseModel):
    count: int
    files: list[FileMetaOut]


class FileReadOut(BaseModel):
    path: str
    content: str
    truncated: bool
    size_bytes: int
