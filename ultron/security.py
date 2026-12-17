"""Políticas de autorização, PIN local e operações de arquivos reversíveis."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import shutil
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from ultron.config import Settings
from ultron.memory import MemoryStore

RiskLevel = Literal["free", "confirm", "pin"]
ConfirmCallback = Callable[[str], bool]
PinCallback = Callable[[], str | None]


class SecurityError(RuntimeError):
    """Uma operação foi bloqueada pela política de segurança."""


class SecurityManager:
    """Autoriza ferramentas e limita mudanças de arquivos ao espaço pessoal."""

    def __init__(self, settings: Settings, memory: MemoryStore) -> None:
        self.settings = settings
        self.memory = memory
        self.data_dir = self._resolve(settings.paths.data_dir)
        self.security_file = self.data_dir / "security.json"
        self.trash_dir = self.data_dir / "trash"
        self.backup_dir = self.data_dir / "backups"
        self.journal_file = self.data_dir / "file-journal.json"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._restrict_permissions(self.data_dir)

    def _resolve(self, value: str) -> Path:
        candidate = Path(value).expanduser()
        if candidate.is_absolute():
            return candidate.resolve()
        return (self.settings.project_root / candidate).resolve()

    @staticmethod
    def _restrict_permissions(path: Path) -> None:
        if os.name != "nt":
            try:
                path.chmod(0o700)
            except OSError:
                pass

    def _read_security_file(self) -> dict[str, str]:
        if not self.security_file.is_file():
            return {}
        try:
            raw = json.loads(self.security_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        if not isinstance(raw, dict):
            return {}
        return {str(key): str(value) for key, value in raw.items()}

    def set_pin(self, pin: str) -> None:
        if len(pin) < 6 or not pin.isdigit():
            raise ValueError("O PIN precisa ter pelo menos 6 dígitos numéricos.")
        salt = secrets.token_bytes(16)
        derived = hashlib.scrypt(pin.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
        record = {
            "algorithm": "scrypt",
            "salt": salt.hex(),
            "digest": derived.hex(),
        }
        temporary = self.security_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(record), encoding="utf-8")
        if os.name != "nt":
            temporary.chmod(0o600)
        os.replace(temporary, self.security_file)

    def has_pin(self) -> bool:
        record = self._read_security_file()
        return record.get("algorithm") == "scrypt" and bool(record.get("salt")) and bool(record.get("digest"))

    def verify_pin(self, pin: str) -> bool:
        record = self._read_security_file()
        if not self.has_pin():
            return False
        try:
            salt = bytes.fromhex(record["salt"])
            expected = bytes.fromhex(record["digest"])
            actual = hashlib.scrypt(pin.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
        except (KeyError, ValueError):
            return False
        return hmac.compare_digest(actual, expected)

    def authorize(
        self,
        action: str,
        risk: RiskLevel,
        confirm: ConfirmCallback | None = None,
        pin: PinCallback | None = None,
    ) -> bool:
        accepted = False
        if risk == "free":
            accepted = True
        elif risk == "confirm" and confirm is not None:
            accepted = bool(confirm(action))
        elif risk == "pin" and pin is not None and self.has_pin():
            candidate = pin()
            accepted = candidate is not None and self.verify_pin(candidate)

        outcome = "authorized" if accepted else "denied"
        self.memory.record_action(action, risk, outcome)
        return accepted

    def safe_user_path(self, value: str, allow_missing: bool = True) -> Path:
        candidate = Path(value).expanduser()
        resolved = candidate.resolve(strict=False)
        home = Path.home().resolve()
        if resolved != home and home not in resolved.parents:
            raise SecurityError("Por segurança, o Ultron só altera arquivos dentro da sua pasta pessoal.")
        protected_defaults = (
            home / ".ssh",
            home / ".gnupg",
            home / ".config" / "autostart",
            Path("/etc"),
            Path("/usr"),
            Path("/bin"),
            Path("/sbin"),
            Path("/boot"),
            Path("/proc"),
            Path("/sys"),
            Path("/dev"),
        )
        configured = [self._resolve(item) for item in self.settings.security.protected_paths]
        for protected in (*protected_defaults, *configured):
            if resolved == protected or protected in resolved.parents:
                raise SecurityError(f"O caminho está protegido: {protected}")
        if not allow_missing and not resolved.exists():
            raise FileNotFoundError(resolved)
        return resolved

    def backup_file(self, source: str | Path) -> Path:
        path = self.safe_user_path(str(source), allow_missing=False)
        if not path.is_file():
            raise SecurityError("Somente arquivos regulares podem receber backup automático.")
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        destination = self.backup_dir / f"{stamp}-{secrets.token_hex(4)}-{path.name}"
        shutil.copy2(path, destination)
        if os.name != "nt":
            destination.chmod(0o600)
        entries = self._journal()
        entries.append({"kind": "backup", "source": str(path), "target": str(destination)})
        self._save_journal(entries)
        return destination

    def _journal(self) -> list[dict[str, str]]:
        if not self.journal_file.is_file():
            return []
        try:
            data = json.loads(self.journal_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        return data if isinstance(data, list) else []

    def _save_journal(self, entries: list[dict[str, str]]) -> None:
        temporary = self.journal_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
        if os.name != "nt":
            temporary.chmod(0o600)
        os.replace(temporary, self.journal_file)

    def move_to_trash(self, value: str) -> Path:
        source = self.safe_user_path(value, allow_missing=False)
        if source == Path.home().resolve():
            raise SecurityError("A pasta pessoal inteira não pode ser enviada à lixeira.")
        self.trash_dir.mkdir(parents=True, exist_ok=True)
        target = self.trash_dir / f"{secrets.token_hex(8)}-{source.name}"
        shutil.move(str(source), str(target))
        entries = self._journal()
        entries.append({"kind": "trash", "source": str(source), "target": str(target)})
        self._save_journal(entries)
        return target

    def undo_last_file_operation(self) -> str:
        entries = self._journal()
        if not entries:
            raise SecurityError("Não há operação de arquivo para desfazer.")
        entry = entries[-1]
        kind = entry.get("kind")
        source = Path(entry["source"])
        target = Path(entry["target"])
        self.safe_user_path(str(source), allow_missing=True)
        if not target.exists():
            raise FileNotFoundError(target)

        if kind == "trash":
            source.parent.mkdir(parents=True, exist_ok=True)
            if source.exists():
                raise FileExistsError(f"O destino original já existe: {source}")
            shutil.move(str(target), str(source))
        elif kind == "backup":
            if not source.is_file() or not target.is_file():
                raise SecurityError("O backup ou o arquivo original não é válido.")
            safety_copy = self.backup_dir / (
                f"before-undo-{secrets.token_hex(4)}-{source.name}"
            )
            shutil.copy2(source, safety_copy)
            shutil.copy2(target, source)
        else:
            raise SecurityError("A última operação não pode ser desfeita automaticamente.")

        entries.pop()
        self._save_journal(entries)
        return str(source)
