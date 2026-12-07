import pytest

from image_service import build_led_prompt


def test_led_prompt_contains_reference_style():
    prompt = build_led_prompt("a small fox under the moon")
    assert "a small fox under the moon" in prompt
    assert "LED dot-matrix" in prompt
    assert "dark navy-black" in prompt


def test_led_prompt_rejects_empty_description():
    with pytest.raises(ValueError):
        build_led_prompt("   ")
