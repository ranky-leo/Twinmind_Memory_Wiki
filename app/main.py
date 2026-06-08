from contextlib import asynccontextmanager
import logging

import helpers.date_helper
import helpers.file_helper
import helpers.string_helper
import helpers.validation_helper

from fastapi import FastAPI

from database import engine, Base
from models import transcript  # noqa: F401
from routers import transcripts, memories

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables ensured")
    yield


app = FastAPI(
    title="Memory Wiki API",
    description=(
        "Ingests conversation transcripts, generates structured memories via LLM, "
        "and exposes them through a navigable file-tree API."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(transcripts.router, prefix="/transcripts", tags=["Transcripts"])
app.include_router(memories.router, prefix="/memories", tags=["Memories"])


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok"}
