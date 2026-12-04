import asyncio
import glob
import os
from typing import Callable

import yt_dlp
from yt_dlp.utils import DownloadError

import config


class DownloadFailed(Exception):
    def __init__(self, key: str):
        super().__init__(key)
        self.key = key


def classify(msg: str) -> str:
    m = msg.lower()
    if "sign in to confirm" in m or ("confirm you" in m and "bot" in m):
        return "bot_check"
    if any(s in m for s in ("private", "login required", "log in", "members-only",
                            "age-restricted", "not available in your country", "drm")):
        return "private"
    if any(s in m for s in ("not found", "unavailable", "removed", "404", "does not exist")):
        return "not_found"
    return "download"


def _download_sync(url: str, workdir: str, platform: str,
                   on_progress: Callable[[int], None]) -> str:
    def hook(d):
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                on_progress(min(99, int(d["downloaded_bytes"] * 100 / total)))

    opts = {
        "format": "bv*+ba/b",
        "merge_output_format": "mp4",
        "outtmpl": os.path.join(workdir, "source.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "retries": config.RETRIES,
        "fragment_retries": config.RETRIES,
        "extractor_retries": config.RETRIES,
        "progress_hooks": [hook],
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except DownloadError as e:
        raise DownloadFailed(classify(str(e)))
    files = [f for f in glob.glob(os.path.join(workdir, "source.*"))
             if not f.endswith((".part", ".ytdl"))]
    if not files:
        raise DownloadFailed("download")
    return max(files, key=os.path.getsize)


async def download(url: str, workdir: str, platform: str,
                   on_progress: Callable[[int], None]) -> str:
    loop = asyncio.get_running_loop()
    # hook runs in a worker thread -> hop back to the loop safely
    cb = lambda p: loop.call_soon_threadsafe(on_progress, p)
    return await loop.run_in_executor(None, _download_sync, url, workdir, platform, cb)
