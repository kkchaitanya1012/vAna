import asyncio
import json

import httpx
import pytest
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    LLMTextFrame,
    TranscriptionFrame,
    TTSAudioRawFrame,
    TTSStartedFrame,
    UserStoppedSpeakingFrame,
    VADUserStartedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.observers.base_observer import FramePushed, ProcessorSetUp
from pipecat.pipeline.pipeline import Pipeline
from pipecat.processors.frame_processor import FrameDirection
from pipecat.services.deepgram.stt import DeepgramSTTService

from vana_pipecat import VanaObserver
from vana_pipecat import ingest
from vana_pipecat.ingest import describe_service


@pytest.fixture(autouse=True)
def short_setup_wait(monkeypatch):
    monkeypatch.setattr(ingest, "SETUP_WAIT_S", 0.2)


class FakeApi:
    def __init__(self):
        self.created, self.events, self.headers = None, [], []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.headers.append(request.headers.get("authorization"))
        if request.url.path == "/ingest/sessions":
            self.created = json.loads(request.content)
            return httpx.Response(201, json={"session_id": "s-1"})
        if request.url.path == "/ingest/sessions/s-1/events":
            self.events += json.loads(request.content)["events"]
            return httpx.Response(204)
        return httpx.Response(404)


def observer(api: FakeApi, **kw) -> VanaObserver:
    obs = VanaObserver("support-bot", url="http://vana", api_key="k", **kw)
    obs.client._http = httpx.AsyncClient(transport=httpx.MockTransport(api), headers=obs.client._http.headers)
    return obs


async def push(obs, *frames, source=None):
    for f in frames:
        await obs.on_push_frame(FramePushed(source, None, f, FrameDirection.DOWNSTREAM, 0))


def test_describe_service_reads_class_and_model():
    stage, info = describe_service(DeepgramSTTService(api_key="x"))
    assert stage == "stt"
    assert info["service"] == "pipecat.services.deepgram.stt.DeepgramSTTService"
    assert describe_service(object()) is None


async def test_full_call_creates_session_streams_events_and_closes():
    api = FakeApi()
    obs = observer(api, llm={"provider": "openai", "model": "gpt-4.1-mini"})
    await obs.on_processor_setup(ProcessorSetUp(DeepgramSTTService(api_key="x"), 0, 0))
    await obs.on_pipeline_started()
    await push(
        obs,
        VADUserStartedSpeakingFrame(start_secs=0.2),
        VADUserStoppedSpeakingFrame(stop_secs=0.4),
        UserStoppedSpeakingFrame(),
        TranscriptionFrame(text="hi", user_id="u", timestamp="t"),
        LLMFullResponseStartFrame(),
        LLMTextFrame(text="hello"),
        TTSStartedFrame(),
        TTSAudioRawFrame(audio=b"\0\0", sample_rate=16000, num_channels=1),
        BotStartedSpeakingFrame(),
        LLMFullResponseEndFrame(),
    )
    await obs.cleanup()

    assert api.created["name"] == "support-bot"
    assert api.created["stt"]["service"].endswith("DeepgramSTTService")
    assert api.created["llm"] == {"provider": "openai", "model": "gpt-4.1-mini"}
    types = [e["type"] for e in api.events]
    assert types[0] == "session_started" and types[-1] == "session_closed"
    assert {"stt_final", "llm_first_token", "tts_first_byte", "bot_started_speaking"} <= set(types)
    assert [e["seq"] for e in api.events] == sorted(e["seq"] for e in api.events)
    assert set(api.headers) == {"Bearer k"}
    assert obs.session_id == "s-1"


async def test_events_are_kept_until_the_session_exists():
    calls = {"n": 0}

    def flaky(request):
        if request.url.path == "/ingest/sessions":
            calls["n"] += 1
            if calls["n"] == 1:
                return httpx.Response(503)
            return httpx.Response(201, json={"session_id": "s-1"})
        api.events += json.loads(request.content)["events"]
        return httpx.Response(204)

    api = FakeApi()
    obs = VanaObserver("bot", url="http://vana")
    obs.client._http = httpx.AsyncClient(transport=httpx.MockTransport(flaky))
    await obs.on_pipeline_started()
    await obs.cleanup()
    assert calls["n"] == 2
    assert [e["type"] for e in api.events] == ["session_started", "session_closed"]


async def test_session_waits_for_services_set_up_after_the_pipeline_started():
    # Pipecat can start the pipeline before a slow service (here speech-to-text) finishes setting up.
    api = FakeApi()
    obs = observer(api)
    await obs.on_pipeline_started()

    async def late_setup():
        await asyncio.sleep(0.05)
        await obs.on_processor_setup(ProcessorSetUp(DeepgramSTTService(api_key="x"), 0, 0))
        await obs.on_processor_setup(ProcessorSetUp(Pipeline([]), 0, 0))

    await asyncio.gather(late_setup(), obs.cleanup())
    assert api.created["stt"]["service"].endswith("DeepgramSTTService")
