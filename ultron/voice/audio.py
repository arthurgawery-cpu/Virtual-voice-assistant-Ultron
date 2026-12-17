"""Captura de áudio em blocos e redução de ruído opcional."""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Iterator
from types import TracebackType
from typing import Any


class AudioError(RuntimeError):
    """Erro de inicialização ou leitura do dispositivo de áudio."""


class AudioCapture:
    """Captura mono de 16 kHz sem persistir áudio em disco."""

    def __init__(self, device: int = -1, sample_rate: int = 16000,
                 block_size: int = 512, queue_size: int = 64) -> None:
        self.device = None if device < 0 else device
        self.sample_rate = sample_rate
        self.block_size = block_size
        self._frames: queue.Queue[Any] = queue.Queue(maxsize=queue_size)
        self._stream: Any = None
        self._logger = logging.getLogger("ultron.voice.audio")
        self.dropped_frames = 0

    def _callback(self, audio: Any, frames: int, timing: Any, status: Any) -> None:
        if status:
            self._logger.warning("Aviso de captura de áudio: %s", status)
        block = audio[:, 0].copy()
        try:
            self._frames.put_nowait(block)
        except queue.Full:
            try:
                self._frames.get_nowait()
            except queue.Empty:
                pass
            self.dropped_frames += 1
            try:
                self._frames.put_nowait(block)
            except queue.Full:
                self.dropped_frames += 1

    def start(self) -> None:
        try:
            import sounddevice as sd
        except ImportError as exc:
            raise AudioError("sounddevice ausente. Instale com: python -m pip install -e '.[audio]'.") from exc

        try:
            self._stream = sd.InputStream(
                device=self.device,
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
                blocksize=self.block_size,
                callback=self._callback,
            )
            self._stream.start()
        except Exception as exc:
            raise AudioError(f"Não foi possível abrir o microfone: {exc}") from exc

    def read(self, timeout: float = 0.2) -> Any | None:
        try:
            return self._frames.get(timeout=timeout)
        except queue.Empty:
            return None

    def stop(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None

    def __enter__(self) -> AudioCapture:
        self.start()
        return self

    def __exit__(self, exc_type: type[BaseException] | None,
                 exc_value: BaseException | None,
                 traceback: TracebackType | None) -> None:
        self.stop()


def reduce_noise(audio: Any, sample_rate: int, enabled: bool) -> Any:
    """Aplica redução espectral não estacionária; em caso de erro preserva o áudio original."""
    if not enabled:
        return audio
    try:
        import noisereduce as nr

        cleaned = nr.reduce_noise(
            y=audio,
            sr=sample_rate,
            stationary=False,
            prop_decrease=0.7,
        )
        return cleaned
    except Exception as exc:
        logging.getLogger("ultron.voice.audio").warning(
            "Redução de ruído indisponível nesta amostra; usando áudio original: %s", exc
        )
        return audio


def to_pcm16(audio: Any) -> Any:
    """Converte áudio float32 normalizado para PCM signed 16-bit."""
    import numpy as np

    samples = np.asarray(audio, dtype=np.float32)
    return np.clip(samples * 32767.0, -32768, 32767).astype(np.int16)
