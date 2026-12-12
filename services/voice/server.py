"""Voice server: internal control (/start, /stop) plus the browser's WebRTC offer endpoint.

Run:  .venv/bin/python server.py   (port 8100)
"""

import asyncio
import hmac
import os
import time
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
from pydantic import BaseModel, Field

load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=True)

from pipecat.transports.base_transport import TransportParams
from pipecat.transports.smallwebrtc.request_handler import (
    SmallWebRTCPatchRequest,
    SmallWebRTCRequest,
    SmallWebRTCRequestHandler,
)
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport

from vana_pipecat.events import ApiEvents
import persona as personas_mod
from persona import list_personas, load_persona, prompt_hash
from session import SessionConfig, SessionHandle, _secs, run_session

API_URL = os.getenv("API_URL", "http://localhost:8000")
WEB_ORIGIN = os.getenv("WEB_ORIGIN", "http://localhost:3000")

app = FastAPI(title="vAna voice server")
app.add_middleware(CORSMiddleware, allow_origins=[WEB_ORIGIN], allow_methods=["*"], allow_headers=["*"])
webrtc = SmallWebRTCRequestHandler()

pending: dict[str, SessionConfig] = {}  # registered by /start, consumed by the first offer
running: dict[str, SessionHandle] = {}


def _prune_pending() -> None:
    """Forget sessions that were started but never connected, so /start calls cannot pile up."""
    ttl = _secs("VANA_PENDING_TTL_S", 60)
    now = time.monotonic()
    for sid in [k for k, c in pending.items() if now - c.created_at > ttl]:
        del pending[sid]


class StartBody(BaseModel):
    session_id: str
    persona: str = "default"
    system_prompt: str | None = Field(None, min_length=1, max_length=personas_mod.PROMPT_MAX)  # edited for this call only
    stt: dict = {"provider": "deepgram"}
    llm: dict = {"provider": "openrouter", "model": "meta-llama/llama-3.3-70b-instruct"}
    tts: dict = {"provider": "cartesia"}


class PersonaBody(BaseModel):
    prompt: str = Field(min_length=1, max_length=personas_mod.PROMPT_MAX)


class StopBody(BaseModel):
    session_id: str


async def require_internal(request: Request) -> None:
    """/start and /stop are for the API only. No-op when VANA_INTERNAL_TOKEN is unset (local dev)."""
    token = os.getenv("VANA_INTERNAL_TOKEN", "")
    if token and not hmac.compare_digest(request.headers.get("x-internal-token", "").encode(), token.encode()):
        raise HTTPException(401, "internal token required")


@app.post("/start", status_code=202, dependencies=[Depends(require_internal)])
async def start(body: StartBody):
    _prune_pending()
    if len(pending) + len(running) >= int(_secs("VANA_MAX_CONCURRENT", 10)):
        raise HTTPException(503, "The demo is busy right now. Try again in a minute.")
    try:
        if body.system_prompt is not None:
            personas_mod.check_name(body.persona)  # still recorded as the persona it was edited from
            prompt, version = body.system_prompt.strip(), None
            if not prompt:
                raise ValueError("The prompt is empty")
        else:
            prompt, version = load_persona(body.persona)
        cfg = SessionConfig(body.session_id, body.persona, prompt, version, prompt_hash(prompt), body.stt, body.llm, body.tts)
        cfg.validate()
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(400, str(e))
    pending[body.session_id] = cfg
    return {"prompt_version": version, "prompt_hash": prompt_hash(prompt)}


@app.get("/personas")
async def personas():
    return list_personas()


@app.put("/personas/{name}", dependencies=[Depends(require_internal)])
async def save_persona(name: str, body: PersonaBody):
    if not personas_mod.writable():
        raise HTTPException(403, "Saving personas is off. Set VANA_PERSONA_WRITE=1 and VANA_INTERNAL_TOKEN in .env, then restart the API and voice server.")
    try:
        return personas_mod.save_persona(name, body.prompt)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/stop", status_code=202, dependencies=[Depends(require_internal)])
async def stop(body: StopBody):
    pending.pop(body.session_id, None)
    handle = running.get(body.session_id)
    if handle and handle.task:
        await handle.task.cancel()
    return {"ok": True}


@app.post("/api/offer")
async def offer(http_request: Request):
    # The browser client sends camelCase `requestData`; from_dict maps it.
    request = SmallWebRTCRequest.from_dict(await http_request.json())
    data = request.request_data or {}
    _prune_pending()
    session_id = data.get("session_id") if isinstance(data, dict) else None
    cfg = pending.get(session_id) if session_id else None
    # A new connection needs a session registered by /start. A pc_id only helps renegotiate a connection we already hold;
    # an invented one would otherwise open an orphan peer connection that nothing ever closes.
    if cfg is None and (request.pc_id is None or request.pc_id not in webrtc._pcs_map):
        raise HTTPException(404, "Unknown session. Call POST /sessions on the API first.")

    async def on_connection(connection):
        pending.pop(cfg.session_id, None)
        transport = SmallWebRTCTransport(
            webrtc_connection=connection,
            params=TransportParams(audio_in_enabled=True, audio_out_enabled=True),
        )
        handle = SessionHandle()
        running[cfg.session_id] = handle

        async def go():
            try:
                await run_session(transport, cfg, ApiEvents(API_URL, cfg.session_id), handle)
            except Exception:
                logger.exception(f"[{cfg.session_id}] session crashed")
            finally:
                running.pop(cfg.session_id, None)

        asyncio.create_task(go())

    return await webrtc.handle_web_request(request=request, webrtc_connection_callback=on_connection)


@app.patch("/api/offer")
async def ice_candidate(request: SmallWebRTCPatchRequest):
    await webrtc.handle_patch_request(request)
    return {"status": "success"}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8100)
