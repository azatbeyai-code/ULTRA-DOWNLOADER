from urllib.parse import urlparse

ALLOWED_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be",
    "instagram.com", "www.instagram.com",
    "tiktok.com", "www.tiktok.com", "vm.tiktok.com", "vt.tiktok.com",
}

def is_supported_public_url(value: str) -> bool:
    if not isinstance(value, str):
        return False

    try:
        parsed = urlparse(value.strip())

        if parsed.scheme not in ("http", "https"):
            return False

        host = (parsed.hostname or "").lower()
        return host in ALLOWED_HOSTS and bool(parsed.path and parsed.path != "/")

    except (ValueError, TypeError):
        return False