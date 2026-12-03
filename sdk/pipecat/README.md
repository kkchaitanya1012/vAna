# vana-pipecat

Send per-turn latency, transcripts and cost from any [Pipecat](https://github.com/pipecat-ai/pipecat) voice bot to [vAna](https://github.com/kkchaitanya1012/vAna).

## Install

```bash
pip install vana-pipecat
```

Or from a checkout of the repository: `pip install -e sdk/pipecat`.

It needs `pipecat-ai` 1.15 or later (below 2.0) and a running vAna API.

## Use

```python
from vana_pipecat import VanaObserver

task = PipelineTask(
    pipeline,
    params=PipelineParams(enable_metrics=True, enable_usage_metrics=True),
    observers=[VanaObserver(name="support-bot")],
)
```

The observer:

1. Finds the speech-to-text, language model and voice services in the pipeline (class and model or voice), so vAna can label the call and estimate its cost from `config/providers.yaml`.
2. Creates a vAna session when the pipeline starts. Events are buffered until the session exists, so none are lost.
3. Turns Pipecat frames into vAna's events (user speech, end of turn, final transcript, first LLM token, first TTS audio, bot speech, interruptions, usage metrics), batched and retried in the background. It never blocks the audio pipeline.
4. Closes the session when the pipeline is torn down. vAna then derives turns, the verdict and the summary.

## Options

| Argument | Default | Meaning |
|---|---|---|
| `name` | `pipecat-bot` | Label shown in vAna's session list |
| `url` | `$VANA_URL`, then `http://localhost:8000` | vAna API base URL |
| `api_key` | `$VANA_INGEST_KEY` | Ingest key; not needed for a local API without one |
| `stt`, `llm`, `tts` | detected | Overrides, for example `llm={"provider": "openai", "model": "gpt-4.1-mini"}` |
| `source` | `pipecat` | Short tag for where the call came from |

`observer.session_id` holds the vAna session id once it is created, for linking to `http://<web>/sessions/<id>`.

## What is measured

Times come from the observer's own monotonic clock, at the moment frames pass through your pipeline. They are server-side: they do not include the caller's microphone or network. Recordings are not sent by the observer; you can upload a WAV yourself with `observer.client.upload_audio(wav_bytes)` before the pipeline ends.

## Troubleshooting

**The browser never connects to a SmallWebRTC bot.** This is a Pipecat and aiortc issue, not one in this package, but a fresh install hits it. With current releases of the crypto packages that aiortc uses, the WebRTC handshake stalls and Pipecat logs `Timeout establishing the connection to the remote peer`. These versions work with `pipecat-ai` 1.15:

```bash
pip install aiortc==1.15.0 aioice==0.12.1 cryptography==50.0.2 pyOpenSSL==26.4.0 pylibsrtp==1.0.0
```

## Test

```bash
python -m pytest     # from sdk/pipecat, in an environment with pipecat-ai installed
```
