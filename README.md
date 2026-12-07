# Juklep24 Bot — @Juklep24_bot

Telegram bot for publicly accessible videos from YouTube, YouTube Shorts, Instagram Reels/posts, and TikTok. It prepares MP4 and, when audio exists, a separate MP3.


## Rasm chizdirish (LED Matrix)

The bot includes a `🎨 Rasm chizdirish` service with two modes:
- Text prompt to image using Replicate FLUX Schnell.
- Uploaded image transformation using Replicate FLUX Kontext Pro, styled as retro LED dot-matrix / glitch-pixel artwork.

Set `REPLICATE_API_TOKEN` in the hosting environment. The same token is used by the old-photo restoration feature. Replicate usage is billed per model/output; check the current model pricing before enabling the service for users.

## Telegram Mini App
- Open the Mini App from the `📱 Mini App` button in the bot's reply keyboard.
- The Mini App is served by the same aiohttp process at `/` and `/miniapp` on the configured `PORT`.
- Set `WEB_APP_URL=https://ultra-downloader.fadehost.app` in FadeHost (or use `PUBLIC_BASE_URL`) so Telegram opens the correct HTTPS address.
- The Mini App provides a responsive service catalogue in Uzbek, Russian, and English. Selecting a service securely sends the selection through Telegram Web App data to the bot; existing bot handlers then continue the selected workflow in the Telegram chat, including media uploads and generated-file delivery.
- Configure the Telegram bot's Mini App domain in BotFather if Telegram requests domain authorization. The web app URL must use HTTPS.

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

## Official MA’LUMOTNOMA builder
- The main menu includes `📄 MA’LUMOTNOMA tayyorlash`.
- Users choose the document language independently: Uzbek, Russian, or English. The prompts, field labels, section headings, relatives table, completion message, and PDF are localized consistently.
- The two-page layout follows the user's supplied official form: personal details and employment history on page one; a close-relatives table on page two.
- The form collects the 31 fields in the supplied template, including father, mother, older brother, and younger brother details.
- A portrait photo is optional. When provided, it is automatically EXIF-corrected, cropped to a 4:3 frame, lightly adjusted, and placed in the top-right area. Users can skip the photo and continue.
- Optional text fields can be skipped. The birth-year field is validated as four digits to match the supplied form.
- The PDF contains the Juklep24 promotional line in its footer and the delivery caption.
- ReportLab and Pillow are installed from requirements.txt to generate the PDF and prepare the photo.

## Private Telegram media archive (Topics)
- Create a **private supergroup**, enable **Topics**, and add the bot as an administrator with **Manage Topics** permission.
- Make the configured administrator (Telegram ID 8501495238) a group administrator.
- Send `/set_archive` as a message inside that private Topics group while logged in as the configured administrator. The bot validates permissions and links the group.
- The bot creates one topic per user, named with that user's permanent Telegram ID (for example, `827383`). The topic mapping is stored in SQLite, so media sent days or months later is added to the same topic rather than creating another topic.
- Photos, videos, documents, audio, voice messages, animations, and video notes are copied into that user's topic with the upload date/time, current username, and media type in the caption or adjacent metadata.
- Each archive record is indexed by Telegram ID and stores upload date/time, media type, Telegram file ID, and topic/message identifiers.
- Media bytes are stored in Telegram, not persistently on FadeHost. Existing bot features may still use temporary files while processing uploads; those temporary files are cleaned up after processing.
- Do not delete archive topics or their messages if you want to retain media history. Telegram is not a guaranteed permanent backup; keep an independent backup for critical data.

## Service failure notifications
- Technical failures are logged and sent immediately to the administrator (Telegram ID 8501495238), including the service name, affected user's Telegram ID, timestamp, and traceback details.
- Users receive a polite localized temporary-unavailability message instead of FadeHost paths, environment-variable names, or raw exception text.
