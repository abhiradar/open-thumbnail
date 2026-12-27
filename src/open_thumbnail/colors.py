"""Shared sRGB parsing and linear-light WCAG contrast calculations."""

from __future__ import annotations

import re

import numpy as np

RGB = tuple[float, float, float] | np.ndarray


def hex_to_rgb(value: str) -> tuple[int, int, int] | None:
    """Return the color channels only. A trailing alpha byte is ignored."""
    cleaned = value.strip()
    if not re.fullmatch(r"#(?:[\da-fA-F]{3}|[\da-fA-F]{6}|[\da-fA-F]{8})", cleaned, re.ASCII):
        return None
    s = cleaned[1:]
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    return int(s[:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def relative_luminance(rgb: RGB) -> np.ndarray:
    norm = np.clip(np.asarray(rgb, dtype=np.float64) / 255.0, 0.0, 1.0)
    lin = np.where(norm <= 0.04045, norm / 12.92, ((norm + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def contrast_ratios(foreground: RGB, background: RGB) -> np.ndarray:
    fg, bg = relative_luminance(foreground), relative_luminance(background)
    return (np.maximum(fg, bg) + 0.05) / (np.minimum(fg, bg) + 0.05)


def compute_contrast_ratio(fg_rgb: RGB, bg_rgb: RGB) -> float:
    return float(contrast_ratios(fg_rgb, bg_rgb))
