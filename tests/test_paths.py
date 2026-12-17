from pathlib import Path

from ultron.config import load_settings
from ultron.paths import get_runtime_paths, prepare_runtime_directories


def test_runtime_paths_are_resolved_under_custom_root(tmp_path: Path) -> None:
    settings = load_settings()
    paths = get_runtime_paths(settings, tmp_path)

    assert paths.data_dir == (tmp_path / "data").resolve()
    assert paths.memory_db == (tmp_path / "data" / "memory.sqlite3").resolve()


def test_prepare_runtime_directories_creates_private_folders(tmp_path: Path) -> None:
    settings = load_settings()
    paths = prepare_runtime_directories(settings, tmp_path)

    assert paths.data_dir.is_dir()
    assert paths.models_dir.is_dir()
    assert paths.voice_profile_dir.is_dir()
    assert paths.logs_dir.is_dir()
    assert paths.memory_db.parent.is_dir()
