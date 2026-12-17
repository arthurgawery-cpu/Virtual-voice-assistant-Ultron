from dataclasses import replace
from pathlib import Path

import pytest

from ultron.config import load_settings


def test_log_mel_shape_and_private_positive_sample(tmp_path: Path) -> None:
    np = pytest.importorskip("numpy")
    from ultron.voice.wake_training import SAMPLE_RATE, audio_features, save_wake_sample, wake_sample_counts

    features = audio_features(np.zeros(SAMPLE_RATE, dtype=np.float32))
    assert features.shape == (1, 1, 40, 98)
    settings = load_settings()
    settings = replace(
        settings,
        project_root=tmp_path,
        paths=replace(settings.paths, data_dir="data"),
    )
    sample = save_wake_sample(settings, "positive", np.ones(SAMPLE_RATE, dtype=np.float32) * 0.1)
    assert sample.is_file()
    assert wake_sample_counts(settings) == {"positive": 1, "negative": 0}


def test_wake_sample_rejects_invalid_labels_and_silence(tmp_path: Path) -> None:
    np = pytest.importorskip("numpy")
    from ultron.voice.wake_training import SAMPLE_RATE, save_wake_sample

    settings = load_settings()
    settings = replace(settings, project_root=tmp_path, paths=replace(settings.paths, data_dir="data"))
    with pytest.raises(ValueError):
        save_wake_sample(settings, "other", np.ones(SAMPLE_RATE, dtype=np.float32))
    with pytest.raises(ValueError):
        save_wake_sample(settings, "negative", np.zeros(SAMPLE_RATE, dtype=np.float32))
