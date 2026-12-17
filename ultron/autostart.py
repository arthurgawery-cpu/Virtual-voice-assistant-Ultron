"""Integração opt-in de autostart gráfico e serviço de notificações no Linux."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from ultron.config import Settings


def _desktop_file() -> Path:
    return Path.home() / ".config" / "autostart" / "ultron.desktop"


def _desktop_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    return f'"{escaped}"'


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
    executable = _desktop_quote(sys.executable)
    command = f"{executable} -m ultron desktop"
    target.parent.mkdir(parents=True, exist_ok=True)
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Ultron\n"
        "Comment=Assistente pessoal local\n"
        f"TryExec={executable}\n"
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


def _systemd_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    return f'"{escaped}"'


def manage_service(action: str, settings: Settings) -> int:
    """Instala ou remove um serviço systemd --user para lembretes e rotinas."""
    if sys.platform != "linux":
        print("O serviço em segundo plano desta versão requer Linux com systemd --user.")
        return 1
    systemctl = shutil.which("systemctl")
    if systemctl is None:
        print("systemctl não encontrado.")
        return 1
    target = Path.home() / ".config" / "systemd" / "user" / "ultron.service"

    def run(arguments: list[str]) -> bool:
        result = subprocess.run(
            [systemctl, "--user", *arguments],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        if result.returncode:
            print(result.stderr.strip() or result.stdout.strip() or "systemctl falhou.")
            return False
        return True

    if action == "status":
        active_result = subprocess.run(
            [systemctl, "--user", "is-active", "ultron.service"],
            capture_output=True,
            text=True,
            check=False,
        )
        enabled_result = subprocess.run(
            [systemctl, "--user", "is-enabled", "ultron.service"],
            capture_output=True,
            text=True,
            check=False,
        )
        print(
            f"Serviço: {active_result.stdout.strip() or 'inactive'} | "
            f"Inicialização: {enabled_result.stdout.strip() or 'disabled'}"
        )
        print(f"Unidade: {target}")
        return 0
    if action == "uninstall":
        run(["disable", "--now", "ultron.service"])
        target.unlink(missing_ok=True)
        run(["daemon-reload"])
        print("Serviço de lembretes/rotinas removido.")
        return 0
    if action != "install":
        print("Ação desconhecida.")
        return 2

    content = (
        "[Unit]\n"
        "Description=Ultron background reminders and routines\n"
        "After=graphical-session.target\n"
        "[Service]\n"
        "Type=simple\n"
        f"WorkingDirectory={_systemd_quote(str(settings.project_root))}\n"
        f"ExecStart={_systemd_quote(sys.executable)} -m ultron.daemon "
        f"--config {_systemd_quote(str(settings.config_path))}\n"
        "Restart=on-failure\n"
        "RestartSec=5\n"
        "Environment=PYTHONUNBUFFERED=1\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(content, encoding="utf-8")
    os.chmod(temporary, 0o600)
    os.replace(temporary, target)
    if not run(["daemon-reload"]):
        return 1
    if not run(["enable", "--now", "ultron.service"]):
        return 1
    print(f"Serviço instalado e iniciado: {target}")
    print("Lembretes e rotinas serão processados enquanto a sessão Linux do usuário estiver ativa.")
    return 0
