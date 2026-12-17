"""Cliente HTTP restrito à instância Ollama local."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlparse


class OllamaError(RuntimeError):
    """Falha na comunicação com a instância Ollama local."""


class OllamaClient:
    """Cliente sem dependências externas; recusa endereços fora de loopback."""

    def __init__(self, base_url: str, model: str, timeout: float = 120.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model.strip()
        self.timeout = timeout
        host = urlparse(self.base_url).hostname
        if host not in {"127.0.0.1", "localhost", "::1"}:
            raise OllamaError("Por privacidade, o Ultron só aceita um Ollama executado neste computador.")

    def _request(self, endpoint: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}{endpoint}",
            data=data,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="GET" if payload is None else "POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise OllamaError(
                f"Não foi possível acessar Ollama em {self.base_url}. "
                "Confirme se o serviço local está em execução."
            ) from exc
        if not isinstance(result, dict):
            raise OllamaError("Ollama retornou uma resposta em formato inesperado.")
        return result

    def list_models(self) -> list[dict[str, Any]]:
        payload = self._request("/api/tags")
        models = payload.get("models", [])
        return models if isinstance(models, list) else []

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if not self.model:
            raise OllamaError(
                "Nenhum modelo local foi selecionado. Configure com 'ultron ai use qwen2.5:3b'."
            )
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "keep_alive": "2m",
            "options": {"num_ctx": 2048, "num_predict": 256, "temperature": 0.2},
        }
        if tools:
            payload["tools"] = tools
        result = self._request("/api/chat", payload)
        message = result.get("message")
        if not isinstance(message, dict):
            raise OllamaError("A resposta do modelo não contém um objeto message.")
        return message

    def pull_model(self, model: str) -> list[str]:
        """Puxa um modelo somente após chamada explícita do usuário."""
        if not model or len(model) > 120 or any(char.isspace() for char in model):
            raise ValueError("Informe um identificador de modelo Ollama válido.")
        payload = json.dumps({"name": model, "stream": True}).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/api/pull",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        events: list[str] = []
        try:
            with urllib.request.urlopen(request, timeout=3600) as response:
                while line := response.readline():
                    try:
                        event = json.loads(line.decode("utf-8"))
                    except json.JSONDecodeError:
                        continue
                    status = str(event.get("status", ""))
                    if status:
                        events.append(status)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise OllamaError(f"Falha ao baixar o modelo {model}: {exc}") from exc
        return events
