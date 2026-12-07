from downloader import DownloadError, classify_download_error


def test_youtube_authentication_gate_is_classified_without_retry_category():
    message = "Sign in to confirm you’re not a bot"
    assert classify_download_error(message) == "authentication_required"


def test_private_video_is_classified_as_unavailable():
    assert classify_download_error("Video unavailable: private video") == "authentication_required"


def test_unknown_download_error_is_generic():
    assert classify_download_error("connection reset by peer") == "download_failed"


def test_download_error_messages_are_localized():
    error = DownloadError("authentication_required")
    assert "qo‘shimcha tasdiqlash" in error.user_message("uz")
    assert "дополнительной проверки" in error.user_message("ru")
    assert "additional verification" in error.user_message("en")
