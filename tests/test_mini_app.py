from pathlib import Path


def test_mini_app_is_a_business_game_not_a_services_catalog():
    page = Path("webapp/index.html")
    assert page.is_file()
    source = page.read_text(encoding="utf-8")

    # Services are intentionally kept in the Telegram bot menu, not in the game.
    assert "Biznesni boshqarish" in source
    assert "BUSINESS MANAGEMENT" in source
    assert "window.__businessSimCustomerPurchase" in source
    assert "localStorage" in source
    assert "ISSIQ SOMSA" in source
    assert "three.module.js" in source

    for language in ('uz:', 'ru:', 'en:'):
        assert language in source

    for control in ('id="serve"', 'id="restock"', 'id="hire"',
                    'id="ads"', 'id="upgrade"', 'id="endDay"'):
        assert control in source

    assert "@juklep24_bot" in source
    assert "Telegram.WebApp" in source or "window.Telegram.WebApp" in source


def test_mini_app_page_has_mobile_responsive_layout():
    source = Path("webapp/index.html").read_text(encoding="utf-8")
    assert "viewport" in source
    assert "safe-area-inset-bottom" in source
    assert "@media" in source
