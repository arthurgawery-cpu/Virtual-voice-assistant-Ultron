from __future__ import annotations

from pathlib import Path

import pytest

from ultron.config import load_settings
from ultron.voice.models import _download_verified


def test_download_verified_rejects_zero_byte_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from ultron.voice import models

    class EmptyResponse:
        def __enter__(self) -> EmptyResponse:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self, size: int = -1) -> bytes:
            return b""

    monkeypatch.setattr(models.urllib.request, "urlopen", lambda *args, **kwargs: EmptyResponse())
    with pytest.raises(RuntimeError, match="vazio"):
        _download_verified("https://example.invalid/model", tmp_path / "model.bin")


def test_download_verified_does_not_replace_destination_on_hash_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ultron.voice import models

    class Response:
        def __init__(self) -> None:
            self.done = False

        def __enter__(self) -> Response:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self, size: int = -1) -> bytes:
            if self.done:
                return b""
            self.done = True
            return b"test"

    monkeypatch.setattr(models.urllib.request, "urlopen", lambda *args, **kwargs: Response())
    target = tmp_path / "model.bin"
    target.write_bytes(b"previous")
    with pytest.raises(RuntimeError, match="Hash MD5"):
        _download_verified(
            "https://example.invalid/model",
            target,
            expected_size=4,
            expected_md5="00000000000000000000000000000000",
        )
    assert target.read_bytes() == b"previous"
