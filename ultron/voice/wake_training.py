"""Coleta e treinamento local de um detector ONNX para a palavra Ultron em pt-BR."""
from __future__ import annotations

import json
import os
import random
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import numpy as np

from ultron.config import Settings
from ultron.paths import get_runtime_paths

SAMPLE_RATE = 16000
WINDOW = 16000
FRAME = 400
HOP = 160
FFT_SIZE = 512
MEL_BANDS = 40


def wake_data_dir(settings: Settings) -> Path:
    return get_runtime_paths(settings).data_dir / "wakeword"


def save_wake_sample(settings: Settings, label: str, audio: Any) -> Path:
    if label not in {"positive", "negative"}:
        raise ValueError("Tipo de amostra inválido.")
    values = np.asarray(audio, dtype=np.float32).reshape(-1)
    if values.size < SAMPLE_RATE // 2:
        raise ValueError("Amostra muito curta; grave pelo menos meio segundo.")
    peak = float(np.max(np.abs(values)))
    if not np.isfinite(peak) or peak < 0.003:
        raise ValueError("Amostra sem áudio útil ou com volume muito baixo.")
    pcm = np.clip(values * 32767.0, -32768, 32767).astype("<i2")
    folder = wake_data_dir(settings) / label
    folder.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        folder.chmod(0o700)
    destination = folder / f"clip-{uuid4().hex}.wav"
    with wave.open(str(destination), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(SAMPLE_RATE)
        output.writeframes(pcm.tobytes())
    if os.name != "nt":
        destination.chmod(0o600)
    return destination


def wake_sample_counts(settings: Settings) -> dict[str, int]:
    root = wake_data_dir(settings)
    return {
        label: len(list((root / label).glob("*.wav"))) if (root / label).is_dir() else 0
        for label in ("positive", "negative")
    }


def _mel(value: np.ndarray) -> np.ndarray:
    return 2595.0 * np.log10(1.0 + value / 700.0)


def _inverse_mel(value: np.ndarray) -> np.ndarray:
    return 700.0 * (np.power(10.0, value / 2595.0) - 1.0)


def _mel_filters() -> np.ndarray:
    frequencies = np.linspace(0.0, SAMPLE_RATE / 2, FFT_SIZE // 2 + 1)
    points = _inverse_mel(np.linspace(_mel(np.array([0.0]))[0], _mel(np.array([SAMPLE_RATE / 2]))[0], MEL_BANDS + 2))
    filters = np.zeros((MEL_BANDS, len(frequencies)), dtype=np.float32)
    for index in range(MEL_BANDS):
        left, center, right = points[index:index + 3]
        filters[index] = np.maximum(
            0.0,
            np.minimum((frequencies - left) / max(center - left, 1e-6),
                       (right - frequencies) / max(right - center, 1e-6)),
        )
    return filters


_MEL_FILTERS = _mel_filters()
_WINDOW_FUNCTION = np.hanning(FRAME).astype(np.float32)


def audio_features(audio: Any) -> np.ndarray:
    """Transforma uma janela de 1 s em log-mel [1, 1, 40, 98]."""
    values = np.asarray(audio, dtype=np.float32).reshape(-1)
    if values.size < WINDOW:
        values = np.pad(values, (0, WINDOW - values.size))
    elif values.size > WINDOW:
        values = values[:WINDOW]
    frames = np.lib.stride_tricks.sliding_window_view(values, FRAME)[::HOP]
    frames = frames[:98] * _WINDOW_FUNCTION
    spectrum = np.abs(np.fft.rfft(frames, n=FFT_SIZE, axis=1)) ** 2
    mel_energy = _MEL_FILTERS @ spectrum.T
    logged = np.log(np.maximum(mel_energy, 1e-8))
    mean = float(logged.mean())
    deviation = max(float(logged.std()), 1e-4)
    normalized = np.clip((logged - mean) / deviation, -5.0, 5.0)
    return cast(np.ndarray, normalized.astype(np.float32)[None, None, :, :])


def _read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as source:
        if source.getnchannels() != 1 or source.getsampwidth() != 2 or source.getframerate() != SAMPLE_RATE:
            raise ValueError(f"{path.name}: esperado WAV mono PCM 16-bit em 16 kHz.")
        samples = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")
    return samples.astype(np.float32) / 32768.0


def _dataset(settings: Settings) -> tuple[np.ndarray, np.ndarray]:
    root = wake_data_dir(settings)
    features: list[np.ndarray] = []
    labels: list[float] = []
    for label, target in (("positive", 1.0), ("negative", 0.0)):
        folder = root / label
        for path in sorted(folder.glob("*.wav")) if folder.is_dir() else []:
            audio = _read_wav(path)
            if audio.size < WINDOW:
                audio = np.pad(audio, (0, WINDOW - audio.size))
            start = max(0, (audio.size - WINDOW) // 2)
            clip = audio[start:start + WINDOW]
            if clip.size < WINDOW:
                clip = np.pad(clip, (0, WINDOW - clip.size))
            features.append(audio_features(clip)[0])
            labels.append(target)
    if not features:
        raise RuntimeError("Nenhuma amostra válida foi encontrada.")
    return np.stack(features), np.asarray(labels, dtype=np.float32)


def train_custom_wakeword(settings: Settings) -> dict[str, Any]:
    """Treina uma CNN compacta em CPU e publica o ONNX somente após exportação."""
    counts = wake_sample_counts(settings)
    if counts["positive"] < 15 or counts["negative"] < 25:
        raise RuntimeError(
            "Amostras insuficientes. Colete pelo menos 15 positivas e 25 negativas; "
            "recomendado: 30 positivas e 60 negativas."
        )
    try:
        import torch
        from torch import nn
        from torch.utils.data import DataLoader, TensorDataset, random_split
    except ImportError as exc:
        raise RuntimeError("PyTorch ausente. Reinstale com o instalador completo para CPU.") from exc

    torch.set_num_threads(min(4, os.cpu_count() or 1))
    torch.manual_seed(42)
    random.seed(42)
    np.random.seed(42)
    x_values, y_values = _dataset(settings)
    x_tensor = torch.from_numpy(x_values)
    y_tensor = torch.from_numpy(y_values.reshape(-1, 1))
    dataset = TensorDataset(x_tensor, y_tensor)
    validation_count = max(4, int(len(dataset) * 0.2))
    training_count = len(dataset) - validation_count
    if training_count < 8:
        raise RuntimeError("Dataset muito pequeno após divisão treino/validação.")
    train_set, validation_set = random_split(
        dataset, [training_count, validation_count],
        generator=torch.Generator().manual_seed(42),
    )
    train_loader = DataLoader(train_set, batch_size=16, shuffle=True)
    validation_loader = DataLoader(validation_set, batch_size=32, shuffle=False)

    model = nn.Sequential(
        nn.Conv2d(1, 8, kernel_size=3, padding=1),
        nn.BatchNorm2d(8),
        nn.ReLU(),
        nn.MaxPool2d(2),
        nn.Conv2d(8, 16, kernel_size=3, padding=1),
        nn.BatchNorm2d(16),
        nn.ReLU(),
        nn.MaxPool2d(2),
        nn.AdaptiveAvgPool2d((1, 1)),
        nn.Flatten(),
        nn.Linear(16, 1),
    ).cpu()
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
    loss_function = nn.BCEWithLogitsLoss()
    for _epoch in range(35):
        model.train()
        for batch_x, batch_y in train_loader:
            optimizer.zero_grad()
            loss = loss_function(model(batch_x), batch_y)
            loss.backward()
            optimizer.step()

    model.eval()
    predicted: list[float] = []
    expected: list[float] = []
    with torch.no_grad():
        for batch_x, batch_y in validation_loader:
            predicted.extend(torch.sigmoid(model(batch_x)).reshape(-1).tolist())
            expected.extend(batch_y.reshape(-1).tolist())
    scores = np.asarray(predicted, dtype=np.float32)
    truth = np.asarray(expected, dtype=np.float32)
    negative_scores = scores[truth < 0.5]
    positive_scores = scores[truth >= 0.5]
    if negative_scores.size and positive_scores.size:
        candidates = np.linspace(0.05, 0.99, 95)
        def error_rates(candidate: float) -> tuple[float, float]:
            false_accept = float(np.mean(negative_scores >= candidate))
            false_reject = float(np.mean(positive_scores < candidate))
            return false_accept, false_reject
        threshold = float(min(
            candidates,
            key=lambda candidate: (
                abs(error_rates(float(candidate))[0] - error_rates(float(candidate))[1]),
                sum(error_rates(float(candidate))),
            ),
        ))
        false_accept, false_reject = error_rates(threshold)
    else:
        threshold = 0.85
        false_accept = 1.0 if negative_scores.size == 0 else float(np.mean(negative_scores >= threshold))
        false_reject = 1.0 if positive_scores.size == 0 else float(np.mean(positive_scores < threshold))
    accuracy = float(1.0 - (false_accept + false_reject) / 2.0)

    model_path = Path(settings.voice.wake_model_path).expanduser()
    if not model_path.is_absolute():
        model_path = (settings.project_root / model_path).resolve()
    model_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = model_path.with_name(model_path.stem + ".pending.onnx")
    example = torch.zeros((1, 1, MEL_BANDS, 98), dtype=torch.float32)
    try:
        torch.onnx.export(
            model, example, str(temporary), input_names=["features"],
            output_names=["logits"], opset_version=17,
            dynamic_axes={"features": {0: "batch"}, "logits": {0: "batch"}},
            dynamo=False,
        )
        import onnxruntime as ort
        session = ort.InferenceSession(str(temporary), providers=["CPUExecutionProvider"])
        session.run(None, {"features": np.zeros((1, 1, MEL_BANDS, 98), dtype=np.float32)})
        os.replace(temporary, model_path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    metadata = {
        "name": "Ultron pt-BR",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "threshold": threshold,
        "validation_balanced_accuracy": accuracy,
        "validation_false_accept_rate": false_accept,
        "validation_false_reject_rate": false_reject,
        "validation_samples": int(len(truth)),
        "positive_recordings": counts["positive"],
        "negative_recordings": counts["negative"],
        "sample_rate": SAMPLE_RATE,
        "window_seconds": 1,
    }
    metadata_path = model_path.with_name("ultron.metadata.json")
    temp_metadata = metadata_path.with_suffix(".tmp")
    temp_metadata.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp_metadata, metadata_path)
    return metadata
