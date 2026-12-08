from pathlib import Path


def test_mini_app_is_supermarket_tycoon_game_only():
    source = Path("webapp/index.html").read_text(encoding="utf-8")
    assert "Supermarket Empire Tycoon 3D" in source
    assert "three.module.js" in source
    assert "OrthographicCamera" in source
    assert "WalkToEntrance" in source
    assert "WalkToShelf" in source
    assert "SearchProducts" in source
    assert "WalkToCashier" in source
    assert "Queue" in source and "Pay" in source and "Despawn" in source
    assert "Vegetables & Fruits" in source
    for department in ("Bakery", "Dairy", "Meat", "Seafood", "Frozen Foods",
                       "Drinks", "Snacks", "Cosmetics", "Electronics"):
        assert department in source
    for feature in ("RESEARCH TREE", "Facebook Ads", "Instagram Ads",
                    "TV Ads", "Radio Ads", "City Billboards",
                    "Parking Capacity", "Worker Productivity",
                    "localStorage", "window.Telegram?.WebApp", "@juklep24_bot"):
        assert feature in source
    for role in ("Cashier", "Stocker", "Cleaner", "Manager", "Security Guard"):
        assert role in source
    for control in ('data-tab="store"', 'data-tab="research"',
                    'data-tab="staff"', 'data-tab="marketing"',
                    'data-tab="stats"'):
        assert control in source


def test_mini_app_has_mobile_safe_layout_and_camera_controls():
    source = Path("webapp/index.html").read_text(encoding="utf-8")
    assert "viewport-fit=cover" in source
    assert "safe-area-inset-bottom" in source
    assert "touch-action:none" in source
    assert "OrthographicCamera" in source
    assert "pointermove" in source
    assert "localStorage.setItem" in source
