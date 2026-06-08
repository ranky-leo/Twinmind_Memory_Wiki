from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from models.transcript import ProcessingStatus


class TranscriptCreate(BaseModel):
    content: str = Field(..., min_length=1, description="Full text of the conversation transcript")
    title: Optional[str] = Field(None, max_length=255, description="Human-readable title (optional)")


class TranscriptResponse(BaseModel):
    id: str
    content: str
    title: Optional[str]
    status: ProcessingStatus
    error_message: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
