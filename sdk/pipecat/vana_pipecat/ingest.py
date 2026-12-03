"""VanaObserver: send per-turn latency from any Pipecat bot to a vAna API.

    from vana_pipecat import VanaObserver

    task = PipelineTask(pipeline, params=PipelineParams(enable_metrics=True, enable_usage_metrics=True),
                        observers=[VanaObserver(name="support-bot")])

The observer finds the speech-to-text, language model and voice services in the
pipeline by itself, so vAna can label the call and estimate its cost. It creates
the session when the pipeline starts and closes it when the pipeline ends.
"""

import asyncio
import os

import httpx
from loguru import logger
from pipecat.observers.base_observer import FramePushed, ProcessorSetUp
from pipecat.pipeline.base_pipeline import BasePipeline
from pipecat.services.llm_service import LLMService
from pipecat.services.stt_service import STTService
from pipecat.services.tts_service import TTSService

from vana_pipecat.events import ApiEvents
from vana_pipecat.observer import SessionMetricsObserver

_STAGES = (("stt", STTService), ("llm", LLMService), ("tts", TTSService))
# Pipecat sets processors up concurrently and can start the pipeline before slow services
# (Deepgram, Cartesia) finish, so the session waits this long at most for the stack to be known.
SETUP_WAIT_S = 3.0


def _setting(processor, name: str) -> str | None:
    value = getattr(getattr(processor, "_settings", None), name, None)
    return value if isinstance(value, str) and value else None


def describe_service(processor) -> tuple[str, dict] | None:
    """(stage, {service, model or voice}) for an STT, LLM or TTS service; None for anything else."""
    for stage, base in _STAGES:
        if isinstance(processor, base):
            cls = type(processor)
            info = {"service": f"{cls.__module__}.{cls.__qualname__}", "model": _setting(processor, "model")}
            if stage == "tts":
                info["voice"] = _setting(processor, "voice")
            return stage, info
    return None


class VanaObserver(SessionMetricsObserver):
    """Pipecat observer that records a call in vAna.

    Args:
        name: Label shown in vAna's session list (for example the bot or persona name).
        url: vAna API base URL. Defaults to $VANA_URL, then http://localhost:8000.
        api_key: Ingest key. Defaults to $VANA_INGEST_KEY. Not needed for a local API without one.
        stt, llm, tts: Optional overrides, for example {"provider": "deepgram", "model": "nova-3-general"}.
            Anything not given is detected from the pipeline's services.
        source: Short tag for where the call came from. Defaults to "pipecat".
    """

    def __init__(self, name: str = "pipecat-bot", *, url: str | None = None, api_key: str | None = None,
                 stt: dict | None = None, llm: dict | None = None, tts: dict | None = None,
                 source: str = "pipecat"):
        url = url or os.getenv("VANA_URL", "http://localhost:8000")
        key = api_key if api_key is not None else os.getenv("VANA_INGEST_KEY", "")
        self._label, self._source = name, source
        self._overrides = {"stt": stt or {}, "llm": llm or {}, "tts": tts or {}}
        self._detected: dict[str, dict] = {}
        self._started = self._closed = False
        self._setup_done = asyncio.Event()
        self.client = ApiEvents(url, prefix="/ingest", headers={"authorization": f"Bearer {key}"} if key else {},
                                open_session=self._create_session)
        super().__init__(self.client)

    @property
    def session_id(self) -> str | None:
        return self.client.session_id

    def _note(self, processor) -> None:
        found = describe_service(processor)
        if found and found[0] not in self._detected:
            self._detected[found[0]] = found[1]
        known = self._detected.keys() | {stage for stage, o in self._overrides.items() if o}
        if isinstance(processor, BasePipeline) or known >= {"stt", "llm", "tts"}:
            self._setup_done.set()  # a pipeline finished setting up, or every step is known

    def stack(self) -> dict:
        """What will be sent for each step: detected values, with any overrides on top."""
        out = {}
        for stage in ("stt", "llm", "tts"):
            merged = {**self._detected.get(stage, {}), **self._overrides[stage]}
            out[stage] = {k: v for k, v in merged.items() if v is not None}
        return out

    async def _create_session(self, http: httpx.AsyncClient) -> str:
        try:
            await asyncio.wait_for(self._setup_done.wait(), SETUP_WAIT_S)
        except TimeoutError:
            pass  # send what was found; events stay buffered meanwhile
        r = await http.post(f"{self.client._base}", json={"name": self._label, "source": self._source, **self.stack()})
        r.raise_for_status()
        sid = r.json()["session_id"]
        logger.info(f"vAna session {sid}")
        return sid

    async def on_processor_setup(self, data: ProcessorSetUp):
        self._note(data.processor)

    async def on_pipeline_started(self):
        if self._started:
            return
        self._started = True
        self.client.start()
        self.client.emit("session_started", {"persona": self._label, "source": self._source, **self.stack()})

    async def on_push_frame(self, data: FramePushed):
        self._note(data.source)  # fallback when setup events were not observed
        if not self._started:
            await self.on_pipeline_started()
        await super().on_push_frame(data)

    async def cleanup(self):
        """Called by Pipecat when the pipeline is torn down: close the session and flush."""
        await super().cleanup()
        if self._closed or not self._started:
            return
        self._closed = True
        self.client.emit("session_closed", {"duration_ms": round(self.client.t_ms())})
        await self.client.close()
