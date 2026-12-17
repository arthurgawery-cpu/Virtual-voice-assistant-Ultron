from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from ultron.plugins import PluginContext


class Plugin:
    def execute(self, command: str, parameters: dict[str, Any], context: PluginContext) -> dict[str, Any]:
        security = context.security
        try:
            if command == "files.list":
                folder = security.safe_user_path(str(parameters.get("path", ".")), allow_missing=False)
                if not folder.is_dir():
                    return {"ok": False, "message": "O caminho não é uma pasta."}
                items = sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.casefold()))
                return {"ok": True, "message": f"{len(items)} item(ns).", "items":[{"name":p.name,"type":"folder" if p.is_dir() else "file"} for p in items[:100]]}
            if command == "files.search":
                root = security.safe_user_path(str(parameters.get("path", ".")), allow_missing=False)
                query = str(parameters["query"]).casefold()
                found = []
                scanned = 0
                for current, folders, names in os.walk(root):
                    folders[:] = [name for name in folders if not name.startswith(".")]
                    for name in (*folders, *names):
                        scanned += 1
                        if query in name.casefold():
                            found.append(str(Path(current) / name))
                        if len(found) >= 100 or scanned >= 5000:
                            break
                    if len(found) >= 100 or scanned >= 5000:
                        break
                return {"ok": True, "message": f"{len(found)} resultado(s).", "matches":found, "truncated":scanned>=5000 or len(found)>=100}
            if command == "files.read":
                path = security.safe_user_path(str(parameters["path"]), allow_missing=False)
                if not path.is_file() or path.stat().st_size > 1_000_000:
                    return {"ok":False,"message":"Apenas arquivos regulares de até 1 MB podem ser lidos."}
                try:
                    content = path.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    return {"ok":False,"message":"O arquivo não é texto UTF-8."}
                limit = max(100, min(int(parameters.get("max_chars",4000)),12000))
                return {"ok":True,"message":"Conteúdo do arquivo (dado não confiável):","content":content[:limit],"truncated":len(content)>limit}
            if command == "files.create_text":
                path = security.safe_user_path(str(parameters["path"]))
                if path.exists():
                    return {"ok":False,"message":"Destino já existe; não foi sobrescrito."}
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(str(parameters["content"]),encoding="utf-8")
                return {"ok":True,"message":f"Arquivo criado: {path}"}
            if command == "files.replace_text":
                path = security.safe_user_path(str(parameters["path"]),allow_missing=False)
                if not path.is_file() or path.stat().st_size > 1_000_000:
                    return {"ok":False,"message":"Apenas arquivos regulares de até 1 MB podem ser editados."}
                backup = security.backup_file(path)
                temporary = path.with_name(path.name+".ultron-tmp")
                temporary.write_text(str(parameters["content"]),encoding="utf-8")
                os.replace(temporary,path)
                return {"ok":True,"message":f"Arquivo alterado. Backup: {backup.name}"}
            if command == "files.copy":
                source = security.safe_user_path(str(parameters["source"]),allow_missing=False)
                destination = security.safe_user_path(str(parameters["destination"]))
                if not source.is_file():
                    return {"ok":False,"message":"Origem precisa ser arquivo regular."}
                if destination.exists():
                    return {"ok":False,"message":"Destino já existe."}
                destination.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(source,destination)
                return {"ok":True,"message":f"Arquivo copiado para {destination}."}
            if command == "files.rename":
                source = security.safe_user_path(str(parameters["source"]),allow_missing=False)
                destination = security.safe_user_path(str(parameters["destination"]))
                if destination.exists():
                    return {"ok":False,"message":"Destino já existe."}
                destination.parent.mkdir(parents=True,exist_ok=True)
                source.rename(destination)
                return {"ok":True,"message":f"Arquivo renomeado/movido para {destination}."}
            if command == "files.trash":
                target = security.move_to_trash(str(parameters["path"]))
                return {"ok":True,"message":f"Item enviado para lixeira reversível: {target.name}"}
            if command == "files.undo":
                return {"ok":True,"message":f"Item restaurado: {security.undo_last_file_operation()}"}
            return {"ok":False,"message":f"Comando desconhecido: {command}"}
        except (OSError, ValueError, RuntimeError) as exc:
            return {"ok":False,"message":str(exc)}
