from dataclasses import replace
from pathlib import Path

import pytest

from ultron.config import load_settings
from ultron.memory import MemoryStore
from ultron.security import SecurityError, SecurityManager


def create_manager(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SecurityManager:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    settings = load_settings()
    settings = replace(
        settings,
        project_root=home,
        paths=replace(settings.paths, data_dir="data", memory_db="data/memory.sqlite3"),
        security=replace(settings.security, protected_paths=()),
    )
    return SecurityManager(settings, MemoryStore(home / "data" / "memory.sqlite3"))


def test_pin_uses_scrypt_and_never_stores_plaintext(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manager = create_manager(tmp_path, monkeypatch)
    manager.set_pin("123456")
    assert manager.has_pin()
    assert manager.verify_pin("123456")
    assert not manager.verify_pin("000000")
    stored = manager.security_file.read_text(encoding="utf-8")
    assert "123456" not in stored
    assert "scrypt" in stored


def test_path_policy_rejects_system_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manager = create_manager(tmp_path, monkeypatch)
    with pytest.raises(SecurityError):
        manager.safe_user_path("/etc/passwd")


def test_undo_restores_file_from_backup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = create_manager(tmp_path, monkeypatch)
    source = Path.home() / "Documents" / "note.txt"
    source.parent.mkdir(parents=True)
    source.write_text("original", encoding="utf-8")
    manager.backup_file(source)
    source.write_text("edited", encoding="utf-8")

    restored = manager.undo_last_file_operation()
    assert restored == str(source.resolve())
    assert source.read_text(encoding="utf-8") == "original"
