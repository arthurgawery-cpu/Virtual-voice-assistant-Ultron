from dataclasses import replace
from ultron.assistant import AssistantCore, _safe_calculate
from ultron.config import load_settings


def test_calculator_supports_arithmetic() -> None:
    assert _safe_calculate("2 + 3 * 4") == 14
    assert _safe_calculate("(10 - 2) / 4") == 2


def test_deterministic_answer_does_not_require_ollama(tmp_path) -> None:
    settings = load_settings()
    settings = replace(
        settings,
        project_root=tmp_path,
        paths=replace(settings.paths, data_dir="data", memory_db="data/memory.sqlite3"),
    )
    core = AssistantCore(settings)
    assert "14" in core.handle("calcule 2 + 3 * 4")
