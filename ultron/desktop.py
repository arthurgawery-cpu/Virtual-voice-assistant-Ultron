"""Interface desktop escura com bandeja, histórico e controles de voz."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from ultron.config import Settings


def run_desktop(settings: Settings) -> int:
    try:
        from PySide6.QtCore import QProcess, QTimer, QUrl
        from PySide6.QtGui import QAction, QDesktopServices
        from PySide6.QtWidgets import (
            QApplication,
            QDialog,
            QHBoxLayout,
            QLabel,
            QLineEdit,
            QListWidget,
            QMainWindow,
            QMenu,
            QMessageBox,
            QPlainTextEdit,
            QInputDialog,
            QPushButton,
            QStyle,
            QSystemTrayIcon,
            QVBoxLayout,
            QWidget,
        )
    except ImportError as exc:
        raise RuntimeError(
            "PySide6 não está instalado. Use: python -m pip install -e .[desktop]."
        ) from exc

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Ultron")
    app.setStyle("Fusion")
    app.setStyleSheet(
        """
        QWidget { background: #0b1020; color: #e7ecf5; font-family: 'Inter', 'Noto Sans', sans-serif; }
        QMainWindow { background: #0b1020; }
        QLabel#brand { color: #e7ecf5; font-size: 28px; font-weight: 700; letter-spacing: 4px; }
        QLabel#subtitle { color: #8290aa; font-size: 11px; }
        QLabel#orb { color: #5eead4; font-size: 58px; padding: 6px; }
        QLabel#status { color: #8fa3bf; font-size: 12px; }
        QPlainTextEdit, QLineEdit, QListWidget {
            background: #111a2d; border: 1px solid #273650; border-radius: 10px;
            padding: 10px; selection-background-color: #176b73;
        }
        QPushButton {
            background: #17243a; border: 1px solid #30445f; border-radius: 9px;
            padding: 10px 15px; color: #e8f1f8;
        }
        QPushButton:hover { background: #20324c; border-color: #4c7990; }
        QPushButton:pressed { background: #0f5962; }
        QPushButton#primary { background: #115e65; border-color: #1d8990; font-weight: 600; }
        QPushButton#danger { border-color: #713d53; color: #ffb8c8; }
        QDialog { background: #0b1020; }
        """
    )

    class PluginDialog(QDialog):  # type: ignore[misc]
        def __init__(self, parent: QWidget) -> None:
            super().__init__(parent)
            self.setWindowTitle("Gerenciador de plugins")
            self.resize(650, 450)
            self.manager = _plugin_manager(settings)
            layout = QVBoxLayout(self)
            self.listing = QListWidget(self)
            layout.addWidget(self.listing)
            buttons = QHBoxLayout()
            self.toggle_button = QPushButton("Ativar / desativar", self)
            self.reload_button = QPushButton("Recarregar", self)
            buttons.addWidget(self.toggle_button)
            buttons.addWidget(self.reload_button)
            layout.addLayout(buttons)
            self.toggle_button.clicked.connect(self.toggle_selected)
            self.reload_button.clicked.connect(self.refresh)
            self.refresh()

        def refresh(self) -> None:
            self.listing.clear()
            for plugin in self.manager.list_plugins():
                state = "ATIVO" if plugin["enabled"] else "DESATIVADO"
                permissions = ", ".join(plugin["permissions"]) or "nenhuma"
                self.listing.addItem(
                    f"{plugin['id']}  |  {state}  |  {plugin['name']}\n"
                    f"  {plugin['description']}\n  Permissões: {permissions}"
                )

        def toggle_selected(self) -> None:
            item = self.listing.currentItem()
            if item is None:
                return
            plugin_id = item.text().split("  |", maxsplit=1)[0]
            info = next((row for row in self.manager.list_plugins() if row["id"] == plugin_id), None)
            if info is None:
                return
            if info["enabled"]:
                self.manager.disable(plugin_id)
            else:
                permissions = "\n".join(f"• {value}" for value in info["permissions"]) or "Nenhuma"
                answer = QMessageBox.question(
                    self,
                    "Conceder permissões",
                    f"O plugin {plugin_id} solicita:\n{permissions}\n\nAtivar este código Python confiável?",
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
                if not self.manager.security.has_pin():
                    QMessageBox.warning(
                        self,
                        "PIN necessário",
                        "Configure o PIN com 'ultron security set-pin' antes de ativar plugins.",
                    )
                    return
                pin, accepted = QInputDialog.getText(
                    self,
                    "PIN de segurança",
                    "Digite seu PIN para conceder as permissões:",
                    QLineEdit.EchoMode.Password,
                )
                if not accepted or not self.manager.security.verify_pin(pin):
                    QMessageBox.warning(self, "Acesso negado", "PIN incorreto ou operação cancelada.")
                    return
                self.manager.enable(plugin_id)
            self.refresh()

    class UltronWindow(QMainWindow):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__()
            self.setWindowTitle("Ultron — Assistente local")
            self.resize(960, 700)
            self.setMinimumSize(720, 540)
            self.listen = QProcess(self)
            self.listen.setWorkingDirectory(str(settings.project_root))
            self.listen.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
            self.listen.readyReadStandardOutput.connect(self.read_listen_output)
            self.listen.finished.connect(self.listen_finished)
            self.ask = QProcess(self)
            self.ask.setWorkingDirectory(str(settings.project_root))
            self.ask.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
            self.ask.readyReadStandardOutput.connect(self.read_ask_output)
            self.ask.finished.connect(self.ask_finished)
            self._tray_available = QSystemTrayIcon.isSystemTrayAvailable()
            self._muted = False

            central = QWidget(self)
            self.setCentralWidget(central)
            main = QVBoxLayout(central)
            main.setContentsMargins(28, 24, 28, 24)
            main.setSpacing(15)

            header = QHBoxLayout()
            title_column = QVBoxLayout()
            brand = QLabel("ULTRON", self)
            brand.setObjectName("brand")
            subtitle = QLabel("ASSISTENTE PESSOAL LOCAL  •  PRIVACIDADE EM PRIMEIRO LUGAR", self)
            subtitle.setObjectName("subtitle")
            title_column.addWidget(brand)
            title_column.addWidget(subtitle)
            header.addLayout(title_column)
            header.addStretch(1)
            self.orb = QLabel("◉", self)
            self.orb.setObjectName("orb")
            self.orb.setAlignment(__import__("PySide6.QtCore", fromlist=["Qt"]).Qt.AlignmentFlag.AlignCenter)
            header.addWidget(self.orb)
            main.addLayout(header)

            self.status = QLabel("Desconectado", self)
            self.status.setObjectName("status")
            main.addWidget(self.status)
            self.history = QPlainTextEdit(self)
            self.history.setReadOnly(True)
            self.history.setPlaceholderText("O histórico de conversas e ações aparecerá aqui.")
            main.addWidget(self.history, 1)

            controls = QHBoxLayout()
            self.start_button = QPushButton("Iniciar escuta", self)
            self.start_button.setObjectName("primary")
            self.activate_button = QPushButton("Ativar microfone", self)
            self.mute_button = QPushButton("Silenciar microfone", self)
            self.stop_button = QPushButton("Parar", self)
            self.stop_button.setObjectName("danger")
            controls.addWidget(self.start_button)
            controls.addWidget(self.activate_button)
            controls.addWidget(self.mute_button)
            controls.addWidget(self.stop_button)
            main.addLayout(controls)

            prompt_row = QHBoxLayout()
            self.prompt = QLineEdit(self)
            self.prompt.setPlaceholderText("Escreva uma pergunta para o Ultron…")
            self.send_button = QPushButton("Enviar", self)
            prompt_row.addWidget(self.prompt, 1)
            prompt_row.addWidget(self.send_button)
            main.addLayout(prompt_row)

            utilities = QHBoxLayout()
            self.plugins_button = QPushButton("Plugins", self)
            self.settings_button = QPushButton("Configurações", self)
            self.startup_button = QPushButton("Iniciar com o sistema", self)
            utilities.addWidget(self.plugins_button)
            utilities.addWidget(self.settings_button)
            utilities.addWidget(self.startup_button)
            utilities.addStretch(1)
            main.addLayout(utilities)

            self.start_button.clicked.connect(self.start_listening)
            self.activate_button.clicked.connect(self.activate_microphone)
            self.mute_button.clicked.connect(self.toggle_mute)
            self.stop_button.clicked.connect(self.stop_listening)
            self.send_button.clicked.connect(self.send_prompt)
            self.prompt.returnPressed.connect(self.send_prompt)
            self.plugins_button.clicked.connect(self.show_plugins)
            self.settings_button.clicked.connect(self.open_settings)
            self.startup_button.clicked.connect(self.enable_startup)

            self.animation = QTimer(self)
            self.animation.setInterval(650)
            self.animation.timeout.connect(self.animate_orb)
            self._pulse = False
            self.animation.start()

            self.tray = QSystemTrayIcon(
                self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon),
                self,
            )
            self.tray.setToolTip("Ultron — assistente local")
            menu = QMenu(self)
            show_action = QAction("Abrir Ultron", menu)
            exit_action = QAction("Encerrar", menu)
            show_action.triggered.connect(self.showNormal)
            exit_action.triggered.connect(self.exit_application)
            menu.addAction(show_action)
            menu.addSeparator()
            menu.addAction(exit_action)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(self.tray_activated)
            if self._tray_available:
                self.tray.show()

        def append(self, text: str) -> None:
            clean = text.replace("\x00", "").rstrip()
            if clean:
                self.history.appendPlainText(clean)

        def read_listen_output(self) -> None:
            raw = bytes(self.listen.readAllStandardOutput()).decode("utf-8", errors="replace")
            if raw:
                self.append(raw)

        def read_ask_output(self) -> None:
            raw = bytes(self.ask.readAllStandardOutput()).decode("utf-8", errors="replace")
            if not raw:
                return
            self.append(raw)
            if "Confirma '" in raw or "Confirma a ação" in raw:
                answer = QMessageBox.question(
                    self,
                    "Confirmar ação",
                    "O Ultron solicitou confirmação para executar esta ação.",
                )
                self.ask.write(b"s\n" if answer == QMessageBox.StandardButton.Yes else b"n\n")
            elif "PIN de segurança" in raw:
                self.ask.write(b"\n")

        def listen_finished(self, code: int, status: Any) -> None:
            self.status.setText("Escuta encerrada.")
            self.start_button.setEnabled(True)
            self.append(f"[Ultron] Processo de áudio encerrado ({code}).")

        def ask_finished(self, code: int, status: Any) -> None:
            self.send_button.setEnabled(True)
            self.prompt.setEnabled(True)
            self.append(f"[Ultron] Consulta finalizada ({code}).")

        def start_listening(self) -> None:
            if self.listen.state() != QProcess.ProcessState.NotRunning:
                return
            self.listen.start(sys.executable, ["-m", "ultron", "listen", "--push-to-talk"])
            self.start_button.setEnabled(False)
            self.status.setText("Iniciando microfone…")

        def activate_microphone(self) -> None:
            if self.listen.state() == QProcess.ProcessState.Running:
                self.listen.write(b"\n")
                self.status.setText("Escuta ativada.")

        def toggle_mute(self) -> None:
            if self.listen.state() != QProcess.ProcessState.Running:
                return
            self.listen.write(b"m\n")
            self._muted = not self._muted
            self.mute_button.setText("Reativar microfone" if self._muted else "Silenciar microfone")
            self.status.setText("Microfone silenciado." if self._muted else "Microfone reativado.")

        def stop_listening(self) -> None:
            if self.listen.state() == QProcess.ProcessState.Running:
                self.listen.write(b"q\n")
                if not self.listen.waitForFinished(2500):
                    self.listen.terminate()
            self.start_button.setEnabled(True)
            self.status.setText("Escuta parada.")

        def send_prompt(self) -> None:
            text = self.prompt.text().strip()
            if not text or self.ask.state() != QProcess.ProcessState.NotRunning:
                return
            self.append(f"Você: {text}")
            self.ask.start(sys.executable, ["-m", "ultron", "ask", text])
            self.prompt.clear()
            self.prompt.setEnabled(False)
            self.send_button.setEnabled(False)

        def show_plugins(self) -> None:
            dialog = PluginDialog(self)
            dialog.exec()

        def open_settings(self) -> None:
            settings_path = settings.config_path
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(settings_path)))

        def enable_startup(self) -> None:
            from ultron.autostart import manage_autostart

            if manage_autostart("enable") == 0:
                self.tray.showMessage("Ultron", "Inicialização automática ativada.")

        def animate_orb(self) -> None:
            self._pulse = not self._pulse
            if self.listen.state() == QProcess.ProcessState.Running:
                self.orb.setStyleSheet("color: #5eead4;" if self._pulse else "color: #2fb4b2;")
                self.status.setText("Assistente ativo — ative para falar.")
            else:
                self.orb.setStyleSheet("color: #50617a;")
                if self.status.text().startswith("Assistente ativo"):
                    self.status.setText("Desconectado")

        def tray_activated(self, reason: Any) -> None:
            if self._tray_available:
                self.showNormal()
                self.raise_()
                self.activateWindow()

        def exit_application(self) -> None:
            self.stop_listening()
            self.tray.hide()
            app.quit()

        def closeEvent(self, event: Any) -> None:
            if self._tray_available:
                self.hide()
                self.tray.showMessage("Ultron", "Continuo disponível na bandeja do sistema.")
                event.ignore()
            else:
                self.stop_listening()
                event.accept()

    window = UltronWindow()
    window.show()
    return int(app.exec())


def _plugin_manager(settings: Settings) -> Any:
    from ultron.memory import MemoryStore
    from ultron.plugins import PluginManager
    from ultron.security import SecurityManager

    database = Path(settings.paths.memory_db)
    if not database.is_absolute():
        database = settings.project_root / database
    memory = MemoryStore(database)
    return PluginManager(settings, memory, SecurityManager(settings, memory))
