from utils.validators import is_supported_public_url

def test_youtube():
    assert is_supported_public_url("https://youtu.be/abc123")

def test_instagram():
    assert is_supported_public_url("https://www.instagram.com/reel/example/")

def test_tiktok():
    assert is_supported_public_url("https://www.tiktok.com/@user/video/123")

def test_reject_private_or_unknown_host():
    assert not is_supported_public_url("https://example.com/video")
    assert not is_supported_public_url("file:///etc/passwd")
