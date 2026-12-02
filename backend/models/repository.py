from pydantic import BaseModel, HttpUrl
from typing import Optional, List

class RepositoryCreate(BaseModel):
    url: str

class RepositoryResponse(BaseModel):
    id: str
    url: str
    status: str
    cloned_path: Optional[str] = None
    language_detected: Optional[List[str]] = None
    files_discovered: int = 0
