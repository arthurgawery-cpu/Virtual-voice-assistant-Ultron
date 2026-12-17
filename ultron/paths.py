"""Resolução dos caminhos locais e preparação do espaço de dados."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ultron.config import Settings


@dataclass(frozen=True, slots=True)
class RuntimePaths:
    data_dir: Path
    models_dir: Path
    voice_profile_dir: Path
    logs_dir: Path
    memory_db: Path


def _resolve(root: Path, configured: str) -> Path:
    expanded = Path(configured).expanduser()
    if expanded.is_absolute():
        return expanded.resolve()
    return (root / expanded).resolve()


def get_runtime_paths(
    settings: Settings,
    project_root: str | Path | None = None,
) -> RuntimePaths:
    """Resolve todos os caminhos sem criar arquivos ou diretórios."""

    root = Path(project_root).expanduser().resolve() if project_root else settings.project_root
    return RuntimePaths(
        data_dir=_resolve(root, settings.paths.data_dir),
        models_dir=_resolve(root, settings.paths.models_dir),
        voice_profile_dir=_resolve(root, settings.paths.voice_profile_dir),
        logs_dir=_resolve(root, settings.paths.logs_dir),
        memory_db=_resolve(root, settings.paths.memory_db),
    )


def prepare_runtime_directories(
    settings: Settings,
    project_root: str | Path | None = None,
) -> RuntimePaths:
    """Cria somente os diretórios locais necessários ao funcionamento."""

    paths = get_runtime_paths(settings, project_root)
    directories = (
        paths.data_dir,
        paths.models_dir,
        paths.voice_profile_dir,
        paths.logs_dir,
        paths.memory_db.parent,
    )
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)
    return paths
