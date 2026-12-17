"""Controle de janelas por wmctrl; não executa comandos arbitrários."""
from __future__ import annotations

import re
import shutil
import subprocess
from typing import Any

from ultron.plugins import PluginContext


class Plugin:
    @staticmethod
    def _wmctrl() -> str:
        executable = shutil.which("wmctrl")
        if executable is None:
            raise RuntimeError("wmctrl não encontrado. Instale com: sudo apt install wmctrl")
        return executable

    @staticmethod
    def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(args, capture_output=True, text=True, timeout=8, check=False)

    def execute(self, command: str, parameters: dict[str, Any], context: PluginContext) -> dict[str, Any]:
        if command == "windows.list":
            result = self._run([self._wmctrl(), "-lG"])
            if result.returncode:
                return {"ok": False, "message": result.stderr.strip() or "Não foi possível listar janelas."}
            items = []
            for line in result.stdout.splitlines():
                parts = line.split(None, 7)
                if len(parts) >= 8:
                    items.append({"id": parts[0], "desktop": parts[1], "x": parts[2], "y": parts[3], "width": parts[4], "height": parts[5], "title": parts[7]})
            return {"ok": True, "message": f"{len(items)} janela(s) encontrada(s).", "windows": items[:100]}

        window_id = str(parameters.get("window_id", ""))
        if not re.fullmatch(r"0x[0-9a-fA-F]{1,16}", window_id):
            raise ValueError("ID de janela inválido. Consulte windows.list.")
        base = [self._wmctrl()]
        commands = {
            "windows.focus": ["-ia", window_id],
            "windows.minimize": ["-ir", window_id, "-b", "add,hidden"],
            "windows.restore": ["-ir", window_id, "-b", "remove,hidden"],
            "windows.maximize": ["-ir", window_id, "-b", "add,maximized_vert,maximized_horz"],
            "windows.unmaximize": ["-ir", window_id, "-b", "remove,maximized_vert,maximized_horz"],
            "windows.close": ["-ic", window_id],
        }
        if command == "windows.move_resize":
            args = ["-ir", window_id, "-e", f"0,{int(parameters['x'])},{int(parameters['y'])},{int(parameters['width'])},{int(parameters['height'])}"]
        elif command in commands:
            args = commands[command]
        else:
            return {"ok": False, "message": f"Comando desconhecido: {command}"}
        result = self._run(base + args)
        if result.returncode:
            return {"ok": False, "message": result.stderr.strip() or "O gerenciador de janelas recusou a operação."}
        return {"ok": True, "message": f"Operação concluída: {command}."}
