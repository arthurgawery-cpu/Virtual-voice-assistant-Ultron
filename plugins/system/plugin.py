"""Ferramentas de sistema Linux com allowlist, sem shell arbitrário."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ultron.plugins import PluginContext


class Plugin:
    @staticmethod
    def _run(args: list[str], timeout: float = 8.0) -> subprocess.CompletedProcess[str]:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)

    def execute(self, command: str, parameters: dict[str, Any], context: PluginContext) -> dict[str, Any]:
        if command == "system.status":
            cpu = "não disponível"
            ram = "não disponível"
            battery = "não disponível"
            try:
                import psutil
                cpu = f"{psutil.cpu_percent(interval=0.15):.0f}%"
                value = psutil.virtual_memory()
                ram = f"{value.percent:.0f}% usado"
                power = psutil.sensors_battery()
                if power is not None:
                    battery = f"{power.percent:.0f}%"
                    battery += " (conectado)" if power.power_plugged else " (na bateria)"
            except ImportError:
                pass
            return {"ok":True,"message":f"{platform.system()} {platform.release()}; CPU {cpu}; RAM {ram}; bateria {battery}; {os.cpu_count() or 0} núcleos lógicos."}

        if command == "system.battery":
            try:
                import psutil
                battery = psutil.sensors_battery()
            except (ImportError, OSError) as exc:
                return {"ok":False,"message":f"Leitura de bateria indisponível: {exc}"}
            if battery is None:
                return {"ok":False,"message":"Este computador não expõe sensor de bateria."}
            state = "conectado à energia" if battery.power_plugged else "usando bateria"
            remaining = f"; estimativa {battery.secsleft // 60} minutos" if battery.secsleft >= 0 and not battery.power_plugged else ""
            return {"ok":True,"message":f"Bateria em {battery.percent:.0f}%, {state}{remaining}."}

        if command == "system.set_volume":
            percent=int(parameters["percent"])
            if not 0<=percent<=100:
                return {"ok":False,"message":"Volume precisa estar entre 0 e 100."}
            executable=shutil.which("pactl")
            if executable is None:
                return {"ok":False,"message":"pactl não encontrado; instale PulseAudio/PipeWire utilities."}
            result=self._run([executable,"set-sink-volume","@DEFAULT_SINK@",f"{percent}%"])
            if result.returncode:
                return {"ok":False,"message":result.stderr.strip() or "Falha ao alterar volume."}
            return {"ok":True,"message":f"Volume definido para {percent}%."}

        if command == "system.set_brightness":
            percent=int(parameters["percent"])
            if not 0<=percent<=100:
                return {"ok":False,"message":"Brilho precisa estar entre 0 e 100."}
            executable=shutil.which("brightnessctl")
            if executable is None:
                return {"ok":False,"message":"brightnessctl não encontrado. Instale brightnessctl e confira permissões do backlight."}
            result=self._run([executable,"set",f"{percent}%"])
            if result.returncode:
                return {"ok":False,"message":result.stderr.strip() or "Falha ao alterar brilho."}
            return {"ok":True,"message":f"Brilho solicitado em {percent}%."}

        if command == "system.lock":
            loginctl=shutil.which("loginctl")
            if loginctl is not None:
                result=self._run([loginctl,"lock-session"])
                if result.returncode==0:
                    return {"ok":True,"message":"Solicitação de bloqueio de sessão enviada."}
            locker=shutil.which("xdg-screensaver")
            if locker is not None:
                result=self._run([locker,"lock"])
                if result.returncode==0:
                    return {"ok":True,"message":"Solicitação de bloqueio de tela enviada."}
            return {"ok":False,"message":"Nenhum serviço de bloqueio compatível foi encontrado."}

        power_commands={"system.suspend":"suspend","system.shutdown":"poweroff","system.restart":"reboot"}
        if command in power_commands:
            executable=shutil.which("systemctl")
            if executable is None:
                return {"ok":False,"message":"systemctl não está disponível neste sistema."}
            action=power_commands[command]
            result=self._run([executable,action],timeout=12.0)
            if result.returncode:
                return {"ok":False,"message":result.stderr.strip() or f"systemctl {action} não foi aceito."}
            return {"ok":True,"message":f"Solicitação systemctl {action} enviada ao sistema."}

        if command == "system.open_app":
            app=str(parameters["app"])
            opener=shutil.which("xdg-open")
            if app in {"browser","files"}:
                if opener is None:
                    return {"ok":False,"message":"xdg-open não encontrado."}
                target="https://www.google.com" if app=="browser" else str(Path.home())
                args=[opener,target]
            elif app=="code":
                executable=shutil.which("code")
                if executable is None:
                    return {"ok":False,"message":"VS Code não encontrado no PATH."}
                args=[executable]
            elif app=="terminal":
                executable=next((shutil.which(name) for name in ("x-terminal-emulator","gnome-terminal","xfce4-terminal") if shutil.which(name)),None)
                if executable is None:
                    return {"ok":False,"message":"Terminal gráfico permitido não encontrado."}
                args=[executable]
            else:
                return {"ok":False,"message":"Aplicativo não permitido."}
            subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
            return {"ok":True,"message":f"Aplicativo iniciado: {app}."}
        return {"ok":False,"message":f"Comando desconhecido: {command}"}
