from pathlib import Path
from typing import Callable
import yt_dlp
from media import extract_mp3


def download_media(url: str, workdir: Path, progress_callback: Callable[[float], None] | None = None):
    template = str(workdir / "%(title).150B.%(ext)s")
    is_youtube = "youtube.com/" in url.lower() or "youtu.be/" in url.lower()

    options = {
        "format": "bv*+ba/b[ext=mp4]/b",
        "outtmpl": template,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "restrictfilenames": True,
        "quiet": True,
        "no_warnings": True,
        "retries": 2,
        "fragment_retries": 2,
        "socket_timeout": 25,
    }

    # Public player-client fallback only; no login/access-control bypass.
    if is_youtube:
        options["extractor_args"] = {
            "youtube": {"player_client": ["android_vr", "ios", "web"]}
        }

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

    mp4s = list(workdir.glob("*.mp4"))
    if mp4s:
        video = max(mp4s, key=lambda p: p.stat().st_mtime)
    elif prepared.exists():
        video = prepared
    else:
        candidates = [p for p in workdir.iterdir()
                      if p.is_file() and p.suffix.lower() in {".mkv", ".webm", ".mov"}]
        if not candidates:
            raise RuntimeError("Скачанный видеофайл не найден.")
        video = max(candidates, key=lambda p: p.stat().st_mtime)

    audio = extract_mp3(video, workdir)
    if progress_callback:
        progress_callback(100.0)
    return video, audio
