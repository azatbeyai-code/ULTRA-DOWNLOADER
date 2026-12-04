import os
from pathlib import Path
from typing import Callable

import yt_dlp
from media import extract_mp3


def download_media(
    url: str,
    workdir: Path,
    progress_callback: Callable[[float], None] | None = None,
):
    template = str(workdir / "%(title).150B.%(ext)s")
    options = {
        "format": "bv*+ba/b[ext=mp4]/b",
        "outtmpl": template,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "restrictfilenames": True,
        "quiet": True,
        "no_warnings": True,
    }

    # Optional: user's own YouTube cookies file stored securely on the host.
    cookies_file = os.getenv("YOUTUBE_COOKIES_FILE", "").strip()
    if cookies_file:
        cookie_path = Path(cookies_file)
        if not cookie_path.is_file():
            raise RuntimeError("YOUTUBE_COOKIES_FILE ko'rsatilgan, lekin fayl topilmadi.")
        options["cookiefile"] = str(cookie_path)

    if progress_callback:
        def progress_hook(data):
            if data.get("status") == "downloading":
                total = data.get("total_bytes") or data.get("total_bytes_estimate")
                downloaded = data.get("downloaded_bytes", 0)
                if total:
                    progress_callback(min(99.0, downloaded * 100.0 / total))
            elif data.get("status") == "finished":
                progress_callback(99.0)
        options["progress_hooks"] = [progress_hook]

    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=True)
        prepared = Path(ydl.prepare_filename(info))

    candidates = list(workdir.glob("*.mp4"))
    if candidates:
        video = max(candidates, key=lambda p: p.stat().st_mtime)
    elif prepared.exists():
        video = prepared
    else:
        candidates = [
            p for p in workdir.iterdir()
            if p.is_file() and p.suffix.lower() in {".mkv", ".webm", ".mov"}
        ]
        if not candidates:
            raise RuntimeError("Скачанный видеофайл не найден.")
        video = max(candidates, key=lambda p: p.stat().st_mtime)

    audio = extract_mp3(video, workdir)
    if progress_callback:
        progress_callback(100.0)
    return video, audio
