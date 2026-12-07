from pathlib import Path


def test_mini_app_page_contains_all_bot_services_and_languages():
    page = Path("webapp/index.html")
    assert page.is_file()
    source = page.read_text(encoding="utf-8")

    for service in (
        '"video"', '"audio"', '"bg"', '"restore"', '"draw"',
        '"repeat"', '"convert"', '"qr"', '"resume"', '"nick"', '"help"',
    ):
        assert service in source

    for language in ('uz:', 'ru:', 'en:'):
        assert language in source

    assert "Telegram.WebApp" in source
    assert "sendData" in source
    assert "@juklep24_bot" in source


def test_mini_app_page_has_mobile_responsive_layout():
    source = Path("webapp/index.html").read_text(encoding="utf-8")
    assert "viewport" in source
    assert "safe-area-inset-bottom" in source
    assert "@media" in source
