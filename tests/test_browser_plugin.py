import pytest

from plugins.browser.plugin import _validated_url


def test_browser_accepts_public_https() -> None:
    assert _validated_url("https://example.com/docs") == "https://example.com/docs"


@pytest.mark.parametrize("url", [
    "file:///etc/passwd",
    "http://127.0.0.1:8080",
    "http://192.168.1.1",
    "http://localhost",
    "https://user:secret@example.com",
])
def test_browser_blocks_local_or_unsafe_urls(url: str) -> None:
    with pytest.raises(ValueError):
        _validated_url(url)
