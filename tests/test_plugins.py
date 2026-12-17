import shutil
import zipfile
from dataclasses import replace
from pathlib import Path

from ultron.config import load_settings
from ultron.memory import MemoryStore
from ultron.plugins import PluginManager
from ultron.security import SecurityManager


def create_manager(tmp_path: Path, monkeypatch):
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
    shutil.copytree(Path(__file__).resolve().parents[1] / "plugins", home / "plugins")
    memory = MemoryStore(home / "data" / "memory.sqlite3")
    manager = PluginManager(settings, memory, SecurityManager(settings, memory))
    return manager


def test_plugins_are_disabled_until_granted(tmp_path: Path, monkeypatch) -> None:
    manager = create_manager(tmp_path, monkeypatch)
    assert all(not item["enabled"] for item in manager.list_plugins())
    assert manager.tool_definitions() == []
    manager.enable("productivity", ["memory.notes"])
    names = [item["function"]["name"] for item in manager.tool_definitions()]
    assert "productivity.note_add" in names
    assert "productivity.task_add" not in names
    manager.enable("developer", ["developer.git.read"])
    names = [item["function"]["name"] for item in manager.tool_definitions()]
    assert "developer.git_status" in names
    assert "developer.run_tests" not in names


def test_plugin_parameter_schema_blocks_out_of_range_value(tmp_path: Path, monkeypatch) -> None:
    manager = create_manager(tmp_path, monkeypatch)
    manager.enable("system")
    outcome = manager.execute("system.set_volume", {"percent": 101}, confirm=lambda _name: True)
    assert outcome["ok"] is False


def test_file_plugin_archives_and_blocks_zip_slip(tmp_path: Path, monkeypatch) -> None:
    manager = create_manager(tmp_path, monkeypatch)
    manager.enable("files")
    home = Path.home()
    source = home / "Documents" / "project"
    source.mkdir(parents=True)
    (source / "readme.txt").write_text("arquivo local", encoding="utf-8")
    archive = home / "Documents" / "project.zip"

    created = manager.execute(
        "files.archive",
        {"source": str(source), "destination": str(archive)},
        confirm=lambda _action: True,
    )
    assert created["ok"] is True

    destination = home / "Documents" / "extracted"
    extracted = manager.execute(
        "files.unarchive",
        {"source": str(archive), "destination": str(destination)},
        confirm=lambda _action: True,
    )
    assert extracted["ok"] is True
    assert (destination / "project" / "readme.txt").read_text(encoding="utf-8") == "arquivo local"

    unsafe_zip = home / "Documents" / "unsafe.zip"
    with zipfile.ZipFile(unsafe_zip, "w") as malicious:
        malicious.writestr("../outside.txt", "não deve sair da pasta")
    unsafe_target = home / "Documents" / "unsafe-out"
    blocked = manager.execute(
        "files.unarchive",
        {"source": str(unsafe_zip), "destination": str(unsafe_target)},
        confirm=lambda _action: True,
    )
    assert blocked["ok"] is False
    assert not (home / "Documents" / "outside.txt").exists()
