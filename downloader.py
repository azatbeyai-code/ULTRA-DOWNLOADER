import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Awaitable, Callable

import yt_dlp

from config import Config

logger = logging.getLogger(__name__)


class DownloadError(Exception):
    def __init__(self, ru_message: str):
        super().__init__(ru_message)
        self.ru_message = ru_message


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
                        logger.warning("Download attempt %s failed: %s", attempt + 1, exc)
                raise error

            try:
                path, title = await asyncio.to_thread(run_download)
                return DownloadedMedia(path, title)
            except Exception as exc:
                detail = str(exc).lower()
                if any(term in detail for term in (
                    "sign in", "login required", "confirm you're not a bot",
                    "private video", "authentication"
                )):
                    raise DownloadError(
                        "🔒 Платформа требует входа или дополнительную проверку. "
                        "Бот не обходит ограничения доступа."
                    ) from exc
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
