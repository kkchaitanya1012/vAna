from app import metrics
from app.samples import SAMPLES, add_samples, remove_samples
from tests.conftest import *  # noqa: F401,F403  (fixtures)


async def _db(client):
    from app.db import get_db
    from app.main import app

    gen = app.dependency_overrides[get_db]()
    return gen, await gen.__anext__()


async def test_samples_load_once_and_analyze_like_real_calls(client):
    gen, db = await _db(client)
    assert await add_samples(db) == len(SAMPLES)
    assert await add_samples(db) == 0  # idempotent
    rows = (await client.get("/sessions")).json()
    assert {r["source"] for r in rows} == {"sample"}
    for r in rows:
        s = (await client.get(f"/sessions/{r['id']}")).json()
        assert s["status"] == "complete" and s["summary"]["responded_turns"] == len(s["turns"])
        assert s["summary"]["v2v_p50"] is not None and s["summary"]["cost_usd"]["total"] is not None
        for t in s["turns"][1:]:
            st = t["stages"]
            assert abs(st["endpoint"] + st["pre_llm"] + st["llm_ttft"] + st["tts_ttfb"] + st["transport"] - st["v2v"]) < 0.5
    fast, slow = (await client.get(f"/sessions/{SAMPLES[0].id}")).json(), (await client.get(f"/sessions/{SAMPLES[1].id}")).json()
    assert fast["summary"]["v2v_p50"] < 800 < 1100 < slow["summary"]["v2v_p50"]  # one natural, one slow stack
    assert (await client.get(f"/sessions/{SAMPLES[2].id}")).json()["summary"]["interruptions"] == 1
    cmp = await client.get("/compare", params={"ids": f"{SAMPLES[0].id},{SAMPLES[1].id}"})
    assert cmp.status_code == 200
    assert await remove_samples(db) == len(SAMPLES)
    assert (await client.get("/sessions")).json() == []
    await gen.aclose()


async def test_ingest_cannot_write_to_samples_or_claim_reserved_tags(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "ingest_key", "")
    monkeypatch.setattr(settings, "internal_token", "")
    gen, db = await _db(client)
    await add_samples(db)
    r = await client.post(f"/ingest/sessions/{SAMPLES[0].id}/events", json={"events": []})
    assert r.status_code == 404
    for tag in ("sample", "vana"):
        assert (await client.post("/ingest/sessions", json={"source": tag})).status_code == 422
    await gen.aclose()
