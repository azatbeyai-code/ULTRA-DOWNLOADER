from pathlib import Path
from media import has_audio_stream

def test_missing_file_has_no_audio(tmp_path):
    assert not has_audio_stream(tmp_path / "missing.mp4")
