"""Daemon de lembretes e rotinas, independente da interface e do pipeline de voz."""
from __future__ import annotations

import argparse
import logging
import shutil
import subprocess
import time
from collections.abc import Sequence

from ultron.config import ConfigError, load_settings
from ultron.logging_setup import configure_logging
from ultron.memory import MemoryStore
from ultron.paths import get_runtime_paths, prepare_runtime_directories
from ultron.routines import run_due_routines


def deliver_due_reminders(memory: MemoryStore) -> int:
    notify = shutil.which("notify-send")
    if notify is None:
        logging.getLogger("ultron.daemon").warning("notify-send não está instalado; lembretes permanecem pendentes.")
        return 0
    delivered = 0
    for reminder in memory.due_reminders():
        result = subprocess.run(
            [notify, "-a", "Ultron", "Lembrete", str(reminder["message"])],
            capture_output=True, text=True, timeout=8, check=False,
        )
        if result.returncode == 0 and memory.complete_reminder(int(reminder["id"])):
            delivered += 1
    return delivered


def run_daemon(config_path: str | None = None) -> int:
    settings = load_settings(config_path)
    if __import__("sys").platform != "linux":
        raise RuntimeError("O serviço de notificações desta versão requer Linux desktop.")
    paths = prepare_runtime_directories(settings)
    configure_logging(settings)
    memory = MemoryStore(get_runtime_paths(settings).memory_db)
    logger = logging.getLogger("ultron.daemon")
    logger.info("Daemon iniciado; SQLite: %s", paths.memory_db)
    try:
        while True:
            try:
                reminders = deliver_due_reminders(memory)
                routines = run_due_routines(settings, memory)
                if reminders or routines:
                    logger.info("Entregas: %d lembretes; %d rotinas", reminders, len(routines))
            except Exception:
                logger.exception("Falha em um ciclo do daemon; tentando novamente.")
            time.sleep(5)
    except KeyboardInterrupt:
        logger.info("Daemon encerrado.")
        return 130


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ultron-daemon")
    parser.add_argument("--config", default=None)
    args = parser.parse_args(argv)
    try:
        return run_daemon(args.config)
    except (ConfigError, RuntimeError, OSError) as exc:
        print(f"Não foi possível iniciar o serviço: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
