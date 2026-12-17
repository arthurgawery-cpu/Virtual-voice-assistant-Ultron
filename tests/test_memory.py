from pathlib import Path

from ultron.memory import MemoryStore


def test_memory_features_persist(tmp_path: Path) -> None:
    store = MemoryStore(tmp_path / "memory.sqlite3")
    store.set_preference("language", "pt-BR")
    assert store.get_preferences()["language"] == "pt-BR"
    note_id = store.add_note("Projeto", "Conteúdo local.")
    assert store.get_note(note_id)["title"] == "Projeto"
    task_id = store.add_task("Revisar código")
    assert store.complete_task(task_id)
    reminder_id = store.add_reminder("Pausa", "2000-01-01T12:00:00+00:00")
    assert store.due_reminders("2000-01-02T12:00:00+00:00")[0]["id"] == reminder_id
    assert store.complete_reminder(reminder_id)
    store.record_action("files.trash", "pin", "authorized")
    store.record_speaker_event(0.9, True, True)
    store.record_speaker_event(0.8, True, False)
    store.record_speaker_event(0.2, False, True)
    assert store.speaker_metrics()["false_accepts"] == 1
    assert store.speaker_metrics()["false_rejects"] == 1
