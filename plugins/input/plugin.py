"""Entrada de teclado e mouse deliberadamente restrita e confirmada."""
from __future__ import annotations

from typing import Any

from ultron.plugins import PluginContext


class Plugin:
    def execute(self, command: str, parameters: dict[str, Any], context: PluginContext) -> dict[str, Any]:
        try:
            import pyautogui
        except ImportError as exc:
            raise RuntimeError("PyAutoGUI ausente. Instale o extra desktop-control.") from exc
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.08

        if command == "input.screen":
            width, height = pyautogui.size()
            x, y = pyautogui.position()
            return {"ok": True, "message": f"Resolução {width}x{height}; ponteiro em {x},{y}.", "width": width, "height": height, "x": x, "y": y}

        if command in {"input.move_mouse", "input.click"}:
            width, height = pyautogui.size()
            x, y = int(parameters["x"]), int(parameters["y"])
            if not 0 <= x < width or not 0 <= y < height:
                raise ValueError(f"Coordenadas fora da tela {width}x{height}.")
            if command == "input.move_mouse":
                pyautogui.moveTo(x, y, duration=0.15)
                return {"ok": True, "message": f"Ponteiro movido para {x},{y}."}
            button = str(parameters.get("button", "left"))
            clicks = int(parameters.get("clicks", 1))
            if button not in {"left", "right", "middle"} or clicks not in {1, 2}:
                raise ValueError("Botão ou quantidade de cliques inválidos.")
            pyautogui.click(x=x, y=y, clicks=clicks, interval=0.12, button=button)
            return {"ok": True, "message": f"{clicks} clique(s) em {x},{y}."}

        if command == "input.drag_mouse":
            width, height = pyautogui.size()
            coordinates = [int(parameters[key]) for key in ("x1", "y1", "x2", "y2")]
            x1, y1, x2, y2 = coordinates
            if any(not 0 <= x < width for x in (x1, x2)) or any(not 0 <= y < height for y in (y1, y2)):
                raise ValueError(f"Coordenadas fora da tela {width}x{height}.")
            duration = float(parameters.get("duration", 0.5))
            if not 0.1 <= duration <= 5.0:
                raise ValueError("Duração do arraste precisa estar entre 0.1 e 5 segundos.")
            pyautogui.moveTo(x1, y1)
            pyautogui.dragTo(x2, y2, duration=duration, button="left")
            return {"ok": True, "message": "Arraste concluído."}

        if command == "input.scroll":
            amount = int(parameters["amount"])
            if not -10 <= amount <= 10:
                raise ValueError("Rolagem fora do limite.")
            pyautogui.scroll(amount)
            return {"ok": True, "message": f"Rolagem executada: {amount}."}

        if command == "input.type_text":
            text = str(parameters["text"])
            if not text or len(text) > 500:
                raise ValueError("O texto deve ter de 1 a 500 caracteres.")
            try:
                import pyperclip
                pyperclip.copy(text)
                pyautogui.hotkey("ctrl", "v")
            except ImportError:
                if not text.isascii():
                    raise RuntimeError("Para digitar acentos e Unicode, instale pyperclip e xclip.")
                pyautogui.write(text, interval=0.015)
            return {"ok": True, "message": f"{len(text)} caractere(s) digitado(s) na janela em foco."}

        if command == "input.press_key":
            value = str(parameters["keys"]).casefold().replace(" ", "")
            allowed = {
                "enter", "esc", "tab", "space", "backspace", "delete", "up", "down", "left", "right",
                "home", "end", "pageup", "pagedown", "ctrl+a", "ctrl+c", "ctrl+v", "ctrl+x",
                "ctrl+z", "ctrl+y", "ctrl+s", "ctrl+f", "ctrl+tab", "ctrl+shift+tab",
                "ctrl+w", "ctrl+t", "ctrl+r", "ctrl+l", "ctrl+d", "ctrl+p", "ctrl+n", "ctrl+o",
                "ctrl+shift+s", "ctrl+shift+n", "ctrl+shift+f", "ctrl+shift+v",
                "ctrl+home", "ctrl+end", "ctrl+left", "ctrl+right", "ctrl+backspace", "ctrl+delete",
                "alt+tab", "alt+left", "alt+right", "alt+f4", "shift+tab", "shift+home", "shift+end",
                "insert", "pause", "capslock", "numlock", "printscreen",
                "win+tab", "win+e", "win+d", "win+up", "win+down", "win+left", "win+right",
            }
            allowed.update(f"f{index}" for index in range(1, 13))
            if value not in allowed:
                raise ValueError("Atalho bloqueado. A lista permitida exclui execução de terminal e ações destrutivas.")
            pyautogui.hotkey(*value.split("+")) if "+" in value else pyautogui.press(value)
            return {"ok": True, "message": f"Tecla/atalho enviado: {value}."}
        return {"ok": False, "message": f"Comando desconhecido: {command}"}
