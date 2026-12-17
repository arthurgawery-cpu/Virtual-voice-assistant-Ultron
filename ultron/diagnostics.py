"""Verificações locais de ambiente, áudio, armazenamento e Ollama."""

from __future__ import annotations

import importlib.util
import json
import os
import platform
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from ultron import __version__
from ultron.config import Settings

Status = Literal["ok", "warning", "info", "error"]


@dataclass(frozen=True, slots=True)
class DiagnosticResult:
    name: str
    status: Status
    message: str


def _cpu_name() -> str:
    cpu_info = Path("/proc/cpuinfo")
    if cpu_info.exists():
        try:
            for line in cpu_info.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.lower().startswith("model name"):
                    return line.split(":", maxsplit=1)[-1].strip()
        except OSError:
            pass
    return platform.processor() or platform.machine() or "Não identificado"


def _memory_bytes() -> int | None:
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        try:
            for line in meminfo.read_text(encoding="ascii").splitlines():
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) * 1024
        except (OSError, ValueError, IndexError):
            pass
    try:
        page_size = os.sysconf("SC_PAGE_SIZE")
        page_count = os.sysconf("SC_PHYS_PAGES")
        return int(page_size * page_count)
    except (AttributeError, OSError, ValueError):
        return None


def _format_bytes(amount: int) -> str:
    value = float(amount)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def _loopback_url(url: str) -> bool:
    host = urlparse(url).hostname
    return host in {"localhost", "127.0.0.1", "::1"}


def _check_microphone(settings: Settings) -> DiagnosticResult:
    if importlib.util.find_spec("sounddevice") is None:
        return DiagnosticResult(
            "Microfone",
            "warning",
            "sounddevice não está instalado. Instale o extra de áudio com: "
            "python -m pip install -e '.[audio]'.",
        )

    try:
        import sounddevice as sd

        devices = sd.query_devices()
        input_devices = [
            (index, device)
            for index, device in enumerate(devices)
            if int(device.get("max_input_channels", 0)) > 0
        ]
        if not input_devices:
            return DiagnosticResult(
                "Microfone",
                "warning",
                "PortAudio foi carregado, mas nenhum dispositivo de entrada foi encontrado.",
            )

        selected = settings.audio.input_device
        if selected >= 0:
            try:
                device = sd.query_devices(selected, "input")
            except (ValueError, sd.PortAudioError) as exc:
                return DiagnosticResult(
                    "Microfone",
                    "warning",
                    f"O dispositivo configurado ({selected}) não está disponível: {exc}",
                )
            label = f"{device.get('name', 'Dispositivo')} (índice {selected})"
        else:
            default_input = sd.default.device[0]
            if default_input is None or int(default_input) < 0:
                return DiagnosticResult(
                    "Microfone",
                    "warning",
                    "Há entradas de áudio, mas o sistema não definiu um microfone padrão.",
                )
            device = sd.query_devices(int(default_input), "input")
            label = f"{device.get('name', 'Dispositivo')} (padrão, índice {default_input})"

        return DiagnosticResult(
            "Microfone",
            "ok",
            f"Dispositivo de entrada detectado: {label}. Nenhum áudio foi gravado.",
        )
    except Exception as exc:
        return DiagnosticResult(
            "Microfone",
            "warning",
            f"Não foi possível consultar o áudio: {type(exc).__name__}: {exc}",
        )


def _check_ollama(settings: Settings) -> DiagnosticResult:
    if settings.ai.provider == "none":
        return DiagnosticResult(
            "Ollama",
            "info",
            "Integração de IA local desativada na configuração.",
        )

    if not _loopback_url(settings.ai.base_url):
        return DiagnosticResult(
            "Ollama",
            "info",
            "Consulta ignorada: o endereço configurado não é loopback. "
            "O diagnóstico não acessa serviços remotos.",
        )

    endpoint = settings.ai.base_url.rstrip("/") + "/api/tags"
    request = urllib.request.Request(endpoint, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=0.8) as response:
            payload = json.loads(response.read().decode("utf-8"))
        models = payload.get("models", []) if isinstance(payload, dict) else []
        count = len(models) if isinstance(models, list) else 0
        return DiagnosticResult(
            "Ollama",
            "ok",
            f"Serviço local disponível; {count} modelo(s) listado(s).",
        )
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return DiagnosticResult(
            "Ollama",
            "info",
            f"Serviço local não detectado em {endpoint}. Isso é opcional nesta etapa ({exc}).",
        )


def run_diagnostics(settings: Settings) -> list[DiagnosticResult]:
    """Executa verificações sem gravar áudio e sem acessar a internet."""

    results: list[DiagnosticResult] = []
    version_parts = tuple(int(part) for part in platform.python_version_tuple())
    python_ok = version_parts >= (3, 12, 0)
    results.append(
        DiagnosticResult(
            "Python",
            "ok" if python_ok else "error",
            f"{platform.python_version()} — requisito: Python 3.12 ou superior.",
        )
    )
    results.append(
        DiagnosticResult(
            "Sistema",
            "ok",
            f"{platform.system()} {platform.release()} ({platform.machine()}).",
        )
    )
    results.append(
        DiagnosticResult(
            "CPU",
            "ok",
            f"{_cpu_name()} — {os.cpu_count() or 'N/A'} núcleo(s) lógico(s).",
        )
    )

    memory = _memory_bytes()
    results.append(
        DiagnosticResult(
            "Memória RAM",
            "ok" if memory is not None else "info",
            _format_bytes(memory) if memory is not None else "Não foi possível detectar a memória.",
        )
    )

    try:
        if hasattr(os, "statvfs"):
            usage = os.statvfs(settings.project_root)
            free = usage.f_bavail * usage.f_frsize
            results.append(
                DiagnosticResult(
                    "Armazenamento",
                    "ok",
                    f"{_format_bytes(free)} livres no volume do projeto.",
                )
            )
        else:
            results.append(
                DiagnosticResult(
                    "Armazenamento",
                    "info",
                    "Consulta detalhada não disponível nesta plataforma.",
                )
            )
    except OSError as exc:
        results.append(
            DiagnosticResult("Armazenamento", "warning", f"Consulta indisponível: {exc}")
        )

    results.append(_check_microphone(settings))
    results.append(_check_ollama(settings))

    configured_models = (
        ("Silero VAD", settings.voice.vad_model_path),
        ("Whisper STT", settings.voice.whisper_model_path + "/model.bin"),
        ("Piper TTS", settings.voice.piper_voice_path),
    )
    for label, configured_path in configured_models:
        candidate = Path(configured_path).expanduser()
        model_path = (
            candidate.resolve()
            if candidate.is_absolute()
            else (settings.project_root / candidate).resolve()
        )
        results.append(
            DiagnosticResult(
                f"Modelo: {label}",
                "ok" if model_path.is_file() else "info",
                (
                    f"Encontrado em {model_path}."
                    if model_path.is_file()
                    else (
                        f"Ausente em {model_path}; baixe com "
                        "o comando correspondente em 'ultron models'."
                    )
                ),
            )
        )

    wake_path = Path(settings.voice.wake_model_path).expanduser()
    if not wake_path.is_absolute():
        wake_path = (settings.project_root / wake_path).resolve()
    if settings.voice.activation_mode == "wakeword":
        results.append(
            DiagnosticResult(
                "Wake word personalizado",
                "ok" if wake_path.is_file() else "warning",
                (
                    f"Classificador encontrado em {wake_path}."
                    if wake_path.is_file()
                    else (
                        f"Classificador não encontrado em {wake_path}; "
                        "o atalho continuará disponível."
                    )
                ),
            )
        )
    else:
        results.append(
            DiagnosticResult(
                "Wake word personalizado",
                "info",
                "Desativado; o atalho de teclado é o modo de ativação configurado.",
            )
        )
    results.append(
        DiagnosticResult("Ultron", "ok", f"Versão {__version__}; diagnóstico concluído.")
    )
    return results


def diagnostics_as_json(results: list[DiagnosticResult]) -> str:
    return json.dumps([asdict(result) for result in results], ensure_ascii=False, indent=2)
