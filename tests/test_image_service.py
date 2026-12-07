import io
import sys
from types import SimpleNamespace

import pytest
from PIL import Image

from image_service import build_led_prompt, generate_led_matrix_image


def test_led_prompt_contains_reference_style():
    prompt = build_led_prompt("a small fox under the moon")
    assert "a small fox under the moon" in prompt
    assert "LED-matrix display" in prompt
    assert "rectangular grid" in prompt
    assert "warm white" in prompt
    assert "very dark charcoal" in prompt


def test_led_prompt_rejects_empty_description():
    with pytest.raises(ValueError):
        build_led_prompt("   ")


def png_bytes():
    image = Image.new("RGB", (12, 12), "white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


class FakeOutput(io.BytesIO):
    pass


def test_text_generation_calls_flux_schnell_and_saves_png(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setenv("REPLICATE_API_TOKEN", "test-token")

    def fake_run(model, *, input):
        calls.append((model, input))
        return FakeOutput(png_bytes())

    monkeypatch.setitem(sys.modules, "replicate", SimpleNamespace(run=fake_run))
    output = tmp_path / "generated.png"

    result = generate_led_matrix_image("a neon city at night", None, output)

    assert result == output
    assert output.read_bytes().startswith(b"\x89PNG")
    assert calls[0][0] == "black-forest-labs/flux-schnell"
    assert calls[0][1]["output_format"] == "png"
    assert calls[0][1]["aspect_ratio"] == "16:9"
    assert "LED dot-matrix" in calls[0][1]["prompt"]


def test_image_edit_calls_flux_kontext_and_preserves_input_ratio(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setenv("REPLICATE_API_TOKEN", "test-token")

    def fake_run(model, *, input):
        calls.append((model, input))
        assert input["input_image"].read(2) == b"\xff\xd8"
        return FakeOutput(png_bytes())

    monkeypatch.setitem(sys.modules, "replicate", SimpleNamespace(run=fake_run))
    source = tmp_path / "source.png"
    Image.new("RGBA", (24, 16), (255, 0, 0, 128)).save(source)
    output = tmp_path / "edited.png"

    result = generate_led_matrix_image(
        "Transform this photo into a retro LED dot-matrix artwork.",
        source,
        output,
    )

    assert result == output
    assert output.read_bytes().startswith(b"\x89PNG")
    assert calls[0][0] == "black-forest-labs/flux-kontext-pro"
    assert calls[0][1]["aspect_ratio"] == "match_input_image"
    assert "preserve" in calls[0][1]["prompt"].lower()
    assert calls[0][1]["output_format"] == "png"
