"""Pesquisa externa sob confirmação, sem URLs arbitrárias fornecidas pelo modelo."""
from __future__ import annotations

import shutil
import subprocess
from typing import Any
from urllib.parse import quote_plus

from ultron.plugins import PluginContext


class Plugin:
    def execute(self, command: str, parameters: dict[str, Any], context: PluginContext) -> dict[str, Any]:
        if command != "browser.search":
            return {"ok": False, "message": f"Comando desconhecido: {command}"}
        query = str(parameters["query"]).strip()
        if not query:
            return {"ok": False, "message": "Consulta vazia."}
        opener = shutil.which("xdg-open")
        if opener is None:
            return {"ok": False, "message": "xdg-open não encontrado neste desktop."}
        url = f"https://duckduckgo.com/?q={quote_plus(query)}"
        try:
            subprocess.Popen(
                [opener, url],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as exc:
            return {"ok": False, "message": f"Não foi possível abrir o navegador: {exc}"}
        return {
            "ok": True,
            "message": "Pesquisa aberta no navegador padrão. O resultado depende da internet.",
        }
