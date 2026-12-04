import asyncio
from dataclasses import dataclass
import json
import logging
from pathlib import Path
import re
import shutil

logger = logging.getLogger(__name__)


class MediaProcessingError(Exception):
    """FFmpeg yoki FFprobe ishlashida yuzaga kelgan xato."""

    def __init__(self, ru_message: str, detail: str = ""):
        super().__init__(detail or ru_message)
        self.ru_message = ru_message
        self.detail = detail


@dataclass
class PreparedMedia:
    mp4_path: Path
    mp3_path: Path
    has_audio: bool
    safe_title: str


def sanitize_filename(title: str, max_length: int = 48) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', " ", title)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ._-")
    if not cleaned:
        cleaned = "video"
    return cleaned[:max_length].strip(" ._-") or "video"


async def _run_cmd(args: list[str]) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    return (
        proc.returncode or 0,
        stdout.decode("utf-8", errors="replace"),
        stderr.decode("utf-8", errors="replace"),
    )


async def probe_has_audio(media_path: Path) -> bool:
    """FFprobe orqali faylda audio oqimi bor-yo'qligini aniqlaydi."""
    if not shutil.which("ffprobe"):
        raise MediaProcessingError("⚙️ Ошибка обработки медиа: не найден ffprobe.")

    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "a",
        "-show_entries",
        "stream=index,codec_type",
        "-of",
        "json",
        str(media_path),
    ]
    code, out, err = await _run_cmd(cmd)
    if code != 0:
        logger.warning("ffprobe xatosi: %s", err.strip())
        return False

    try:
        data = json.loads(out)
        streams = data.get("streams") or []
        return len(streams) > 0
    except json.JSONDecodeError:
        return False


async def prepare_mp4_and_mp3(
    source_path: Path,
    work_dir: Path,
    raw_title: str,
) -> PreparedMedia:
    """Videoni MP4 ko'rinishida tayyorlaydi va yuqori sifatli MP3 ajratib oladi."""
    if not shutil.which("ffmpeg"):
        raise MediaProcessingError("⚙️ Ошибка обработки медиа: не найден ffmpeg.")

    if not source_path.exists() or source_path.stat().st_size == 0:
        raise MediaProcessingError("⚠️ Исходный видеофайл пуст или повреждён.")

    safe_title = sanitize_filename(raw_title)
    mp4_path = work_dir / f"{safe_title}.mp4"
    mp3_path = work_dir / f"{safe_title}.mp3"

    has_audio = await probe_has_audio(source_path)

    if source_path.suffix.lower() == ".mp4":
        mp4_cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(source_path),
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(mp4_path),
        ]
    else:
        mp4_cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(source_path),
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "18",
            *(["-c:a", "aac", "-b:a", "192k"] if has_audio else ["-an"]),
            "-movflags",
            "+faststart",
            str(mp4_path),
        ]

    code, _, err = await _run_cmd(mp4_cmd)
    if code != 0 or not mp4_path.exists() or mp4_path.stat().st_size == 0:
        logger.error("MP4 FFmpeg xatosi: %s", err.strip())
        raise MediaProcessingError("⚙️ Не удалось подготовить видео в формате MP4 из-за ошибки FFmpeg.", err)

    if has_audio:
        mp3_cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(mp4_path),
            "-vn",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "320k",
            str(mp3_path),
        ]
    else:
        mp3_cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=stereo",
            "-t",
            "1",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "192k",
            str(mp3_path),
        ]

    code_mp3, _, err_mp3 = await _run_cmd(mp3_cmd)
    if code_mp3 != 0 or not mp3_path.exists() or mp3_path.stat().st_size == 0:
        logger.error("MP3 FFmpeg xatosi: %s", err_mp3.strip())
        raise MediaProcessingError("🎵 Не удалось создать аудиофайл MP3 из-за ошибки FFmpeg.", err_mp3)

    return PreparedMedia(
        mp4_path=mp4_path,
        mp3_path=mp3_path,
        has_audio=has_audio,
        safe_title=safe_title,
    )
