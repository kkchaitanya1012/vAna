# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2026-12-12

### Upgrade notes

- Database migrations `0004` and `0005` add columns to `sessions`. Docker runs them on start. Without Docker, run `.venv/bin/alembic upgrade head` in `services/api` before starting the API.
- "Save as persona" is off by default. To turn it on, set `VANA_PERSONA_WRITE=1` and `VANA_INTERNAL_TOKEN` in `.env`. Leave it off on any shared or hosted deployment: the API has no sign-in.

### Added

- Persona editing: New session shows the selected persona's full prompt. Edits apply to that call only and are stored on the session (`sessions.system_prompt`, shown on the session page). "Save as persona" writes a persona file through `PUT /personas/{name}`, which is off unless `VANA_PERSONA_WRITE=1` and `VANA_INTERNAL_TOKEN` are set. With Langfuse prompts, the editor starts empty and any text typed overrides the Langfuse prompt for that call.
- LLM temperature: optional 0 to 2 per call (`llm.temperature`), stored as `sessions.llm_temperature` and shown on the session and compare pages. Left unset, nothing is sent and the provider default applies.
- Migration `0005` adds both nullable columns.
- Record calls from your own Pipecat bot: the `vana-pipecat` package (`sdk/pipecat`, released separately as `sdk-v0.1.0` on PyPI) adds one observer that finds the bot's stack, streams per-turn events, and closes the session when the pipeline ends.
- `POST /ingest/sessions`, `/ingest/sessions/{id}/events` and `/ingest/sessions/{id}/audio`, protected by `VANA_INGEST_KEY`.
- `docker compose up --build` runs the whole app: web, API (SQLite volume), voice server and a local TURN relay for call audio.
- `NEXT_PUBLIC_ICE_SERVERS` (web build setting) for a TURN relay, and `VANA_API_INTERNAL_URL` for server-side rendering behind Docker.
- Sample sessions: four fictional calls on real catalog stacks (natural, noticeable and slow verdicts, one interruption), loaded on first `docker compose up` so the app can be explored without keys. `python -m app.samples [--remove]`; `VANA_SAMPLES=0` skips them.
- Release workflow for the `vana-pipecat` package: a `sdk-v*` tag publishes to PyPI, a manual run publishes to TestPyPI, both through trusted publishing.
- Dependabot groups minor and patch updates and ignores the pinned WebRTC and crypto packages.
- `sessions.source` column (migration `0004`), shown in the session list and session page for ingested calls.

### Fixed

- A call whose browser never connected stayed "starting" forever. Once the voice server has dropped it (`VANA_PENDING_TTL_S` plus 30 seconds), the API marks it failed with "The browser never connected, so the call did not start."
- The missing-key warning on New session listed a key twice when one provider covers two steps, and now links to the sample sessions.
- `services/api/requirements.txt` installs `SQLAlchemy[asyncio]`, which brings `greenlet`. Fresh installs failed to run migrations without it.
- The voice server installs Pipecat's `groq` extra. Groq was in the catalog but failed to load on a fresh install (and in CI).
- The voice server pins its WebRTC and crypto libraries. Newer `cryptography`/`pyOpenSSL`/`pylibsrtp` releases stalled the DTLS handshake, so calls never connected.
- `vana-pipecat` waits up to 3 seconds for the bot's services to finish setting up before it creates the session. Pipecat can start the pipeline before a slow service such as Deepgram is ready, so real calls were recorded with an unknown speech-to-text provider and no speech-to-text cost. The package README now lists the crypto versions that let a SmallWebRTC bot connect.

## [0.1.0]

First public release.

- Start a voice call from the browser with a chosen speech-to-text, language model, voice and persona.
- Per-turn latency in four steps (hearing, thinking, voicing, delivery) with a plain-language verdict.
- Audio replay synced to the transcript.
- Compare 2 to 4 sessions on speed and cost.
- Provider catalog in `config/providers.yaml`; cost guards and an internal token for public hosting.
