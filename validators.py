from urllib.parse import urlparse

ALLOWED_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be",
    "instagram.com", "www.instagram.com", "tiktok.com", "www.tiktok.com",
    "vm.tiktok.com", "vt.tiktok.com",
}

def is_supported_public_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
        host = (parsed.hostname or "").lower()
        return parsed.scheme in {"http", "https"} and host in ALLOWED_HOSTS
    except Exception:
        return False
