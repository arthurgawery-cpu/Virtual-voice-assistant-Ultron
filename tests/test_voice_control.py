from ultron.voice.control import is_cancel_phrase, normalize_text


def test_cancel_phrase_is_accent_and_case_insensitive() -> None:
    assert is_cancel_phrase("CANCELA!")
    assert is_cancel_phrase("silêncio")
    assert is_cancel_phrase("Pare.")


def test_cancel_phrase_requires_complete_command() -> None:
    assert not is_cancel_phrase("não para de falar")
    assert not is_cancel_phrase("parabéns")
    assert not is_cancel_phrase("cancela a música e abra o navegador")


def test_text_normalization_removes_accents_and_punctuation() -> None:
    assert normalize_text("  Olá, MUNDO! ") == "ola mundo"
