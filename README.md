# Juklep24 Bot — @Juklep24_bot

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

## Support inbox
- The support request limit is disabled; users can send unlimited requests.
- Each request can include text and any number of photos/videos; media is delivered in Telegram album batches (up to 10 items per album).
- Add @Juklep24_bot to your private support group, then send /set_support in that group as the configured administrator (Telegram ID 8501495238).
- The bot stores the group's chat ID and sends future requests there. Reply to a request's header/caption in the group to answer the user through the bot.
- Insulting messages are filtered before delivery: the first detected abuse gets a warning, repeated abuse blocks the user. No detected abusive message is forwarded to the support group.
- The interface supports Uzbek, Russian, and English.

## QR Generator
- QR codes for public HTTP/HTTPS links work without extra hosting configuration.
- For QR codes that share uploaded videos or cut video clips, configure `PUBLIC_BASE_URL` to the public HTTPS domain routed to this service and expose `PORT` (default 8080).
- Shared clips are limited to 1–60 seconds and are removed after 24 hours. Anyone with the generated link can view them until expiry.
- The hosting provider must keep the public web process and files available and route inbound HTTP traffic to the configured port.


## Nick PRO
- Nicknames include Unicode bold, italic, bold-italic, script, fraktur, double-struck, monospace, sans-serif bold, and sans-serif italic letter styles, mixed with decorative symbols and emoji.

## Old photo restoration
- The menu includes AI restoration for old family photos with scratches, folds, stains, fading, and blur.
- The service uses Microsoft's Bringing Old Photos Back to Life model through Replicate.
- Add `REPLICATE_API_TOKEN` to FadeHost environment variables. The feature will report that setup is missing until the token is configured.
- Replicate usage is billed by the provider; check the model's current pricing before enabling the feature for users.

## Resume builder
- The main menu includes a resume/CV builder.
- Users choose the resume document language independently: Uzbek, Russian, or English.
- The bot optionally collects a profile photo, then asks for full name, phone, email, location, target role, work experience, education, skills, languages, and additional information.
- Optional questions can be skipped. The finished resume is generated as a PDF with the Juklep24 promotional line in the footer and delivery caption.
- ReportLab is installed from requirements.txt to generate PDF files.

## Private Telegram media archive
- Create a private Telegram channel and add the bot as an administrator with permission to post messages.
- Make the configured administrator (Telegram ID 8501495238) a channel administrator too.
- Publish `/set_archive` as a post in that private channel. The bot links the channel automatically.
- User-submitted photos, videos, documents, audio, voice messages, animations, and video notes are indexed in SQLite first, then copied to the private channel.
- Each archive record is keyed by the user's permanent Telegram ID and stores the upload date/time, media type, Telegram file ID, and channel message ID. The user's current username is updated in the local index when it changes; the channel post retains the username shown when that media was uploaded.
- Media bytes are stored in Telegram, not persistently on FadeHost. Existing bot features may still use temporary files while processing uploads; those temporary files are cleaned up after processing.
- Do not delete archive channel posts if you want to retain the media history. Telegram is not a guaranteed permanent backup; keep an independent backup for critical data.
