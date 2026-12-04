import pytest

from utils.validators import Platform, URLValidationError, detect_platform, extract_and_validate_url


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", Platform.YOUTUBE),
        ("https://youtu.be/dQw4w9WgXcQ", Platform.YOUTUBE),
        ("https://www.youtube.com/shorts/abc123XYZ", Platform.YOUTUBE),
        ("https://www.instagram.com/reel/Cxyz123abc/", Platform.INSTAGRAM),
        ("https://www.instagram.com/p/Cxyz123abc/", Platform.INSTAGRAM),
        ("https://www.tiktok.com/@username/video/7123456789012345678", Platform.TIKTOK),
        ("https://vm.tiktok.com/ZMr123abc/", Platform.TIKTOK),
    ],
)
def test_valid_urls(url: str, expected: Platform) -> None:
    assert detect_platform(url) == expected


@pytest.mark.parametrize(
    "bad_url",
    [
        "not a url",
        "ftp://example.com/video.mp4",
        "http://127.0.0.1/video.mp4",
        "http://192.168.1.1/test",
        "https://vimeo.com/123456789",
        "https://example.com/watch?v=123",
        "https://www.youtube.com/channel/UC12345",
    ],
)
def test_invalid_or_unsafe_urls(bad_url: str) -> None:
    with pytest.raises(URLValidationError):
        detect_platform(bad_url)


def test_extract_from_message_text() -> None:
    msg = "Mana havola: https://youtu.be/dQw4w9WgXcQ, tekshirib ko'ring."
    url, platform = extract_and_validate_url(msg)
    assert url == "https://youtu.be/dQw4w9WgXcQ"
    assert platform == Platform.YOUTUBE
