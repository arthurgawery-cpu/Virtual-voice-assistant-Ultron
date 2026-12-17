from __future__ import annotations

import os
import shutil
import stat
import zipfile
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
            if command == "files.archive":
                source = security.safe_user_path(str(parameters["source"]), allow_missing=False)
                destination = security.safe_user_path(str(parameters["destination"]))
                if not source.exists() or destination.exists():
                    return {"ok": False, "message": "Origem inválida ou destino já existente."}
                if source == destination or source in destination.parents:
                    return {"ok": False, "message": "O ZIP não pode ser criado dentro da própria origem."}
                destination.parent.mkdir(parents=True, exist_ok=True)
                temporary = destination.with_name(destination.name + ".ultron-tmp")
                if temporary.exists():
                    return {"ok": False, "message": "Existe um arquivo temporário de compactação; revise antes de continuar."}
                count = 0
                try:
                    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                        if source.is_file():
                            archive.write(source, arcname=source.name)
                            count = 1
                        else:
                            for current, folders, names in os.walk(source):
                                folders[:] = [
                                    name for name in folders
                                    if not (Path(current) / name).is_symlink()
                                ]
                                for name in names:
                                    item = Path(current) / name
                                    if item.is_symlink():
                                        continue
                                    count += 1
                                    if count > 10000:
                                        raise ValueError("A pasta excede o limite de 10.000 arquivos.")
                                    archive.write(item, arcname=item.relative_to(source.parent))
                    os.replace(temporary, destination)
                except Exception:
                    temporary.unlink(missing_ok=True)
                    raise
                return {"ok": True, "message": f"Arquivo compactado em {destination} ({count} item(ns))."}

            if command == "files.unarchive":
                source = security.safe_user_path(str(parameters["source"]), allow_missing=False)
                destination = security.safe_user_path(str(parameters["destination"]))
                if not source.is_file() or not zipfile.is_zipfile(source):
                    return {"ok": False, "message": "A origem precisa ser um arquivo ZIP válido."}
                destination.mkdir(parents=True, exist_ok=True)
                base = destination.resolve()
                with zipfile.ZipFile(source) as archive:
                    members = archive.infolist()
                    if len(members) > 10000:
                        return {"ok": False, "message": "O ZIP excede 10.000 itens."}
                    if sum(member.file_size for member in members) > 500 * 1024 * 1024:
                        return {"ok": False, "message": "O ZIP excede o limite de 500 MB descompactados."}
                    for member in members:
                        mode = member.external_attr >> 16
                        if stat.S_ISLNK(mode):
                            return {"ok": False, "message": "O ZIP contém link simbólico e foi bloqueado."}
                        target = (base / member.filename).resolve()
                        if target != base and base not in target.parents:
                            return {"ok": False, "message": "O ZIP contém caminho que sai da pasta de destino."}
                    archive.extractall(base)
                return {"ok": True, "message": f"ZIP extraído em {base} ({len(members)} item(ns))."}

            if command == "files.trash":
                target = security.move_to_trash(str(parameters["path"]))
                return {"ok":True,"message":f"Item enviado para lixeira reversível: {target.name}"}
            if command == "files.undo":
                return {"ok":True,"message":f"Item restaurado: {security.undo_last_file_operation()}"}
            return {"ok":False,"message":f"Comando desconhecido: {command}"}
        except (OSError, ValueError, RuntimeError) as exc:
            return {"ok":False,"message":str(exc)}
