# ULTRA DOWNLOADER

Telegram bot that downloads publicly accessible YouTube, Instagram and TikTok videos and extracts a separate MP3.

## Requirements
- Python 3.11+
- FFmpeg and FFprobe
- Telegram bot token stored as `BOT_TOKEN` in Replit Secrets or `.env`

## Run
```bash
pip install -r requirements.txt
python bot.py
```

Only public URLs are supported. The bot does not access private accounts, bypass login restrictions, DRM, or other access controls. It does not upscale media. A video is checked with FFprobe and is never sent if it has no audio stream.

For production use, add rate limits, robust progress updates from yt-dlp hooks, and validate Telegram upload limits for your bot/API environment.
