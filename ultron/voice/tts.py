"""Síntese local com Piper e reprodução direta sem gravar WAV em disco."""

from __future__ import annotations

import io
import logging
import wave
from pathlib import Path


class SpeechUnavailableError(RuntimeError):
    """Voz Piper ou dependências de áudio não disponíveis."""


class PiperSpeaker:
    """TTS local assíncrono do ponto de vista do loop principal."""

    def __init__(self, voice_path: str | Path, output_device: int = -1) -> None:
        self.voice_path = Path(voice_path).expanduser()
        self.output_device = None if output_device < 0 else output_device
        if not self.voice_path.is_file() or not Path(str(self.voice_path) + ".json").is_file():
            raise SpeechUnavailableError(
                f"Voz Piper não encontrada em {self.voice_path}. "
                "Execute: ultron models download-voice --name pt_BR-cadu-medium"
            )
        try:
            from piper_tts import PiperVoice
        except ImportError as exc:
            raise SpeechUnavailableError(
                "Piper ausente. Instale com scripts/install-voice-linux.sh."
            ) from exc
        try:
            self.voice = PiperVoice.load(str(self.voice_path))
        except Exception as exc:
            raise SpeechUnavailableError(f"Não foi possível carregar a voz Piper: {exc}") from exc
        self._playing = False

    def start(self, text: str, volume: float = 1.0, speech_rate: float = 1.0) -> None:
        """Sintetiza em memória e inicia reprodução sem bloquear o loop de escuta."""
        import numpy as np
        import sounddevice as sd
        from piper_tts import SynthesisConfig

        buffer = io.BytesIO()
        synthesis = SynthesisConfig(
            volume=max(0.0, min(2.0, volume)),
            length_scale=1.0 / max(0.5, min(2.0, speech_rate)),
        )
        try:
            with wave.open(buffer, "wb") as wav_file:
                self.voice.synthesize_wav(text, wav_file, syn_config=synthesis)
            buffer.seek(0)
            with wave.open(buffer, "rb") as wav_file:
                sample_rate = wav_file.getframerate()
                channels = wav_file.getnchannels()
                sample_width = wav_file.getsampwidth()
                frames = wav_file.readframes(wav_file.getnframes())
            if sample_width != 2:
                raise SpeechUnavailableError(
                    f"Piper retornou {sample_width * 8} bits; somente PCM 16-bit é aceito."
                )
            samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
            if channels > 1:
                samples = samples.reshape(-1, channels)
            sd.play(samples, samplerate=sample_rate, device=self.output_device, blocking=False)
            self._playing = True
        except Exception as exc:
            self._playing = False
            if isinstance(exc, SpeechUnavailableError):
                raise
            raise SpeechUnavailableError(f"Falha ao sintetizar ou reproduzir a voz: {exc}") from exc

    def is_playing(self) -> bool:
        if not self._playing:
            return False
        try:
            import sounddevice as sd

            stream = sd.get_stream()
            self._playing = bool(stream is not None and stream.active)
        except Exception:
            self._playing = False
        return self._playing

    def stop(self) -> None:
        if not self._playing:
            return
        try:
            import sounddevice as sd

            sd.stop()
        except Exception as exc:
            logging.getLogger("ultron.voice.tts").warning(
                "Falha ao interromper reprodução: %s",
                exc,
            )
        finally:
            self._playing = False
