"""
Memory file tree layout in object storage
==========================================

memories/
├── sessions/         One .md file per ingested transcript (immutable)
│   └── {uuid}.md
├── people/           One .md file per named person (merged across transcripts)
│   └── {name_slug}.md
├── topics/           One .md file per topic (merged across transcripts)
│   └── {topic_slug}.md
├── facts/            One .md file per fact category (facts appended over time)
│   └── {category_slug}.md
└── actions/          Action items grouped by date
    └── {YYYY-MM-DD}/
        └── {uuid}.md

All files use YAML frontmatter for metadata and Markdown body for human-readable,
grep-friendly content.
"""

import logging
import re
from datetime import datetime, timezone
from typing import Optional

from config import Settings
from services.llm_service import LLMService
from services.storage_service import StorageService

logger = logging.getLogger(__name__)

# ── Helpers ───────────────────────────────────────────────────────────────────


def _slugify(text: str) -> str:
    """Convert arbitrary text to a filesystem-safe slug (max 64 chars)."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "_", text)
    return text[:64].strip("_")


# ── Markdown builders ────────────────────────────────────────────────────────


def _build_person_md(person: dict, transcript_id: str, date: str) -> str:
    name = person.get("name", "Unknown")
    role = person.get("role") or ""
    facts = person.get("facts") or []
    rels = person.get("relationships") or []

    facts_md = "\n".join(f"- {f}" for f in facts) or "- (none recorded)"
    rels_md = "\n".join(f"- {r}" for r in rels) or "- (none recorded)"

    return f"""\
---
name: {name}
role: {role}
last_updated: {date}
source_transcripts:
  - {transcript_id}
---

# {name}

**Role:** {role or "unknown"}

## Known Facts
{facts_md}

## Relationships
{rels_md}

## Transcript References
- [{transcript_id}](/sessions/{transcript_id}.md) on {date}
"""


def _build_topic_md(topic: dict, transcript_id: str, date: str) -> str:
    name = topic.get("name", "Unknown Topic")
    summary = topic.get("summary") or ""
    key_points = topic.get("key_points") or []
    category = topic.get("category") or "general"

    points_md = "\n".join(f"- {p}" for p in key_points) or "- (none recorded)"

    return f"""\
---
name: {name}
category: {category}
last_updated: {date}
source_transcripts:
  - {transcript_id}
---

# {name}

**Category:** {category}

## Summary
{summary}

## Key Points
{points_md}

## Transcript References
- [{transcript_id}](/sessions/{transcript_id}.md) on {date}
"""


def _build_session_md(session: dict, transcript_id: str, transcript_content: str, date: str) -> str:
    title = session.get("title") or "Untitled Session"
    participants = session.get("participants") or []
    summary = session.get("summary") or ""
    mood = session.get("mood") or "neutral"

    participants_md = "\n".join(f"- {p}" for p in participants) or "- (unknown)"
    # YAML list representation
    participants_yaml = "\n".join(f"  - {p}" for p in participants) or "  - unknown"

    return f"""\
---
session_id: {transcript_id}
title: {title}
date: {date}
mood: {mood}
participants:
{participants_yaml}
---

# {title}

**Date:** {date}
**Mood:** {mood}

## Participants
{participants_md}

## Summary
{summary}
"""


def _build_action_items_md(actions: list, transcript_id: str, date: str) -> str:
    items_md = ""
    for action in actions:
        task = action.get("task") or "Unnamed task"
        assignee = action.get("assignee") or "Unassigned"
        deadline = action.get("deadline") or "Not specified"
        context = action.get("context") or ""
        items_md += f"""\

### {task}
- **Assignee:** {assignee}
- **Deadline:** {deadline}
- **Context:** {context}
"""

    return f"""\
---
date: {date}
source_transcript: {transcript_id}
---

# Action Items — {date}
{items_md}
## Source
- [{transcript_id}](/sessions/{transcript_id}.md)
"""


def _build_facts_md(category: str, facts: list, transcript_id: str, date: str) -> str:
    entries_md = ""
    for fact in facts:
        fact_text = fact.get("fact") or ""
        confidence = fact.get("confidence") or "medium"
        entries_md += f"""\

### {fact_text}
- **Confidence:** {confidence}
- **Source:** [{transcript_id}](/sessions/{transcript_id}.md) on {date}
"""

    return f"""\
---
category: {category}
last_updated: {date}
source_transcripts:
  - {transcript_id}
---

# Facts: {category.replace("_", " ").title()}
{entries_md}"""


def _append_facts_to_md(existing: str, facts: list, transcript_id: str, date: str) -> str:
    """Append new fact entries to an existing facts file."""
    new_entries = ""
    for fact in facts:
        fact_text = fact.get("fact") or ""
        confidence = fact.get("confidence") or "medium"
        new_entries += f"""\

### {fact_text}
- **Confidence:** {confidence}
- **Source:** [{transcript_id}](/sessions/{transcript_id}.md) on {date}
"""
    return existing.rstrip() + "\n" + new_entries


# ── Processor ─────────────────────────────────────────────────────────────────


class MemoryProcessor:
    """Orchestrates LLM extraction and writes structured memory files to object storage."""

    def __init__(self, settings: Settings):
        self._llm = LLMService(settings)
        self._storage = StorageService(settings)

    def process(self, transcript_id: str, transcript_content: str) -> None:
        """Extract memories from *transcript_content* and persist them to the file tree."""
        date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        logger.info("Extracting memories for transcript %s", transcript_id)

        memories = self._llm.extract_memories(transcript_content)

        # Guard against LLM returning unexpected shapes
        people = memories.get("people") or []
        topics = memories.get("topics") or []
        action_items = memories.get("action_items") or []
        facts = memories.get("facts") or []
        session_data = memories.get("session_summary") or {}

        self._write_session(session_data, transcript_id, transcript_content, date)
        self._write_people(people, transcript_id, date)
        self._write_topics(topics, transcript_id, date)
        self._write_facts(facts, transcript_id, date)
        self._write_actions(action_items, transcript_id, date)

        logger.info("Memory processing complete for transcript %s", transcript_id)

    # ── Private writers ──────────────────────────────────────────────────

    def _write_session(
        self,
        session_data: dict,
        transcript_id: str,
        transcript_content: str,
        date: str,
    ) -> None:
        key = f"sessions/{transcript_id}.md"
        content = _build_session_md(session_data, transcript_id, transcript_content, date)
        self._storage.put_file(key, content, metadata={"transcript_id": transcript_id})
        logger.debug("Stored session: %s", key)

    def _write_people(self, people: list, transcript_id: str, date: str) -> None:
        for person in people:
            name = (person.get("name") or "").strip()
            if not name:
                continue
            key = f"people/{_slugify(name)}.md"
            if self._storage.file_exists(key):
                existing = self._storage.get_file(key)
                updated = self._llm.merge_person_memory(existing, person)
                self._storage.put_file(key, updated)
                logger.debug("Merged person: %s", key)
            else:
                self._storage.put_file(key, _build_person_md(person, transcript_id, date))
                logger.debug("Stored person: %s", key)

    def _write_topics(self, topics: list, transcript_id: str, date: str) -> None:
        for topic in topics:
            name = (topic.get("name") or "").strip()
            if not name:
                continue
            key = f"topics/{_slugify(name)}.md"
            if self._storage.file_exists(key):
                existing = self._storage.get_file(key)
                updated = self._llm.merge_topic_memory(existing, topic)
                self._storage.put_file(key, updated)
                logger.debug("Merged topic: %s", key)
            else:
                self._storage.put_file(key, _build_topic_md(topic, transcript_id, date))
                logger.debug("Stored topic: %s", key)

    def _write_facts(self, facts: list, transcript_id: str, date: str) -> None:
        # Group facts by category so each category has one file
        by_category: dict[str, list] = {}
        for fact in facts:
            cat = _slugify(fact.get("category") or "general")
            by_category.setdefault(cat, []).append(fact)

        for cat, cat_facts in by_category.items():
            key = f"facts/{cat}.md"
            if self._storage.file_exists(key):
                existing = self._storage.get_file(key)
                updated = _append_facts_to_md(existing, cat_facts, transcript_id, date)
                self._storage.put_file(key, updated)
                logger.debug("Appended to facts: %s", key)
            else:
                self._storage.put_file(
                    key,
                    _build_facts_md(cat, cat_facts, transcript_id, date),
                )
                logger.debug("Stored facts: %s", key)

    def _write_actions(self, action_items: list, transcript_id: str, date: str) -> None:
        if not action_items:
            return
        key = f"actions/{date}/{transcript_id}.md"
        content = _build_action_items_md(action_items, transcript_id, date)
        self._storage.put_file(key, content, metadata={"date": date, "transcript_id": transcript_id})
        logger.debug("Stored actions: %s", key)
