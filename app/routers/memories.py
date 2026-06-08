import re
import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from config import get_settings
from services.storage_service import StorageService

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Dependency ──────────────────────────────────────────────────────────────


def get_storage() -> StorageService:
    """Provide a StorageService instance (overridable in tests)."""
    return StorageService(get_settings())


# ── Helpers ──────────────────────────────────────────────────────────────────


def _normalize_prefix(path: str) -> str:
    """Convert a user-supplied path like '/people' into the S3 prefix 'people/'."""
    stripped = path.strip("/")
    return f"{stripped}/" if stripped else ""


# ── Endpoints ────────────────────────────────────────────────────────────────


@router.get(
    "/ls",
    summary="List memory entries (like Unix `ls`)",
    description=(
        "Lists the immediate files and virtual sub-directories under *path*. "
        "Paths mirror the memory file tree: `/`, `/people`, `/topics`, `/facts`, `/sessions`, `/actions`."
    ),
)
def list_memories(
    path: str = Query("/", description="Directory path to list, e.g. '/' or '/people'"),
    storage: StorageService = Depends(get_storage),
):
    prefix = _normalize_prefix(path)
    try:
        entries = storage.list_entries(prefix)
    except Exception as exc:
        logger.exception("ls failed for path=%s", path)
        raise HTTPException(status_code=500, detail=str(exc))
    return {"path": path, "entries": entries}


@router.get(
    "/cat",
    summary="Read a memory file (like Unix `cat`)",
    description="Returns the full Markdown content of the memory file at *path*.",
)
def read_memory(
    path: str = Query(..., description="File path to read, e.g. '/people/alice.md'"),
    storage: StorageService = Depends(get_storage),
):
    key = path.strip("/")
    if not key:
        raise HTTPException(status_code=400, detail="Path must point to a file, not a directory root")
    try:
        content = storage.get_file(key)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Memory file not found: {path}")
    except Exception as exc:
        logger.exception("cat failed for path=%s", path)
        raise HTTPException(status_code=500, detail=str(exc))
    return {"path": path, "content": content}


@router.get(
    "/grep",
    summary="Search memory files (like Unix `grep -r`)",
    description=(
        "Searches all memory files under *path* for lines matching *pattern* (Python regex). "
        "Returns matched lines with their file and line number."
    ),
)
def grep_memories(
    pattern: str = Query(..., description="Python regex pattern to search for"),
    path: str = Query("/", description="Root path to search within"),
    case_sensitive: bool = Query(False, description="Enable case-sensitive matching"),
    storage: StorageService = Depends(get_storage),
):
    try:
        flags = 0 if case_sensitive else re.IGNORECASE
        compiled = re.compile(pattern, flags)
    except re.error as exc:
        raise HTTPException(status_code=422, detail=f"Invalid regex pattern: {exc}")

    prefix = _normalize_prefix(path)
    try:
        all_files = storage.list_all_files(prefix)
    except Exception as exc:
        logger.exception("grep list failed for path=%s", path)
        raise HTTPException(status_code=500, detail=str(exc))

    results = []
    for file_key in all_files:
        try:
            content = storage.get_file(file_key)
        except Exception:
            continue  # skip unreadable files rather than aborting the whole search
        matches = [
            {"line": lineno, "text": line}
            for lineno, line in enumerate(content.splitlines(), start=1)
            if compiled.search(line)
        ]
        if matches:
            results.append({"file": f"/{file_key}", "matches": matches})

    return {
        "pattern": pattern,
        "path": path,
        "case_sensitive": case_sensitive,
        "total_files_searched": len(all_files),
        "results": results,
    }
