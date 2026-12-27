"""Optional local background removal wrapper (requires open-thumbnail[cutout]) + Pillow alpha feathering."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter


def _import_rembg() -> Any | None:
    try:
        import rembg

        return rembg
    except Exception:
        return None


def feather_alpha_edges(
    input_path: Path,
    output_path: Path,
    *,
    radius: float = 1.5,
    erode_px: int = 0,
) -> Path:
    """Apply pure-Pillow alpha-channel edge feathering (and optional erosion choke) to a cutout PNG."""
    if radius < 0:
        raise ValueError(f"radius must be >= 0 (got {radius}).")
    if erode_px < 0:
        raise ValueError(f"erode_px must be >= 0 (got {erode_px}).")

    src = Path(input_path)
    if not src.exists():
        raise FileNotFoundError(f"Input image not found: {src}")

    with Image.open(src) as im:
        rgba = im.convert("RGBA")
        r, g, b, a = rgba.split()
        if erode_px > 0:
            # MinFilter kernel size must be odd >= 3
            size = erode_px * 2 + 1
            a = a.filter(ImageFilter.MinFilter(size=size))
        if radius > 0:
            a = a.filter(ImageFilter.GaussianBlur(radius=radius))
        refined = Image.merge("RGBA", (r, g, b, a))

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    refined.save(out, format="PNG")
    return out


def remove_background(
    input_path: Path,
    output_path: Path,
    *,
    feather_radius: float = 0.0,
) -> Path:
    """Remove subject background to a transparent PNG using optional rembg.

    Note: on first run, optional rembg downloads Apache-2.0 U-2-Net model weights (~170 MB)
    into the user cache directory.
    """
    src = Path(input_path)
    if not src.exists():
        raise FileNotFoundError(f"Input image not found: {src}")

    rembg_mod = _import_rembg()
    if rembg_mod is None:
        raise RuntimeError(
            "Background removal requires the optional cutout extra. "
            'Install with: pip install "open-thumbnail[cutout]" '
            "(note: rembg downloads Apache-2.0 U-2-Net weights, ~170 MB, into your user cache on first run)."
        )

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    result_bytes = rembg_mod.remove(src.read_bytes())
    if feather_radius > 0:
        with Image.open(io.BytesIO(result_bytes)) as im:
            rgba = im.convert("RGBA")
            r, g, b, a = rgba.split()
            a = a.filter(ImageFilter.GaussianBlur(radius=feather_radius))
            Image.merge("RGBA", (r, g, b, a)).save(out, format="PNG")
    else:
        out.write_bytes(result_bytes)
    return out
