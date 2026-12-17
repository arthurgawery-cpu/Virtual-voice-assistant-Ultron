"""Configuração de logs rotativos locais."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from ultron.config import Settings
from ultron.paths import get_runtime_paths, prepare_runtime_directories


def configure_logging(settings: Settings) -> logging.Logger:
    """Configura logs no diretório privado data/logs."""

    paths = prepare_runtime_directories(settings)
    logger = logging.getLogger("ultron")
    logger.setLevel(settings.logging.level.upper())
    logger.propagate = False

    if logger.handlers:
        return logger

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler = RotatingFileHandler(
        get_runtime_paths(settings).logs_dir / "ultron.log",
        maxBytes=settings.logging.max_bytes,
        backupCount=settings.logging.backup_count,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    return logger
