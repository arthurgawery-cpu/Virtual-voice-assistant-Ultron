"""Carregamento e validação centralizada das configurações TOML."""

from __future__ import annotations

import math
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ConfigError(ValueError):
    """Indica que o arquivo de configuração é inválido ou não pode ser lido."""


@dataclass(frozen=True, slots=True)
class AssistantSettings:
    name: str
    language: str
    wake_word: str


@dataclass(frozen=True, slots=True)
class AudioSettings:
    input_device: int
    output_device: int
    sample_rate: int
    channels: int
    wake_threshold: float
    vad_threshold: float
    silence_seconds: float
    conversation_seconds: float
    max_utterance_seconds: float
    output_volume: float
    speech_rate: float


@dataclass(frozen=True, slots=True)
class VoiceSettings:
    activation_mode: str
    wake_model_path: str
    wake_model_threshold: float
    wake_assets_dir: str
    activation_hotkey: str
    interrupt_hotkey: str
    whisper_model: str
    whisper_model_path: str
    whisper_cpu_threads: int
    vad_model_path: str
    piper_voice_path: str
    noise_reduction: bool


@dataclass(frozen=True, slots=True)
class SecuritySettings:
    default_policy: str
    pin_hash: str
    require_speaker_verification: bool
    speaker_model_path: str
    speaker_profile_path: str
    speaker_threshold: float
    emergency_stop_hotkey: str
    protected_paths: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AISettings:
    provider: str
    base_url: str
    model: str
    allow_network: bool


@dataclass(frozen=True, slots=True)
class PathsSettings:
    data_dir: str
    models_dir: str
    voice_profile_dir: str
    logs_dir: str
    memory_db: str


@dataclass(frozen=True, slots=True)
class LoggingSettings:
    level: str
    max_bytes: int
    backup_count: int


@dataclass(frozen=True, slots=True)
class Settings:
    config_path: Path
    project_root: Path
    assistant: AssistantSettings
    audio: AudioSettings
    voice: VoiceSettings
    security: SecuritySettings
    ai: AISettings
    paths: PathsSettings
    logging: LoggingSettings


def _section(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = data.get(key)
    if not isinstance(value, dict):
        raise ConfigError(f"A seção [{key}] está ausente ou não é uma tabela.")
    return value


def _string(section: dict[str, Any], key: str, section_name: str) -> str:
    value = section.get(key)
    if not isinstance(value, str):
        raise ConfigError(f"[{section_name}].{key} precisa ser texto.")
    return value


def _integer(section: dict[str, Any], key: str, section_name: str) -> int:
    value = section.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"[{section_name}].{key} precisa ser um número inteiro.")
    return value


def _number(section: dict[str, Any], key: str, section_name: str) -> float:
    value = section.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"[{section_name}].{key} precisa ser numérico.")
    converted = float(value)
    if not math.isfinite(converted):
        raise ConfigError(f"[{section_name}].{key} precisa ser finito.")
    return converted


def _boolean(section: dict[str, Any], key: str, section_name: str) -> bool:
    value = section.get(key)
    if not isinstance(value, bool):
        raise ConfigError(f"[{section_name}].{key} precisa ser verdadeiro ou falso.")
    return value


def _validate(settings: Settings) -> None:
    audio = settings.audio
    if audio.sample_rate != 16000:
        raise ConfigError("[audio].sample_rate deve ser 16000 Hz no pipeline de voz.")
    if audio.channels != 1:
        raise ConfigError("[audio].channels deve ser 1 no pipeline mono.")
    for key, value in (
        ("wake_threshold", audio.wake_threshold),
        ("vad_threshold", audio.vad_threshold),
    ):
        if not 0.0 < value <= 1.0:
            raise ConfigError(f"[audio].{key} deve estar entre 0 e 1.")
    if not 0.1 <= audio.silence_seconds <= 10:
        raise ConfigError("[audio].silence_seconds deve estar entre 0.1 e 10 segundos.")
    if not 1 <= audio.conversation_seconds <= 60:
        raise ConfigError("[audio].conversation_seconds deve estar entre 1 e 60 segundos.")
    if not 1 <= audio.max_utterance_seconds <= 120:
        raise ConfigError("[audio].max_utterance_seconds deve estar entre 1 e 120 segundos.")
    if not 0.0 <= audio.output_volume <= 2.0:
        raise ConfigError("[audio].output_volume deve estar entre 0 e 2.")
    if not 0.5 <= audio.speech_rate <= 2.0:
        raise ConfigError("[audio].speech_rate deve estar entre 0.5 e 2.")

    voice = settings.voice
    if voice.activation_mode not in {"hotkey", "wakeword"}:
        raise ConfigError("[voice].activation_mode deve ser hotkey ou wakeword.")
    if not 0.0 < voice.wake_model_threshold <= 1.0:
        raise ConfigError("[voice].wake_model_threshold deve estar entre 0 e 1.")
    if voice.whisper_model not in {"tiny", "base", "small"}:
        raise ConfigError("[voice].whisper_model deve ser tiny, base ou small.")
    if not 1 <= voice.whisper_cpu_threads <= 8:
        raise ConfigError("[voice].whisper_cpu_threads deve estar entre 1 e 8.")

    if not 0.0 < settings.security.speaker_threshold <= 1.0:
        raise ConfigError("[security].speaker_threshold deve estar entre 0 e 1.")
    if settings.security.default_policy not in {"free", "confirm", "pin"}:
        raise ConfigError("[security].default_policy deve ser free, confirm ou pin.")
    if settings.ai.provider not in {"ollama", "none"}:
        raise ConfigError("[ai].provider deve ser ollama ou none.")
    if settings.logging.level.upper() not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise ConfigError("[logging].level não é um nível de log reconhecido.")
    if settings.logging.max_bytes < 1024:
        raise ConfigError("[logging].max_bytes precisa ser pelo menos 1024.")
    if settings.logging.backup_count < 0:
        raise ConfigError("[logging].backup_count não pode ser negativo.")


def load_settings(config_path: str | Path | None = None) -> Settings:
    """Carrega o TOML, valida os tipos e retorna configurações imutáveis."""

    default_root = Path(__file__).resolve().parents[1]
    configured_path = config_path or os.environ.get("ULTRON_CONFIG")
    path = Path(configured_path).expanduser() if configured_path else (
        default_root / "config" / "settings.toml"
    )
    path = path.resolve()

    try:
        with path.open("rb") as config_file:
            raw = tomllib.load(config_file)
    except FileNotFoundError as exc:
        raise ConfigError(f"Arquivo de configuração não encontrado: {path}") from exc
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"Não foi possível ler a configuração {path}: {exc}") from exc

    assistant = _section(raw, "assistant")
    audio = _section(raw, "audio")
    voice = _section(raw, "voice")
    security = _section(raw, "security")
    ai = _section(raw, "ai")
    paths = _section(raw, "paths")
    logging = _section(raw, "logging")

    protected_paths = security.get("protected_paths")
    if not isinstance(protected_paths, list) or not all(
        isinstance(item, str) for item in protected_paths
    ):
        raise ConfigError("[security].protected_paths precisa ser uma lista de textos.")

    settings = Settings(
        config_path=path,
        project_root=default_root,
        assistant=AssistantSettings(
            name=_string(assistant, "name", "assistant"),
            language=_string(assistant, "language", "assistant"),
            wake_word=_string(assistant, "wake_word", "assistant"),
        ),
        audio=AudioSettings(
            input_device=_integer(audio, "input_device", "audio"),
            output_device=_integer(audio, "output_device", "audio"),
            sample_rate=_integer(audio, "sample_rate", "audio"),
            channels=_integer(audio, "channels", "audio"),
            wake_threshold=_number(audio, "wake_threshold", "audio"),
            vad_threshold=_number(audio, "vad_threshold", "audio"),
            silence_seconds=_number(audio, "silence_seconds", "audio"),
            conversation_seconds=_number(audio, "conversation_seconds", "audio"),
            max_utterance_seconds=_number(audio, "max_utterance_seconds", "audio"),
            output_volume=_number(audio, "output_volume", "audio"),
            speech_rate=_number(audio, "speech_rate", "audio"),
        ),
        voice=VoiceSettings(
            activation_mode=_string(voice, "activation_mode", "voice"),
            wake_model_path=_string(voice, "wake_model_path", "voice"),
            wake_model_threshold=_number(voice, "wake_model_threshold", "voice"),
            wake_assets_dir=_string(voice, "wake_assets_dir", "voice"),
            activation_hotkey=_string(voice, "activation_hotkey", "voice"),
            interrupt_hotkey=_string(voice, "interrupt_hotkey", "voice"),
            whisper_model=_string(voice, "whisper_model", "voice"),
            whisper_model_path=_string(voice, "whisper_model_path", "voice"),
            whisper_cpu_threads=_integer(voice, "whisper_cpu_threads", "voice"),
            vad_model_path=_string(voice, "vad_model_path", "voice"),
            piper_voice_path=_string(voice, "piper_voice_path", "voice"),
            noise_reduction=_boolean(voice, "noise_reduction", "voice"),
        ),
        security=SecuritySettings(
            default_policy=_string(security, "default_policy", "security"),
            pin_hash=_string(security, "pin_hash", "security"),
            require_speaker_verification=_boolean(
                security, "require_speaker_verification", "security"
            ),
            speaker_model_path=_string(security, "speaker_model_path", "security"),
            speaker_profile_path=_string(security, "speaker_profile_path", "security"),
            speaker_threshold=_number(security, "speaker_threshold", "security"),
            emergency_stop_hotkey=_string(security, "emergency_stop_hotkey", "security"),
            protected_paths=tuple(protected_paths),
        ),
        ai=AISettings(
            provider=_string(ai, "provider", "ai"),
            base_url=_string(ai, "base_url", "ai"),
            model=_string(ai, "model", "ai"),
            allow_network=_boolean(ai, "allow_network", "ai"),
        ),
        paths=PathsSettings(
            data_dir=_string(paths, "data_dir", "paths"),
            models_dir=_string(paths, "models_dir", "paths"),
            voice_profile_dir=_string(paths, "voice_profile_dir", "paths"),
            logs_dir=_string(paths, "logs_dir", "paths"),
            memory_db=_string(paths, "memory_db", "paths"),
        ),
        logging=LoggingSettings(
            level=_string(logging, "level", "logging"),
            max_bytes=_integer(logging, "max_bytes", "logging"),
            backup_count=_integer(logging, "backup_count", "logging"),
        ),
    )
    _validate(settings)
    return settings
