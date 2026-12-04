from pathlib import Path
import subprocess

def has_audio_stream(path: Path) -> bool:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a",
         "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True
    )
    return result.returncode == 0 and "audio" in result.stdout.lower()

def extract_mp3(video: Path, workdir: Path) -> Path:
    output = workdir / f"{video.stem}.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(video), "-vn", "-codec:a", "libmp3lame",
         "-q:a", "2", str(output)],
        check=True, capture_output=True
    )
    return output
