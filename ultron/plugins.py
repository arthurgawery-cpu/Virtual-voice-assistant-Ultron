"""Carregamento dinâmico de plugins com manifesto, grants e isolamento de falhas."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ultron.config import Settings
from ultron.memory import MemoryStore
from ultron.security import ConfirmCallback, PinCallback, RiskLevel, SecurityManager


_PLUGIN_ID = re.compile(r"^[a-z][a-z0-9_-]{1,39}$")


@dataclass(frozen=True, slots=True)
class PluginCommand:
    name: str
    description: str
    parameters: dict[str, Any]
    permissions: tuple[str, ...]
    risk: RiskLevel


@dataclass(frozen=True, slots=True)
class PluginManifest:
    plugin_id: str
    name: str
    version: str
    description: str
    entrypoint: str
    permissions: tuple[str, ...]
    commands: tuple[PluginCommand, ...]
    directory: Path


@dataclass(slots=True)
class PluginContext:
    settings: Settings
    memory: MemoryStore
    security: SecurityManager


class PluginManager:
    """Novos plugins permanecem desativados até que o usuário conceda permissões."""

    def __init__(
        self,
        settings: Settings,
        memory: MemoryStore,
        security: SecurityManager,
    ) -> None:
        self.settings = settings
        self.memory = memory
        self.security = security
        self.plugin_dir = settings.project_root / "plugins"
        self.registry_file = Path(settings.project_root) / settings.paths.data_dir / "plugins.json"
        self.registry_file.parent.mkdir(parents=True, exist_ok=True)
        self.context = PluginContext(settings, memory, security)
        self._manifests: dict[str, PluginManifest] = {}
        self._instances: dict[str, Any] = {}
        self.scan()

    def _registry(self) -> dict[str, Any]:
        if not self.registry_file.is_file():
            return {}
        try:
            payload = json.loads(self.registry_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return payload if isinstance(payload, dict) else {}

    def _write_registry(self, registry: dict[str, Any]) -> None:
        temporary = self.registry_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")
        if sys.platform != "win32":
            temporary.chmod(0o600)
        temporary.replace(self.registry_file)

    def _read_manifest(self, folder: Path) -> PluginManifest:
        manifest_path = folder / "manifest.json"
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        plugin_id = str(raw.get("id", ""))
        if not _PLUGIN_ID.fullmatch(plugin_id):
            raise ValueError(f"ID de plugin inválido em {manifest_path}.")
        entrypoint = str(raw.get("entrypoint", "plugin.py"))
        if entrypoint != "plugin.py":
            raise ValueError("O entrypoint permitido nesta versão é plugin.py.")
        permissions = raw.get("permissions", [])
        raw_commands = raw.get("commands", [])
        if not isinstance(permissions, list) or not all(isinstance(item, str) for item in permissions):
            raise ValueError("A lista de permissões do plugin é inválida.")
        if not isinstance(raw_commands, list):
            raise ValueError("A lista de comandos do plugin é inválida.")
        commands: list[PluginCommand] = []
        for item in raw_commands:
            if not isinstance(item, dict):
                raise ValueError("Definição de comando inválida.")
            name = str(item.get("name", ""))
            if not name.startswith(plugin_id + "."):
                raise ValueError(f"O comando {name} precisa começar por '{plugin_id}.'.")
            risk = str(item.get("risk", "confirm"))
            if risk not in {"free", "confirm", "pin"}:
                raise ValueError(f"Nível de risco inválido no comando {name}.")
            command_permissions = item.get("permissions", [])
            parameters = item.get("parameters", {"type": "object", "properties": {}})
            if not isinstance(command_permissions, list) or not all(
                isinstance(value, str) for value in command_permissions
            ):
                raise ValueError(f"Permissões inválidas no comando {name}.")
            if not set(command_permissions).issubset(set(permissions)):
                raise ValueError(f"O comando {name} solicita permissão não declarada no manifesto.")
            if not isinstance(parameters, dict) or parameters.get("type") != "object":
                raise ValueError(f"Schema JSON inválido no comando {name}.")
            commands.append(
                PluginCommand(
                    name=name,
                    description=str(item.get("description", name)),
                    parameters=parameters,
                    permissions=tuple(command_permissions),
                    risk=risk,  # type: ignore[arg-type]
                )
            )
        return PluginManifest(
            plugin_id=plugin_id,
            name=str(raw.get("name", plugin_id)),
            version=str(raw.get("version", "0.0.0")),
            description=str(raw.get("description", "")),
            entrypoint=entrypoint,
            permissions=tuple(permissions),
            commands=tuple(commands),
            directory=folder.resolve(),
        )

    def scan(self) -> list[str]:
        self._manifests.clear()
        errors: list[str] = []
        if not self.plugin_dir.is_dir():
            return errors
        for folder in sorted(self.plugin_dir.iterdir()):
            if not folder.is_dir() or folder.name.startswith((".", "_")):
                continue
            try:
                manifest = self._read_manifest(folder)
                if manifest.plugin_id in self._manifests:
                    raise ValueError(f"ID de plugin duplicado: {manifest.plugin_id}")
                if not (manifest.directory / manifest.entrypoint).is_file():
                    raise ValueError(f"Entry point ausente: {manifest.directory / manifest.entrypoint}")
                self._manifests[manifest.plugin_id] = manifest
            except Exception as exc:
                errors.append(f"{folder.name}: {exc}")
        self.reload_enabled()
        return errors

    def list_plugins(self) -> list[dict[str, Any]]:
        registry = self._registry()
        result: list[dict[str, Any]] = []
        for plugin_id, manifest in sorted(self._manifests.items()):
            entry = registry.get(plugin_id, {})
            enabled = isinstance(entry, dict) and entry.get("enabled") is True
            granted = entry.get("permissions", []) if isinstance(entry, dict) else []
            result.append(
                {
                    "id": plugin_id,
                    "name": manifest.name,
                    "version": manifest.version,
                    "description": manifest.description,
                    "enabled": enabled,
                    "permissions": list(manifest.permissions),
                    "granted": list(granted) if isinstance(granted, list) else [],
                    "commands": [command.name for command in manifest.commands],
                }
            )
        return result

    def describe(self, plugin_id: str) -> PluginManifest:
        if plugin_id not in self._manifests:
            raise KeyError(f"Plugin não encontrado: {plugin_id}")
        return self._manifests[plugin_id]

    def enable(self, plugin_id: str, permissions: list[str] | None = None) -> None:
        manifest = self.describe(plugin_id)
        grants = permissions if permissions is not None else list(manifest.permissions)
        if not set(grants).issubset(set(manifest.permissions)):
            raise ValueError("Foram concedidas permissões que o manifesto não declarou.")
        registry = self._registry()
        registry[plugin_id] = {"enabled": True, "permissions": grants}
        self._write_registry(registry)
        self.reload_enabled()

    def disable(self, plugin_id: str) -> None:
        self.describe(plugin_id)
        registry = self._registry()
        entry = registry.get(plugin_id, {})
        if not isinstance(entry, dict):
            entry = {}
        entry["enabled"] = False
        registry[plugin_id] = entry
        self._write_registry(registry)
        self._instances.pop(plugin_id, None)

    def remove(self, plugin_id: str) -> None:
        manifest = self.describe(plugin_id)
        self.disable(plugin_id)
        import shutil

        shutil.rmtree(manifest.directory)
        self._manifests.pop(plugin_id, None)

    def install(self, source: str | Path) -> str:
        source_dir = Path(source).expanduser().resolve()
        if not source_dir.is_dir():
            raise ValueError("A origem precisa ser uma pasta de plugin.")
        manifest = self._read_manifest(source_dir)
        destination = self.plugin_dir / manifest.plugin_id
        if destination.exists():
            raise FileExistsError(f"Plugin já instalado: {manifest.plugin_id}")
        import shutil

        self.plugin_dir.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source_dir, destination)
        self.scan()
        return manifest.plugin_id

    def reload_enabled(self) -> list[str]:
        registry = self._registry()
        self._instances.clear()
        errors: list[str] = []
        for plugin_id, manifest in self._manifests.items():
            entry = registry.get(plugin_id, {})
            if not isinstance(entry, dict) or entry.get("enabled") is not True:
                continue
            grants = entry.get("permissions", [])
            if (
                not isinstance(grants, list)
                or not all(isinstance(grant, str) for grant in grants)
                or not set(grants).issubset(set(manifest.permissions))
            ):
                errors.append(f"{plugin_id}: o registro contém grants inválidos.")
                continue
            module_name = f"ultron_user_plugin_{plugin_id}"
            try:
                spec = importlib.util.spec_from_file_location(
                    module_name,
                    manifest.directory / manifest.entrypoint,
                )
                if spec is None or spec.loader is None:
                    raise ImportError("Não foi possível criar o loader do plugin.")
                module = importlib.util.module_from_spec(spec)
                sys.modules[module_name] = module
                spec.loader.exec_module(module)
                plugin_class = getattr(module, "Plugin", None)
                if plugin_class is None:
                    raise TypeError("O módulo precisa declarar uma classe Plugin.")
                self._instances[plugin_id] = plugin_class()
            except Exception as exc:
                sys.modules.pop(module_name, None)
                errors.append(f"{plugin_id}: falha ao carregar: {type(exc).__name__}: {exc}")
        return errors

    @staticmethod
    def _validate_parameters(command: PluginCommand, parameters: dict[str, Any]) -> None:
        schema = command.parameters
        required = schema.get("required", [])
        if isinstance(required, list):
            missing = [key for key in required if key not in parameters]
            if missing:
                raise ValueError(f"Parâmetros obrigatórios ausentes: {', '.join(map(str, missing))}")
        properties = schema.get("properties", {})
        if not isinstance(properties, dict):
            raise ValueError("Schema de parâmetros inválido.")
        for key, value in parameters.items():
            definition = properties.get(key)
            if not isinstance(definition, dict):
                if schema.get("additionalProperties") is False:
                    raise ValueError(f"Parâmetro não permitido: {key}")
                continue
            expected = definition.get("type")
            if expected == "string" and not isinstance(value, str):
                raise ValueError(f"{key} precisa ser texto.")
            if expected == "integer" and (isinstance(value, bool) or not isinstance(value, int)):
                raise ValueError(f"{key} precisa ser inteiro.")
            if expected == "number" and (
                isinstance(value, bool) or not isinstance(value, (int, float))
            ):
                raise ValueError(f"{key} precisa ser numérico.")
            if expected == "boolean" and not isinstance(value, bool):
                raise ValueError(f"{key} precisa ser verdadeiro/falso.")
            if isinstance(value, str):
                if len(value) > int(definition.get("maxLength", 4096)):
                    raise ValueError(f"{key} ultrapassa o tamanho máximo permitido.")
                if len(value) < int(definition.get("minLength", 0)):
                    raise ValueError(f"{key} está abaixo do tamanho mínimo permitido.")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if "minimum" in definition and value < definition["minimum"]:
                    raise ValueError(f"{key} está abaixo do mínimo permitido.")
                if "maximum" in definition and value > definition["maximum"]:
                    raise ValueError(f"{key} está acima do máximo permitido.")
            if "enum" in definition and value not in definition["enum"]:
                raise ValueError(f"{key} tem um valor não permitido.")

    def tool_definitions(self) -> list[dict[str, Any]]:
        registry = self._registry()
        tools: list[dict[str, Any]] = []
        for plugin_id, manifest in self._manifests.items():
            entry = registry.get(plugin_id, {})
            if not isinstance(entry, dict) or entry.get("enabled") is not True:
                continue
            granted = entry.get("permissions", [])
            for command in manifest.commands:
                if not set(command.permissions).issubset(set(granted)):
                    continue
                tools.append(
                    {
                        "type": "function",
                        "function": {
                            "name": command.name,
                            "description": command.description,
                            "parameters": command.parameters,
                        },
                    }
                )
        return tools

    def execute(
        self,
        name: str,
        parameters: dict[str, Any],
        confirm: ConfirmCallback | None = None,
        pin: PinCallback | None = None,
    ) -> dict[str, Any]:
        plugin_id = name.split(".", maxsplit=1)[0]
        manifest = self._manifests.get(plugin_id)
        plugin = self._instances.get(plugin_id)
        if manifest is None or plugin is None:
            return {"ok": False, "message": f"Plugin '{plugin_id}' está ausente ou desativado."}
        command = next((item for item in manifest.commands if item.name == name), None)
        if command is None:
            return {"ok": False, "message": f"Comando não declarado: {name}"}
        registry_entry = self._registry().get(plugin_id, {})
        grants = registry_entry.get("permissions", []) if isinstance(registry_entry, dict) else []
        if not set(command.permissions).issubset(set(grants)):
            return {"ok": False, "message": f"Permissões não concedidas para {name}."}
        try:
            self._validate_parameters(command, parameters)
            if not self.security.authorize(
                name,
                command.risk,
                confirm=confirm,
                pin=pin,
            ):
                return {"ok": False, "message": f"Ação {name} foi cancelada ou não foi autorizada."}
            result = plugin.execute(name, parameters, self.context)
            if not isinstance(result, dict) or not isinstance(result.get("ok"), bool):
                raise TypeError("O plugin deve retornar um dicionário com o campo booleano 'ok'.")
            self.memory.record_action(name, command.risk, "success" if result["ok"] else "failed", result)
            return result
        except Exception as exc:
            self.memory.record_action(name, command.risk, "plugin_error", {"error": str(exc)})
            return {
                "ok": False,
                "message": f"Falha isolada no plugin {plugin_id}: {type(exc).__name__}: {exc}",
            }
