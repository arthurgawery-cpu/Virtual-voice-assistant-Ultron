"""Cadastro e verificação local de locutor com embeddings ECAPA."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import numpy as np


class SpeakerVerificationError(RuntimeError):
    """Modelo de biometria ou perfil vocal indisponível."""


def _unit_vector(value: np.ndarray) -> np.ndarray:
    vector = np.asarray(value, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(vector))
    if norm < 1e-8:
        raise SpeakerVerificationError("O modelo produziu um embedding vazio.")
    return vector / norm


def download_speaker_model(destination: str | Path) -> Path:
    """Baixa um snapshot do modelo ECAPA Apache-2.0 explicitamente solicitado."""
    try:
        from huggingface_hub import snapshot_download
    except ImportError as exc:
        raise SpeakerVerificationError(
            "Instale a dependência biométrica com: python -m pip install -e '.[speaker]'."
        ) from exc
    target = Path(destination).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    try:
        snapshot_download(
            repo_id="speechbrain/spkrec-ecapa-voxceleb",
            local_dir=str(target),
            allow_patterns=[
                "hyperparams.yaml",
                "embedding_model.ckpt",
                "mean_var_norm_emb.ckpt",
                "classifier.ckpt",
                "label_encoder.txt",
                "config.json",
            ],
            max_workers=2,
        )
    except Exception as exc:
        raise SpeakerVerificationError(f"Download do modelo ECAPA falhou: {exc}") from exc
    required = ("hyperparams.yaml", "embedding_model.ckpt", "mean_var_norm_emb.ckpt")
    missing = [name for name in required if not (target / name).is_file()]
    if missing:
        raise SpeakerVerificationError(f"Arquivos do modelo ECAPA ausentes: {missing}")
    return target


class SpeakerVerifier:
    """Gera embeddings em memória e compara com um perfil local sem salvar gravações."""

    def __init__(
        self,
        model_dir: str | Path,
        profile_path: str | Path,
        threshold: float = 0.65,
        require_profile: bool = True,
    ) -> None:
        self.model_dir = Path(model_dir).expanduser().resolve()
        self.profile_path = Path(profile_path).expanduser().resolve()
        self.threshold = threshold
        if not 0.0 < threshold <= 1.0:
            raise ValueError("O limiar de locutor precisa estar entre 0 e 1.")
        if not (self.model_dir / "hyperparams.yaml").is_file():
            raise SpeakerVerificationError(
                f"Modelo ECAPA não encontrado em {self.model_dir}. Execute: ultron models download-speaker"
            )
        try:
            from speechbrain.inference.speaker import SpeakerRecognition
            import torch
        except ImportError as exc:
            raise SpeakerVerificationError(
                "SpeechBrain/PyTorch ausente. Instale com: python -m pip install -e '.[speaker]'."
            ) from exc
        try:
            self._torch = torch
            self.model = SpeakerRecognition.from_hparams(
                source=str(self.model_dir),
                savedir=str(self.model_dir),
                run_opts={"device": "cpu"},
            )
        except Exception as exc:
            raise SpeakerVerificationError(f"Não foi possível carregar ECAPA: {exc}") from exc
        self._centroid = (
            self._load_profile()
            if require_profile
            else None
        )

    def _load_profile(self) -> np.ndarray:
        if not self.profile_path.is_file():
            raise SpeakerVerificationError(
                "Nenhuma voz foi cadastrada. Execute 'ultron voice enroll' antes de usar comandos."
            )
        try:
            with np.load(self.profile_path, allow_pickle=False) as profile:
                embeddings = np.asarray(profile["embeddings"], dtype=np.float32)
        except (OSError, KeyError, ValueError) as exc:
            raise SpeakerVerificationError(f"Perfil vocal inválido: {exc}") from exc
        if embeddings.ndim != 2 or embeddings.shape[0] < 3:
            raise SpeakerVerificationError(
                "O perfil vocal precisa conter pelo menos três amostras válidas. Refaça o cadastro."
            )
        vectors = np.stack([_unit_vector(item) for item in embeddings])
        return _unit_vector(np.mean(vectors, axis=0))

    def _embed(self, audio: np.ndarray) -> np.ndarray:
        samples = np.asarray(audio, dtype=np.float32).reshape(-1)
        if samples.size < 32000:
            raise SpeakerVerificationError("A fala é curta demais para validar o locutor; fale por 2 segundos.")
        peak = float(np.max(np.abs(samples))) if samples.size else 0.0
        if peak < 0.005:
            raise SpeakerVerificationError("O áudio está muito baixo para validar o locutor.")
        waveform = self._torch.from_numpy(samples).float().unsqueeze(0)
        try:
            with self._torch.no_grad():
                embedding: Any = self.model.encode_batch(waveform)
            vector = embedding.detach().cpu().numpy().astype(np.float32).reshape(-1)
        except Exception as exc:
            raise SpeakerVerificationError(f"Falha ao gerar embedding do locutor: {exc}") from exc
        return _unit_vector(vector)

    def enroll(self, samples: list[np.ndarray]) -> Path:
        if len(samples) < 5:
            raise SpeakerVerificationError("O cadastro exige no mínimo cinco frases diferentes.")
        vectors = np.stack([self._embed(audio) for audio in samples])
        self.profile_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.profile_path.with_suffix(".tmp.npz")
        np.savez_compressed(temporary, embeddings=vectors)
        if os.name != "nt":
            temporary.chmod(0o600)
        os.replace(temporary, self.profile_path)
        metadata_path = self.profile_path.with_suffix(".json")
        metadata_path.write_text(
            json.dumps(
                {
                    "provider": "SpeechBrain ECAPA",
                    "samples": int(vectors.shape[0]),
                    "sample_rate": 16000,
                    "raw_audio_saved": False,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        if os.name != "nt":
            metadata_path.chmod(0o600)
        self._centroid = _unit_vector(np.mean(vectors, axis=0))
        return self.profile_path

    def score(self, audio: np.ndarray) -> float:
        vector = self._embed(audio)
        if self._centroid is None:
            raise SpeakerVerificationError("O perfil vocal ainda não foi cadastrado.")
        return float(np.dot(self._centroid, vector))

    def verify(self, audio: np.ndarray) -> tuple[bool, float]:
        score = self.score(audio)
        return score >= self.threshold, score

    def has_profile(self) -> bool:
        return self.profile_path.is_file()

    def update_threshold(self, threshold: float) -> None:
        if not 0.0 < threshold <= 1.0:
            raise ValueError("O limiar precisa estar entre 0 e 1.")
        self.threshold = threshold
