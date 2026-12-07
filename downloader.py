import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Awaitable, Callable

import yt_dlp

from config import Config

logger = logging.getLogger(__name__)


def classify_download_error(error: object) -> str:
    """Return a stable, user-safe category without exposing extractor output."""
    detail = str(error).casefold()
    if any(term in detail for term in (
        "sign in", "login required", "not a bot", "confirm you're not",
        "confirm you’re not", "authentication", "private video",
    )):
        return "authentication_required"
    if any(term in detail for term in (
        "video unavailable", "not available", "private", "404",
    )):
        return "unavailable"
    return "download_failed"


class DownloadError(Exception):
    MESSAGES = {
        "authentication_required": {
            "uz": "🔒 Platforma qo‘shimcha tasdiqlash yoki tizimga kirishni talab qilmoqda. Bot bu cheklovni chetlab o‘tmaydi. Boshqa ochiq havolani yuborib ko‘ring.",
            "ru": "🔒 Платформа требует входа или дополнительной проверки. Бот не обходит эти ограничения. Попробуйте другую общедоступную ссылку.",
            "en": "🔒 The platform requires sign-in or additional verification. The bot does not bypass these restrictions. Try another public link.",
        },
        "unavailable": {
            "uz": "❌ Video mavjud emas yoki unga kirish cheklangan.",
            "ru": "❌ Видео недоступно или доступ к нему ограничен.",
            "en": "❌ The video is unavailable or access is restricted.",
        },
        "download_failed": {
            "uz": "⚠️ Videoni yuklab bo‘lmadi. Platformada vaqtinchalik muammo bo‘lishi mumkin. Keyinroq urinib ko‘ring.",
            "ru": "⚠️ Не удалось скачать видео. Возможно, на платформе временная проблема. Попробуйте позже.",
            "en": "⚠️ The video could not be downloaded. The platform may be temporarily unavailable. Please try again later.",
        },
    }

    def __init__(self, code: str):
        self.code = code if code in self.MESSAGES else "download_failed"
        super().__init__(self.MESSAGES[self.code]["ru"])

    def user_message(self, lang: str = "ru") -> str:
        return self.MESSAGES[self.code].get(lang, self.MESSAGES[self.code]["ru"])


@dataclass
class DownloadedMedia:
    video_path: Path
    title: str


class VideoDownloader:
    def __init__(self, config: Config):
        self.semaphore = asyncio.Semaphore(config.max_concurrent)

    async def download(
        self,
        url: str,
        platform: str,
        user_dir: Path,
        on_progress: Callable[[int], Awaitable[None]],
        mode: str = "video",
    ) -> DownloadedMedia:
        async with self.semaphore:
            loop = asyncio.get_running_loop()
            last_percent = -1

            def progress_hook(data: dict) -> None:
                nonlocal last_percent
                if data.get("status") != "downloading":
                    return
                total = data.get("total_bytes") or data.get("total_bytes_estimate")
                current = data.get("downloaded_bytes", 0)
                if not total:
                    return
                percent = max(0, min(100, int(current * 100 / total)))
                if percent == 100 or percent // 5 > last_percent // 5:
                    last_percent = percent
                    loop.call_soon_threadsafe(
                        lambda p=percent: asyncio.create_task(on_progress(p))
                    )

            options = {
                "format": "bv*+ba/b",
                "outtmpl": str(user_dir / "source.%(ext)s"),
                "merge_output_format": "mp4",
                "noplaylist": True,
                "retries": 2,
                "fragment_retries": 2,
                "socket_timeout": 20,
                "progress_hooks": [progress_hook],
                "quiet": True,
                "no_warnings": True,
                "restrictfilenames": True,
            }
            if mode == "audio":
                options["format"] = "bestaudio[acodec!=none]/best"
                options.pop("merge_output_format", None)
                options["postprocessors"] = [{
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }]
            elif platform == "youtube":
                options["format"] = (
                    "bestvideo[ext=mp4]+bestaudio[ext=m4a]/"
                    "best[ext=mp4]/best"
                )

            def run_download():
                error = None
                for attempt in range(2):
                    try:
                        with yt_dlp.YoutubeDL(options) as ydl:
                            info = ydl.extract_info(url, download=True)
                            title = info.get("title") or "video"
                            requested = info.get("requested_downloads") or []
                            candidates = [
                                Path(item["filepath"]) for item in requested
                                if item.get("filepath")
                            ]
                            candidates += list(user_dir.glob("source.*"))
                            files = [
                                path for path in candidates
                                if path.exists() and path.is_file()
                                and path.suffix.lower() not in {".part", ".ytdl"}
                            ]
                            if not files:
                                raise RuntimeError("Downloaded file not found")
                            # Prefer the merged output over separate video/audio streams.
                            unique_files = list(dict.fromkeys(files))
                            unique_files.sort(key=lambda item: item.stat().st_size, reverse=True)
                            return unique_files[0], title
                    except Exception as exc:
                        error = exc
                        category = classify_download_error(exc)
                        if category == "authentication_required":
                            logger.warning(
                                "Download stopped: platform requested authentication (attempt %s)",
                                attempt + 1,
                            )
                            break
                        logger.warning(
                            "Download attempt %s failed (%s)",
                            attempt + 1, type(exc).__name__,
                        )
                raise error

            try:
                path, title = await asyncio.to_thread(run_download)
                return DownloadedMedia(path, title)
            except Exception as exc:
                code = classify_download_error(exc)
                raise DownloadError(code) from exc
                if any(term in detail for term in (
                    "video unavailable", "not available", "private", "404"
                )):
                    raise DownloadError(
                        "❌ Видео недоступно или имеет ограниченный доступ."
                    ) from exc
                raise DownloadError(
                    "⚠️ Не удалось скачать видео. Платформа могла временно "
                    "ограничить запрос. Попробуйте позже."
                ) from exc
