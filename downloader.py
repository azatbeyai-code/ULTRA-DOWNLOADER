from pathlib import Path
import yt_dlp
from media import extract_mp3

def download_media(url: str, workdir: Path, status_message):
    template = str(workdir / "%(title).150B.%(ext)s")
    options = {
        "format": "bestvideo*+bestaudio/best",
        "outtmpl": template,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "restrictfilenames": True,
        "quiet": True,
        "no_warnings": True,
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=True)
        prepared = Path(ydl.prepare_filename(info))
    candidates = list(workdir.glob("*.mp4"))
    if candidates:
        video = candidates[0]
    elif prepared.exists():
        video = prepared
    else:
        raise RuntimeError("Не удалось найти скачанное видео.")
    audio = extract_mp3(video, workdir)
    return video, audio
