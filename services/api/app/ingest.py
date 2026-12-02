"""/ingest: record calls made by your own voice bot, outside vAna.

A bot creates a session, streams the same events vAna's voice server sends
(docs/DESIGN.md 2.4), and closes it with session_closed. The `vana-pipecat`
package (sdk/pipecat) does all of this from one Pipecat observer.

Auth, by configuration:
- VANA_INGEST_KEY set: requests need `Authorization: Bearer <key>`.
- Only VANA_INTERNAL_TOKEN set (the app is exposed): ingest is off until a key is set.
- Neither set (local dev): open.
Ingest routes only touch ingested sessions, never calls made in vAna or sample data.
"""

import hmac
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app import catalog
from app.config import settings
from app.db import get_db
from app.models import Session, utcnow
from app.schemas import EventsIn, IngestSessionCreate, IngestStage
from app.store import store_audio, store_events


async def require_ingest(request: Request) -> None:
    key = settings.ingest_key
    if key:
        given = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
        if not hmac.compare_digest(given.encode(), key.encode()):
            raise HTTPException(401, "ingest key required")
    elif settings.internal_token:
        raise HTTPException(403, "ingest is disabled: set VANA_INGEST_KEY")


router = APIRouter(prefix="/ingest", tags=["ingest"], dependencies=[Depends(require_ingest)])


def _provider(stage: str, cfg: IngestStage) -> str:
    """Explicit id, else the catalog entry for the Pipecat class, else the vendor folder in its module path."""
    if cfg.provider:
        return cfg.provider
    if found := catalog.provider_for(stage, cfg.service):
        return found
    parts = (cfg.service or "").split(".")
    if len(parts) > 3 and parts[:2] == ["pipecat", "services"]:
        return parts[2]
    return "unknown"


async def _ingested(db: AsyncSession, session_id: uuid.UUID) -> Session:
    s = await db.get(Session, session_id)
    if s is None or s.source in ("vana", "sample"):
        raise HTTPException(404, "session not found")
    return s


@router.post("/sessions", status_code=201)
async def create(body: IngestSessionCreate, db: AsyncSession = Depends(get_db)):
    s = Session(
        status="live",
        source=body.source,
        started_at=utcnow(),
        persona_name=body.name,
        stt_provider=_provider("stt", body.stt),
        stt_model=body.stt.model,
        llm_provider=_provider("llm", body.llm),
        llm_model=body.llm.model,
        tts_provider=_provider("tts", body.tts),
        tts_voice=body.tts.voice,
    )
    db.add(s)
    await db.commit()
    return {"session_id": s.id}


@router.post("/sessions/{session_id}/events", status_code=204)
async def events(session_id: uuid.UUID, body: EventsIn, db: AsyncSession = Depends(get_db)):
    await store_events(db, await _ingested(db, session_id), body.events)


@router.put("/sessions/{session_id}/audio", status_code=204)
async def audio(session_id: uuid.UUID, request: Request, db: AsyncSession = Depends(get_db)):
    await store_audio(db, await _ingested(db, session_id), request)
