# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Record calls from your own Pipecat bot: the `vana-pipecat` package (`sdk/pipecat`) adds one observer that finds the bot's stack, streams per-turn events, and closes the session when the pipeline ends.
- `POST /ingest/sessions`, `/ingest/sessions/{id}/events` and `/ingest/sessions/{id}/audio`, protected by `VANA_INGEST_KEY`.
- `sessions.source` column (migration `0004`), shown in the session list and session page for ingested calls.

## [0.1.0]

First public release.

- Start a voice call from the browser with a chosen speech-to-text, language model, voice and persona.
- Per-turn latency in four steps (hearing, thinking, voicing, delivery) with a plain-language verdict.
- Audio replay synced to the transcript.
- Compare 2 to 4 sessions on speed and cost.
- Provider catalog in `config/providers.yaml`; cost guards and an internal token for public hosting.
