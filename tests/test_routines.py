from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from ultron.config import load_settings
from ultron.memory import MemoryStore
from ultron.routines import (
    RoutineError,
    create_routine,
    list_routines,
    run_due_routines,
    run_routine,
    set_routine_enabled,
    validate_steps,
)


def make_settings(tmp_path: Path):
    settings = load_settings()
    return replace(
        settings,
        project_root=tmp_path,
        paths=replace(
            settings.paths,
            data_dir="data",
            models_dir="data/models",
            voice_profile_dir="data/voice-profile",
            logs_dir="data/logs",
            memory_db="data/memory.sqlite3",
        ),
    )


def test_routine_is_saved_disabled_and_can_run_manually(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    memory = MemoryStore(tmp_path / "data" / "memory.sqlite3")
    routine_id = create_routine(
        settings,
        "Pausa",
        "manual",
        [{"action": "add_reminder", "message": "Beber água", "in_minutes": 5}],
    )
    assert list_routines(settings)[0]["enabled"] is False
    result = run_routine(settings, memory, routine_id)
    assert result["ok"] is True
    reminders = memory.list_reminders()
    assert len(reminders) == 1
    assert reminders[0]["message"] == "Beber água"


def test_daily_routine_runs_once_per_local_day(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    memory = MemoryStore(tmp_path / "data" / "memory.sqlite3")
    routine_id = create_routine(
        settings,
        "Agenda diária",
        "daily",
        [{"action": "add_reminder", "message": "Revisar agenda", "in_minutes": 5}],
        time_of_day="00:00",
    )
    assert set_routine_enabled(settings, routine_id, True)
    now = datetime.now().astimezone()
    assert len(run_due_routines(settings, memory, now)) == 1
    assert run_due_routines(settings, memory, now + timedelta(seconds=10)) == []
    assert len(memory.list_reminders()) == 1


def test_automation_steps_validate_public_urls_and_battery_conditions() -> None:
    steps = validate_steps([
        {"action": "open_url", "url": "https://example.com"},
        {"action": "lock_screen"},
        {
            "action": "condition",
            "when": {"battery_below": 20, "weekday": [0, 1, 2, 3, 4]},
            "then": [{"action": "notify", "message": "Bateria baixa"}],
        },
    ])
    assert steps[0]["action"] == "open_url"
    assert steps[1]["action"] == "lock_screen"
    assert steps[2]["when"]["battery_below"] == 20
    with pytest.raises(RoutineError):
        validate_steps([{"action": "open_url", "url": "http://127.0.0.1:8080"}])
    with pytest.raises(RoutineError):
        validate_steps([{"action": "condition", "when": {"battery_below": 0}, "then": [{"action": "notify", "message": "x"}]}])


def test_condition_steps_validate_filters() -> None:
    steps = validate_steps([{
        "action": "condition",
        "when": {"weekday": [0, 1, 2, 3, 4], "after": "08:00", "before": "18:00"},
        "then": [{"action": "notify", "message": "Dia útil"}],
        "else": [{"action": "notify", "message": "Fora do horário"}],
    }])
    assert steps[0]["action"] == "condition"
    assert steps[0]["then"][0]["action"] == "notify"
    with pytest.raises(RoutineError):
        validate_steps([{"action": "condition", "when": {"weekday": [9]}, "then": [{"action": "notify", "message": "x"}]}])
    with pytest.raises(RoutineError):
        validate_steps([{"action": "shell", "command": "echo unsafe"}])


def test_condition_executes_matching_branch(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    memory = MemoryStore(tmp_path / "data" / "memory.sqlite3")
    current_weekday = datetime.now().astimezone().weekday()
    routine_id = create_routine(
        settings,
        "Condição",
        "manual",
        [{
            "action": "condition",
            "when": {"weekday": [current_weekday]},
            "then": [{"action": "add_reminder", "message": "Ramo correto", "in_minutes": 5}],
            "else": [{"action": "add_reminder", "message": "Ramo incorreto", "in_minutes": 5}],
        }],
    )
    result = run_routine(settings, memory, routine_id)
    assert result["ok"] is True
    assert memory.list_reminders()[0]["message"] == "Ramo correto"
