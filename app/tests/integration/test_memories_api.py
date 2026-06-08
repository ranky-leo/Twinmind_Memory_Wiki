import pytest

from main import app
from routers.memories import get_storage


@pytest.mark.integration
def test_ls_cat_grep(client, fake_storage):
    fake_storage.put_file(
        "people/alice.md",
        "# Alice\n\n- likes Python\n- works on Project Alpha\n",
    )
    fake_storage.put_file(
        "topics/project_alpha.md",
        "# Project Alpha\n\nKey point: launch in Q3\n",
    )

    app.dependency_overrides[get_storage] = lambda: fake_storage

    ls_resp = client.get("/memories/ls", params={"path": "/"})
    assert ls_resp.status_code == 200
    entries = ls_resp.json()["entries"]
    names = sorted(e["name"] for e in entries)
    assert "people" in names
    assert "topics" in names

    cat_resp = client.get("/memories/cat", params={"path": "/people/alice.md"})
    assert cat_resp.status_code == 200
    assert "likes Python" in cat_resp.json()["content"]

    grep_resp = client.get(
        "/memories/grep",
        params={"pattern": "python|q3", "path": "/", "case_sensitive": False},
    )
    assert grep_resp.status_code == 200
    results = grep_resp.json()["results"]
    assert len(results) >= 1
    assert any("alice.md" in r["file"] for r in results)

    app.dependency_overrides.pop(get_storage, None)


@pytest.mark.integration
def test_grep_invalid_regex_returns_422(client, fake_storage):
    app.dependency_overrides[get_storage] = lambda: fake_storage
    resp = client.get("/memories/grep", params={"pattern": "(", "path": "/"})
    assert resp.status_code == 422
    app.dependency_overrides.pop(get_storage, None)
