"""Normalização de texto e comandos de interrupção da fala."""

from __future__ import annotations

import re
import unicodedata

_CANCEL_PHRASES = {
    "para", "pare", "parar", "cancela", "cancelar", "silencio", "chega",
    "interrompe", "interromper", "pode parar",
}


def normalize_text(text: str) -> str:
    """Remove acentos e pontuação para comparar comandos curtos com segurança."""
    normalized = unicodedata.normalize("NFKD", text.casefold())
    without_marks = "".join(char for char in normalized if not unicodedata.combining(char))
    cleaned = re.sub(r"[^a-z0-9 ]+", " ", without_marks)
    return re.sub(r"\\s+", " ", cleaned).strip()


def is_cancel_phrase(text: str) -> bool:
    """Reconhece apenas frases completas de interrupção, evitando falsos positivos por substring."""
    normalized = normalize_text(text)
    return normalized in _CANCEL_PHRASES
