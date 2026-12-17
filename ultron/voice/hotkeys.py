"""Atalhos globais de ativação, interrupção e parada de emergência."""

from __future__ import annotations

import logging
import threading
from typing import Any


def _pynput_combo(combo: str) -> str:
    aliases = {
        "ctrl": "<ctrl>", "control": "<ctrl>", "alt": "<alt>",
        "shift": "<shift>", "cmd": "<cmd>", "super": "<cmd>",
        "space": "<space>", "esc": "<esc>", "escape": "<esc>",
    }
    parts = [part.strip().lower() for part in combo.split("+") if part.strip()]
    if not parts:
        raise ValueError("Atalho vazio.")
    return "+".join(aliases.get(part, part) for part in parts)


class HotkeyController:
    """Encaminha combinações do teclado para eventos thread-safe."""

    def __init__(self, activation: str, interruption: str, emergency: str) -> None:
        self.activation_event = threading.Event()
        self.interrupt_event = threading.Event()
        self.stop_event = threading.Event()
        self._listener: Any = None
        self._logger = logging.getLogger("ultron.voice.hotkeys")
        self.bindings = {
            _pynput_combo(activation): self.activation_event.set,
            _pynput_combo(interruption): self.interrupt_event.set,
            _pynput_combo(emergency): self.stop_event.set,
        }
        if len(self.bindings) != 3:
            raise ValueError("Os três atalhos precisam ser diferentes.")

    def start(self) -> bool:
        try:
            from pynput.keyboard import GlobalHotKeys

            self._listener = GlobalHotKeys(self.bindings)
            self._listener.start()
            return True
        except Exception as exc:
            self._logger.warning("Atalhos globais indisponíveis neste ambiente gráfico: %s", exc)
            return False

    def stop(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None
