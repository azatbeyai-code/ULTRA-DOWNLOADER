import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from utils.validators import extract_url, detect_platform


def test_extract():
    assert extract_url("смотри https://youtu.be/abc123 тут") == "https://youtu.be/abc123"
    assert extract_url("нет ссылки") is None


def test_platforms():
    assert detect_platform("https://www.youtube.com/watch?v=x") == "youtube"
    assert detect_platform("https://youtube.com/shorts/x") == "youtube"
    assert detect_platform("https://www.instagram.com/reel/x/") == "instagram"
    assert detect_platform("https://vm.tiktok.com/x/") == "tiktok"


def test_rejects():
    assert detect_platform("https://evil.com/youtube.com") is None
    assert detect_platform("https://notyoutube.com/x") is None
    assert detect_platform("ftp://youtube.com/x") is None
    assert detect_platform("javascript:alert(1)") is None
