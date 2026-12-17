"""Ferramentas Git e pytest sem shell genérico."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from ultron.plugins import PluginContext


class Plugin:
    def execute(self, command: str, parameters: dict[str, Any], context: PluginContext) -> dict[str, Any]:
        try:
            project = context.security.safe_user_path(
                str(parameters["path"]),
                allow_missing=False,
            )
        except (OSError, ValueError, RuntimeError) as exc:
            return {"ok": False, "message": str(exc)}
        if not project.is_dir():
            return {"ok": False, "message": "O caminho do projeto precisa ser uma pasta."}

        if command in {"developer.git_status", "developer.git_log"}:
            git = shutil.which("git")
            if git is None:
                return {"ok": False, "message": "Git não está instalado ou não está no PATH."}
            if not (project / ".git").exists():
                return {"ok": False, "message": "A pasta não parece ser um repositório Git."}
            if command == "developer.git_status":
                args = [git, "-C", str(project), "status", "--short", "--branch"]
            else:
                limit = max(1, min(int(parameters.get("limit", 10)), 20))
                args = [git, "-C", str(project), "log", f"-n{limit}", "--oneline", "--decorate"]
            try:
                result = subprocess.run(args, capture_output=True, text=True, timeout=15, check=False)
            except (OSError, subprocess.TimeoutExpired) as exc:
                return {"ok": False, "message": f"Falha ao executar Git: {exc}"}
            if result.returncode:
                return {"ok": False, "message": result.stderr.strip() or "Git retornou erro."}
            return {"ok": True, "message": result.stdout[:12000] or "Sem saída do Git."}

        if command == "developer.run_tests":
            if shutil.which("pytest") is None:
                return {"ok": False, "message": "pytest não está instalado neste ambiente."}
            if not (project / "pyproject.toml").is_file() and not (project / "pytest.ini").is_file():
                return {"ok": False, "message": "Projeto sem pyproject.toml ou pytest.ini na raiz."}
            try:
                result = subprocess.run(
                    [sys.executable, "-m", "pytest", "-q"],
                    cwd=project,
                    capture_output=True,
                    text=True,
                    timeout=180,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                return {"ok": False, "message": "A execução de testes excedeu 180 segundos."}
            except OSError as exc:
                return {"ok": False, "message": f"Não foi possível iniciar pytest: {exc}"}
            output = (result.stdout + "\n" + result.stderr).strip()
            return {
                "ok": result.returncode == 0,
                "message": "Testes aprovados." if result.returncode == 0 else f"Pytest retornou código {result.returncode}.",
                "output": output[-12000:],
            }

        return {"ok": False, "message": f"Comando desconhecido: {command}"}
