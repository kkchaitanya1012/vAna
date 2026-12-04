



# vAna

[![CI](https://github.com/kkchaitanya1012/vAna/actions/workflows/ci.yml/badge.svg)](https://github.com/kkchaitanya1012/vAna/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

**Open-source, self-hosted latency analytics for voice agents.** See where each turn spent its time: hearing you, thinking, voicing, or delivery. Compare speech-to-text, language model and voice stacks side by side, and see what each call cost.

Use it two ways: talk to a test agent in the browser, or add one observer to **your own Pipecat bot** and every call shows up in vAna. Your calls and keys stay on your machine.

![vAna demo: a call's verdict, where the wait went, then the turn-by-turn waterfall (sample data)](docs/images/demo.gif)

https://github.com/user-attachments/assets/82428a98-06f4-4e6c-8f38-47a011394a0c

![The new-session screen: choose how the agent hears, thinks and speaks](docs/images/home.jpg)

## What it does

A voice agent pauses before it answers. vAna turns that pause into numbers you can act on.

- **Choose the stack.** Pick the speech-to-text, language model and voice for each call, and the persona (the system prompt). Providers, models, voices and prices live in one catalog, `config/providers.yaml`.
- **Have a short call.** The browser talks to a [Pipecat](https://github.com/pipecat-ai/pipecat) voice server over WebRTC.
- **Get a plain verdict.** Every turn is split into four steps and shown as a waterfall:
  - **Hearing you:** detecting the end of your speech and transcribing it.
  - **Thinking:** the language model, time until its first word.
  - **Voicing:** text to speech, time until the first sound.
  - **Delivery:** audio handed to the connection.
- **Replay the call.** The recording plays back in sync with the transcript.
- **Compare.** Pick 2 to 4 sessions and read off which answers fastest and which costs least. The best value in each row is marked with a label.

| | |
|---|---|
| ![A session's verdict and four-step breakdown](docs/images/session-detail.jpg) | ![Compare sessions side by side](docs/images/compare.jpg) |

The sessions in these screenshots are fictional sample data.

More screens: [session list](docs/images/sessions.jpg), [a slower session](docs/images/session-slow.jpg).

## Use it with your own Pipecat bot

Add one observer to the bot you already have. vAna finds the speech-to-text, language model and voice services in your pipeline, records every turn, and shows the call next to the ones you made in vAna.

```bash
pip install vana-pipecat
```

```python
from vana_pipecat import VanaObserver

task = PipelineTask(
    pipeline,
    params=PipelineParams(enable_metrics=True, enable_usage_metrics=True),
    observers=[VanaObserver(name="support-bot")],  # VANA_URL, VANA_INGEST_KEY from the environment
)
```

When the pipeline ends, the call is analyzed like any other: verdict, four-step waterfall, transcript, and cost when the provider is in `config/providers.yaml`. Details and options: [`sdk/pipecat/README.md`](sdk/pipecat/README.md).

## Integrate any other stack

vAna is not tied to Pipecat. Any chained voice agent (speech to text, then a language model, then a voice, from any vendors) can send its timings over HTTP. There is no SDK for other frameworks yet, so you map your own callbacks to vAna's events. Four calls:

```bash
API=http://localhost:8000   # add -H "Authorization: Bearer $VANA_INGEST_KEY" when a key is set

# 1. Create a session. Name the providers so vAna can label the call and estimate its cost.
curl -s -X POST $API/ingest/sessions -H 'content-type: application/json' -d '{
  "name": "support-bot", "source": "custom",
  "stt": {"provider": "deepgram", "model": "nova-3"},
  "llm": {"provider": "openai", "model": "gpt-4.1-mini"},
  "tts": {"provider": "cartesia", "voice": "<voice-id>"}}'
# -> {"session_id": "..."}

# 2. Send events as they happen (batch them if you like). One clock for the whole call:
#    t_ms is milliseconds since the call started. seq increases; repeats are ignored.
curl -s -X POST $API/ingest/sessions/$SID/events -H 'content-type: application/json' -d '{"events": [
  {"seq": 1, "type": "session_started",       "t_ms": 0,    "payload": {"epoch_ms": 1764800000000}},
  {"seq": 2, "type": "user_started_speaking", "t_ms": 400,  "turn_idx": 0},
  {"seq": 3, "type": "user_stopped_speaking", "t_ms": 2100, "turn_idx": 0},
  {"seq": 4, "type": "stt_final",             "t_ms": 2350, "turn_idx": 0, "payload": {"text": "What are your hours?"}},
  {"seq": 5, "type": "llm_started",           "t_ms": 2380, "turn_idx": 0},
  {"seq": 6, "type": "llm_first_token",       "t_ms": 2790, "turn_idx": 0},
  {"seq": 7, "type": "tts_first_byte",        "t_ms": 2980, "turn_idx": 0},
  {"seq": 8, "type": "bot_started_speaking",  "t_ms": 3010, "turn_idx": 0},
  {"seq": 9, "type": "llm_completed",         "t_ms": 3300, "turn_idx": 0, "payload": {"text": "We are open nine to five."}},
  {"seq": 10, "type": "bot_stopped_speaking", "t_ms": 4900, "turn_idx": 0}]}'

# 3. Optional: upload the recording (WAV, caller on the left channel, agent on the right).
curl -s -X PUT $API/ingest/sessions/$SID/audio -H 'content-type: audio/wav' --data-binary @call.wav

# 4. Close the session. vAna then derives the turns, the four-step waterfall and the cost.
curl -s -X POST $API/ingest/sessions/$SID/events -H 'content-type: application/json' -d '{"events": [
  {"seq": 11, "type": "session_closed", "t_ms": 5200}]}'
```

Every event of a turn carries the same `turn_idx`. Token and character counts for the cost estimate go in `metrics` events (`{"kind": "llm_usage", "prompt_tokens": 120, "completion_tokens": 18}` and `{"kind": "tts_chars", "chars": 25}`). The full event list is in [`docs/DESIGN.md`](docs/DESIGN.md) section 2.4. An adapter for LiveKit Agents is the next planned integration.

## How vAna compares

vAna is a small open-source tool for choosing and tuning a voice stack. Hosted voice observability platforms such as [Tuner](https://usetuner.ai) cover more of production monitoring. Pick by what you need:

| | vAna | Hosted platforms (for example Tuner) |
|---|---|---|
| Hosting | Self-hosted, Apache-2.0. Your data stays with you | Hosted service |
| Per-turn latency by step | Yes: hearing, thinking, voicing, delivery | Yes |
| Calls from your own Pipecat bot | Yes, one observer | Yes |
| Calls from Retell or Vapi | Not yet | Yes |
| Test calls in the browser with any stack | Yes, 9 speech-to-text and 8 voice providers | Check the vendor |
| Side-by-side stack comparison and cost per call | Yes | Check the vendor |
| Live monitoring, alerts, regression detection | Not yet | Yes |

## How it works

```mermaid
flowchart LR
  B["Browser<br/>Next.js"] -- "POST /sessions" --> A["API<br/>FastAPI"]
  A -- "/start (internal)" --> V["Voice server<br/>Pipecat"]
  B <-- "audio over WebRTC<br/>(/api/offer)" --> V
  V -- "per-turn events,<br/>recording" --> A
  A --> D[("Database<br/>SQLite or Postgres")]
  B -- "analytics" --> A
```

- `apps/web`: the Next.js app (new session, live call, analytics, compare).
- `services/api`: FastAPI. Creates sessions, ingests timing events, derives turns and metrics, stores the recording.
- `services/voice`: the Pipecat pipeline for one call, plus the observer that timestamps each step.
- `config/providers.yaml`: the catalog of providers, models, voices and prices, read by the API and the voice server.

Metric definitions and the API, event and database contracts are in [`docs/DESIGN.md`](docs/DESIGN.md) (Part 2).

## Quickstart

You need Docker and API keys in `.env`. The default stack uses Deepgram, OpenRouter and Cartesia. A provider becomes selectable once its key is set.

```bash
cp .env.example .env          # then add your keys. Never commit .env
docker compose up --build     # http://localhost:3000
```

No keys yet? It still starts: four fictional sample sessions are loaded on first run, so you can explore the verdicts, waterfalls and Compare. They are marked "Sample data". Remove them with `docker compose exec api python -m app.samples --remove`, or skip them with `VANA_SAMPLES=0 docker compose up`.

Compose runs four containers: the web app (`:3000`), the API (`:8000`, SQLite in the `vana_data` volume), the voice server (`:8100`) and a small TURN relay (`:3478`) that carries call audio between your browser and the voice container. All ports bind to `127.0.0.1` only.

### Without Docker

You need Python 3.12 and Node 20+.

```bash
# 1. API (SQLite by default; Postgres via infra/docker-compose.yml)
cd services/api && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
DATABASE_URL=sqlite+aiosqlite:////tmp/vana-dev.db .venv/bin/alembic upgrade head
DATABASE_URL=sqlite+aiosqlite:////tmp/vana-dev.db .venv/bin/python -m app.samples   # optional sample sessions
DATABASE_URL=sqlite+aiosqlite:////tmp/vana-dev.db .venv/bin/uvicorn app.main:app --port 8000

# 2. Voice server (new terminal)
cd services/voice && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python server.py            # port 8100

# 3. Web (new terminal)
cd apps/web && npm install && npm run dev   # http://localhost:3000
```

Open http://localhost:3000, choose a stack, and start the call.

Tests: `cd services/api && .venv/bin/python -m pytest`, and the same in `services/voice` and `sdk/pipecat` (with the voice server's virtualenv). Web lint: `cd apps/web && npm run lint`.

## Configuration

| Setting | What it does |
|---|---|
| `*_API_KEY` | One per provider. See `.env.example` for the list. |
| `DATABASE_URL` | SQLite by default. Use `infra/docker-compose.yml` for Postgres. |
| `VANA_INTERNAL_TOKEN` | Shared secret between the API and the voice server. Set it before exposing the app. |
| `VANA_MAX_CALL_S`, `VANA_IDLE_S`, `VANA_MAX_CONCURRENT`, `VANA_PENDING_TTL_S` | Cost guards on the voice server: call length (300), idle hang-up (60), concurrent calls (10), unconnected-session expiry (60). |
| `VANA_INGEST_KEY` | Key your own bots send to `/ingest` (`Authorization: Bearer`). Empty is open for local use. Once `VANA_INTERNAL_TOKEN` is set, ingest stays off until this is set too. |
| `VANA_EXTENSIONS` | Optional extension modules (a request guard and events). Empty for the stock app. |
| `LANGFUSE_*` | Optional. Load personas from Langfuse instead of `services/voice/personas/*.md`. |

Recordings are stored on local disk (`data/audio`). `services/api/app/storage.py` is the one place to swap in S3 or MinIO.

## Adding a provider or voice

Everything selectable is in `config/providers.yaml`. A provider is one entry: its API key name (`env`), the Pipecat class that runs it (`service`), and its models or voices. No code change is needed for providers that use Pipecat's standard `api_key` plus `Settings(model=..., voice=...)` pattern. `services/voice/tests/test_providers.py` builds every entry, so a wrong class path fails the tests.

| Step | Providers |
|---|---|
| Speech to text | Deepgram, AssemblyAI, OpenAI, Groq Whisper, ElevenLabs Scribe, Cartesia Ink, Soniox, Gladia, Together AI |
| Voice | Deepgram Aura (53 voices), Groq Orpheus, OpenAI, Cartesia (full library, live), ElevenLabs (full library, live), xAI, Together AI, Smallest AI |

Tested with real calls: Deepgram, Groq Whisper, Cartesia (speech to text and voice), Deepgram Aura, Groq Orpheus. The rest build correctly but have not been run with a real key; expect to fix small details. Voice lists for Cartesia and ElevenLabs are fetched with your key (`GET /providers/tts/{provider}/voices`, cached for an hour). Providers marked `custom_voice` also accept any voice id typed by hand.

## Before you expose it to the internet

Local defaults are open on purpose. Before anyone else can reach the API or the voice server:

- The API has no user accounts. Anyone who can reach it can list every session, read transcripts, download call recordings, end sessions and start new calls on your provider keys (`POST /sessions` is the route the browser uses). `VANA_INTERNAL_TOKEN` does not change this. Put sign-in in front of the API, or keep it on a private network.
- Set `VANA_INTERNAL_TOKEN` (a long random value, same in the API and voice server environments). Without it, the voice server's `/start` and `/stop` and the API's event and audio-upload routes accept anyone, so a stranger could start calls on your provider keys.
- The voice server's `/api/offer` has to be public for browsers to connect. It only accepts a session that the API registered through `/start`.
- Add your own sign-in or rate limits in front (see the optional extension seams in `services/api/app/extensions.py`), and set spend limits in each provider's dashboard.
- The model and voice a caller picks are passed to the provider as given when the catalog allows a custom id (`custom_model`, `custom_voice`). Pin them if you host a public demo.
- The TURN relay in `docker-compose.yml` uses fixed local credentials. For a public host, run TURN with its own secret credentials (or a hosted TURN service), and rebuild the web image with `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_VOICE_URL` and `NEXT_PUBLIC_ICE_SERVERS` pointing at your public addresses.
- The web app sets no security headers by default. Add a Content-Security-Policy and `X-Frame-Options` if you serve it publicly, since it asks for the microphone.

## Contributing and security

See [`CONTRIBUTING.md`](CONTRIBUTING.md), the [Code of Conduct](CODE_OF_CONDUCT.md) and the [changelog](CHANGELOG.md). To report a vulnerability, follow [`SECURITY.md`](SECURITY.md).

## License

Apache License 2.0. See `LICENSE` and `NOTICE`.
