import uuid

import pytest

from app.config import settings
from tests.test_metrics import normal_session

STACK = {
    "stt": {"service": "pipecat.services.deepgram.stt.DeepgramSTTService", "model": "nova-3-general"},
    "llm": {"service": "pipecat.services.openai.llm.OpenAILLMService", "model": "gpt-4.1-mini"},
    "tts": {"service": "my_company.voices.CustomTTS", "voice": "alloy"},
}


def events_payload():
    out = [{"seq": e.seq, "type": e.type, "t_ms": e.t_ms, "turn_idx": e.turn_idx, "payload": e.payload}
           for e in normal_session()]
    out.append({"seq": 99, "type": "session_closed", "t_ms": 9500, "payload": {"duration_ms": 9500}})
    return {"events": out}


@pytest.fixture
def keys(monkeypatch):
    def set_(ingest="", internal=""):
        monkeypatch.setattr(settings, "ingest_key", ingest)
        monkeypatch.setattr(settings, "internal_token", internal)
    set_()
    return set_


async def test_ingested_call_is_analyzed_like_a_native_one(client, voice, keys):
    r = await client.post("/ingest/sessions", json={"name": "support-bot", **STACK})
    assert r.status_code == 201
    sid = r.json()["session_id"]
    assert (await client.post(f"/ingest/sessions/{sid}/events", json=events_payload())).status_code == 204
    s = (await client.get(f"/sessions/{sid}")).json()
    assert s["source"] == "pipecat" and s["status"] == "complete"
    assert (s["stt_provider"], s["llm_provider"], s["tts_provider"]) == ("deepgram", "openai", "unknown")
    assert s["persona_name"] == "support-bot" and s["tts_voice"] == "alloy"
    assert len(s["turns"]) >= 1 and s["summary"]["turns"] >= 1
    assert voice.started == []  # never touches vAna's own voice server


async def test_end_does_not_call_voice_server_for_ingested_session(client, voice, keys):
    sid = (await client.post("/ingest/sessions", json={})).json()["session_id"]
    assert (await client.post(f"/sessions/{sid}/end")).json()["status"] == "complete"
    assert voice.stopped == []


async def test_ingest_cannot_touch_native_sessions(client, keys):
    native = (await client.post("/sessions", json={})).json()["session_id"]
    r = await client.post(f"/ingest/sessions/{native}/events", json={"events": []})
    assert r.status_code == 404
    assert (await client.post(f"/ingest/sessions/{uuid.uuid4()}/events", json={"events": []})).status_code == 404


async def test_ingest_key_required_when_set(client, keys):
    keys(ingest="secret")
    assert (await client.post("/ingest/sessions", json={})).status_code == 401
    bad = await client.post("/ingest/sessions", json={}, headers={"authorization": "Bearer nope"})
    assert bad.status_code == 401
    ok = await client.post("/ingest/sessions", json={}, headers={"authorization": "Bearer secret"})
    assert ok.status_code == 201


async def test_ingest_closed_on_exposed_app_without_key(client, keys):
    keys(internal="tok")
    assert (await client.post("/ingest/sessions", json={})).status_code == 403


async def test_ingest_rejects_odd_ids(client, keys):
    r = await client.post("/ingest/sessions", json={"llm": {"model": "a b?c"}})
    assert r.status_code == 422
