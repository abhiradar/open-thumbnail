"""Deterministic bad-vs-good calibration fixtures for auditing and linting open-thumbnail."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720


def _font(size: int) -> ImageFont.ImageFont:
    for path in (
        "arialbd.ttf",
        "segoeuib.ttf",
        "DejaVuSans-Bold.ttf",
    ):
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def make_strong_reference(path: Path) -> tuple[Path, Path]:
    """Strong clean reference thumbnail: 2 focal anchors, high contrast, top-half bold hook, safe corner."""
    img = Image.new("RGB", (W, H), (12, 22, 42))
    draw = ImageDraw.Draw(img)
    # Warm right-side studio hero block with clean silhouette separation
    draw.ellipse((780, 120, 1140, 480), fill=(255, 112, 48))
    draw.rounded_rectangle((840, 190, 1080, 620), radius=48, fill=(28, 42, 68), outline=(255, 196, 120), width=6)
    # Crisp top-left headline block well above y=360 and left of x=1050
    draw.text((68, 74), "FIX THIS", fill=(255, 255, 255), font=_font(124))
    draw.rounded_rectangle((68, 226, 372, 290), radius=10, fill=(250, 204, 21))
    draw.text((92, 238), "10 MIN FIX", fill=(15, 23, 42), font=_font(36))
    img.save(path, format="PNG")

    dom_path = path.with_suffix(".dom.json")
    dom_path.write_text(
        json.dumps(
            {
                "text_boxes": [
                    {
                        "role": "primary",
                        "text": "FIX THIS",
                        "x": 68.0,
                        "y": 74.0,
                        "w": 520.0,
                        "h": 130.0,
                        "font_size_px": 124.0,
                        "mobile_px_at_120": 11.63,
                        "contrast_ratio": 16.4,
                    },
                    {
                        "role": "secondary",
                        "text": "10 MIN FIX",
                        "x": 68.0,
                        "y": 226.0,
                        "w": 304.0,
                        "h": 64.0,
                        "font_size_px": 36.0,
                        "mobile_px_at_120": 3.38,
                        "contrast_ratio": 11.8,
                    },
                ],
                "focal_boxes": [{"role": "subject", "x": 780.0, "y": 120.0, "w": 360.0, "h": 500.0}],
                "badge_overlap_ratio": 0.0,
                "tv_top_half_text_ratio": 1.0,
                "min_mobile_text_px_at_120": 3.38,
                "primary_mobile_text_px_at_120": 11.63,
                "text_contrast_ratios": [16.4, 11.8],
                "overflow_warnings": [],
            }
        ),
        encoding="utf-8",
    )
    return path, dom_path


def make_cluttered_collage(path: Path) -> Path:
    """Bad fixture: chaotic multi-tile collage with 10+ competing shapes and heavy edge density."""
    rng = np.random.default_rng(7)
    img = Image.new("RGB", (W, H), (240, 240, 240))
    draw = ImageDraw.Draw(img)
    # Dense checkerboard + harsh diagonal stripes + 12 bright stickers
    step = 18
    for y in range(0, H, step):
        for x in range(0, W, step):
            if ((x // step) + (y // step)) % 2 == 0:
                draw.rectangle((x, y, x + step, y + step), fill=(25, 25, 30))
    colors = [(255, 40, 40), (40, 255, 60), (40, 120, 255), (255, 220, 0), (255, 0, 220), (0, 240, 255)]
    for i in range(12):
        cx = int(110 + (i % 4) * 320 + rng.integers(-20, 20))
        cy = int(120 + (i // 4) * 230 + rng.integers(-20, 20))
        col = colors[i % len(colors)]
        draw.rectangle((cx - 82, cy - 68, cx + 82, cy + 68), fill=col, outline=(255, 255, 255), width=6)
        draw.text((cx - 58, cy - 18), f"ITEM{i}", fill=(0, 0, 0), font=_font(28))
    img.save(path, format="PNG")
    return path


def make_duration_badge_overlap(path: Path) -> tuple[Path, Path]:
    """Bad fixture: primary hook placed straight under YouTube's bottom-right timestamp pill."""
    img = Image.new("RGB", (W, H), (14, 24, 46))
    draw = ImageDraw.Draw(img)
    draw.rectangle((960, 560, 1265, 705), fill=(250, 204, 21))
    draw.text((985, 595), "BIG WIN", fill=(10, 15, 25), font=_font(56))
    img.save(path, format="PNG")

    dom_path = path.with_suffix(".dom.json")
    dom_path.write_text(
        json.dumps(
            {
                "text_boxes": [
                    {
                        "role": "primary",
                        "text": "BIG WIN",
                        "x": 985.0,
                        "y": 595.0,
                        "w": 270.0,
                        "h": 100.0,
                        "font_size_px": 56.0,
                        "mobile_px_at_120": 5.25,
                        "contrast_ratio": 13.5,
                    }
                ],
                "focal_boxes": [],
                "badge_overlap_ratio": 0.78,
                "tv_top_half_text_ratio": 0.0,
                "min_mobile_text_px_at_120": 5.25,
                "primary_mobile_text_px_at_120": 5.25,
                "text_contrast_ratios": [13.5],
                "overflow_warnings": [],
            }
        ),
        encoding="utf-8",
    )
    return path, dom_path


def make_tv_bottom_50_loss(path: Path) -> tuple[Path, Path]:
    """Bad fixture: empty top half; all focal subject and hook copy live in y > 360."""
    img = Image.new("RGB", (W, H), (12, 18, 30))
    draw = ImageDraw.Draw(img)
    draw.ellipse((140, 400, 440, 690), fill=(255, 92, 56))
    draw.text((480, 490), "SECRET REVEAL", fill=(255, 255, 255), font=_font(82))
    img.save(path, format="PNG")

    dom_path = path.with_suffix(".dom.json")
    dom_path.write_text(
        json.dumps(
            {
                "text_boxes": [
                    {
                        "role": "primary",
                        "text": "SECRET REVEAL",
                        "x": 480.0,
                        "y": 490.0,
                        "w": 660.0,
                        "h": 92.0,
                        "font_size_px": 82.0,
                        "mobile_px_at_120": 7.69,
                        "contrast_ratio": 15.8,
                    }
                ],
                "focal_boxes": [{"role": "subject", "x": 140.0, "y": 400.0, "w": 300.0, "h": 290.0}],
                "badge_overlap_ratio": 0.0,
                "tv_top_half_text_ratio": 0.0,
                "min_mobile_text_px_at_120": 7.69,
                "primary_mobile_text_px_at_120": 7.69,
                "text_contrast_ratios": [15.8],
                "overflow_warnings": [],
            }
        ),
        encoding="utf-8",
    )
    return path, dom_path


def make_unreadable_text(path: Path) -> tuple[Path, Path]:
    """Bad fixture: low-contrast pale-gray text directly on muddy mid-gray background (no scrim)."""
    img = Image.new("RGB", (W, H), (124, 126, 130))
    draw = ImageDraw.Draw(img)
    draw.text((100, 120), "WAIT FOR IT", fill=(154, 156, 160), font=_font(96))
    img.save(path, format="PNG")

    dom_path = path.with_suffix(".dom.json")
    dom_path.write_text(
        json.dumps(
            {
                "text_boxes": [
                    {
                        "role": "primary",
                        "text": "WAIT FOR IT",
                        "x": 100.0,
                        "y": 120.0,
                        "w": 620.0,
                        "h": 110.0,
                        "font_size_px": 96.0,
                        "mobile_px_at_120": 9.0,
                        "contrast_ratio": 1.52,
                    }
                ],
                "focal_boxes": [],
                "badge_overlap_ratio": 0.0,
                "tv_top_half_text_ratio": 1.0,
                "min_mobile_text_px_at_120": 9.0,
                "primary_mobile_text_px_at_120": 9.0,
                "text_contrast_ratios": [1.52],
                "overflow_warnings": [],
            }
        ),
        encoding="utf-8",
    )
    return path, dom_path


def make_microscopic_mobile_text(path: Path) -> tuple[Path, Path]:
    """Bad fixture: tiny 22px canvas text (collapses to ~2.1px tall at 120px / ~2.75px at 160px / ~5.5px at 320px)."""
    img = Image.new("RGB", (W, H), (16, 24, 42))
    draw = ImageDraw.Draw(img)
    draw.text((80, 90), "Here is the exact checklist of 12 hidden settings to change", fill=(255, 255, 255), font=_font(22))
    img.save(path, format="PNG")

    dom_path = path.with_suffix(".dom.json")
    dom_path.write_text(
        json.dumps(
            {
                "text_boxes": [
                    {
                        "role": "primary",
                        "text": "Here is the exact checklist of 12 hidden settings to change",
                        "x": 80.0,
                        "y": 90.0,
                        "w": 680.0,
                        "h": 28.0,
                        "font_size_px": 22.0,
                        "mobile_px_at_120": 2.06,
                        "contrast_ratio": 15.2,
                    }
                ],
                "focal_boxes": [],
                "badge_overlap_ratio": 0.0,
                "tv_top_half_text_ratio": 1.0,
                "min_mobile_text_px_at_120": 2.06,
                "primary_mobile_text_px_at_120": 2.06,
                "text_contrast_ratios": [15.2],
                "overflow_warnings": [],
            }
        ),
        encoding="utf-8",
    )
    return path, dom_path


def make_theme_invisible_borders(out_dir: Path) -> tuple[Path, Path]:
    """Bad fixtures: near-white edge vanishes on Light Mode (#FFFFFF); near-black edge vanishes on Dark Mode (#0F0F0F)."""
    white_path = out_dir / "bad_near_white_border.png"
    w_img = Image.new("RGB", (W, H), (253, 253, 253))
    w_draw = ImageDraw.Draw(w_img)
    w_draw.text((160, 200), "CLEAN LOOK", fill=(30, 41, 59), font=_font(96))
    w_img.save(white_path, format="PNG")

    black_path = out_dir / "bad_near_black_border.png"
    b_img = Image.new("RGB", (W, H), (14, 14, 15))
    b_draw = ImageDraw.Draw(b_img)
    b_draw.text((160, 200), "DARK MOOD", fill=(241, 245, 249), font=_font(96))
    b_img.save(black_path, format="PNG")

    return white_path, black_path
