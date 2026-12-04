import asyncio
import json


class FFmpegError(Exception):
    pass


async def _run(*args: str) -> tuple[int, bytes, bytes]:
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out, err = await proc.communicate()
    return proc.returncode, out, err


async def probe(path: str) -> dict:
    code, out, _ = await _run(
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_streams", "-show_format", path,
    )
    if code != 0:
        raise FFmpegError("ffprobe failed")
    return json.loads(out)


def _stream(info: dict, kind: str):
    return next((s for s in info.get("streams", []) if s.get("codec_type") == kind), None)


async def ensure_mp4(src: str, dst: str) -> dict:
    """Make a Telegram-friendly MP4 (H.264/AAC). Copies streams when possible."""
    info = await probe(src)
    v, a = _stream(info, "video"), _stream(info, "audio")
    if not v:
        raise FFmpegError("no video stream")
    vcodec = "copy" if v.get("codec_name") == "h264" else "libx264"
    args = ["ffmpeg", "-y", "-i", src, "-c:v", vcodec]
    if vcodec == "libx264":
        args += ["-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p"]
    if a:
        acodec = "copy" if a.get("codec_name") == "aac" else "aac"
        args += ["-c:a", acodec]
    args += ["-movflags", "+faststart", dst]
    code, _, _ = await _run(*args)
    if code != 0:
        raise FFmpegError("mp4 conversion failed")
    return {
        "has_audio": a is not None,
        "width": v.get("width"),
        "height": v.get("height"),
        "duration": int(float(info.get("format", {}).get("duration", 0) or 0)),
    }


async def extract_mp3(src: str, dst: str) -> None:
    code, _, _ = await _run(
        "ffmpeg", "-y", "-i", src, "-vn", "-c:a", "libmp3lame", "-q:a", "0", dst
    )
    if code != 0:
        raise FFmpegError("mp3 extraction failed")
