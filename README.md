# ULTRA DOWNLOADER — @Juklep24_bot

Telegram bot for publicly accessible videos from YouTube, YouTube Shorts, Instagram Reels/posts, and TikTok. It prepares MP4 and, when audio exists, a separate MP3.

## Requirements
- Python 3.11+
- FFmpeg and FFprobe installed on the host
- BOT_TOKEN environment variable

## Local setup
1. Install dependencies: pip install -r requirements.txt
2. Copy .env.example to .env and set BOT_TOKEN.
3. Install FFmpeg/FFprobe and ensure both commands are on PATH.
4. Run tests: pytest -q
5. Start: python bot.py

## FadeHost
Set BOT_TOKEN (required), MAX_FILE_MB (default 49), MAX_CONCURRENT (default 1), and TEMP_DIR (default temp).
Start command: python bot.py (also defined in Procfile).

## Notes
- Only public URLs on supported platforms are accepted.
- The bot does not bypass private-account restrictions, DRM, login checks, or other access controls.
- Platforms can change their systems or block automated requests; uninterrupted downloads cannot be guaranteed.
- Files larger than the configured Telegram upload limit are rejected.
- Per-user temporary job folders are removed after processing.
- Never commit .env or expose your Telegram bot token.
