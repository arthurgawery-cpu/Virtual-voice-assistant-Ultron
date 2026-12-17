"""Armazenamento e execução limitada de rotinas locais."""
from __future__ import annotations

import ipaddress
import json
import os
import socket
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

from ultron.config import Settings
from ultron.memory import MemoryStore
from ultron.paths import get_runtime_paths


class RoutineError(ValueError):
    """Rotina inválida ou ação fora da lista de segurança."""


def _store_path(settings: Settings) -> Path:
    return get_runtime_paths(settings).data_dir / "routines.json"


def _read(settings: Settings) -> list[dict[str, Any]]:
    path = _store_path(settings)
    if not path.is_file():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RoutineError(f"Banco de rotinas inválido: {exc}") from exc
    if not isinstance(payload, list):
        raise RoutineError("O arquivo de rotinas precisa conter uma lista.")
    return [item for item in payload if isinstance(item, dict)]


def _write(settings: Settings, routines: list[dict[str, Any]]) -> None:
    path = _store_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(routines, ensure_ascii=False, indent=2), encoding="utf-8")
    if os.name != "nt":
        temporary.chmod(0o600)
    os.replace(temporary, path)


def validate_steps(value: str | list[dict[str, Any]], depth: int = 0) -> list[dict[str, Any]]:
    try:
        steps = json.loads(value) if isinstance(value, str) else value
    except json.JSONDecodeError as exc:
        raise RoutineError("steps_json não contém JSON válido.") from exc
    if not isinstance(steps, list) or not 1 <= len(steps) <= 12:
        raise RoutineError("Uma rotina precisa conter de 1 a 12 etapas.")
    if depth > 1:
        raise RoutineError("Condições aninhadas não são permitidas.")
    validated: list[dict[str, Any]] = []
    for step in steps:
        if not isinstance(step, dict):
            raise RoutineError("Cada etapa deve ser um objeto JSON.")
        action = step.get("action")
        if action == "notify":
            message = str(step.get("message", "")).strip()
            if not message or len(message) > 400:
                raise RoutineError("A etapa notify exige mensagem de 1 a 400 caracteres.")
            validated.append({"action": action, "message": message})

        elif action == "open_url":
            url = str(step.get("url", "")).strip()
            parsed = urlsplit(url)
            host = (parsed.hostname or "").casefold().rstrip(".")
            if (
                len(url) > 2000 or parsed.scheme not in {"http", "https"} or not host
                or parsed.username or parsed.password
                or host in {"localhost", "metadata.google.internal"}
                or host.endswith((".localhost", ".local", ".internal"))
            ):
                raise RoutineError("open_url exige URL HTTP/HTTPS pública, sem credenciais ou host local.")
            try:
                address = ipaddress.ip_address(host)
            except ValueError:
                address = None
            if address is not None and not address.is_global:
                raise RoutineError("open_url não aceita endereços IP privados ou locais.")
            validated.append({"action": action, "url": url})
        elif action == "lock_screen":
            validated.append({"action": action})
        elif action == "open_app":
            app = step.get("app")
            if app not in {"browser", "files", "code"}:
                raise RoutineError("open_app aceita apenas browser, files ou code.")
            validated.append({"action": action, "app": app})
        elif action == "condition":
            if depth != 0:
                raise RoutineError("Uma condição não pode conter outra condição.")
            condition = step.get("when")
            if not isinstance(condition, dict) or not condition:
                raise RoutineError("condition exige when com weekday, after ou before.")
            if set(condition) - {"weekday", "after", "before", "battery_below", "battery_above"}:
                raise RoutineError("Condição contém filtros não reconhecidos.")
            clean_condition: dict[str, Any] = {}
            if "weekday" in condition:
                days = condition["weekday"]
                if not isinstance(days, list) or not days or any(
                    isinstance(day, bool) or not isinstance(day, int) or not 0 <= day <= 6
                    for day in days
                ):
                    raise RoutineError("weekday deve ser uma lista de dias da semana entre 0 e 6.")
                clean_condition["weekday"] = sorted(set(days))
            for key in ("after", "before"):
                if key in condition:
                    value_time = condition[key]
                    if not isinstance(value_time, str):
                        raise RoutineError(f"{key} deve estar no formato HH:MM.")
                    try:
                        datetime.strptime(value_time, "%H:%M")
                    except ValueError as exc:
                        raise RoutineError(f"{key} deve estar no formato HH:MM.") from exc
                    clean_condition[key] = value_time

            for key in ("battery_below", "battery_above"):
                if key in condition:
                    percent = condition[key]
                    if isinstance(percent, bool) or not isinstance(percent, int) or not 1 <= percent <= 100:
                        raise RoutineError(f"{key} deve ser um percentual inteiro entre 1 e 100.")
                    clean_condition[key] = percent
            if not clean_condition:
                raise RoutineError("Condição sem filtros válidos.")
            then_steps = validate_steps(step.get("then", []), depth + 1)
            else_steps = validate_steps(step.get("else", []), depth + 1) if step.get("else") else []
            validated.append({
                "action": action, "when": clean_condition,
                "then": then_steps, "else": else_steps,
            })
        elif action in {"set_volume", "set_brightness"}:
            percent = step.get("percent")
            if isinstance(percent, bool) or not isinstance(percent, int) or not 0 <= percent <= 100:
                raise RoutineError(f"{action} exige percent inteiro de 0 a 100.")
            validated.append({"action": action, "percent": percent})
        elif action == "add_reminder":
            message = str(step.get("message", "")).strip()
            minutes = step.get("in_minutes")
            if (
                not message
                or len(message) > 240
                or isinstance(minutes, bool)
                or not isinstance(minutes, int)
                or not 1 <= minutes <= 43200
            ):
                raise RoutineError("add_reminder exige message e in_minutes de 1 a 43200.")
            validated.append({"action": action, "message": message, "in_minutes": minutes})
        else:
            raise RoutineError(f"Ação não permitida em rotinas: {action!r}.")
    return validated


def create_routine(
    settings: Settings, name: str, trigger: str, steps_json: str,
    interval_minutes: int | None = None, time_of_day: str | None = None,
) -> str:
    clean_name = name.strip()
    if not clean_name or len(clean_name) > 80:
        raise RoutineError("O nome deve ter entre 1 e 80 caracteres.")
    if trigger not in {"manual", "interval", "daily"}:
        raise RoutineError("trigger deve ser manual, interval ou daily.")
    if trigger == "interval" and (interval_minutes is None or not 1 <= interval_minutes <= 1440):
        raise RoutineError("Rotinas intervaladas exigem interval_minutes de 1 a 1440.")
    if trigger == "daily":
        if not time_of_day or len(time_of_day) != 5:
            raise RoutineError("Rotinas diárias exigem horário HH:MM.")
        try:
            datetime.strptime(time_of_day, "%H:%M")
        except ValueError as exc:
            raise RoutineError("Horário diário inválido; use HH:MM.") from exc
    steps = validate_steps(steps_json)
    items = _read(settings)
    routine_id = uuid4().hex[:12]
    now = datetime.now().astimezone().isoformat()
    items.append({
        "id": routine_id, "name": clean_name, "trigger": trigger,
        "interval_minutes": interval_minutes if trigger == "interval" else None,
        "time": time_of_day if trigger == "daily" else None,
        "steps": steps, "enabled": False, "created_at": now, "last_run": None,
    })
    _write(settings, items)
    return routine_id


def list_routines(settings: Settings) -> list[dict[str, Any]]:
    return _read(settings)


def set_routine_enabled(settings: Settings, routine_id: str, enabled: bool) -> bool:
    items = _read(settings)
    for item in items:
        if item.get("id") == routine_id:
            item["enabled"] = enabled
            _write(settings, items)
            return True
    return False


def delete_routine(settings: Settings, routine_id: str) -> bool:
    items = _read(settings)
    updated = [item for item in items if item.get("id") != routine_id]
    if len(updated) == len(items):
        return False
    _write(settings, updated)
    return True


def _notify(title: str, message: str) -> bool:
    executable = shutil.which("notify-send")
    if executable is None:
        return False
    result = subprocess.run(
        [executable, "-a", "Ultron", title, message],
        capture_output=True, text=True, timeout=8, check=False,
    )
    return result.returncode == 0


def _run_step(step: dict[str, Any], memory: MemoryStore, title: str) -> tuple[bool, str]:
    action = step["action"]
    if action == "notify":
        ok = _notify(title, step["message"])
        return ok, "notificação enviada" if ok else "notify-send indisponível ou falhou"
    if action == "open_app":
        app = step["app"]
        if app == "browser":
            executable = shutil.which("xdg-open")
            args = [executable, "https://duckduckgo.com/"] if executable else []
        elif app == "files":
            executable = shutil.which("xdg-open")
            args = [executable, str(Path.home())] if executable else []
        else:
            executable = shutil.which("code")
            args = [executable] if executable else []
        if not args:
            return False, f"aplicativo {app} indisponível"
        subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True, f"{app} aberto"

    if action == "open_url":
        url = str(step["url"])
        parsed = urlsplit(url)
        hostname = parsed.hostname or ""
        try:
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            resolved = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
            addresses = {ipaddress.ip_address(item[4][0]) for item in resolved}
        except (OSError, ValueError):
            return False, "host da URL não pôde ser validado"
        if not addresses or any(not address.is_global for address in addresses):
            return False, "URL aponta para destino privado ou local"
        executable = shutil.which("xdg-open")
        if executable is None:
            return False, "xdg-open indisponível"
        subprocess.Popen(
            [executable, url],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True, "URL pública aberta no navegador"
    if action == "lock_screen":
        loginctl = shutil.which("loginctl")
        if loginctl is not None:
            result = subprocess.run([loginctl, "lock-session"], capture_output=True, timeout=8, check=False)
            if result.returncode == 0:
                return True, "sessão bloqueada"
        screensaver = shutil.which("xdg-screensaver")
        if screensaver is None:
            return False, "loginctl e xdg-screensaver indisponíveis"
        result = subprocess.run([screensaver, "lock"], capture_output=True, timeout=8, check=False)
        return result.returncode == 0, "sessão bloqueada" if result.returncode == 0 else "falha ao bloquear a sessão"
    if action == "set_volume":
        executable = shutil.which("pactl")
        if executable is None:
            return False, "pactl indisponível"
        result = subprocess.run(
            [executable, "set-sink-volume", "@DEFAULT_SINK@", f"{step['percent']}%"],
            capture_output=True,
            timeout=8,
            check=False,
        )
        return result.returncode == 0, "volume alterado" if result.returncode == 0 else "falha ao alterar volume"
    if action == "set_brightness":
        executable = shutil.which("brightnessctl")
        if executable is None:
            return False, "brightnessctl indisponível"
        result = subprocess.run([executable, "set", f"{step['percent']}%"], capture_output=True, timeout=8, check=False)
        return result.returncode == 0, "brilho alterado" if result.returncode == 0 else "falha ao alterar brilho"
    if action == "add_reminder":
        when = datetime.now().astimezone() + timedelta(minutes=step["in_minutes"])
        reminder_id = memory.add_reminder(step["message"], when.isoformat())
        return True, f"lembrete #{reminder_id} criado"
    return False, "ação desconhecida"


def _condition_matches(condition: dict[str, Any], current: datetime) -> bool:
    if "weekday" in condition and current.weekday() not in condition["weekday"]:
        return False
    after = condition.get("after")
    before = condition.get("before")
    now_minutes = current.hour * 60 + current.minute
    if after and before:
        start = datetime.strptime(str(after), "%H:%M")
        end = datetime.strptime(str(before), "%H:%M")
        start_minutes = start.hour * 60 + start.minute
        end_minutes = end.hour * 60 + end.minute
        if start_minutes <= end_minutes:
            return start_minutes <= now_minutes <= end_minutes
        return now_minutes >= start_minutes or now_minutes <= end_minutes
    if after:
        start = datetime.strptime(str(after), "%H:%M")
        if now_minutes < start.hour * 60 + start.minute:
            return False
    if before:
        end = datetime.strptime(str(before), "%H:%M")
        if now_minutes > end.hour * 60 + end.minute:
            return False

    for key, comparison in (("battery_below", "below"), ("battery_above", "above")):
        if key in condition:
            try:
                import psutil
                battery = psutil.sensors_battery()
            except (ImportError, OSError):
                battery = None
            if battery is None:
                return False
            percent = float(battery.percent)
            if comparison == "below" and percent >= float(condition[key]):
                return False
            if comparison == "above" and percent <= float(condition[key]):
                return False
    return True


def run_routine(settings: Settings, memory: MemoryStore, routine_id: str) -> dict[str, Any]:
    item = next((entry for entry in _read(settings) if entry.get("id") == routine_id), None)
    if item is None:
        return {"ok": False, "message": "Rotina não encontrada."}
    steps = validate_steps(item.get("steps", []))
    results: list[str] = []
    failed = False
    for step in steps:
        branch = step
        if step["action"] == "condition":
            selected = "then" if _condition_matches(step["when"], datetime.now().astimezone()) else "else"
            nested_results = step[selected]
            results.append(f"condição: {selected}")
            for nested in nested_results:
                try:
                    success, message = _run_step(nested, memory, str(item.get("name", "Ultron")))
                except Exception as exc:
                    success, message = False, f"{type(exc).__name__}: {exc}"
                results.append(message)
                failed = failed or not success
            continue
        try:
            success, message = _run_step(branch, memory, str(item.get("name", "Ultron")))
        except Exception as exc:
            success, message = False, f"{type(exc).__name__}: {exc}"
        results.append(message)
        failed = failed or not success
    _mark_run(settings, routine_id)
    memory.record_action(
        "automation.routine_run",
        "confirm",
        "failed" if failed else "success",
        {"routine_id": routine_id, "steps": results},
    )
    return {"ok": not failed, "message": "; ".join(results), "steps": results}


def _mark_run(settings: Settings, routine_id: str) -> None:
    items = _read(settings)
    for item in items:
        if item.get("id") == routine_id:
            item["last_run"] = datetime.now().astimezone().isoformat()
            break
    _write(settings, items)


def run_due_routines(settings: Settings, memory: MemoryStore, now: datetime | None = None) -> list[dict[str, Any]]:
    current = now or datetime.now().astimezone()
    results: list[dict[str, Any]] = []
    for item in _read(settings):
        if item.get("enabled") is not True:
            continue
        trigger = item.get("trigger")
        due = False
        last_value = item.get("last_run")
        try:
            last = datetime.fromisoformat(last_value) if isinstance(last_value, str) else None
            if trigger == "interval":
                created = datetime.fromisoformat(str(item["created_at"]))
                due = current >= (last or created) + timedelta(minutes=int(item["interval_minutes"]))
            elif trigger == "daily":
                due = current.strftime("%H:%M") >= str(item.get("time", "99:99"))
                due = due and (last is None or last.astimezone(current.tzinfo).date() < current.date())
        except (ValueError, TypeError, KeyError):
            due = False
        if due:
            results.append(run_routine(settings, memory, str(item["id"])))
    return results
