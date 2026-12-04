# ULTRA DOWNLOADER

Telegram-бот (@Juklep24_bot): скачивает публичные видео YouTube / Instagram / TikTok и отправляет MP4 + MP3.

## Запуск
1. Python 3.11+, установленные `ffmpeg` и `ffprobe`.
2. `pip install -r requirements.txt`
3. Переменная окружения `BOT_TOKEN` (на FadeHost — в Environment Variables; локально — `.env` по образцу `.env.example`).
4. `python bot.py`

## Тесты
`pytest`

## Заметки
- Только публичные видео; обход входа/DRM не выполняется.
- Лимит Telegram для ботов — 50 МБ (`MAX_FILE_MB`).
- Платформы могут менять защиту — регулярно обновляйте `yt-dlp`.
