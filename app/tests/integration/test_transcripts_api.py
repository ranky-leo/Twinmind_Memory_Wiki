import pytest

from routers import transcripts as transcripts_router


@pytest.mark.integration
def test_post_transcript_and_get_by_id(client, monkeypatch):
    calls = []

    def fake_apply_async(*args, **kwargs):
        calls.append({"args": args, "kwargs": kwargs})
        class Dummy:
            id = "fake-task"
        return Dummy()

    monkeypatch.setattr(transcripts_router.process_transcript_task, "apply_async", fake_apply_async)

    payload = {
        "title": "Team Sync",
        "content": "Alice: let's ship Friday. Bob: I will own deployment.",
    }
    post_resp = client.post("/transcripts", json=payload)
    assert post_resp.status_code == 202

    body = post_resp.json()
    assert body["id"]
    assert body["title"] == "Team Sync"
    assert body["status"] == "pending"

    assert len(calls) == 1

    transcript_id = body["id"]
    get_resp = client.get(f"/transcripts/{transcript_id}")
    assert get_resp.status_code == 200
    get_body = get_resp.json()
    assert get_body["id"] == transcript_id
    assert get_body["content"] == payload["content"]


@pytest.mark.integration
def test_get_missing_transcript_returns_404(client):
    resp = client.get("/transcripts/not-a-real-id")
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()
