"""Fictional sample sessions, so vAna can be explored without API keys or a microphone.

    python -m app.samples           # add them (skips ones already there)
    python -m app.samples --remove  # delete them

Each sample is a scripted event stream in the format of docs/DESIGN.md 2.4. It goes
through the same derivation as a real call (turns, verdict, summary, cost), so
nothing on screen is hard-coded. Stacks use real catalog ids; the conversations
and timings are invented. Samples carry source "sample" and have no recording.
"""

import asyncio
import random
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.derive import finalize_session
from app.models import Event, Session, Turn

SOURCE = "sample"
VAD_STOP_MS = 200  # silence the VAD waits for before it reports the user stopped (voice server default)


@dataclass(frozen=True)
class Timing:
    """Typical milliseconds for each step of a turn. Each turn varies these by up to ±`jitter`."""

    turn_end: int
    stt: int
    pre_llm: int
    ttft: int
    tts: int
    transport: int = 2
    jitter: float = 0.2


@dataclass(frozen=True)
class Sample:
    id: str
    persona: str
    stt: tuple[str, str]
    llm: tuple[str, str]
    tts: tuple[str, str]
    timing: Timing
    greeting: str
    turns: list[tuple[str, str]]
    interrupt_turn: int | None = None  # user talks over the bot's answer in this turn
    reports_tts_chars: bool = True
    hours_ago: int = 1


SAMPLES = [
    Sample(
        id="7c1e4b2a-93d5-4f6e-8a1b-5d2c9e0f3a41",
        persona="support-agent",
        stt=("deepgram", "nova-3-general"),
        llm=("openrouter", "meta-llama/llama-3.3-70b-instruct"),
        tts=("deepgram", "aura-asteria-en"),
        timing=Timing(turn_end=250, stt=270, pre_llm=8, ttft=280, tts=140, jitter=0.15),
        greeting="Hi, thanks for calling. How can I help today?",
        turns=[
            ("I ordered a lamp last week and it hasn't arrived", "Sorry about that. Can you share your order number?"),
            ("It's four four eight two one", "Thanks. It left our warehouse on Monday and should arrive tomorrow."),
            ("Can I change the delivery address", "Yes, until it ships from the local depot tonight. What's the new address?"),
            ("Actually never mind, tomorrow is fine", "Great. You'll get a text when it's out for delivery."),
            ("Thanks that's all", "You're welcome. Have a good evening."),
        ],
        reports_tts_chars=False,  # Deepgram Aura reports no character count
        hours_ago=3,
    ),
    Sample(
        id="b84f0d36-2e7a-4c19-9f53-1a6d8c2e7b02",
        persona="support-agent",
        stt=("assemblyai", "universal-3-6-pro"),
        llm=("openrouter", "meta-llama/llama-3.3-70b-instruct"),
        tts=("elevenlabs", "21m00Tcm4TlvDq8ikWAM"),
        timing=Timing(turn_end=470, stt=520, pre_llm=12, ttft=610, tts=440, jitter=0.15),
        greeting="Hello, you've reached support. What can I do for you?",
        turns=[
            ("I ordered a lamp last week and it hasn't arrived", "I'm sorry to hear that. Could you give me your order number?"),
            ("It's four four eight two one", "Thank you. Your lamp shipped on Monday and is due tomorrow."),
            ("Can I change the delivery address", "You can, as long as it hasn't reached the local depot. What address would you like?"),
            ("Actually never mind, tomorrow is fine", "No problem. We'll text you when it's on its way."),
            ("Thanks that's all", "Thanks for calling, and have a lovely evening."),
        ],
        hours_ago=2,
    ),
    Sample(
        id="3e9a7c15-6b48-4d2f-a0c7-9e1f5b3d8c63",
        persona="interviewer",
        stt=("groq", "whisper-large-v3-turbo"),
        llm=("groq", "openai/gpt-oss-120b"),
        tts=("groq", "autumn"),
        timing=Timing(turn_end=230, stt=610, pre_llm=10, ttft=180, tts=240, jitter=0.25),
        greeting="Thanks for joining. Tell me a little about your last role.",
        turns=[
            ("I led a team of four building a billing system", "What was the hardest decision you made on that project?"),
            ("Moving from monthly batches to real time invoices", "How did you convince the team that was worth it?"),
            ("We ran both systems side by side for a month", "And what did that comparison show you?"),
            ("Errors dropped by about half", "That's a strong result. What would you do differently next time?"),
        ],
        interrupt_turn=3,
        hours_ago=26,
    ),
    Sample(
        id="d2063f8e-71bc-4a95-b3e4-0c8a6f2d9e14",
        persona="explainer",
        stt=("deepgram", "nova-3-general"),
        llm=("openai", "gpt-4o-mini"),
        tts=("cartesia", "71a7ad14-091c-4e8e-a314-022ece01c121"),
        timing=Timing(turn_end=200, stt=230, pre_llm=9, ttft=420, tts=110),
        greeting="Hi! What would you like me to explain?",
        turns=[
            ("How does a heat pump work", "It moves heat instead of making it, pulling warmth from outside air into your home."),
            ("Even when it's cold outside", "Yes. Even cold air holds some heat, and the pump concentrates it with a refrigerant."),
            ("Is it cheaper than gas", "Often, because it moves three or four units of heat for each unit of electricity."),
        ],
        hours_ago=50,
    ),
]


def _events(s: Sample) -> list[dict]:
    rng = random.Random(s.id)  # same numbers on every machine
    seq = 0
    out: list[dict] = []

    def ev(type_: str, t: float, turn: int | None, payload: dict | None = None):
        nonlocal seq
        seq += 1
        out.append({"seq": seq, "type": type_, "t_ms": round(t, 1), "turn_idx": turn, "payload": payload})

    def vary(ms: int) -> float:
        return ms * (1 + rng.uniform(-s.timing.jitter, s.timing.jitter))

    def answer(turn: int, start: float, text: str, prompt_tokens: int) -> float:
        """LLM -> TTS -> playout from `start`; returns when the bot stops speaking."""
        ev("llm_started", start, turn)
        first = start + vary(s.timing.ttft)
        ev("llm_first_token", first, turn)
        tts = first + vary(s.timing.tts)
        ev("tts_first_byte", tts, turn)
        bot = tts + s.timing.transport
        ev("bot_started_speaking", bot, turn)
        done = first + 40 * len(text.split())
        ev("metrics", done, turn, {"kind": "llm_usage", "prompt_tokens": prompt_tokens,
                                   "completion_tokens": round(len(text.split()) * 1.3)})
        ev("llm_completed", done, turn, {"text": text})
        if s.reports_tts_chars:
            ev("metrics", done + 5, turn, {"kind": "tts_chars", "chars": len(text)})
        return bot + 65 * len(text)  # roughly how long the voice takes to say it

    ev("session_started", 0, None, {"persona": s.persona, "source": SOURCE})
    ev("recording_started", 0, None)
    t = answer(0, 300, s.greeting, 140)
    ev("bot_stopped_speaking", t, 0)

    for i, (user, bot) in enumerate(s.turns, start=1):
        start = t + rng.uniform(700, 1600)
        stop = start + 280 * len(user.split())
        ev("user_started_speaking", start + 200, i, {"start_secs": 0.2})
        ev("user_stopped_speaking", stop + VAD_STOP_MS, i, {"stop_secs": VAD_STOP_MS / 1000})
        # Turn end and transcript can only follow the VAD stop, as in a real pipeline.
        turn_end = stop + max(VAD_STOP_MS + 10, vary(s.timing.turn_end))
        stt = stop + max(VAD_STOP_MS + 10, vary(s.timing.stt))
        ev("turn_end_detected", turn_end, i)
        ev("stt_final", stt, i, {"text": user})
        end = answer(i, max(turn_end, stt) + vary(s.timing.pre_llm), bot, 140 + 70 * i)
        if s.interrupt_turn == i:
            end = (end + stop) / 2 + 900  # cut off part way through the answer
            ev("interruption", end - 150, i, {"during": "playout"})
        ev("bot_stopped_speaking", end, i)
        t = end

    ev("session_closed", t + 600, None, {"duration_ms": round(t + 600)})
    return out


async def add_samples(db: AsyncSession) -> int:
    """Insert the samples that are missing. Returns how many were added."""
    added = 0
    now = datetime.now(timezone.utc)
    for s in SAMPLES:
        sid = uuid.UUID(s.id)
        if await db.get(Session, sid) is not None:
            continue
        events = _events(s)
        started = now - timedelta(hours=s.hours_ago)
        row = Session(
            id=sid, status="complete", source=SOURCE, persona_name=s.persona,
            stt_provider=s.stt[0], stt_model=s.stt[1], llm_provider=s.llm[0], llm_model=s.llm[1],
            tts_provider=s.tts[0], tts_voice=s.tts[1],
            created_at=started, started_at=started,
            ended_at=started + timedelta(milliseconds=events[-1]["t_ms"]),
        )
        db.add(row)
        for e in events:
            db.add(Event(session_id=sid, **e))
        await db.commit()
        await finalize_session(db, row)
        added += 1
    return added


async def remove_samples(db: AsyncSession) -> int:
    ids = list((await db.scalars(select(Session.id).where(Session.source == SOURCE))).all())
    if ids:
        for table in (Turn, Event, Session):  # children first: SQLite does not enforce ON DELETE CASCADE here
            col = table.id if table is Session else table.session_id
            await db.execute(delete(table).where(col.in_(ids)))
        await db.commit()
    return len(ids)


async def _main(remove: bool) -> None:
    from app.db import SessionLocal

    async with SessionLocal() as db:
        if remove:
            print(f"removed {await remove_samples(db)} sample sessions")
        else:
            print(f"added {await add_samples(db)} sample sessions")


if __name__ == "__main__":
    asyncio.run(_main("--remove" in sys.argv))
