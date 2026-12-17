from pathlib import Path

import pytest

from ultron.config import ConfigError, load_settings


def test_load_default_settings() -> None:
    settings = load_settings()
    assert settings.assistant.language == "pt-BR"
    assert settings.assistant.wake_word == "Ultron"
    assert settings.audio.sample_rate == 16000
    assert settings.security.default_policy == "confirm"
    assert settings.ai.allow_network is False
    assert settings.voice.activation_mode == "hotkey"
    assert settings.voice.whisper_model == "tiny"


def test_invalid_audio_threshold_is_rejected(tmp_path: Path) -> None:
    original = load_settings().config_path.read_text(encoding="utf-8")
    invalid = original.replace("wake_threshold = 0.55", "wake_threshold = 1.5")
    config_path = tmp_path / "settings.toml"
    config_path.write_text(invalid, encoding="utf-8")

    with pytest.raises(ConfigError, match="wake_threshold"):
        load_settings(config_path)


def test_pin_policy_uses_private_data_store_not_toml(tmp_path: Path) -> None:
    original = load_settings().config_path.read_text(encoding="utf-8")
    valid = original.replace('default_policy = "confirm"', 'default_policy = "pin"')
    config_path = tmp_path / "settings.toml"
    config_path.write_text(valid, encoding="utf-8")
    settings = load_settings(config_path)
    assert settings.security.default_policy == "pin"
    assert 'default_policy = "pin"' in config_path.read_text(encoding="utf-8")


def test_invalid_wake_word_threshold_is_rejected(tmp_path: Path) -> None:
    original = load_settings().config_path.read_text(encoding="utf-8")
    invalid = original.replace("wake_model_threshold = 0.65", "wake_model_threshold = 1.5")
    config_path = tmp_path / "settings.toml"
    config_path.write_text(invalid, encoding="utf-8")

    with pytest.raises(ConfigError, match="wake_model_threshold"):
        load_settings(config_path)


def test_invalid_activation_mode_is_rejected(tmp_path: Path) -> None:
    original = load_settings().config_path.read_text(encoding="utf-8")
    invalid = original.replace('activation_mode = "hotkey"', 'activation_mode = "automatic"')
    config_path = tmp_path / "settings.toml"
    config_path.write_text(invalid, encoding="utf-8")

    with pytest.raises(ConfigError, match="activation_mode"):
        load_settings(config_path)


def test_missing_config_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="não encontrado"):
        load_settings(tmp_path / "missing.toml")
