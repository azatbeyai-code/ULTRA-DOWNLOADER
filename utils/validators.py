import re
from urllib.parse import urlparse


class URLValidationError(ValueError):
    def __init__(self, ru_message: str):
        super().__init__(ru_message)
        self.ru_message = ru_message


PLATFORMS = {
    "youtube.com": "youtube",
    "www.youtube.com": "youtube",
    "m.youtube.com": "youtube",
    "youtu.be": "youtube",
    "www.youtu.be": "youtube",
    "instagram.com": "instagram",
    "www.instagram.com": "instagram",
    "m.instagram.com": "instagram",
    "tiktok.com": "tiktok",
    "www.tiktok.com": "tiktok",
    "vm.tiktok.com": "tiktok",
    "vt.tiktok.com": "tiktok",
}
URL_PATTERN = re.compile(r"https?://[^\s<>]+", re.IGNORECASE)


def extract_and_validate_url(text: str) -> tuple[str, str]:
    match = URL_PATTERN.search(text or "")
    if not match:
        raise URLValidationError("❌ Отправьте корректную ссылку на видео.")
    url = match.group(0).rstrip(".,!?;:)]}\"'")
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise URLValidationError("❌ Некорректная ссылка. Проверьте адрес.")
    host = parsed.hostname.lower().rstrip(".")
    platform = PLATFORMS.get(host)
    if not platform:
        raise URLValidationError(
            "❌ Этот тип ссылки не поддерживается. Отправьте корректную ссылку на доступное видео."
        )
    if not parsed.path or parsed.path == "/":
        raise URLValidationError("❌ В ссылке не найдено видео.")
    return url, platform
