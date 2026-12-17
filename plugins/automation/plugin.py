"""Plugin de gestão de rotinas; scheduler separado executa apenas ações validadas."""
from __future__ import annotations

from typing import Any

from ultron.plugins import PluginContext
from ultron.routines import (
    RoutineError, create_routine, delete_routine, list_routines,
    run_routine, set_routine_enabled,
)


class Plugin:
    def execute(self, command: str, parameters: dict[str, Any], context: PluginContext) -> dict[str, Any]:
        settings = context.settings
        try:
            if command == "automation.routine_create":
                routine_id = create_routine(
                    settings, str(parameters["name"]), str(parameters["trigger"]),
                    str(parameters["steps_json"]), parameters.get("interval_minutes"),
                    parameters.get("time"),
                )
                return {"ok": True, "message": f"Rotina criada e desativada por padrão. ID: {routine_id}"}
            if command == "automation.routine_list":
                items = list_routines(settings)
                compact = [{"id": item["id"], "name": item["name"], "trigger": item["trigger"], "enabled": item["enabled"], "steps": len(item["steps"])} for item in items]
                return {"ok": True, "message": f"{len(items)} rotina(s).", "routines": compact}
            routine_id = str(parameters["id"])
            if command == "automation.routine_enable":
                changed = set_routine_enabled(settings, routine_id, True)
                return {"ok": changed, "message": "Rotina ativada." if changed else "Rotina não encontrada."}
            if command == "automation.routine_disable":
                changed = set_routine_enabled(settings, routine_id, False)
                return {"ok": changed, "message": "Rotina desativada." if changed else "Rotina não encontrada."}
            if command == "automation.routine_run":
                return run_routine(settings, context.memory, routine_id)
            if command == "automation.routine_delete":
                changed = delete_routine(settings, routine_id)
                return {"ok": changed, "message": "Rotina removida." if changed else "Rotina não encontrada."}
        except (RoutineError, OSError, ValueError) as exc:
            return {"ok": False, "message": str(exc)}
        return {"ok": False, "message": f"Comando desconhecido: {command}"}
