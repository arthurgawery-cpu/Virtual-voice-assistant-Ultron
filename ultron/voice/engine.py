"""Pipeline de voz local com autenticação do locutor e ferramentas seguras."""
from __future__ import annotations

import getpass
import logging
import queue
import secrets
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

from ultron.assistant import AssistantCore
from ultron.config import Settings
from ultron.memory import MemoryStore
from ultron.paths import get_runtime_paths
from ultron.security import SecurityManager
from ultron.speaker import SpeakerVerificationError, SpeakerVerifier
from ultron.voice.audio import AudioCapture, reduce_noise
from ultron.voice.control import is_cancel_phrase, normalize_text
from ultron.voice.hotkeys import HotkeyController
from ultron.voice.stt import WhisperTranscriber
from ultron.voice.tts import PiperSpeaker
from ultron.voice.vad import SileroOnnxVAD
from ultron.voice.wake import WakeWordDetector, WakeWordUnavailableError


class VoiceEngineError(RuntimeError):
    """Erro que impede o pipeline de voz de iniciar."""


class VoiceEngine:
    def __init__(self, settings: Settings, push_to_talk: bool=False,
                 listen_only: bool=False, once: bool=False) -> None:
        self.settings=settings
        self.push_to_talk=push_to_talk
        self.listen_only=listen_only
        self.once=once
        self.logger=logging.getLogger("ultron.voice.engine")
        self.paths=get_runtime_paths(settings)
        self.vad=SileroOnnxVAD(self._path(settings.voice.vad_model_path))
        self.transcriber=WhisperTranscriber(
            self._path(settings.voice.whisper_model_path),
            cpu_threads=settings.voice.whisper_cpu_threads,
        )
        self.speaker: PiperSpeaker | None=None
        self.core: AssistantCore | None=None
        self.memory: MemoryStore | None=None
        self.security: SecurityManager | None=None
        self.verifier: SpeakerVerifier | None=None
        self._last_audio: Any=None
        if not listen_only:
            self.speaker=PiperSpeaker(
                self._path(settings.voice.piper_voice_path),
                output_device=settings.audio.output_device,
            )
            self.memory=MemoryStore(self._path(settings.paths.memory_db))
            self.security=SecurityManager(settings,self.memory)
            self.core=AssistantCore(settings)
            if settings.security.require_speaker_verification:
                try:
                    self.verifier=SpeakerVerifier(
                        self._path(settings.security.speaker_model_path),
                        self._path(settings.security.speaker_profile_path),
                        settings.security.speaker_threshold,
                    )
                except SpeakerVerificationError as exc:
                    raise VoiceEngineError(
                        f"Cadastro biométrico obrigatório: {exc}"
                    ) from exc
        self.wake: WakeWordDetector | None=None
        if settings.voice.activation_mode=="wakeword":
            try:
                self.wake=WakeWordDetector(
                    self._path(settings.voice.wake_model_path),
                    self._path(settings.voice.wake_assets_dir),
                )
            except WakeWordUnavailableError as exc:
                self.logger.warning("%s",exc)
                print(f"Detector indisponível; usando atalho: {exc}")
        self.controls=HotkeyController(
            settings.voice.activation_hotkey,
            settings.voice.interrupt_hotkey,
            settings.security.emergency_stop_hotkey,
        )
        self._terminal_commands: queue.Queue[str]=queue.Queue()
        self._pre_roll: deque[Any]=deque(maxlen=8)

    def _path(self,value:str)->Path:
        path=Path(value).expanduser()
        return path.resolve() if path.is_absolute() else (self.settings.project_root/path).resolve()

    def _start_terminal_controls(self)->None:
        def reader()->None:
            while not self.controls.stop_event.is_set():
                try:
                    command=input("ENTER = ativar | m = silenciar | u = microfone ativo | q = sair: ").strip().lower()
                except EOFError:
                    self.controls.stop_event.set()
                    return
                if command in {"q","quit","sair"}:
                    self.controls.stop_event.set()
                    return
                self._terminal_commands.put(command or "activate")
        threading.Thread(target=reader,name="ultron-terminal-controls",daemon=True).start()

    def _transcribe(self,chunks:list[Any])->str:
        import numpy as np
        audio=np.concatenate(chunks).astype(np.float32,copy=False)
        if audio.size<4000:
            self._last_audio=None
            return ""
        cleaned=reduce_noise(audio,self.settings.audio.sample_rate,self.settings.voice.noise_reduction)
        self._last_audio=cleaned
        try:
            return self.transcriber.transcribe(cleaned)
        except Exception as exc:
            self.logger.exception("Falha STT: %s",exc)
            return ""

    def _verify(self,audio:Any)->bool:
        if self.verifier is None:
            return True
        if self.memory is None:
            return False
        try:
            accepted,score=self.verifier.verify(audio)
        except SpeakerVerificationError as exc:
            self.memory.record_speaker_event(-1.0,False)
            self.logger.warning("Áudio rejeitado: %s",exc)
            return False
        self.memory.record_speaker_event(score,accepted)
        self.logger.info("Speaker score=%.4f accepted=%s",score,accepted)
        return accepted

    def _confirm_by_voice(self,capture:AudioCapture,action:str)->bool:
        words=("azul","casa","livro","praia","janela","nuvem","ponte","verde","cobre","flor")
        challenge=f"{secrets.choice(words)} {secrets.choice(words)}"
        if self.speaker is not None:
            try:
                self.speaker.start(
                    (
                        f"Confirma a ação {action}? Para autorizar, diga: "
                        f"eu confirmo {challenge}. Para cancelar, diga: eu cancelo esta ação."
                    ),
                    self.settings.audio.output_volume,
                    self.settings.audio.speech_rate,
                )
                deadline=time.monotonic()+25
                while self.speaker.is_playing() and time.monotonic()<deadline:
                    if self.controls.stop_event.is_set() or self.controls.interrupt_event.is_set():
                        self.speaker.stop()
                        self.controls.interrupt_event.clear()
                        return False
                    time.sleep(0.05)
            except Exception as exc:
                self.logger.warning("Falha ao anunciar confirmação: %s",exc)
        self.vad.reset()
        chunks:list[Any]=[]
        started=False
        last_voice=time.monotonic()
        start=time.monotonic()
        while time.monotonic()-start<9.0:
            block=capture.read(timeout=0.25)
            if block is None:
                continue
            score=self.vad.probability(block)
            now=time.monotonic()
            if score>=self.settings.audio.vad_threshold:
                started=True
                last_voice=now
                chunks.append(block)
            elif started:
                chunks.append(block)
                if now-last_voice>=0.9:
                    break
        self.vad.reset()
        if not chunks:
            return False
        import numpy as np
        audio=np.concatenate(chunks).astype(np.float32,copy=False)
        if not self._verify(audio):
            return False
        phrase=normalize_text(self.transcriber.transcribe(audio))
        return phrase == normalize_text(f"eu confirmo {challenge}")

    def _pin_callback(self)->str | None:
        if not sys.stdin.isatty():
            print("Ação PIN bloqueada: abra o Ultron em um terminal interativo.")
            return None
        try:
            return getpass.getpass("PIN de segurança: ")
        except (EOFError,KeyboardInterrupt):
            return None

    def _respond(self,transcript:str,capture:AudioCapture)->str:
        if self.listen_only:
            return ""
        if self.verifier is not None and not self._verify(self._last_audio):
            return "Não reconheci sua voz. Nenhuma ação foi executada."
        if self.core is None:
            return "O núcleo do assistente não está disponível."
        return self.core.handle(
            transcript,
            confirm=lambda action:self._confirm_by_voice(capture,action),
            pin=self._pin_callback,
        )

    def run(self)->int:
        self.paths.data_dir.mkdir(parents=True,exist_ok=True)
        hotkeys=self.controls.start()
        if self.push_to_talk or not hotkeys:
            self._start_terminal_controls()
        print(
            f"Ativar: {self.settings.voice.activation_hotkey} | "
            f"Interromper: {self.settings.voice.interrupt_hotkey} | "
            f"Emergência: {self.settings.security.emergency_stop_hotkey}"
        )
        print("Modo escuta ativo; nenhuma gravação é salva em disco.")
        active_until=0.0
        recording=False
        recorded:list[Any]=[]
        recorded_during_playback=False
        last_voice=0.0
        utterances=0
        frame_seconds=512/self.settings.audio.sample_rate
        last_reminder_poll=0.0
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
                        print("Fala interrompida.")
                    while True:
                        try:
                            cmd=self._terminal_commands.get_nowait()
                        except queue.Empty:
                            break
                        if cmd in {"m","mute","silenciar"}:
                            self.controls.mute_event.set()
                            recording=False
                            recorded=[]
                            print("Microfone silenciado.")
                        elif cmd in {"u","unmute","ativar-microfone"}:
                            self.controls.mute_event.clear()
                            print("Microfone reativado.")
                        else:
                            self.controls.activation_event.set()
                    if self.controls.activation_event.is_set():
                        self.controls.activation_event.clear()
                        active_until=time.monotonic()+self.settings.audio.conversation_seconds
                        print("Ultron ativo. Pode falar.")
                    block=capture.read(timeout=0.1)
                    if block is None:
                        continue
                    if self.controls.mute_event.is_set():
                        self._pre_roll.clear()
                        self.vad.reset()
                        continue
                    now=time.monotonic()
                    playing=self.speaker is not None and self.speaker.is_playing()
                    if (
                        self.memory is not None
                        and self.speaker is not None
                        and not playing
                        and now-last_reminder_poll>=5.0
                    ):
                        last_reminder_poll=now
                        for reminder in self.memory.due_reminders():
                            try:
                                self.speaker.start(
                                    f"Lembrete: {reminder['message']}",
                                    self.settings.audio.output_volume,
                                    self.settings.audio.speech_rate,
                                )
                            except Exception as exc:
                                self.logger.warning("Falha ao anunciar lembrete: %s",exc)
                            else:
                                self.memory.complete_reminder(int(reminder["id"]))
                                playing=self.speaker.is_playing()
                                break
                    if (
                        not recording
                        and not playing
                        and active_until <= now
                        and self.wake is not None
                        and self.wake.score(block)
                        >= getattr(
                            self.wake,
                            "threshold",
                            self.settings.voice.wake_model_threshold,
                        )
                    ):
                        active_until=now+self.settings.audio.conversation_seconds
                        print("Ultron ativo. Pode falar.")
                        self.vad.reset()
                    monitoring=active_until>now or playing or recording
                    if not monitoring:
                        self._pre_roll.clear()
                        self.vad.reset()
                        continue
                    probability=self.vad.probability(block)
                    if not recording:
                        self._pre_roll.append(block)
                        if probability>=self.settings.audio.vad_threshold:
                            recording=True
                            recorded_during_playback=playing
                            recorded=list(self._pre_roll)
                            last_voice=now
                    else:
                        recorded.append(block)
                        if probability>=self.settings.audio.vad_threshold:
                            last_voice=now
                    finished=(
                        now-last_voice>=self.settings.audio.silence_seconds
                        or len(recorded)*frame_seconds>=self.settings.audio.max_utterance_seconds
                    )
                    if recording and finished:
                        text=self._transcribe(recorded)
                        recording=False
                        from_playback=recorded_during_playback
                        recorded_during_playback=False
                        recorded=[]
                        self._pre_roll.clear()
                        self.vad.reset()
                        if text and from_playback:
                            if is_cancel_phrase(text) and self.speaker is not None:
                                self.speaker.stop()
                            else:
                                self.logger.debug("Ignorando áudio captado durante a própria fala.")
                        elif text:
                            print(f"Você: {text}")
                            utterances+=1
                            active_until=time.monotonic()+self.settings.audio.conversation_seconds
                            response=self._respond(text,capture)
                            if response:
                                print(f"{self.settings.assistant.name}: {response}")
                                if self.speaker is not None:
                                    try:
                                        self.speaker.start(
                                            response,
                                            self.settings.audio.output_volume,
                                            self.settings.audio.speech_rate,
                                        )
                                    except Exception as exc:
                                        self.logger.exception("Erro no TTS: %s",exc)
                                        print(f"Não consegui reproduzir a resposta: {exc}")
                            if self.once:
                                while self.speaker is not None and self.speaker.is_playing():
                                    if self.controls.interrupt_event.is_set():
                                        self.speaker.stop()
                                        self.controls.interrupt_event.clear()
                                        break
                                    time.sleep(0.03)
                                break
                        self._last_audio=None
                    if active_until and time.monotonic()>active_until and not recording:
                        active_until=0.0
                        self._pre_roll.clear()
                        self.vad.reset()
                        print("Modo conversa encerrado.")
        except KeyboardInterrupt:
            print("\nEncerrando Ultron...")
        finally:
            if self.speaker is not None:
                self.speaker.stop()
            self.controls.stop()
        self.logger.info("Pipeline encerrado; falas processadas: %d",utterances)
        return 0
