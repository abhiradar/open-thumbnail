"""Score-free review surfaces and advisory comparisons between rendered variants."""

from __future__ import annotations

from itertools import combinations
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def tv_visibility(dom: dict[str, Any]) -> tuple[float | None, list[str]]:
    """Return worst primary text visibility and focal roles mostly lost in a top-half crop."""
    def fraction(box: dict[str, Any]) -> float:
        return max(0.0, min(1.0, (360 - float(box["y"])) / float(box["h"])))

    primary = []
    for box in dom.get("text_boxes") or []:
        if box.get("role") not in {"primary", "h1"}:
            continue
        for line in box.get("lines") or [box]:
            if "y" in line and float(line.get("h") or 0) > 0:
                primary.append(fraction(line))
    hidden = [
        str(box.get("role") or "focal")[:40]
        for box in dom.get("focal_boxes") or []
        if "y" in box and float(box.get("h") or 0) > 0 and fraction(box) < 0.25
    ]
    return min(primary, default=None), hidden


def _signature(image: Image.Image) -> tuple[np.ndarray, np.ndarray | None]:
    """Small RGB preview plus a normalized edge map for detecting recolors."""
    preview = np.asarray(image.convert("RGB").resize((96, 54), Image.Resampling.LANCZOS), dtype=float)
    dy, dx = np.gradient(preview, axis=(0, 1))
    edges = np.linalg.norm(np.hypot(dx, dy), axis=2)
    norm = np.linalg.norm(edges)
    return preview, edges / norm if norm > 50 else None


def compare_designs(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Report evidence of reuse, without ranking concepts or modifying technical scores."""
    signatures = [_signature(item["img"]) for item in items]
    assets = [set((item.get("dom_metrics") or {}).get("image_sha256") or []) for item in items]
    pairs = []
    for i, j in combinations(range(len(items)), 2):
        first, edges_a = signatures[i]
        second, edges_b = signatures[j]
        delta = float(np.mean(np.abs(first - second)))
        alignment = None
        if edges_a is not None and edges_b is not None:
            alignment = float(np.sum(edges_a * edges_b))
        shared = len(assets[i] & assets[j])
        flags = []
        if delta <= 4:
            flags.append("NEAR_DUPLICATE")
        elif alignment is not None and alignment >= 0.95:
            flags.append("SIMILAR_LAYOUT")
        if shared:
            flags.append("SHARED_ARTWORK")
        pairs.append({
            "pair": [chr(65 + i), chr(65 + j)],
            "mean_rgb_difference": round(delta, 2),
            "edge_alignment": round(alignment, 4) if alignment is not None else None,
            "shared_image_count": shared if assets[i] and assets[j] else None,
            "flags": flags,
        })
    return pairs


def blind_sheet(items: list[dict[str, Any]], destination: Path) -> None:
    """Expose only anonymous variants at feed sizes and a real crop, without hidden pixels."""
    column = 344
    canvas = Image.new("RGB", (column * len(items), 568), "#11151d")
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.load_default(size=15)
    except TypeError:  # Pillow 10.0
        font = ImageFont.load_default()
    for index, item in enumerate(items):
        center = column * index + column // 2
        image = item["img"]
        for top, label, width, height in [
            (38, f"{chr(65 + index)}    /    120 x 68", 120, 68),
            (142, "160 x 90", 160, 90),
            (266, "Top half only", 320, 90),
            (372, "", 320, 180),
        ]:
            if label:
                draw.text((center, top - 19), label, font=font, anchor="mm", fill="#e5ebf4")
            if label == "Top half only":
                source = image.crop((0, 0, image.width, image.height // 2))
            else:
                source = image
            canvas.paste(source.resize((width, height), Image.Resampling.LANCZOS), (center - width // 2, top))
    canvas.save(destination, format="PNG")
