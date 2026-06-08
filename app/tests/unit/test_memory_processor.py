import pytest

from services import memory_processor as mp


@pytest.mark.unit
def test_slugify_basic():
    assert mp._slugify("Alice Johnson") == "alice_johnson"
    assert mp._slugify("  Hello, World!  ") == "hello_world"


@pytest.mark.unit
def test_build_person_md_contains_sections():
    person = {
        "name": "Alice",
        "role": "Engineer",
        "facts": ["Uses Python"],
        "relationships": ["Works with Bob"],
    }
    content = mp._build_person_md(person, "tx-1", "2026-06-07")
    assert "# Alice" in content
    assert "## Known Facts" in content
    assert "Uses Python" in content
    assert "Works with Bob" in content


@pytest.mark.unit
def test_append_facts_to_md_appends_new_entries():
    existing = "# Facts: General"
    facts = [{"fact": "API rate limit is 100 rpm", "confidence": "high"}]
    updated = mp._append_facts_to_md(existing, facts, "tx-2", "2026-06-07")
    assert "API rate limit is 100 rpm" in updated
    assert "tx-2" in updated
