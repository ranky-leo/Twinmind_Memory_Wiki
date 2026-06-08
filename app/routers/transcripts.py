import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database import get_db
from models.transcript import Transcript, ProcessingStatus
from schemas.transcript import TranscriptCreate, TranscriptResponse
from workers.tasks import process_transcript_task

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "",
    response_model=TranscriptResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Ingest a transcript",
    description=(
        "Persists a conversation transcript and queues an async job to extract memories via LLM. "
        "Returns 202 Accepted immediately; poll GET /transcripts/{id} to check processing status."
    ),
)
def ingest_transcript(payload: TranscriptCreate, db: Session = Depends(get_db)):
    transcript = Transcript(
        content=payload.content,
        title=payload.title,
        status=ProcessingStatus.PENDING,
    )
    db.add(transcript)
    db.commit()
    db.refresh(transcript)

    # Dispatch background memory extraction.
    # task_id is deterministic so duplicate calls for the same transcript are idempotent
    # at the queue level; the task body also guards against re-processing via status check.
    process_transcript_task.apply_async(
        args=[str(transcript.id)],
        task_id=f"transcript-{transcript.id}",
    )
    logger.info("Transcript %s queued for processing", transcript.id)
    return transcript


@router.get(
    "/{transcript_id}",
    response_model=TranscriptResponse,
    summary="Retrieve a transcript",
)
def get_transcript(transcript_id: str, db: Session = Depends(get_db)):
    transcript = db.query(Transcript).filter(Transcript.id == transcript_id).first()
    if not transcript:
        raise HTTPException(status_code=404, detail=f"Transcript '{transcript_id}' not found")
    return transcript
