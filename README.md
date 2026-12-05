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
\n## QR Generator\n- QR codes for public HTTP/HTTPS links work without extra hosting configuration.\n- For QR codes that share uploaded videos or cut video clips, configure `PUBLIC_BASE_URL` to the public HTTPS domain routed to this service and expose `PORT` (default 8080).\n- Shared clips are limited to 1–60 seconds and are removed after 24 hours. Anyone with the generated link can view them until expiry.\n- The hosting provider must keep the public web process and files available and route inbound HTTP traffic to the configured port.\n