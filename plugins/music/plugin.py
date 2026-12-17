"""Biblioteca musical local e playlists, com controle por IPC do mpv."""
from __future__ import annotations

import json
import os
import random
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

from ultron.plugins import PluginContext

_AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus"}


class MusicEngine:
    def __init__(self, context: PluginContext) -> None:
        data_dir = Path(context.settings.paths.data_dir).expanduser()
        if not data_dir.is_absolute():
            data_dir = (context.settings.project_root / data_dir).resolve()
        data_dir.mkdir(parents=True, exist_ok=True)
        self.database = data_dir / "music-library.json"
        self.socket_path = data_dir / "mpv.sock"

    def _read(self) -> dict[str, Any]:
        if not self.database.is_file():
            return {"library": [], "playlists": {}}
        try:
            value = json.loads(self.database.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"library": [], "playlists": {}}
        if not isinstance(value, dict):
            return {"library": [], "playlists": {}}
        value.setdefault("library", [])
        value.setdefault("playlists", {})
        return value

    def _write(self, value: dict[str, Any]) -> None:
        temporary = self.database.with_suffix(".tmp")
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        if os.name != "nt":
            temporary.chmod(0o600)
        os.replace(temporary, self.database)

    def scan(self, folder: Path, context: PluginContext) -> int:
        root = context.security.safe_user_path(str(folder), allow_missing=False)
        if not root.is_dir():
            raise ValueError("A biblioteca precisa apontar para uma pasta existente.")
        found: list[str] = []
        for path in root.rglob("*"):
            if len(found) >= 10000:
                break
            try:
                if path.is_symlink() or not path.is_file() or path.suffix.casefold() not in _AUDIO_EXTENSIONS:
                    continue
                safe = context.security.safe_user_path(str(path), allow_missing=False)
                found.append(str(safe))
            except (OSError, ValueError):
                continue
        state = self._read()
        state["library"] = sorted(set(found))
        self._write(state)
        return len(found)

    def _mpv(self) -> None:
        if shutil.which("mpv") is None:
            raise RuntimeError("mpv não encontrado. Instale com: sudo apt install mpv")
        if self.socket_path.exists():
            try:
                self._send(["get_property", "idle-active"])
                return
            except OSError:
                self.socket_path.unlink(missing_ok=True)
        subprocess.Popen(
            ["mpv", "--idle=yes", "--no-terminal", "--force-window=no", f"--input-ipc-server={self.socket_path}"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if self.socket_path.exists():
                try:
                    self._send(["get_property", "idle-active"])
                    return
                except OSError:
                    time.sleep(0.1)
            else:
                time.sleep(0.1)
        raise RuntimeError("O mpv não abriu o socket IPC.")

    def _send(self, command: list[Any]) -> Any:
        if os.name == "nt":
            raise RuntimeError("IPC do mpv via socket Unix está disponível nesta versão para Linux.")
        request_id = int(time.time() * 1000) % 2_000_000_000
        payload = json.dumps({"command": command, "request_id": request_id}).encode() + b"\n"
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(3)
            client.connect(str(self.socket_path))
            client.sendall(payload)
            stream = client.makefile("rb")
            while True:
                line = stream.readline()
                if not line:
                    raise RuntimeError("O mpv encerrou a conexão IPC.")
                response = json.loads(line.decode("utf-8", errors="replace"))
                if response.get("request_id") == request_id:
                    if response.get("error") not in {None, "success"}:
                        raise RuntimeError(f"mpv: {response.get('error')}")
                    return response.get("data")
        return None

    def execute(self, command: str, parameters: dict[str, Any], context: PluginContext) -> dict[str, Any]:
        state = self._read()

        if command == "music.status":
            self._mpv()
            properties = {
                "title": self._send(["get_property", "media-title"]),
                "path": self._send(["get_property", "path"]),
                "time_pos": self._send(["get_property", "time-pos"]),
                "duration": self._send(["get_property", "duration"]),
                "paused": self._send(["get_property", "pause"]),
                "volume": self._send(["get_property", "volume"]),
            }
            return {"ok": True, "message": "Estado atual do player.", "player": properties}
        if command == "music.scan":
            folder = Path(str(parameters.get("folder") or (Path.home() / "Music"))).expanduser()
            count = self.scan(folder, context)
            return {"ok": True, "message": f"{count} faixa(s) indexada(s)."}
        if command == "music.search":
            query = str(parameters["query"]).strip().casefold()
            matches = [item for item in state["library"] if query in Path(item).stem.casefold()]
            return {"ok": True, "message": f"{len(matches)} resultado(s).", "tracks": matches[:50]}
        if command == "music.play":
            path = context.security.safe_user_path(str(parameters["path"]), allow_missing=False)
            if not path.is_file() or path.suffix.casefold() not in _AUDIO_EXTENSIONS:
                raise ValueError("A faixa precisa ser um arquivo de áudio local suportado.")
            self._mpv()
            self._send(["loadfile", str(path), "replace"])
            return {"ok": True, "message": f"Reproduzindo: {path.name}"}
        if command in {"music.pause", "music.stop", "music.next", "music.previous", "music.volume", "music.seek", "music.repeat"}:
            self._mpv()
            if command == "music.pause":
                self._send(["cycle", "pause"])
            elif command == "music.stop":
                self._send(["stop"])
            elif command == "music.next":
                self._send(["playlist-next", "weak"])
            elif command == "music.previous":
                self._send(["playlist-prev", "weak"])
            elif command == "music.volume":
                self._send(["set_property", "volume", int(parameters["percent"])])
            elif command == "music.seek":
                self._send(["seek", float(parameters["seconds"]), "relative"])
            else:
                mode = str(parameters["mode"])
                if mode not in {"off", "track", "playlist"}:
                    raise ValueError("Repetição deve ser off, track ou playlist.")
                self._send(["set_property", "loop-file", "inf" if mode == "track" else "no"])
                self._send(["set_property", "loop-playlist", "inf" if mode == "playlist" else "no"])
            return {"ok": True, "message": f"Controle executado: {command}."}

        if command == "music.enqueue":
            path = context.security.safe_user_path(str(parameters["path"]), allow_missing=False)
            if not path.is_file() or path.suffix.casefold() not in _AUDIO_EXTENSIONS:
                raise ValueError("A faixa precisa ser um arquivo de áudio local suportado.")
            self._mpv()
            self._send(["loadfile", str(path), "append"])
            return {"ok": True, "message": f"Adicionada à fila: {path.name}"}
        playlists = state["playlists"]
        if command == "music.playlist_create":
            name = str(parameters["name"]).strip()
            if name in playlists:
                return {"ok": False, "message": "A playlist já existe."}
            playlists[name] = []
            self._write(state)
            return {"ok": True, "message": f"Playlist criada: {name}."}
        if command == "music.playlist_add":
            name = str(parameters["name"])
            if name not in playlists:
                return {"ok": False, "message": "Playlist não encontrada."}
            path = context.security.safe_user_path(str(parameters["path"]), allow_missing=False)
            if not path.is_file() or path.suffix.casefold() not in _AUDIO_EXTENSIONS:
                raise ValueError("Arquivo de áudio local não suportado.")
            if str(path) not in state["library"]:
                state["library"].append(str(path))
            playlists[name].append(str(path))
            self._write(state)
            return {"ok": True, "message": f"{path.name} adicionada à playlist {name}."}
        if command == "music.playlist_list":
            items = [{"name": name, "tracks": len(tracks)} for name, tracks in playlists.items()]
            return {"ok": True, "message": f"{len(items)} playlist(s).", "playlists": items}
        if command == "music.playlist_play":
            name = str(parameters["name"])
            tracks = playlists.get(name)
            if not isinstance(tracks, list) or not tracks:
                return {"ok": False, "message": "Playlist vazia ou não encontrada."}
            valid = []
            for item in tracks:
                path = context.security.safe_user_path(str(item), allow_missing=False)
                if path.is_file() and path.suffix.casefold() in _AUDIO_EXTENSIONS:
                    valid.append(str(path))
            if not valid:
                return {"ok": False, "message": "Nenhuma faixa válida na playlist."}
            if bool(parameters.get("shuffle", False)):
                random.shuffle(valid)
            self._mpv()
            self._send(["loadfile", valid[0], "replace"])
            for item in valid[1:]:
                self._send(["loadfile", item, "append"])
            return {"ok": True, "message": f"Playlist {name} iniciada com {len(valid)} faixa(s)."}

        if command == "music.playlist_remove":
            name = str(parameters["name"])
            tracks = playlists.get(name)
            index = int(parameters["index"])
            if not isinstance(tracks, list) or not 0 <= index < len(tracks):
                return {"ok": False, "message": "Playlist ou posição não encontrada."}
            removed = Path(str(tracks.pop(index))).name
            self._write(state)
            return {"ok": True, "message": f"Faixa removida da playlist {name}: {removed}"}
        if command == "music.playlist_delete":
            name = str(parameters["name"])
            if name not in playlists:
                return {"ok": False, "message": "Playlist não encontrada."}
            del playlists[name]
            self._write(state)
            return {"ok": True, "message": f"Playlist {name} removida; os arquivos originais não foram alterados."}
        return {"ok": False, "message": f"Comando desconhecido: {command}"}


class Plugin:
    def execute(self, command: str, parameters: dict[str, Any], context: PluginContext) -> dict[str, Any]:
        return MusicEngine(context).execute(command, parameters, context)
