import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
import logging
from pathlib import Path
import time
from typing import Any

import yt_dlp

from config import Config
from utils.validators import Platform

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[int], Awaitable[None]]


class DownloadError(Exception):
    """Yuklab olish yoki kirish/platforma cheklovi bilan bog'liq xato."""

    def __init__(self, code: str, ru_message: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code
        self.ru_message = ru_message
        self.detail = detail


@dataclass
class DownloadResult:
    video_path: Path
    title: str
    platform: Platform


def classify_yt_dlp_error(error_text: str, platform: Platform) -> DownloadError:
    lower = error_text.lower()

    if any(
        token in lower
        for token in (
            "sign in to confirm you’re not a bot",
            "sign in to confirm you're not a bot",
            "bot check",
            "confirm your age",
            "age-restricted",
            "login required",
            "cookies",
        )
    ):
        if platform == Platform.YOUTUBE:
            return DownloadError(
                "youtube_bot_check",
                "🤖 YouTube запросил проверку бота или авторизацию. Попробуйте позже или отправьте другую открытую ссылку.",
                error_text,
            )
        return DownloadError(
            "auth_required",
            "🔒 Для доступа к этому видео требуется авторизация или подтверждение. Доступны только открытые материалы.",
            error_text,
        )

    if any(
        token in lower
        for token in (
            "private video",
            "this video is private",
            "private account",
            "members-only",
            "subscribers only",
            "this content isn't available",
            "restricted",
            "drm",
            "protected",
        )
    ):
        return DownloadError(
            "private_or_restricted",
            "🔒 Видео закрыто, ограничено по доступу или защищено. Обход ограничений не выполняется.",
            error_text,
        )

    if any(
        token in lower
        for token in (
            "video unavailable",
            "this video has been removed",
            "not found",
            "404",
            "does not exist",
            "no video formats found",
            "unable to extract",
        )
    ):
        return DownloadError(
            "video_unavailable",
            "❌ Видео недоступно, удалено или по этой ссылке не найдено видео.",
            error_text,
        )

    if any(
        token in lower
        for token in (
            "unsupported url",
            "no suitable extractor",
        )
    ):
        return DownloadError(
            "unsupported_platform",
            "⚠️ Эта ссылка или платформа не поддерживается.",
            error_text,
        )

    return DownloadError(
        "download_failed",
        "⚠️ Не удалось скачать видео из-за временной ошибки платформы или сети. Попробуйте позже.",
        error_text,
    )


class VideoDownloader:
    def __init__(self, config: Config):
        self.config = config
        self._semaphore = asyncio.Semaphore(config.max_concurrent_downloads)

    def _build_ydl_opts(
        self,
        user_dir: Path,
        platform: Platform,
        progress_hook: Callable[[dict[str, Any]], None],
    ) -> dict[str, Any]:
        out_tmpl = str(user_dir / "source_video.%(ext)s")

        if platform == Platform.YOUTUBE:
            format_selector = (
                "bestvideo[ext=mp4]+bestaudio[ext=m4a]/"
                "bestvideo+bestaudio/"
                "best[ext=mp4]/best"
            )
        else:
            format_selector = "bestvideo+bestaudio/best[ext=mp4]/best"

        return {
            "outtmpl": out_tmpl,
            "format": format_selector,
            "merge_output_format": "mp4",
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "retries": self.config.yt_dlp_retries,
            "fragment_retries": self.config.yt_dlp_retries,
            "extractor_retries": self.config.yt_dlp_retries,
            "socket_timeout": 30,
            "nocheckcertificate": False,
            "progress_hooks": [progress_hook],
            "max_filesize": self.config.max_file_size_bytes * 2,
        }

    async def download(
        self,
        url: str,
        platform: Platform,
        user_dir: Path,
        on_progress: ProgressCallback | None = None,
    ) -> DownloadResult:
        loop = asyncio.get_running_loop()
        last_sent_percent = -1
        last_update_time = 0.0
        progress_queue: asyncio.Queue[int] = asyncio.Queue()

        def progress_hook(d: dict[str, Any]) -> None:
            nonlocal last_sent_percent, last_update_time
            if on_progress is None:
                return

            status = d.get("status")
            if status == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                downloaded = d.get("downloaded_bytes", 0)
                if total and total > 0:
                    pct = max(0, min(99, int((downloaded / total) * 100)))
                else:
                    pct = last_sent_percent if last_sent_percent >= 0 else 10

                now = time.monotonic()
                if pct != last_sent_percent and (now - last_update_time >= 1.0 or pct >= 99):
                    last_sent_percent = pct
                    last_update_time = now
                    loop.call_soon_threadsafe(progress_queue.put_nowait, pct)

        def _run_extract_and_download() -> tuple[Path, str]:
            info_title = "video"

            def _opts_factory() -> dict[str, Any]:
                return self._build_ydl_opts(user_dir, platform, progress_hook)

            last_exc: Exception | None = None
            attempts = self.config.yt_dlp_retries if platform == Platform.YOUTUBE else 1

            for attempt in range(1, attempts + 1):
                try:
                    with yt_dlp.YoutubeDL(_opts_factory()) as ydl:
                        info = ydl.extract_info(url, download=True)
                        if not info:
                            raise DownloadError(
                                "video_unavailable",
                                "❌ Не удалось получить информацию о видео.",
                            )
                        info_title = str(info.get("title") or "video")
                        merged_path = user_dir / "source_video.mp4"
                        if merged_path.exists():
                            return merged_path, info_title

                        candidates = sorted(
                            [p for p in user_dir.iterdir() if p.is_file() and p.stem == "source_video"],
                            key=lambda p: p.stat().st_size,
                            reverse=True,
                        )
                        if candidates:
                            return candidates[0], info_title

                        raise DownloadError(
                            "download_failed",
                            "⚠️ Скачанный файл не найден после обработки.",
                        )
                except DownloadError:
                    raise
                except Exception as exc:
                    last_exc = exc
                    msg = str(exc).lower()
                    transient = any(
                        t in msg
                        for t in (
                            "timed out",
                            "timeout",
                            "temporary failure",
                            "connection reset",
                            "http error 5",
                            "http error 429",
                            "incomplete",
                        )
                    )
                    if platform == Platform.YOUTUBE and transient and attempt < attempts:
                        logger.warning(
                            "YouTube vaqtinchalik xato (%s/%s): %s",
                            attempt,
                            attempts,
                            exc,
                        )
                        time.sleep(1.5 * attempt)
                        continue
                    break

            raise classify_yt_dlp_error(str(last_exc or ""), platform)

        async with self._semaphore:
            task = loop.run_in_executor(None, _run_extract_and_download)
            while not task.done():
                try:
                    pct = await asyncio.wait_for(progress_queue.get(), timeout=0.5)
                    if on_progress:
                        await on_progress(pct)
                except asyncio.TimeoutError:
                    continue

            while not progress_queue.empty():
                pct = progress_queue.get_nowait()
                if on_progress:
                    await on_progress(pct)

            downloaded_file, title = await task
            return DownloadResult(video_path=downloaded_file, title=title, platform=platform)
