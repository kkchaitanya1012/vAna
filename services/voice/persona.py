"""Persona loading. File by default; Langfuse only when configured."""

import hashlib
import os
import re
import tempfile
from pathlib import Path

PERSONA_DIR = Path(__file__).parent / "personas"
_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")


PROMPT_MAX = 8000  # characters, same cap as the API


def check_name(name: str) -> None:
    if not _NAME.fullmatch(name):
        raise ValueError(f"Invalid persona name '{name}'")  # also blocks '../' reaching other files


def _langfuse() -> bool:
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


def writable() -> bool:
    """Saving persona files needs VANA_PERSONA_WRITE=1 and VANA_INTERNAL_TOKEN, so only the API can reach the write route.

    The voice server is browser-reachable for WebRTC, and the token check is skipped when the token is unset.
    """
    return (os.getenv("VANA_PERSONA_WRITE", "").strip() == "1" and bool(os.getenv("VANA_INTERNAL_TOKEN"))
            and not _langfuse())


def load_persona(name: str) -> tuple[str, str | None]:
    """Return (system_prompt, version). Version is None for file personas."""
    check_name(name)
    if _langfuse():
        from langfuse import Langfuse  # optional dependency

        prompt = Langfuse().get_prompt(name, label="production", type="text")
        return prompt.compile(), str(prompt.version)
    path = PERSONA_DIR / f"{name}.md"
    if not path.is_file():
        raise FileNotFoundError(f"Persona '{name}' not found")
    return path.read_text().strip(), None


def prompt_hash(prompt: str) -> str:
    """Short fingerprint of the prompt text, so edited personas can be told apart in analytics."""
    return hashlib.sha256(prompt.encode()).hexdigest()[:8]


def save_persona(name: str, prompt: str) -> dict:
    """Create or overwrite personas/<name>.md. Caller checks writable()."""
    check_name(name)
    text = prompt.strip()
    if not text or len(text) > PROMPT_MAX:
        raise ValueError(f"Prompt must be 1 to {PROMPT_MAX} characters")
    path = PERSONA_DIR / f"{name}.md"
    fd, tmp = tempfile.mkstemp(dir=PERSONA_DIR, prefix=f".{name}.", suffix=".tmp")  # unique, so two saves cannot interleave
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text + "\n")
        os.replace(tmp, path)  # atomic, so a session never loads half a file
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return _entry(name, text)


def _entry(name: str, text: str) -> dict:
    return {"name": name, "preview": text.split("\n")[0][:140], "hash": prompt_hash(text), "prompt": text}


def list_personas() -> list[dict]:
    out = [_entry(p.stem, p.read_text().strip()) for p in sorted(PERSONA_DIR.glob("*.md"))]
    if _langfuse():
        for e in out:
            e.pop("prompt")  # calls use the Langfuse prompt, so the file text would mislead the editor
    return out
