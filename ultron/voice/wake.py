"""Detecção opcional de palavra de ativação via openWakeWord e ONNX."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ultron.voice.audio import to_pcm16


class WakeWordUnavailableError(RuntimeError):
    """Modelo personalizado ou dependências de wake word indisponíveis."""


class WakeWordDetector:
    """Carrega somente um detector personalizado; nunca troca por 'Hey Jarvis'."""

    def __init__(self, model_path: str | Path, assets_dir: str | Path) -> None:
        self.model_path = Path(model_path).expanduser()
        self.assets_dir = Path(assets_dir).expanduser()
        if not self.model_path.is_file():
            raise WakeWordUnavailableError(
                f"Detector personalizado não encontrado: {self.model_path}. "
                "Use activation_mode='hotkey' até treinar um modelo ONNX para 'Ultron' em pt-BR."
            )
        mel = self.assets_dir / "melspectrogram.onnx"
        embedding = self.assets_dir / "embedding_model.onnx"
        if not mel.is_file() or not embedding.is_file():
            raise WakeWordUnavailableError(
                "Modelos auxiliares openWakeWord ausentes. Execute: ultron models prepare-wakeword"
            )
        try:
            from openwakeword.model import Model
        except ImportError as exc:
            raise WakeWordUnavailableError(
                "openWakeWord não está instalado. Consulte docs/VOICE_SETUP.md."
            ) from exc
        try:
            self.model = Model(
                wakeword_models=[str(self.model_path)],
                inference_framework="onnx",
                melspec_model_path=str(mel),
                embedding_model_path=str(embedding),
            )
        except Exception as exc:
            raise WakeWordUnavailableError(
                f"Falha ao carregar o detector personalizado: {exc}"
            ) from exc
        self._buffer: list[Any] = []
        self._np: Any = __import__("numpy")

    def score(self, audio: Any) -> float:
        """Aceita áudio de 16 kHz; inferência ocorre em janelas de 80 ms."""
        pcm = to_pcm16(audio).reshape(-1)
        self._buffer.extend(pcm.tolist())
        best = 0.0
        while len(self._buffer) >= 1280:
            frame = self._np.asarray(self._buffer[:1280], dtype=self._np.int16)
            del self._buffer[:1280]
            predictions = self.model.predict(frame)
            if predictions:
                best = max(best, *(float(value) for value in predictions.values()))
        return best
