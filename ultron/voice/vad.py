"""Detector de atividade de fala Silero executado em ONNX Runtime CPU."""

from __future__ import annotations

from pathlib import Path
from typing import Any


class VADUnavailableError(RuntimeError):
    """Modelo ou runtime Silero indisponível."""


class SileroOnnxVAD:
    """Detector streaming Silero VAD para blocos de 512 amostras a 16 kHz."""

    sample_rate = 16000
    frame_samples = 512
    context_samples = 64

    def __init__(self, model_path: str | Path) -> None:
        path = Path(model_path).expanduser()
        if not path.is_file():
            raise VADUnavailableError(
                f"Modelo Silero não encontrado em {path}. Execute: ultron models download-vad"
            )
        try:
            import numpy as np
            import onnxruntime as ort
        except ImportError as exc:
            raise VADUnavailableError(
                "ONNX Runtime ausente. Instale a etapa de voz com scripts/install-voice-linux.sh."
            ) from exc

        options = ort.SessionOptions()
        options.inter_op_num_threads = 1
        options.intra_op_num_threads = 1
        try:
            self.session = ort.InferenceSession(
                str(path), sess_options=options, providers=["CPUExecutionProvider"]
            )
        except Exception as exc:
            raise VADUnavailableError(f"Não foi possível carregar o modelo Silero: {exc}") from exc
        self._np = np
        self.reset()

    def reset(self) -> None:
        self._state = self._np.zeros((2, 1, 128), dtype=self._np.float32)
        self._context = self._np.zeros((1, self.context_samples), dtype=self._np.float32)

    def probability(self, samples: Any) -> float:
        """Retorna a probabilidade de fala para um frame de 512 amostras."""
        audio = self._np.asarray(samples, dtype=self._np.float32).reshape(-1)
        if audio.size != self.frame_samples:
            raise ValueError(f"Silero espera exatamente {self.frame_samples} amostras por frame.")
        model_input = self._np.concatenate(
            (self._context, audio.reshape(1, -1)), axis=1
        ).astype(self._np.float32, copy=False)
        outputs = self.session.run(
            None,
            {
                "input": model_input,
                "state": self._state,
                "sr": self._np.asarray(self.sample_rate, dtype=self._np.int64),
            },
        )
        score = float(self._np.asarray(outputs[0]).reshape(-1)[0])
        self._state = self._np.asarray(outputs[1], dtype=self._np.float32)
        self._context = model_input[:, -self.context_samples:]
        return max(0.0, min(1.0, score))
