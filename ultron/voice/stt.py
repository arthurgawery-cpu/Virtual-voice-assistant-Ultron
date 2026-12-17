"""Transcrição local em português usando faster-whisper CPU int8."""

from __future__ import annotations

from pathlib import Path
from typing import Any


class TranscriptionUnavailableError(RuntimeError):
    """Modelo Whisper ou dependências indisponíveis."""


class WhisperTranscriber:
    """Carrega um modelo Whisper já baixado e nunca usa serviços remotos."""

    def __init__(self, model_path: str | Path, cpu_threads: int = 4) -> None:
        path = Path(model_path).expanduser()
        if not (path / "model.bin").is_file():
            raise TranscriptionUnavailableError(
                f"Modelo Whisper não encontrado em {path}. "
                "Execute: ultron models download-whisper --size tiny"
            )
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise TranscriptionUnavailableError(
                "faster-whisper ausente. Instale com scripts/install-voice-linux.sh."
            ) from exc
        try:
            self.model = WhisperModel(
                str(path),
                device="cpu",
                compute_type="int8",
                cpu_threads=cpu_threads,
                num_workers=1,
            )
        except Exception as exc:
            raise TranscriptionUnavailableError(
                f"Não foi possível carregar o Whisper: {exc}"
            ) from exc

    def transcribe(self, audio: Any) -> str:
        """Transcreve áudio float32 mono 16 kHz e retorna texto limpo."""
        import numpy as np

        samples = np.asarray(audio, dtype=np.float32).reshape(-1)
        if samples.size < 4000:
            return ""
        segments, _info = self.model.transcribe(
            samples,
            language="pt",
            task="transcribe",
            beam_size=1,
            temperature=0.0,
            condition_on_previous_text=False,
            vad_filter=False,
            without_timestamps=True,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()
