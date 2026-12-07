"""Replicate-backed image generation and LED-matrix image editing."""
from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Any


TEXT_MODEL = "black-forest-labs/flux-schnell"
EDIT_MODEL = "black-forest-labs/flux-kontext-pro"


def build_led_prompt(description: str, *, preserve_subject: bool = False) -> str:
    description = (description or "").strip()
    if not description:
        raise ValueError("Image description cannot be empty.")
    subject_instruction = (
        " Preserve the uploaded subject's identity, recognizable features, pose, "
        "silhouette, and overall composition; do not replace it with a different subject."
        if preserve_subject else
        " Keep the main subject clear and centered."
    )
    return (
        "Create a polished, high-contrast retro LED dot-matrix / glitch-pixel artwork "
        "based on this idea: " + description + ". "
        "Use a very dark navy-black CRT screen background, bright warm-white LED dots "
        "arranged in a precise rectangular grid, subtle scanlines, restrained phosphor "
        "glow, slight analog screen texture, and crisp pixel geometry."
        + subject_instruction +
        " If the request includes exact wording, render that wording as accurately and "
        "legibly as possible. No watermark, no logo, no unrelated text."
    )


def _save_output(result: Any, output_path: Path) -> Path:
    if isinstance(result, (list, tuple)):
        if not result:
            raise RuntimeError("Image model returned no output.")
        result = result[0]
    if isinstance(result, dict):
        result = result.get("output") or result.get("image") or result.get("url")
    if hasattr(result, "read"):
        payload = result.read()
    elif isinstance(result, (bytes, bytearray)):
        payload = bytes(result)
    elif isinstance(result, str) and result.startswith(("https://", "http://")):
        import urllib.request
        request = urllib.request.Request(result, headers={"User-Agent": "Juklep24Bot/1.0"})
        with urllib.request.urlopen(request, timeout=90) as response:
            payload = response.read()
    else:
        raise RuntimeError(f"Unsupported image model output: {type(result).__name__}")
    if not payload:
        raise RuntimeError("Image model returned an empty file.")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(payload)
    try:
        from PIL import Image
        with Image.open(output_path) as image:
            image.verify()
    except Exception as exc:
        output_path.unlink(missing_ok=True)
        raise RuntimeError("Image model output is not a valid image.") from exc
    return output_path


def _normalized_jpeg(image_path: Path) -> io.BytesIO:
    """Normalize EXIF orientation and actual image format before upload to Replicate."""
    from PIL import Image, ImageOps

    with Image.open(image_path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=94, optimize=True)
    buffer.name = "juklep24_input.jpg"
    buffer.seek(0)
    return buffer


def generate_led_matrix_image(
    description: str,
    input_image: str | Path | None,
    output_path: str | Path,
) -> Path:
    """Generate an LED-matrix image from text or transform an uploaded image.

    This function is synchronous by design and should be called with asyncio.to_thread.
    """
    token = os.getenv("REPLICATE_API_TOKEN", "").strip()
    if not token:
        raise RuntimeError("REPLICATE_API_TOKEN is not configured")
    import replicate

    if input_image is None:
        result = replicate.run(
            TEXT_MODEL,
            input={
                "prompt": build_led_prompt(description),
                "go_fast": True,
                "num_outputs": 1,
                "aspect_ratio": "16:9",
                "output_format": "png",
            },
        )
    else:
        image_path = Path(input_image)
        if not image_path.is_file():
            raise FileNotFoundError(f"Input image not found: {image_path}")
        normalized = _normalized_jpeg(image_path)
        try:
            result = replicate.run(
                EDIT_MODEL,
                input={
                    "prompt": build_led_prompt(description, preserve_subject=True),
                    "input_image": normalized,
                    "aspect_ratio": "match_input_image",
                    "output_format": "png",
                    "safety_tolerance": 2,
                },
            )
        finally:
            normalized.close()
    return _save_output(result, Path(output_path))
