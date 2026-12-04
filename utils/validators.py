from enum import Enum
import ipaddress
import re
from urllib.parse import urlparse


class Platform(str, Enum):
    YOUTUBE = "youtube"
    INSTAGRAM = "instagram"
    TIKTOK = "tiktok"


class URLValidationError(Exception):
    """Havola noto'g'ri, xavfli yoki qo'llab-quvvatlanmaydigan platformaga tegishli bo'lganda."""

    def __init__(self, reason: str, ru_message: str):
        super().__init__(reason)
        self.reason = reason
        self.ru_message = ru_message


_URL_PATTERN = re.compile(r"(https?://[^\s<>\"']+)", re.IGNORECASE)

_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
}

_INSTAGRAM_HOSTS = {
    "instagram.com",
    "www.instagram.com",
    "m.instagram.com",
}

_TIKTOK_HOSTS = {
    "tiktok.com",
    "www.tiktok.com",
    "m.tiktok.com",
    "vm.tiktok.com",
    "vt.tiktok.com",
}


def _is_unsafe_host(hostname: str) -> bool:
    host = hostname.lower().strip(".")
    if not host or host == "localhost" or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        )
    except ValueError:
        return False


def detect_platform(url: str) -> Platform:
    """Faqat ruxsat etilgan ochiq havolalarni tekshiradi va platformani qaytaradi."""
    cleaned = url.strip().strip(".,!?;:)]}>\"'")
    parsed = urlparse(cleaned)

    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise URLValidationError(
            "invalid_scheme_or_netloc",
            "⚠️ Некорректная ссылка. Отправьте корректный HTTP/HTTPS URL на видео.",
        )

    if parsed.username or parsed.password:
        raise URLValidationError(
            "credentials_in_url",
            "⚠️ Ссылка содержит запрещённые параметры доступа и не поддерживается.",
        )

    hostname = (parsed.hostname or "").lower().strip(".")
    if _is_unsafe_host(hostname):
        raise URLValidationError(
            "unsafe_host",
            "⚠️ Эта ссылка небезопасна или недоступна для обработки.",
        )

    path = parsed.path or ""

    if hostname in _YOUTUBE_HOSTS:
        if hostname == "youtu.be":
            if len(path.strip("/").split("/")) >= 1 and path.strip("/"):
                return Platform.YOUTUBE
        else:
            if path.startswith(("/watch", "/shorts/", "/embed/", "/v/", "/live/")):
                return Platform.YOUTUBE
        raise URLValidationError(
            "unsupported_youtube_url",
            "⚠️ Поддерживаются только ссылки на видео YouTube и YouTube Shorts.",
        )

    if hostname in _INSTAGRAM_HOSTS:
        if re.match(r"^/(?:[A-Za-z0-9._-]+/)?(?:reel|reels|p|tv)/[A-Za-z0-9_-]+/?$", path):
            return Platform.INSTAGRAM
        raise URLValidationError(
            "unsupported_instagram_url",
            "⚠️ Поддерживаются только публичные видео Instagram Reels и постов с видео.",
        )

    if hostname in _TIKTOK_HOSTS:
        if hostname in {"vm.tiktok.com", "vt.tiktok.com"} and path.strip("/"):
            return Platform.TIKTOK
        if re.search(r"/@[A-Za-z0-9._-]+/video/\d+", path) or re.search(r"/v/\d+", path):
            return Platform.TIKTOK
        raise URLValidationError(
            "unsupported_tiktok_url",
            "⚠️ Поддерживаются только публичные ссылки на видео TikTok.",
        )

    raise URLValidationError(
        "unsupported_platform",
        "⚠️ Платформа не поддерживается. Отправьте ссылку на YouTube, Instagram или TikTok.",
    )


def extract_and_validate_url(text: str) -> tuple[str, Platform]:
    """Matndan havolani ajratib oladi va tekshiradi."""
    if not text or not text.strip():
        raise URLValidationError(
            "empty_text",
            "⚠️ Пожалуйста, отправьте ссылку на видео из YouTube, Instagram или TikTok.",
        )

    match = _URL_PATTERN.search(text.strip())
    if not match:
        raise URLValidationError(
            "no_url_found",
            "⚠️ Некорректная ссылка. Отправьте ссылку, начинающуюся с http:// или https://.",
        )

    url = match.group(1).strip(".,!?;:)]}>\"'")
    platform = detect_platform(url)
    return url, platform
