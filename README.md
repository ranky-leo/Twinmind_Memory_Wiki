# Memory Wiki — Take-Home Assignment

A production-minded local service that:

1. Ingests conversation transcripts
2. Persists transcripts in a relational DB
3. Extracts structured memories via LLM in a background worker
4. Stores memories as a navigable file tree in object storage
5. Exposes `ls` / `cat` / `grep`-style REST APIs over that tree

---

## Quick Start (single command)

### 1) Configure env

```bash
cp .env.example .env
# then set OPENAI_API_KEY in .env
```

### 2) Run the full stack

```bash
docker-compose up --build
```

API: http://localhost:8000

OpenAPI docs: http://localhost:8000/docs

MinIO console: http://localhost:9001 (user: `minioadmin`, pass: `minioadmin`)

---

## Architecture

### Components

- **FastAPI** (`app/main.py`) — REST API
- **PostgreSQL** — transcript persistence and processing status
- **Celery + Redis** — async transcript memory extraction
- **MinIO (S3-compatible)** — memory file tree object store
- **OpenAI Chat Completions** — memory extraction + merge logic

### Flow

1. `POST /transcripts` stores transcript row with `pending` status.
2. API enqueues Celery task (`transcript-{id}` deterministic task id).
3. Worker sets status to `processing`, calls LLM, writes/merges memory files.
4. Worker sets status to `done` or `failed` with error details.
5. `GET /transcripts/{id}` returns transcript + processing state.
6. `GET /memories/ls|cat|grep` reads object storage as a virtual file tree.

---

## API

## Transcript Endpoints

- `POST /transcripts`
  - Request: `{ "title": "optional", "content": "..." }`
  - Response: transcript object (`202 Accepted`)

- `GET /transcripts/{id}`
  - Response: transcript object + `status` (`pending|processing|done|failed`)

## Memory Endpoints

- `GET /memories/ls?path=/topics`
  - Lists immediate children (files + directories)

- `GET /memories/cat?path=/people/alice.md`
  - Returns full markdown of a memory file

- `GET /memories/grep?path=/&pattern=deadline`
  - Recursive regex search with matching lines and line numbers

---

## Memory Tree Design

Object keys are organized as:

```text
sessions/{transcript_id}.md         # immutable per transcript extraction snapshot
people/{person_slug}.md             # merged long-term person memory
topics/{topic_slug}.md              # merged topical memory
facts/{category_slug}.md            # append-only facts by category
actions/{YYYY-MM-DD}/{id}.md        # daily action item snapshots
```

### Why this shape?

- **Human-readable** markdown with YAML frontmatter
- **Grep-friendly** plain text
- **Mergeable** long-lived entities (`people`, `topics`)
- **Auditable** session snapshots remain immutable

---

## Background Processing / Reliability

- Celery task retries with exponential backoff (`max_retries=3`)
- Transcript status tracked in DB (`pending`, `processing`, `done`, `failed`)
- Deterministic task id prevents accidental duplicate queue entries
- Task is idempotent: skips if transcript already `done`

---

## Testing Strategy (Pyramid)

Tests live under [app/tests](app/tests):

- **Unit**: markdown helpers + slug logic
- **Integration**: FastAPI endpoints with SQLite + mocked queue/storage
- **E2E**: live-stack smoke test against `http://localhost:8000/health`

Run tests:

```bash
# from repo root, with stack up
docker-compose exec api pytest tests -v

# or by layer
docker-compose exec api pytest tests/unit -v -m unit
docker-compose exec api pytest tests/integration -v -m integration
docker-compose exec api pytest tests/e2e -v -m e2e
```

---

## Key Tradeoffs / Assumptions

- Used OpenAI Chat Completions directly for extraction and merge updates.
- File-tree semantics are implemented over object key prefixes (virtual directories).
- Kept schema lightweight (single transcript table) for clarity and speed.
- Chose markdown files over JSON for grep usefulness and human debugging.
- LLM output contract enforced via strict JSON prompt + parse/retry.

---

## If I Had More Time

- Add Alembic migrations and richer DB schema (jobs table, dedupe keys)
- Add dead-letter queue and explicit backpressure metrics
- Stronger merge strategy via structured diffing instead of free-form LLM merge
- Add auth, RBAC, rate limits, and request tracing
- Add contract tests for object-key naming conventions
