import pytest

from utils.validators import URLValidationError, extract_and_validate_url


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.youtube.com/watch?v=abc123", "youtube"),
        ("https://youtu.be/abc123", "youtube"),
        ("https://www.instagram.com/reel/abc123/", "instagram"),
        ("https://www.tiktok.com/@user/video/123456", "tiktok"),
        ("https://vm.tiktok.com/abc123/", "tiktok"),
    ],
)
def test_supported_urls(url, expected):
    assert extract_and_validate_url(url)[1] == expected


def test_url_can_be_extracted_from_message():
    url, platform = extract_and_validate_url(
        "Please download https://youtu.be/abc123 thanks"
    )
    assert url == "https://youtu.be/abc123"
    assert platform == "youtube"


@pytest.mark.parametrize(
    "text",
    ["hello", "https://example.com/video", "https://youtube.com/"],
)
def test_rejects_invalid_or_unsupported_urls(text):
    with pytest.raises(URLValidationError):
        extract_and_validate_url(text)
