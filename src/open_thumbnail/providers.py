"""On-demand provider adapters. Rendering and local images never import an SDK."""

from __future__ import annotations

import base64
import binascii
import io
import os
from pathlib import Path

from PIL import Image

DEFAULT_MODELS = {"gemini": "gemini-nano-banana-2.1", "openai": "gpt-image-2.6-flare"}
_FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}


def _gemini(prompt: str, model: str, key: str) -> bytes:
    try:
        from google import genai
    except ImportError as exc:
        raise RuntimeError('From a checkout, run pip install ".[gemini]"') from exc
    try:
        with genai.Client(api_key=key) as client:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config={"response_modalities": ["IMAGE"], "image_config": {"aspect_ratio": "16:9"}},
            )
    except Exception as exc:
        # SDK exceptions can contain request URLs, credentials or user prompts.
        raise RuntimeError(f"Gemini request failed ({type(exc).__name__}). Check key, model and quota.") from None
    for candidate in response.candidates or []:
        for part in getattr(candidate.content, "parts", None) or []:
            inline = part.inline_data
            if inline and inline.data and (inline.mime_type or "").startswith("image/"):
                return inline.data
    raise RuntimeError("Gemini returned no image. Check the prompt and model's image support.")


def _openai(prompt: str, model: str, key: str) -> bytes:
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError('From a checkout, run pip install ".[openai]"') from exc
    try:
        with OpenAI(api_key=key) as client:
            response = client.images.generate(model=model, prompt=prompt, size="1536x864" if model == DEFAULT_MODELS["openai"] else "1536x1024")
    except Exception as exc:
        raise RuntimeError(f"OpenAI request failed ({type(exc).__name__}). Check key, model and quota.") from None
    if not response.data or not response.data[0].b64_json:
        raise RuntimeError("OpenAI returned no image data.")
    try:
        return base64.b64decode(response.data[0].b64_json, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise RuntimeError("OpenAI returned invalid base64 image data.") from exc


def generate_background(
    prompt: str,
    output_path: Path,
    *,
    provider: str = "gemini",
    input_image: Path | None = None,
    model: str | None = None,
) -> Path:
    """Validate local or provider bytes before touching the destination."""
    out = Path(output_path)
    fmt = _FORMATS.get(out.suffix.lower())
    if not fmt or out.is_symlink() or out.is_dir():
        raise ValueError("Choose a regular PNG, JPEG or WebP output file.")
    if input_image is not None:
        data = Path(input_image).read_bytes()
    else:
        prov = provider.strip().lower()
        if prov not in DEFAULT_MODELS:
            raise ValueError("Choose gemini or openai, or supply --input-image.")
        if not prompt.strip():
            raise ValueError("Supply an image prompt.")
        key_name = f"{prov.upper()}_API_KEY"
        key = os.environ.get(key_name, "").strip()
        if not key:
            raise RuntimeError(f"{key_name} is not set. Use --input-image for local generation.")
        out.parent.mkdir(parents=True, exist_ok=True)
        request = _gemini if prov == "gemini" else _openai
        data = request(prompt, (model or "").strip() or DEFAULT_MODELS[prov], key)

    try:
        with Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as image:
            image.load()
            if image.format != fmt:
                encoded = io.BytesIO()
                if fmt == "JPEG":
                    image = image.convert("RGB")
                image.save(encoded, format=fmt, quality=95)
                data = encoded.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError("Expected a decodable PNG, JPEG or WebP image.") from exc
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return out
