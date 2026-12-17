"""Inferência local de classificador ONNX treinado para 'Ultron' em pt-BR."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from ultron.voice.wake_training import WINDOW, audio_features


class WakeWordUnavailableError(RuntimeError):
    """Modelo personalizado ou runtime ONNX indisponível."""


class WakeWordDetector:
    """Detector CNN ONNX com janela deslizante de áudio em 16 kHz."""

    def __init__(self, model_path: str | Path, assets_dir: str | Path | None = None) -> None:
        self.model_path = Path(model_path).expanduser()
        if not self.model_path.is_file():
            raise WakeWordUnavailableError(
                f"Classificador 'Ultron' não encontrado: {self.model_path}. "
                "Use 'ultron wake collect' e 'ultron wake train' para criar o seu."
            )
        try:
            import onnxruntime as ort
            self.session = ort.InferenceSession(
                str(self.model_path), providers=["CPUExecutionProvider"]
            )
        except Exception as exc:
            raise WakeWordUnavailableError(f"Não foi possível carregar o modelo ONNX: {exc}") from exc
        self.input_name = self.session.get_inputs()[0].name
        self._buffer = np.empty(0, dtype=np.float32)
        self._step = 3200
        metadata_path = self.model_path.with_name("ultron.metadata.json")
        self.threshold = 0.85
        if metadata_path.is_file():
            try:
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                candidate = float(metadata.get("threshold", self.threshold))
                if 0.0 < candidate <= 1.0:
                    self.threshold = candidate
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                pass

    def score(self, audio: Any) -> float:
        values = np.asarray(audio, dtype=np.float32).reshape(-1)
        if values.size == 0:
            return 0.0
        values = np.nan_to_num(values, nan=0.0, posinf=0.0, neginf=0.0)
        self._buffer = np.concatenate((self._buffer, np.clip(values, -1.0, 1.0)))
        best = 0.0
        while self._buffer.size >= WINDOW:
            sample = self._buffer[:WINDOW]
            features = audio_features(sample)
            try:
                output = self.session.run(None, {self.input_name: features})[0]
                logit = float(np.asarray(output).reshape(-1)[0])
                probability = 1.0 / (1.0 + np.exp(-np.clip(logit, -30.0, 30.0)))
                best = max(best, float(probability))
            except Exception as exc:
                raise WakeWordUnavailableError(f"Falha na inferência ONNX: {exc}") from exc
            self._buffer = self._buffer[self._step:]
        if self._buffer.size > WINDOW * 2:
            self._buffer = self._buffer[-WINDOW:]
        return best
