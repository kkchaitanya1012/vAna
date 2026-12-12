import httpx

from app.config import settings


class VoiceError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status  # a 4xx from the voice server is passed on; None means 502


def _detail(r: httpx.Response) -> str:
    if r.headers.get("content-type", "").startswith("application/json"):
        d = r.json().get("detail", r.text)
        return d if isinstance(d, str) else r.text
    return r.text


def _headers() -> dict[str, str]:
    return {"x-internal-token": settings.internal_token} if settings.internal_token else {}


class VoiceClient:
    """Talks to the voice server's internal control endpoints."""

    async def start(self, session_id: str, body: dict) -> dict:
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.post(f"{settings.voice_url}/start", json={"session_id": session_id, **body}, headers=_headers())
        except httpx.HTTPError as e:
            raise VoiceError(f"voice server unreachable: {e}") from e
        if r.status_code >= 400:
            raise VoiceError(_detail(r))
        return r.json()

    async def save_persona(self, name: str, prompt: str) -> dict:
        try:
            async with httpx.AsyncClient(timeout=10) as c:
                r = await c.put(f"{settings.voice_url}/personas/{name}", json={"prompt": prompt}, headers=_headers())
        except httpx.HTTPError as e:
            raise VoiceError(f"voice server unreachable: {e}") from e
        if r.status_code >= 400:
            raise VoiceError(_detail(r), r.status_code if r.status_code < 500 else None)
        return r.json()

    async def personas(self) -> list[dict]:
        try:
            async with httpx.AsyncClient(timeout=10) as c:
                r = await c.get(f"{settings.voice_url}/personas")
                r.raise_for_status()
                return r.json()
        except httpx.HTTPError as e:
            raise VoiceError(f"voice server unreachable: {e}") from e

    async def stop(self, session_id: str) -> None:
        try:
            async with httpx.AsyncClient(timeout=10) as c:
                await c.post(f"{settings.voice_url}/stop", json={"session_id": session_id}, headers=_headers())
        except httpx.HTTPError:
            pass  # session is ending anyway


voice = VoiceClient()


def get_voice() -> VoiceClient:
    return voice
