import shutil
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
