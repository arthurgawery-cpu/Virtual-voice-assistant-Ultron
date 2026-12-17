"""Download explícito e verificável dos modelos locais de voz."""

from __future__ import annotations

import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from ultron.config import Settings
from ultron.paths import get_runtime_paths

SILERO_MODEL_URL = (
    "https://raw.githubusercontent.com/snakers4/silero-vad/"
    "446da2ad95fc90d67a3b12e12ea3f5410b9b3ec4/"
    "src/silero_vad/data/silero_vad.onnx"
)
PIPER_MANIFEST_URL = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/voices.json?download=true"
)
PIPER_REPOSITORY = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
_ALLOWED_PIPER_VOICES = {"pt_BR-cadu-medium", "pt_BR-jeff-medium"}


def _download_verified(
    url: str,
    destination: Path,
    expected_size: int | None = None,
    expected_md5: str | None = None,
    maximum_size: int = 2_000_000_000,
) -> Path:
    """Baixa em arquivo temporário e só publica após validar tamanho/hash."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    digest = hashlib.md5(usedforsecurity=False)
    received = 0
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Ultron-Local-Voice-Assistant/0.2.0"},
    )
    try:
        with (
            urllib.request.urlopen(request, timeout=45) as response,
            temporary.open("wb") as output,
        ):
            while chunk := response.read(1024 * 1024):
                received += len(chunk)
                if received > maximum_size:
                    raise RuntimeError("O arquivo excedeu o limite de tamanho permitido.")
                output.write(chunk)
                digest.update(chunk)
        if expected_size is not None and received != expected_size:
            raise RuntimeError(
                f"Tamanho inválido para {destination.name}: "
                f"esperado {expected_size}, recebido {received}."
            )
        if expected_md5 and digest.hexdigest().lower() != expected_md5.lower():
            raise RuntimeError(f"Hash MD5 inválido para {destination.name}; arquivo descartado.")
        if received == 0:
            raise RuntimeError(f"O servidor retornou um arquivo vazio: {url}")
        os.replace(temporary, destination)
        return destination
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _resolve_configured_path(settings: Settings, value: str) -> Path:
    configured = Path(value).expanduser()
    if configured.is_absolute():
        return configured.resolve()
    return (settings.project_root / configured).resolve()


def download_silero_vad(settings: Settings) -> str:
    """Baixa o modelo Silero ONNX de um commit fixado do repositório oficial."""
    target = _resolve_configured_path(settings, settings.voice.vad_model_path)
    if target.is_file() and target.stat().st_size > 1_000_000:
        return f"Modelo Silero já existe: {target}"
    result = _download_verified(SILERO_MODEL_URL, target, maximum_size=10_000_000)
    if result.stat().st_size < 1_000_000:
        result.unlink(missing_ok=True)
        raise RuntimeError("O modelo baixado é menor que o tamanho mínimo esperado.")
    return f"Modelo Silero VAD instalado: {result} ({result.stat().st_size:,} bytes)."


def download_whisper_model(settings: Settings, size: str = "tiny") -> str:
    """Baixa um snapshot do faster-whisper via Hugging Face Hub."""
    if size not in {"tiny", "base", "small"}:
        raise ValueError("Tamanho inválido. Escolha tiny, base ou small.")
    try:
        from huggingface_hub import snapshot_download
    except ImportError as exc:
        raise RuntimeError(
            "huggingface-hub ausente. Instale com: python -m pip install -e '.[stt]'."
        ) from exc
    if size == settings.voice.whisper_model:
        target = _resolve_configured_path(settings, settings.voice.whisper_model_path)
    else:
        target = get_runtime_paths(settings).models_dir / "whisper" / size
    target.mkdir(parents=True, exist_ok=True)
    snapshot_download(
        repo_id=f"Systran/faster-whisper-{size}",
        local_dir=str(target),
        allow_patterns=["*.json", "*.bin", "*.txt", "*.model", "*.vocab"],
        max_workers=2,
    )
    if not (target / "model.bin").is_file():
        raise RuntimeError(f"Download não contém model.bin: {target}")
    return f"Modelo Whisper {size} instalado localmente em {target}."


def download_piper_voice(settings: Settings, voice_name: str) -> str:
    """Baixa voz pt-BR aprovada pela lista oficial e verifica cada arquivo pelo manifesto."""
    if voice_name not in _ALLOWED_PIPER_VOICES:
        raise ValueError(f"Voz não permitida nesta versão: {voice_name}")
    request = urllib.request.Request(
        PIPER_MANIFEST_URL,
        headers={"User-Agent": "Ultron-Local-Voice-Assistant/0.2.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            manifest = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(
            f"Não foi possível consultar o manifesto oficial de vozes: {exc}"
        ) from exc

    voice_data = manifest.get(voice_name)
    if not isinstance(voice_data, dict):
        raise RuntimeError(f"A voz {voice_name} não aparece no manifesto oficial atual.")
    files = voice_data.get("files")
    if not isinstance(files, dict):
        raise RuntimeError("O manifesto da voz não contém a lista de arquivos.")

    configured_voice = _resolve_configured_path(settings, settings.voice.piper_voice_path)
    if configured_voice.name == f"{voice_name}.onnx":
        voice_dir = configured_voice.parent
    else:
        voice_dir = get_runtime_paths(settings).models_dir / "piper" / voice_name
    downloaded: dict[str, Path] = {}
    for remote_path, metadata in files.items():
        filename = Path(remote_path).name
        if filename not in {f"{voice_name}.onnx", f"{voice_name}.onnx.json", "MODEL_CARD"}:
            continue
        if not isinstance(metadata, dict):
            raise RuntimeError(f"Metadados inválidos para {remote_path}.")
        expected_size = metadata.get("size_bytes")
        expected_md5 = metadata.get("md5_digest")
        if not isinstance(expected_size, int) or not isinstance(expected_md5, str):
            raise RuntimeError(f"Manifesto sem tamanho/hash para {remote_path}.")
        encoded_path = urllib.parse.quote(remote_path, safe="/")
        url = f"{PIPER_REPOSITORY}{encoded_path}?download=true"
        destination = voice_dir / filename
        _download_verified(
            url,
            destination,
            expected_size=expected_size,
            expected_md5=expected_md5,
            maximum_size=150_000_000,
        )
        downloaded[filename] = destination

    required = {f"{voice_name}.onnx", f"{voice_name}.onnx.json", "MODEL_CARD"}
    if not required.issubset(downloaded):
        missing = sorted(required - set(downloaded))
        raise RuntimeError(
            f"Arquivos essenciais ausentes no manifesto: {missing}"
        )
    card = downloaded["MODEL_CARD"].read_text(encoding="utf-8", errors="replace").casefold()
    if "rdh" not in card or "lessac" in card:
        raise RuntimeError(
            "A cadeia de treinamento da voz não corresponde à licença permissiva esperada. "
            "Nenhum caminho de voz foi ativado; consulte o MODEL_CARD antes de usar."
        )
    return (
        f"Voz Piper instalada e verificada: {downloaded[f'{voice_name}.onnx']}\\n"
        f"MODEL_CARD preservado em: {downloaded['MODEL_CARD']}"
    )


def prepare_wakeword_assets(settings: Settings) -> str:
    """Baixa somente os dois recursos ONNX usados no pré-processamento openWakeWord.

    Não usa download_models(model_names=[]), pois a implementação oficial interpreta
    uma lista vazia como solicitação para baixar todos os classificadores prontos.
    """
    target = _resolve_configured_path(settings, settings.voice.wake_assets_dir)
    assets = {
        "melspectrogram.onnx": (
            "https://github.com/dscripka/openWakeWord/releases/download/"
            "v0.5.1/melspectrogram.onnx",
            1_087_958,
        ),
        "embedding_model.onnx": (
            "https://github.com/dscripka/openWakeWord/releases/download/"
            "v0.5.1/embedding_model.onnx",
            1_326_578,
        ),
    }
    for filename, (url, expected_size) in assets.items():
        destination = target / filename
        if destination.is_file():
            if destination.stat().st_size == expected_size:
                continue
            destination.unlink()
        downloaded = _download_verified(
            url,
            destination,
            expected_size=expected_size,
            maximum_size=25_000_000,
        )
        if downloaded.stat().st_size <= 1_000:
            downloaded.unlink(missing_ok=True)
            raise RuntimeError(f"Recurso ONNX auxiliar inválido: {filename}")
    return (
        f"Recursos auxiliares ONNX preparados em {target}. "
        "Nenhum classificador de wake word foi baixado. "
        "Treine seu classificador 'Ultron' e copie-o para data/models/wakeword/ultron.onnx."
    )
