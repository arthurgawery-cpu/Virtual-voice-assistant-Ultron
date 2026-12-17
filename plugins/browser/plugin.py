"""Busca e controle de abas Chromium via CDP estritamente em loopback."""
from __future__ import annotations

import ipaddress
import shutil
import subprocess
from typing import Any
from urllib.parse import urlsplit

from ultron.plugins import PluginContext


def _validated_url(value: str) -> str:
    url = value.strip()
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Use uma URL HTTP/HTTPS válida, sem credenciais embutidas.")
    host = parsed.hostname.casefold().rstrip(".")
    if host in {"localhost", "metadata.google.internal"} or host.endswith((".localhost", ".local")):
        raise ValueError("Navegação para host local bloqueada.")
    try:
        address = ipaddress.ip_address(host)
        if not address.is_global:
            raise ValueError("Navegação para endereço IP privado ou local bloqueada.")
    except ValueError as exc:
        if "blocked" in str(exc).casefold() or "bloqueada" in str(exc).casefold():
            raise
    return url


class Plugin:
    @staticmethod
    def _open_search(query: str) -> dict[str, Any]:
        opener = shutil.which("xdg-open")
        if opener is None:
            return {"ok": False, "message": "xdg-open não encontrado neste desktop."}
        from urllib.parse import quote_plus
        url = f"https://duckduckgo.com/?q={quote_plus(query)}"
        subprocess.Popen([opener, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True, "message": "Pesquisa aberta no navegador padrão."}

    @staticmethod
    def _with_browser(operation: str, parameters: dict[str, Any]) -> dict[str, Any]:
        try:
            from playwright.sync_api import Error as PlaywrightError, sync_playwright
        except ImportError as exc:
            raise RuntimeError("Playwright ausente. Reinstale com o extra browser-control.") from exc
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.connect_over_cdp("http://127.0.0.1:9222", timeout=4000)
                pages = [page for context in browser.contexts for page in context.pages]
                if operation == "browser.tabs_list":
                    tabs = []
                    for index, page in enumerate(pages):
                        try:
                            tabs.append({"index": index, "title": page.title(), "url": page.url, "active": page.evaluate("() => document.visibilityState === 'visible'")})
                        except Exception:
                            tabs.append({"index": index, "title": "(indisponível)", "url": page.url})
                    return {"ok": True, "message": f"{len(tabs)} aba(s) conectada(s).", "tabs": tabs}
                if not pages:
                    return {"ok": False, "message": "Nenhuma aba disponível no Chromium conectado."}
                if operation == "browser.tab_open":
                    url = _validated_url(str(parameters["url"]))
                    page = pages[0].context.new_page()
                    page.goto(url, wait_until="domcontentloaded", timeout=20000)
                    return {"ok": True, "message": f"Nova aba aberta: {page.url}", "title": page.title()}
                index = int(parameters.get("index", 0))
                if not 0 <= index < len(pages):
                    raise ValueError(f"Índice inválido. Existem {len(pages)} abas.")
                page = pages[index]
                if operation == "browser.tab_focus":
                    page.bring_to_front()
                    return {"ok": True, "message": f"Aba {index} em foco: {page.title()}"}
                if operation == "browser.tab_close":
                    if len(pages) <= 1:
                        raise ValueError("O Ultron não fecha a última aba do navegador.")
                    page.close()
                    return {"ok": True, "message": f"Aba {index} fechada."}
                if operation == "browser.tab_navigate":
                    url = _validated_url(str(parameters["url"]))
                    page.goto(url, wait_until="domcontentloaded", timeout=20000)
                    return {"ok": True, "message": f"Aba {index} navegou para {page.url}", "title": page.title()}
                if operation == "browser.tab_reload":
                    page.reload(wait_until="domcontentloaded", timeout=20000)
                    return {"ok": True, "message": f"Aba {index} recarregada."}
                return {"ok": False, "message": f"Operação desconhecida: {operation}"}
        except (PlaywrightError, OSError, TimeoutError) as exc:
            raise RuntimeError(
                "Não foi possível conectar ao Chromium. Inicie uma instância dedicada com "
                "--remote-debugging-port=9222 e perfil local separado. "
                f"Detalhe: {exc}"
            ) from exc

    def execute(self, command: str, parameters: dict[str, Any], context: PluginContext) -> dict[str, Any]:
        if command == "browser.search":
            query = str(parameters["query"]).strip()
            return self._open_search(query) if query else {"ok": False, "message": "Consulta vazia."}
        if command in {
            "browser.tabs_list", "browser.tab_open", "browser.tab_focus",
            "browser.tab_close", "browser.tab_navigate", "browser.tab_reload",
        }:
            return self._with_browser(command, parameters)
        return {"ok": False, "message": f"Comando desconhecido: {command}"}
