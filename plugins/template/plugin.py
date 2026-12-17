from __future__ import annotations

from typing import Any

from ultron.plugins import PluginContext


class Plugin:
    def execute(self, command: str, parameters: dict[str, Any], context: PluginContext) -> dict[str, Any]:
        if command == "my_plugin.hello":
            return {"ok":True,"message":f"Olá, {parameters.get('name','amigo')}!"}
        return {"ok":False,"message":f"Comando desconhecido: {command}"}
