"""Integração opt-in de inicialização automática no Linux desktop."""

from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path


def _desktop_file() -> Path:
    return Path.home() / ".config" / "autostart" / "ultron.desktop"


def manage_autostart(action: str) -> int:
    if sys.platform != "linux":
        print("Autostart automático desta versão está implementado para Linux desktop.")
        return 1
    target = _desktop_file()
    if action == "status":
        print("Ativo." if target.is_file() else "Desativado.")
        return 0
    if action == "disable":
        target.unlink(missing_ok=True)
        print("Inicialização automática desativada.")
        return 0
    if action != "enable":
        print("Ação de autostart desconhecida.")
        return 2
    executable = shlex.quote(sys.executable)
    command = f"{executable} -m ultron desktop"
    target.parent.mkdir(parents=True, exist_ok=True)
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Ultron\n"
        "Comment=Assistente pessoal local\n"
        f"Exec={command}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )
    temporary = target.with_suffix(".tmp")
    temporary.write_text(content, encoding="utf-8")
    os.chmod(temporary, 0o600)
    os.replace(temporary, target)
    print(f"Inicialização automática ativada: {target}")
    return 0
