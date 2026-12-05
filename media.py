import asyncio
import logging
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Awaitable, Callable

logger = logging.getLogger(__name__)


class MediaProcessingError(Exception):
    def __init__(self, ru_message: str):
        super().__init__(ru_message)
        self.ru_message = ru_message


@dataclass
class PreparedMedia:
    mp4_path: Path
    mp3_path: Path | None
    has_audio: bool
    safe_title: str


def safe_filename(value: str) -> str:
    value = re.sub(r"[^\w -]+", "", value, flags=re.UNICODE).strip()
    value = re.sub(r"\s+", "_", value)
    return value[:80] or "video"


async def run_command(*args: str, timeout: int = 180) -> tuple[int, str]:
    process = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        process.kill()
        await process.communicate()
        raise MediaProcessingError(
            "⏱ Видео обрабатывается слишком долго. Попробуйте более короткое видео."
        )
    return process.returncode, stderr.decode("utf-8", errors="replace")


async def has_audio(path: Path) -> bool:
    code, output = await run_command(
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path),
        timeout=30,
    )
    return code == 0 and "audio" in output.lower()


async def prepare_mp3(source_path: Path, work_dir: Path, raw_title: str) -> tuple[Path, str]:
    if not shutil.which("ffmpeg"):
        raise MediaProcessingError("⚙️ На сервере не найден FFmpeg. Обратитесь к администратору.")
    title = safe_filename(raw_title)
    output = work_dir / f"{title}.mp3"
    code, error = await run_command(
        "ffmpeg", "-y", "-i", str(source_path), "-vn",
        "-codec:a", "libmp3lame", "-q:a", "2", str(output), timeout=240
    )
    if code != 0 or not output.exists() or output.stat().st_size == 0:
        logger.error("FFmpeg audio conversion failed: %s", error[-1600:])
        raise MediaProcessingError("🎵 Не удалось преобразовать аудио в MP3. Попробуйте другую ссылку.")
    return output, title


async def prepare_mp4_and_mp3(
    source_path: Path,
    work_dir: Path,
    raw_title: str,
    on_audio_start: Callable[[], Awaitable[None]] | None = None,
) -> PreparedMedia:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise MediaProcessingError(
            "⚙️ На сервере не найдены FFmpeg/FFprobe. Обратитесь к администратору."
        )

    title = safe_filename(raw_title)
    mp4_path = work_dir / f"processed_{title}.mp4"
    mp3_path = work_dir / f"{title}.mp3"

    # Fast path: remux/copy streams without expensive video re-encoding.
    code, error = await run_command(
        "ffmpeg", "-y", "-i", str(source_path),
        "-map", "0:v:0?", "-map", "0:a:0?", "-c", "copy",
        "-movflags", "+faststart", str(mp4_path),
    )
    if code != 0 or not mp4_path.exists() or mp4_path.stat().st_size == 0:
        logger.info("Stream copy to MP4 failed; falling back to transcoding: %s", error[-1200:])
        mp4_path.unlink(missing_ok=True)
        code, error = await run_command(
            "ffmpeg", "-y", "-i", str(source_path),
            "-map", "0:v:0?", "-map", "0:a:0?", "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "20", "-c:a", "aac",
            "-b:a", "192k", "-movflags", "+faststart", str(mp4_path),
            timeout=300,
        )
    if code != 0 or not mp4_path.exists() or mp4_path.stat().st_size == 0:
        logger.error("FFmpeg MP4 processing failed: %s", error[-2000:])
        raise MediaProcessingError(
            "⚙️ Не удалось обработать видео. Попробуйте другую ссылку."
        )

    audio_present = await has_audio(mp4_path)
    if audio_present:
        if on_audio_start is not None:
            await on_audio_start()
        code, error = await run_command(
            "ffmpeg", "-y", "-i", str(mp4_path), "-vn",
            "-codec:a", "libmp3lame", "-q:a", "2", str(mp3_path)
        )
        if code != 0 or not mp3_path.exists() or mp3_path.stat().st_size == 0:
            logger.error("FFmpeg MP3 extraction failed: %s", error[-2000:])
            raise MediaProcessingError("🎵 Не удалось извлечь аудио в MP3.")
    else:
        mp3_path = None

    return PreparedMedia(mp4_path, mp3_path, audio_present, title)
