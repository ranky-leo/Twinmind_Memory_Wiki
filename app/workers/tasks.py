import logging

from celery import Celery

from config import get_settings
from database import SessionLocal
from models.transcript import Transcript, ProcessingStatus
from services.memory_processor import MemoryProcessor

logger = logging.getLogger(__name__)
settings = get_settings()

celery_app = Celery(
    "memorywiki_worker",
    broker=settings.redis_url,
    backend=settings.redis_url,
)
celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
)


@celery_app.task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    retry_kwargs={"max_retries": 3},
)
def process_transcript_task(self, transcript_id: str):
    """Extract and persist memories for a transcript.

    Idempotency:
    - If transcript is already DONE, task returns without writing.
    - Task ID is deterministic at enqueue time (`transcript-{id}`).
    """
    db = SessionLocal()
    transcript = None
    try:
        transcript = db.query(Transcript).filter(Transcript.id == transcript_id).first()
        if not transcript:
            logger.warning("Transcript %s not found; skipping", transcript_id)
            return {"status": "not_found", "transcript_id": transcript_id}

        if transcript.status == ProcessingStatus.DONE:
            logger.info("Transcript %s already processed; skipping", transcript_id)
            return {"status": "already_done", "transcript_id": transcript_id}

        transcript.status = ProcessingStatus.PROCESSING
        transcript.error_message = None
        db.commit()

        processor = MemoryProcessor(settings)
        processor.process(transcript_id, transcript.content)

        transcript.status = ProcessingStatus.DONE
        transcript.error_message = None
        db.commit()
        logger.info("Transcript %s processed successfully", transcript_id)
        return {"status": "done", "transcript_id": transcript_id}

    except Exception as exc:
        logger.exception("Transcript %s processing failed", transcript_id)
        if transcript:
            transcript.status = ProcessingStatus.FAILED
            transcript.error_message = str(exc)
            db.commit()
        raise
    finally:
        db.close()
