import json
import logging

from openai import OpenAI

from config import Settings

logger = logging.getLogger(__name__)

# ── Prompt ────────────────────────────────────────────────────────────────────

_SYSTEM_PROMPT = (
    "You are a precise memory extraction engine. "
    "Your output must be valid JSON with no markdown fences or extra commentary."
)

_USER_PROMPT_TEMPLATE = """\
Analyze the following conversation transcript and extract structured memories.

Return a single JSON object with exactly these top-level keys:

"people"         – list of {{ name, role, facts: [str], relationships: [str] }}
"topics"         – list of {{ name, summary, key_points: [str], category: str }}
"action_items"   – list of {{ task, assignee, deadline, context }}
"facts"          – list of {{ category, fact, confidence: "high"|"medium"|"low" }}
"session_summary"– {{ title, date, participants: [str], summary, mood }}

Rules:
- Extract only concrete, specific information present in the transcript.
- People: full names where available; include stated role, explicitly mentioned facts, and named relationships.
- Topics: give clear, searchable names (e.g. "Project Alpha Launch", "Q3 Budget Review").
- Facts: categorise as "technical", "business", "personal", or "preference".
- If a field has no data, use an empty list or null.
- Do not invent information not present in the transcript.

Transcript:
{transcript}
"""


class LLMService:
    def __init__(self, settings: Settings):
        self._client = OpenAI(api_key=settings.openai_api_key)
        self._model = settings.openai_model
        self._max_retries = settings.llm_max_retries

    # ── Public API ────────────────────────────────────────────────────────

    def extract_memories(self, transcript: str) -> dict:
        """Call the LLM to extract structured memories from *transcript*.

        Retries up to *max_retries* times on transient or JSON-parse failures.
        """
        last_exc: Exception | None = None
        for attempt in range(1, self._max_retries + 1):
            try:
                raw = self._chat(
                    system=_SYSTEM_PROMPT,
                    user=_USER_PROMPT_TEMPLATE.format(transcript=transcript),
                )
                return json.loads(raw)
            except json.JSONDecodeError as exc:
                logger.warning("Attempt %d – JSON parse error: %s", attempt, exc)
                last_exc = exc
            except Exception as exc:
                logger.warning("Attempt %d – LLM error: %s", attempt, exc)
                last_exc = exc
        raise RuntimeError(f"LLM extraction failed after {self._max_retries} attempts") from last_exc

    def merge_person_memory(self, existing_content: str, new_data: dict) -> str:
        """Merge *new_data* about a person into an existing Markdown memory file."""
        prompt = (
            "You are updating a person memory file in Markdown with YAML frontmatter.\n"
            "Merge the new facts into the existing content without duplicating information.\n"
            "If information conflicts, prefer the newer data but note the discrepancy.\n"
            "Return ONLY the updated Markdown content.\n\n"
            f"=== EXISTING CONTENT ===\n{existing_content}\n\n"
            f"=== NEW FACTS ===\n{json.dumps(new_data, indent=2)}"
        )
        return self._chat(system="You update structured memory files. Return only markdown.", user=prompt)

    def merge_topic_memory(self, existing_content: str, new_data: dict) -> str:
        """Merge *new_data* about a topic into an existing Markdown memory file."""
        prompt = (
            "You are updating a topic memory file in Markdown with YAML frontmatter.\n"
            "Append new key points and update the summary; avoid duplicating information.\n"
            "Return ONLY the updated Markdown content.\n\n"
            f"=== EXISTING CONTENT ===\n{existing_content}\n\n"
            f"=== NEW INFORMATION ===\n{json.dumps(new_data, indent=2)}"
        )
        return self._chat(system="You update structured topic memory files. Return only markdown.", user=prompt)

    # ── Private ──────────────────────────────────────────────────────────

    def _chat(self, system: str, user: str) -> str:
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.2,
        )
        return response.choices[0].message.content
