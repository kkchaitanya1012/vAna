"""Writing a session's events and recording. Shared by the voice server's internal routes and /ingest."""

from datetime import datetime, timezone

from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import storage
from app.config import settings
from app.derive import finalize_session
from app.models import Event, Session, utcnow
from app.schemas import EventIn


async def store_events(db: AsyncSession, s: Session, events: list[EventIn]) -> None:
    """Idempotent: duplicate seq values are dropped. A session_closed event derives turns and summary."""
    have = set((await db.scalars(select(Event.seq).where(Event.session_id == s.id))).all())
    for e in events:
        if e.seq in have:
            continue  # duplicate delivery
        have.add(e.seq)
        db.add(Event(session_id=s.id, seq=e.seq, type=e.type, t_ms=e.t_ms, turn_idx=e.turn_idx, payload=e.payload))
        if e.type == "session_started" and s.status == "starting":
            s.status, s.started_at = "live", datetime.now(timezone.utc)
        elif e.type == "session_closed":
            if s.status in ("starting", "live"):
                s.status = "complete"
            s.ended_at = s.ended_at or utcnow()
            if e.payload and e.payload.get("audio_key"):
                s.audio_key = e.payload["audio_key"]
    await db.commit()
    if any(e.type == "session_closed" for e in events):
        await finalize_session(db, s)


async def store_audio(db: AsyncSession, s: Session, request: Request) -> None:
    """Raw WAV body, streamed to disk with a size cap."""
    path = storage.audio_path(s.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    limit, size = settings.max_audio_mb * 1024 * 1024, 0
    try:
        with tmp.open("wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"audio larger than {settings.max_audio_mb} MB")
                f.write(chunk)
        if size < 44:
            raise HTTPException(400, "not a WAV file")
        tmp.replace(path)  # atomic: readers never see a half-written file
    finally:
        tmp.unlink(missing_ok=True)
    s.audio_key = storage.audio_key(s.id)
    await db.commit()
