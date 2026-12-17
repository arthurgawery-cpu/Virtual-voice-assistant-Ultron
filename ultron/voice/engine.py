"""Loop de escuta, wake word, VAD, transcrição, fala e interrupção."""

from __future__ import annotations

import logging
import queue
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

from ultron.config import Settings
from ultron.paths import get_runtime_paths
from ultron.voice.audio import AudioCapture, reduce_noise
from ultron.voice.control import is_cancel_phrase
from ultron.voice.hotkeys import HotkeyController
from ultron.voice.stt import WhisperTranscriber
from ultron.voice.tts import PiperSpeaker
from ultron.voice.vad import SileroOnnxVAD
from ultron.voice.wake import WakeWordDetector, WakeWordUnavailableError


class VoiceEngineError(RuntimeError):
    """Erro que impede a inicialização do pipeline de voz."""


class VoiceEngine:
    """Executa um pipeline de áudio local com buffers limitados e cancelamento."""

    def __init__(self, settings: Settings, push_to_talk: bool = False,
                 listen_only: bool = False, once: bool = False) -> None:
        self.settings = settings
        self.push_to_talk = push_to_talk
        self.listen_only = listen_only
        self.once = once
        self.logger = logging.getLogger("ultron.voice.engine")
        self.paths = get_runtime_paths(settings)
        self.vad = SileroOnnxVAD(self._path(settings.voice.vad_model_path))
        self.transcriber = WhisperTranscriber(
            self._path(settings.voice.whisper_model_path),
            cpu_threads=settings.voice.whisper_cpu_threads,
        )
        self.speaker: PiperSpeaker | None = None
        if not listen_only:
            self.speaker = PiperSpeaker(
                self._path(settings.voice.piper_voice_path),
                output_device=settings.audio.output_device,
            )
        self.wake: WakeWordDetector | None = None
        if settings.voice.activation_mode == "wakeword":
            try:
                self.wake = WakeWordDetector(
                    self._path(settings.voice.wake_model_path),
                    self._path(settings.voice.wake_assets_dir),
                )
            except WakeWordUnavailableError as exc:
                self.logger.warning("%s", exc)
                print(f"Wake word indisponível; usando somente o atalho: {exc}")
                self.wake = None
        self.controls = HotkeyController(
            settings.voice.activation_hotkey,
            settings.voice.interrupt_hotkey,
            settings.security.emergency_stop_hotkey,
        )
        self._terminal_commands: queue.Queue[str] = queue.Queue()
        self._pre_roll: deque[Any] = deque(maxlen=8)
        self._wake_buffer: list[Any] = []

    def _path(self, value: str) -> Path:
        candidate = Path(value).expanduser()
        if candidate.is_absolute():
            return candidate.resolve()
        return (self.settings.project_root / candidate).resolve()

    def _start_terminal_controls(self) -> None:
        def read_commands() -> None:
            while not self.controls.stop_event.is_set():
                try:
                    command = input("ENTER = ativar | q + ENTER = sair: ").strip().lower()
                except EOFError:
                    self.controls.stop_event.set()
                    return
                if command == "q":
                    self.controls.stop_event.set()
                    return
                self._terminal_commands.put("activate")

        thread = threading.Thread(target=read_commands, name="ultron-terminal-hotkey", daemon=True)
        thread.start()

    def _detect_wakeword(self, block: Any) -> bool:
        if self.wake is None:
            return False
        score = self.wake.score(block)
        if score >= self.settings.voice.wake_model_threshold:
            self.logger.info("Wake word detectada (score=%.3f).", score)
            return True
        return False

    def _transcribe(self, chunks: list[Any]) -> str:
        import numpy as np

        audio = np.concatenate(chunks).astype(np.float32, copy=False)
        if audio.size < 4000:
            return ""
        cleaned = reduce_noise(audio, self.settings.audio.sample_rate,
                               self.settings.voice.noise_reduction)
        try:
            return self.transcriber.transcribe(cleaned)
        except Exception as exc:
            self.logger.exception("Falha na transcrição local: %s", exc)
            print(f"Falha na transcrição: {exc}")
            return ""

    def run(self) -> int:
        self.paths.data_dir.mkdir(parents=True, exist_ok=True)
        hotkeys_available = self.controls.start()
        if self.push_to_talk or not hotkeys_available:
            self._start_terminal_controls()
        if hotkeys_available:
            print(
                f"Ativar: {self.settings.voice.activation_hotkey} | "
                f"Interromper fala: {self.settings.voice.interrupt_hotkey} | "
                f"Parada de emergência: {self.settings.security.emergency_stop_hotkey}"
            )
        if self.settings.voice.activation_mode == "wakeword":
            print("Palavra de ativação personalizada ativa. Atalho continua disponível.")
        else:
            print("Ultron aguardando ativação pelo atalho.")
        if self.push_to_talk or not hotkeys_available:
            print("Pressione q + ENTER no terminal para encerrar.")

        active_until = 0.0
        recording = False
        recorded: list[Any] = []
        recorded_during_playback = False
        last_voice = 0.0
        total_utterances = 0
        frame_seconds = 512 / self.settings.audio.sample_rate

        try:
            with AudioCapture(
                device=self.settings.audio.input_device,
                sample_rate=self.settings.audio.sample_rate,
                block_size=512,
            ) as capture:
                while not self.controls.stop_event.is_set():
                    if self.controls.interrupt_event.is_set():
                        if self.speaker is not None:
                            self.speaker.stop()
                        self.controls.interrupt_event.clear()
                        print("Fala interrompida pelo atalho.")

                    while True:
                        try:
                            self._terminal_commands.get_nowait()
                            self.controls.activation_event.set()
                        except queue.Empty:
                            break

                    if self.controls.activation_event.is_set():
                        self.controls.activation_event.clear()
                        active_until = time.monotonic() + self.settings.audio.conversation_seconds
                        print("Ultron ativo. Pode falar.")

                    block = capture.read(timeout=0.1)
                    if block is None:
                        if self.speaker is not None:
                            self.speaker.is_playing()
                        continue

                    now = time.monotonic()
                    playing = self.speaker is not None and self.speaker.is_playing()

                    if (
                        not recording
                        and not playing
                        and active_until <= now
                        and self.wake is not None
                    ):
                        if self._detect_wakeword(block):
                            active_until = now + self.settings.audio.conversation_seconds
                            print("Ultron ativo. Pode falar.")
                            self.vad.reset()

                    can_monitor_speech = active_until > now or playing or recording
                    if not can_monitor_speech:
                        self._pre_roll.clear()
                        self.vad.reset()
                        continue

                    score = self.vad.probability(block)
                    if not recording:
                        self._pre_roll.append(block)
                        if score >= self.settings.audio.vad_threshold:
                            recording = True
                            recorded_during_playback = playing
                            recorded = list(self._pre_roll)
                            last_voice = now
                    else:
                        recorded.append(block)
                        if score >= self.settings.audio.vad_threshold:
                            last_voice = now

                    if recording and (
                        now - last_voice >= self.settings.audio.silence_seconds
                        or len(recorded) * frame_seconds
                        >= self.settings.audio.max_utterance_seconds
                    ):
                        transcript = self._transcribe(recorded)
                        recording = False
                        came_from_playback = recorded_during_playback
                        recorded_during_playback = False
                        recorded = []
                        self._pre_roll.clear()
                        self.vad.reset()

                        if transcript:
                            interrupted = is_cancel_phrase(transcript)
                            if came_from_playback and not interrupted:
                                self.logger.debug(
                                    "Ignorando transcrição captada durante a reprodução do Piper."
                                )
                            else:
                                print(f"Você: {transcript}")
                                total_utterances += 1
                                active_until = (
                                    time.monotonic() + self.settings.audio.conversation_seconds
                                )
                                if (playing or came_from_playback) and interrupted:
                                    if self.speaker is not None:
                                        self.speaker.stop()
                                    print("Fala interrompida por comando de voz.")
                                elif (
                                    not playing
                                    and not came_from_playback
                                    and self.speaker is not None
                                ):
                                    try:
                                        self.speaker.start(
                                            f"Você disse: {transcript}",
                                            volume=self.settings.audio.output_volume,
                                            speech_rate=self.settings.audio.speech_rate,
                                        )
                                    except Exception as exc:
                                        self.logger.exception("Falha no TTS: %s", exc)
                                        print(f"Voz de resposta indisponível: {exc}")
                                if self.once:
                                    while (
                                        self.speaker is not None
                                        and self.speaker.is_playing()
                                    ):
                                        if self.controls.interrupt_event.is_set():
                                            self.speaker.stop()
                                            self.controls.interrupt_event.clear()
                                            break
                                        time.sleep(0.03)
                                    break

                    if active_until > 0 and time.monotonic() > active_until and not recording:
                        active_until = 0.0
                        self._pre_roll.clear()
                        self.vad.reset()
                        print("Modo conversa encerrado.")

                    if capture.dropped_frames and capture.dropped_frames % 20 == 0:
                        self.logger.warning(
                            "%d blocos de áudio descartados por sobrecarga.",
                            capture.dropped_frames,
                        )

        except KeyboardInterrupt:
            print("\nEncerrando Ultron...")
        finally:
            if self.speaker is not None:
                self.speaker.stop()
            self.controls.stop()
        self.logger.info("Loop de voz encerrado; falas transcritas: %d", total_utterances)
        return 0
