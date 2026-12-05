import asyncio
import re
import shutil
import time
from pathlib import Path
from urllib.parse import urlsplit

import qrcode
from aiohttp import web

from storage import delete_qr_file, get_qr_file, expired_qr_files


def parse_interval(value: str) -> tuple[int, int]:
    value = (value or "").strip().replace(" ", "")
    match = re.fullmatch(r"(\d{1,2}:\d{2}|\d+)-(\d{1,2}:\d{2}|\d+)", value)
    if not match:
        raise ValueError("Use start-end, for example 1:20-1:40 or 0-60.")

    def seconds(part: str) -> int:
        if ":" in part:
            minutes, secs = part.split(":", 1)
            if int(secs) >= 60:
                raise ValueError("Seconds must be between 00 and 59.")
            return int(minutes) * 60 + int(secs)
        return int(part)

    start, end = seconds(match.group(1)), seconds(match.group(2))
    if end <= start:
        raise ValueError("The end time must be after the start time.")
    if end - start > 60:
        raise ValueError("A QR video clip can be at most 60 seconds.")
    return start, end


def create_qr_image(target: str, output: Path) -> Path:
    parsed = urlsplit(target)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Only public HTTP/HTTPS links can be encoded.")
    image = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M,
                          box_size=10, border=4)
    image.add_data(target)
    image.make(fit=True)
    image.make_image(fill_color="black", back_color="white").save(output)
    return output


async def cut_video(source: Path, output: Path, start: int, end: int) -> None:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg is not installed on the server.")
    process = await asyncio.create_subprocess_exec(
        "ffmpeg", "-y", "-ss", str(start), "-i", str(source), "-t", str(end - start),
        "-map", "0:v:0?", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "23", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
        "-t", "60", str(output),
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(process.communicate(), timeout=240)
    except asyncio.TimeoutError:
        process.kill()
        await process.communicate()
        raise RuntimeError("Video processing timed out.")
    if process.returncode or not output.exists() or output.stat().st_size == 0:
        detail = stderr.decode("utf-8", errors="replace")[-1200:]
        raise RuntimeError("Could not cut this video: " + detail)


async def serve_media(request: web.Request) -> web.StreamResponse:
    token = request.match_info["token"]
    row = get_qr_file(token)
    if not row or int(row["expires_at"]) <= int(time.time()):
        if row:
            (request.app["public_dir"] / Path(row["file_name"]).name).unlink(missing_ok=True)
            delete_qr_file(token)
        raise web.HTTPNotFound(text="This shared video has expired or is unavailable.")
    path = request.app["public_dir"] / Path(row["file_name"]).name
    if not path.is_file():
        delete_qr_file(token)
        raise web.HTTPNotFound(text="This shared video is unavailable.")
    return web.FileResponse(path, headers={"Cache-Control": "no-store"})


async def cleanup_expired(public_dir: Path) -> None:
    for row in expired_qr_files():
        (public_dir / Path(row["file_name"]).name).unlink(missing_ok=True)
        delete_qr_file(row["token"])
