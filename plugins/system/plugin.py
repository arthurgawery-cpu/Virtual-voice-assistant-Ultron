from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ultron.plugins import PluginContext


class Plugin:
    def execute(self, command: str, parameters: dict[str, Any], context: PluginContext) -> dict[str, Any]:
        if command == "system.status":
            cpu = "não disponível"
            ram = "não disponível"
            try:
                import psutil
                cpu = f"{psutil.cpu_percent(interval=0.15):.0f}%"
                value = psutil.virtual_memory()
                ram = f"{value.percent:.0f}% usado"
            except ImportError:
                pass
            return {"ok": True, "message": f"{platform.system()} {platform.release()}; CPU {cpu}; RAM {ram}; {os.cpu_count() or 0} núcleos lógicos."}
        if command == "system.set_volume":
            value = int(parameters["percent"])
            if not 0 <= value <= 100:
                return {"ok": False, "message": "Volume precisa estar entre 0 e 100."}
            pactl = shutil.which("pactl")
            if pactl is None:
                return {"ok": False, "message": "pactl não encontrado; instale PulseAudio/PipeWire utilities."}
            result = subprocess.run([pactl, "set-sink-volume", "@DEFAULT_SINK@", f"{value}%"], capture_output=True, text=True, timeout=5, check=False)
            if result.returncode:
                return {"ok": False, "message": result.stderr.strip() or "Falha ao alterar volume."}
            return {"ok": True, "message": f"Volume definido para {value}%."}
        if command == "system.open_app":
            app = str(parameters["app"])
            opener = shutil.which("xdg-open")
            if app in {"browser", "files"}:
                if opener is None:
                    return {"ok": False, "message": "xdg-open não encontrado."}
                target = "https://www.google.com" if app == "browser" else str(Path.home())
                args = [opener, target]
            elif app == "code":
                executable = shutil.which("code")
                if executable is None:
                    return {"ok": False, "message": "VS Code não encontrado no PATH."}
                args = [executable]
            elif app == "terminal":
                executable = next((shutil.which(name) for name in ("x-terminal-emulator", "gnome-terminal", "xfce4-terminal") if shutil.which(name)), None)
                if executable is None:
                    return {"ok": False, "message": "Terminal gráfico permitido não encontrado."}
                args = [executable]
            else:
                return {"ok": False, "message": "Aplicativo não permitido."}
            subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return {"ok": True, "message": f"Aplicativo iniciado: {app}."}
        return {"ok": False, "message": f"Comando desconhecido: {command}"}
