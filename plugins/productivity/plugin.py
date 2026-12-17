from __future__ import annotations

from datetime import datetime
from typing import Any

from ultron.plugins import PluginContext


class Plugin:
    def execute(self, command: str, parameters: dict[str, Any], context: PluginContext) -> dict[str, Any]:
        memory = context.memory
        if command == "productivity.note_add":
            item_id = memory.add_note(str(parameters["title"]),str(parameters["content"]))
            return {"ok":True,"message":f"Nota salva com ID {item_id}."}
        if command == "productivity.note_list":
            items = memory.list_notes(str(parameters.get("query","")))
            return {"ok":True,"message":f"{len(items)} nota(s).","notes":[{"id":i["id"],"title":i["title"],"content":str(i["content"])[:400]} for i in items[:50]]}
        if command == "productivity.note_delete":
            done = memory.delete_note(int(parameters["id"]))
            return {"ok":done,"message":"Nota removida." if done else "Nota não encontrada."}
        if command == "productivity.task_add":
            due = parameters.get("due_at")
            if due:
                datetime.fromisoformat(str(due))
            item_id = memory.add_task(str(parameters["title"]),str(due) if due else None)
            return {"ok":True,"message":f"Tarefa criada com ID {item_id}."}
        if command == "productivity.task_list":
            items = memory.list_tasks()
            return {"ok":True,"message":f"{len(items)} tarefa(s) pendente(s).","tasks":items[:100]}
        if command == "productivity.task_complete":
            done = memory.complete_task(int(parameters["id"]))
            return {"ok":done,"message":"Tarefa concluída." if done else "Tarefa não encontrada."}
        if command == "productivity.reminder_add":
            when = datetime.fromisoformat(str(parameters["remind_at"]))
            if when.tzinfo is None:
                return {"ok":False,"message":"Informe fuso, por exemplo -03:00."}
            item_id = memory.add_reminder(str(parameters["message"]),when.astimezone().isoformat())
            return {"ok":True,"message":f"Lembrete criado com ID {item_id}."}
        if command == "productivity.reminder_list":
            items = memory.list_reminders()
            return {"ok":True,"message":f"{len(items)} lembrete(s).","reminders":items[:100]}
        if command == "productivity.reminder_complete":
            done = memory.complete_reminder(int(parameters["id"]))
            return {"ok":done,"message":"Lembrete concluído." if done else "Lembrete não encontrado."}
        return {"ok":False,"message":f"Comando desconhecido: {command}"}
