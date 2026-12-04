import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
MAX_CONCURRENT = int(os.getenv("MAX_CONCURRENT", "2"))
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "50"))
MAX_FILE_BYTES = MAX_FILE_MB * 1024 * 1024
DOWNLOAD_DIR = os.getenv("DOWNLOAD_DIR", "downloads")
RETRIES = 3

CAPTION = "@Juklep24_bot\n\n✨ Скачивай легко — наслаждайся без границ!"

START_TEXT = (
    "Привет! 👋\n\nЯ — ULTRA DOWNLOADER.\n\n"
    "Отправь ссылку на видео из YouTube, Instagram или TikTok.\n\n"
    "Я подготовлю для тебя:\n🎬 Видео в формате MP4\n🎵 Аудио в формате MP3\n\n"
    "Просто отправь ссылку!"
)

ERRORS = {
    "invalid_url": "❌ Это не похоже на ссылку. Отправь корректную ссылку на видео.",
    "unsupported": "❌ Эта платформа не поддерживается. Доступны YouTube, Instagram и TikTok.",
    "not_found": "❌ Видео не найдено или было удалено.",
    "private": "🔒 Видео закрытое или ограничено. Я скачиваю только публичные видео.",
    "bot_check": "⚠️ YouTube требует подтверждение или вход в аккаунт. Попробуй другую ссылку или повтори позже.",
    "download": "❌ Не удалось скачать видео. Попробуй позже.",
    "ffmpeg": "❌ Ошибка обработки видео. Попробуй другую ссылку.",
    "too_big": "📦 Файл слишком большой для отправки через Telegram (лимит {mb} МБ).",
    "send": "❌ Не удалось отправить файл в Telegram. Попробуй позже.",
}
