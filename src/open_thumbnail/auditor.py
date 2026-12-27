"""Dual-mode (DOM + pixel) multi-surface YouTube thumbnail auditor, review sheet, and A/B/C comparison builder."""

from __future__ import annotations

import base64
import html
import io
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from open_thumbnail import review
from open_thumbnail.colors import compute_contrast_ratio, contrast_ratios
from open_thumbnail.models import SCORE_MEANING, Finding
from open_thumbnail.renderer import DURATION_BADGE_BOX, _load_base_css, render_html_to_png

AUDIT_DISCLAIMER = "Automated DOM/pixel checks support visual review; they do not predict CTR."

# Calibrated thresholds grounded in benchmarks/calibration_fixtures.py and real 10-case benchmark renders
EDGE_CLUTTER_WARN_THRESHOLD = 0.16
EMPTY_VOID_FG_MIN = 0.12
DARK_VOID_RATIO_MAX = 0.68
DARK_VOID_EDGE_MAX = 0.055
BORDER_LIGHT_CONTRAST_MIN = 1.12
BORDER_DARK_CONTRAST_MIN = 1.10
BORDER_LIGHT_RGB_DIST_MAX = 24.0
BORDER_DARK_RGB_DIST_MAX = 20.0
BORDER_NEAR_THEME_FRAC_MAX = 0.75

# ---------- Pure-NumPy / Pillow Computer-Vision Helpers ----------


def _to_float_rgb(rgb: np.ndarray) -> np.ndarray:
    arr = np.asarray(rgb, dtype=np.float64)
    if arr.ndim == 2:
        arr = np.stack([arr, arr, arr], axis=-1)
    return arr[..., :3]


def _luminance_map(rgb: np.ndarray) -> np.ndarray:
    f = _to_float_rgb(rgb) / 255.0
    return 0.2126 * f[..., 0] + 0.7152 * f[..., 1] + 0.0722 * f[..., 2]


def compute_edge_density(rgb: np.ndarray) -> float:
    """Compute fraction of pixels with strong Sobel edge magnitude (0.0 to 1.0)."""
    lum = _luminance_map(rgb)
    if lum.shape[0] < 3 or lum.shape[1] < 3:
        return 0.0
    gx = (
        -lum[:-2, :-2] + lum[:-2, 2:]
        - 2.0 * lum[1:-1, :-2] + 2.0 * lum[1:-1, 2:]
        - lum[2:, :-2] + lum[2:, 2:]
    )
    gy = (
        -lum[:-2, :-2] - 2.0 * lum[:-2, 1:-1] - lum[:-2, 2:]
        + lum[2:, :-2] + 2.0 * lum[2:, 1:-1] + lum[2:, 2:]
    )
    mag = np.sqrt(gx * gx + gy * gy)
    return float(np.mean(mag > 0.28))


def compute_saliency_map(rgb: np.ndarray) -> np.ndarray:
    """Compute luminance + chroma + edge saliency map normalized to [0, 1]."""
    arr = _to_float_rgb(rgb)
    lum = _luminance_map(arr)
    mean_rgb = np.median(arr.reshape(-1, 3), axis=0)
    color_dist = np.linalg.norm(arr - mean_rgb[None, None, :], axis=-1) / math.sqrt(3.0 * 255.0 * 255.0)
    lum_dev = np.abs(lum - float(np.median(lum)))

    edge = np.zeros_like(lum)
    if lum.shape[0] >= 3 and lum.shape[1] >= 3:
        gx = np.abs(lum[1:-1, 2:] - lum[1:-1, :-2])
        gy = np.abs(lum[2:, 1:-1] - lum[:-2, 1:-1])
        edge[1:-1, 1:-1] = np.clip(gx + gy, 0.0, 1.0)

    raw = 0.45 * color_dist + 0.35 * lum_dev + 0.20 * edge
    hi = float(np.max(raw))
    if hi <= 1e-8:
        return np.zeros_like(lum)
    h, w = lum.shape
    norm_u8 = np.clip((raw / hi) * 255.0, 0, 255).astype(np.uint8)
    small = Image.fromarray(norm_u8, mode="L").resize((160, 90), Image.Resampling.BILINEAR)
    blurred_small = small.filter(ImageFilter.GaussianBlur(radius=6))
    blurred = blurred_small.resize((w, h), Image.Resampling.BILINEAR)
    out = np.asarray(blurred, dtype=np.float64) / 255.0
    out_max = float(np.max(out))
    return out / out_max if out_max > 1e-8 else np.zeros_like(out)


def estimate_focal_clusters(
    saliency: np.ndarray,
    *,
    threshold: float = 0.52,
    max_clusters: int = 5,
) -> list[dict[str, float]]:
    """Find distinct focal blobs using downsampled connected-component + NMS peak detection."""
    if saliency.size == 0 or float(np.max(saliency)) <= 1e-6:
        return []

    sh, sw = 90, 160
    small_sal = (
        np.asarray(
            Image.fromarray(np.clip(saliency * 255.0, 0, 255).astype(np.uint8), mode="L").resize(
                (sw, sh), Image.Resampling.BILINEAR
            ),
            dtype=np.float64,
        )
        / 255.0
    )

    active = small_sal >= threshold
    visited = np.zeros_like(active, dtype=bool)
    min_blob_px = 16
    min_sep = min(sh, sw) * 0.22
    raw_blobs: list[dict[str, float]] = []

    for sy, sx in zip(*np.where(active), strict=False):
        if visited[sy, sx]:
            continue
        stack = [(int(sy), int(sx))]
        visited[sy, sx] = True
        ys: list[int] = []
        xs: list[int] = []
        peak = 0.0
        while stack:
            cy, cx = stack.pop()
            ys.append(cy)
            xs.append(cx)
            val = float(small_sal[cy, cx])
            if val > peak:
                peak = val
            for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                if 0 <= ny < sh and 0 <= nx < sw and not visited[ny, nx] and active[ny, nx]:
                    visited[ny, nx] = True
                    stack.append((ny, nx))
        if len(xs) >= min_blob_px:
            raw_blobs.append(
                {
                    "x": round(float(np.mean(xs)) / sw, 3),
                    "y": round(float(np.mean(ys)) / sh, 3),
                    "strength": round(peak, 3),
                }
            )

    raw_blobs.sort(key=lambda b: b["strength"], reverse=True)
    clusters: list[dict[str, float]] = []
    for blob in raw_blobs:
        bx, by = blob["x"] * sw, blob["y"] * sh
        if all(math.hypot(bx - c["x"] * sw, by - c["y"] * sh) >= min_sep for c in clusters):
            clusters.append(blob)
            if len(clusters) >= max_clusters:
                break
    return clusters


def _hue_diff_deg(a: float, b: float) -> float:
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def classify_color_harmony(rgb: np.ndarray) -> dict[str, Any]:
    """Classify dominant color harmony from saturated pixels using a 36-bin hue histogram."""
    img = Image.fromarray(np.clip(_to_float_rgb(rgb), 0, 255).astype(np.uint8), mode="RGB")
    small = img.resize((160, 90), Image.Resampling.BILINEAR).convert("HSV")
    hsv = np.asarray(small, dtype=np.float64)
    sat = hsv[..., 1] / 255.0
    val = hsv[..., 2] / 255.0
    mask = (sat >= 0.25) & (val >= 0.15)
    sat_ratio = float(np.mean(mask))

    if sat_ratio < 0.04:
        return {"scheme": "monochrome", "dominant_hues": [], "saturated_ratio": round(sat_ratio, 3)}

    hues = hsv[..., 0][mask] * (360.0 / 255.0)
    raw_hist, _ = np.histogram(hues, bins=36, range=(0.0, 360.0))
    hist = 0.25 * np.roll(raw_hist, 1) + 0.50 * raw_hist + 0.25 * np.roll(raw_hist, -1)
    total = float(np.sum(hist)) or 1.0

    work = hist.astype(np.float64).copy()
    peaks: list[float] = []
    for _ in range(4):
        bi = int(np.argmax(work))
        frac = float(work[bi]) / total
        if frac < 0.10:
            break
        peak_deg = (bi + 0.5) * 10.0
        peaks.append(round(peak_deg, 1))
        for j in range(36):
            if _hue_diff_deg((j + 0.5) * 10.0, peak_deg) < 32.0:
                work[j] = 0.0

    if len(peaks) <= 1:
        scheme = "monochrome"
    elif len(peaks) == 2:
        delta = _hue_diff_deg(peaks[0], peaks[1])
        if 140.0 <= delta <= 215.0:
            scheme = "complementary"
        elif 95.0 <= delta < 140.0:
            scheme = "triadic-pair"
        else:
            scheme = "analogous"
    else:
        d01 = _hue_diff_deg(peaks[0], peaks[1])
        d02 = _hue_diff_deg(peaks[0], peaks[2])
        d12 = _hue_diff_deg(peaks[1], peaks[2])
        if all(90.0 <= d <= 150.0 for d in (d01, d02, d12)):
            scheme = "triadic"
        elif any(135.0 <= d <= 195.0 for d in (d01, d02, d12)) and any(28.0 <= d <= 75.0 for d in (d01, d02, d12)):
            scheme = "split-complementary"
        elif max(d01, d02, d12) >= 140.0:
            scheme = "complementary"
        else:
            scheme = "analogous"

    return {
        "scheme": scheme,
        "dominant_hues": peaks,
        "saturated_ratio": round(sat_ratio, 3),
    }


def _estimate_global_contrast(rgb: np.ndarray) -> float:
    lum = _luminance_map(rgb)
    p05 = float(np.percentile(lum, 5))
    p95 = float(np.percentile(lum, 95))
    hi, lo = max(p05, p95), min(p05, p95)
    return float((hi + 0.05) / (lo + 0.05))


def _compute_void_and_border_metrics(rgb: np.ndarray) -> dict[str, float]:
    """Measure foreground coverage, dark empty-void share, and outer-border visibility vs Light/Dark YouTube UI."""
    arr = _to_float_rgb(rgb)
    h, w, _ = arr.shape
    lum = _luminance_map(arr)
    band = max(1, min(10, min(h, w) // 20))
    border_px = np.concatenate(
        [
            arr[:band, :, :].reshape(-1, 3),
            arr[-band:, :, :].reshape(-1, 3),
            arr[:, :band, :].reshape(-1, 3),
            arr[:, -band:, :].reshape(-1, 3),
        ],
        axis=0,
    )
    med_rgb = np.median(arr.reshape(-1, 3), axis=0)
    fg_dist = np.linalg.norm(arr - med_rgb[None, None, :], axis=-1)
    fg_coverage = float(np.mean(fg_dist > 28.0))
    dark_void_ratio = float(np.mean(lum < 0.08))

    border_med = np.median(border_px, axis=0)
    c_light = compute_contrast_ratio(border_med, (255, 255, 255))
    c_dark = compute_contrast_ratio(border_med, (15, 15, 15))
    dist_light = float(np.linalg.norm(border_med - np.array([255.0, 255.0, 255.0])))
    dist_dark = float(np.linalg.norm(border_med - np.array([15.0, 15.0, 15.0])))

    near_light_ratio = float(np.mean(contrast_ratios(border_px, (255, 255, 255)) < BORDER_LIGHT_CONTRAST_MIN))
    near_dark_ratio = float(np.mean(contrast_ratios(border_px, (15, 15, 15)) < BORDER_DARK_CONTRAST_MIN))

    return {
        "foreground_coverage": round(fg_coverage, 4),
        "dark_void_ratio": round(dark_void_ratio, 4),
        "border_contrast_light": round(c_light, 2),
        "border_contrast_dark": round(c_dark, 2),
        "border_rgb_dist_light": round(dist_light, 1),
        "border_rgb_dist_dark": round(dist_dark, 1),
        "border_near_light_ratio": round(near_light_ratio, 3),
        "border_near_dark_ratio": round(near_dark_ratio, 3),
    }


def _load_guide_font(size: int = 18) -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _saliency_heatmap_image(base_img: Image.Image, saliency: np.ndarray, clusters: list[dict[str, float]]) -> Image.Image:
    base = ImageOps.pad(base_img.convert("RGB"), (640, 360), color=(7, 11, 20), method=Image.Resampling.LANCZOS)
    sal_resized = (
        np.asarray(
            ImageOps.pad(
                Image.fromarray(np.clip(saliency * 255.0, 0, 255).astype(np.uint8), mode="L"),
                (640, 360),
                color=0,
                method=Image.Resampling.BILINEAR,
            ),
            dtype=np.float64,
        )
        / 255.0
    )

    r = np.clip(sal_resized * 2.1, 0.0, 1.0)
    g = np.clip((sal_resized - 0.35) * 1.9, 0.0, 1.0)
    b = np.clip(0.55 - np.abs(sal_resized - 0.25) * 1.6, 0.0, 0.65)
    heat = np.stack([r, g, b], axis=-1) * 255.0

    base_arr = np.asarray(base, dtype=np.float64) * 0.45
    alpha = np.clip(sal_resized * 0.85, 0.12, 0.82)[..., None]
    blended = np.clip(base_arr * (1.0 - alpha) + heat * alpha, 0, 255).astype(np.uint8)
    out = Image.fromarray(blended, mode="RGB")

    draw = ImageDraw.Draw(out)
    label_font = _load_guide_font(16)
    for idx, c in enumerate(clusters, start=1):
        cx = int(c["x"] * 640)
        cy = int(c["y"] * 360)
        draw.ellipse((cx - 18, cy - 18, cx + 18, cy + 18), outline=(254, 240, 138), width=3)
        draw.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=(254, 240, 138))
        draw.text((cx + 22, cy - 10), f"F{idx}", fill=(254, 240, 138), font=label_font)
    return out


def _annotated_guides_image(
    base_img: Image.Image,
    duration: str,
    dom_metrics: dict[str, Any] | None,
) -> Image.Image:
    out = ImageOps.pad(base_img.convert("RGB"), (1280, 720), color=(7, 11, 20), method=Image.Resampling.LANCZOS).convert("RGBA")
    overlay = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    label_font = _load_guide_font(18)
    dur_font = _load_guide_font(22)

    for x in (1280 // 3, (1280 * 2) // 3):
        draw.line([(x, 0), (x, 720)], fill=(255, 255, 255, 115), width=2)
    for y in (720 // 3, (720 * 2) // 3):
        draw.line([(0, y), (1280, y)], fill=(255, 255, 255, 95), width=2)

    for x in range(0, 1280, 24):
        draw.line([(x, 360), (min(1280, x + 12), 360)], fill=(250, 204, 21, 220), width=3)
    draw.rectangle((14, 322, 222, 354), fill=(15, 23, 42, 225))
    draw.text((22, 327), "TV 50% FOLD LINE", fill=(250, 204, 21, 255), font=label_font)

    bx0, by0, bx1, by1 = [int(v) for v in DURATION_BADGE_BOX]
    draw.rectangle((bx0, by0, bx1, by1), fill=(239, 68, 68, 82), outline=(248, 113, 113, 240), width=3)
    draw.rounded_rectangle((1144, 650, 1256, 696), radius=8, fill=(0, 0, 0, 225))
    draw.text((1170, 660), duration, fill=(255, 255, 255, 255), font=dur_font)
    draw.text((bx0 + 12, by0 + 10), "DURATION SAFE ZONE", fill=(254, 202, 202, 255), font=label_font)

    if dom_metrics:
        for tb in dom_metrics.get("text_boxes") or []:
            x0, y0 = int(tb["x"]), int(tb["y"])
            x1, y1 = int(tb["x"] + tb["w"]), int(tb["y"] + tb["h"])
            draw.rectangle((x0, y0, x1, y1), outline=(34, 211, 238, 225), width=3)
        for fb in dom_metrics.get("focal_boxes") or []:
            x0, y0 = int(fb["x"]), int(fb["y"])
            x1, y1 = int(fb["x"] + fb["w"]), int(fb["y"] + fb["h"])
            draw.rectangle((x0, y0, x1, y1), outline=(251, 191, 36, 205), width=3)

    return Image.alpha_composite(out, overlay).convert("RGB")


def _img_to_data_uri(img: Image.Image, fmt: str = "PNG") -> str:
    buf = io.BytesIO()
    if fmt.upper() == "JPEG":
        img.convert("RGB").save(buf, format="JPEG", quality=88, optimize=True)
        mime = "image/jpeg"
    else:
        img.save(buf, format="PNG")
        mime = "image/png"
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _analyze_thumbnail(
    image_path: Path,
    *,
    dom_metrics_path: Path | None = None,
) -> dict[str, Any]:
    """Run pixel (+ optional DOM) analysis without writing files."""
    img_path = Path(image_path)
    if not img_path.exists():
        raise FileNotFoundError(f"Thumbnail image not found: {img_path}")

    img = Image.open(img_path).convert("RGB")
    w, h = img.size
    rgb = np.asarray(img, dtype=np.uint8)
    findings: list[Finding] = []

    file_bytes = img_path.stat().st_size
    if file_bytes >= 2_000_000:
        findings.append(
            Finding(
                code="FILE_SIZE_LIMIT",
                severity="fail",
                message=f"File is {file_bytes / 1_000_000:.2f} MB (YouTube limit: <2.00 MB).",
                fix="Re-export with open-thumbnail export or convert to optimized JPG.",
            )
        )
    aspect = w / max(1, h)
    if abs(aspect - (16.0 / 9.0)) > 0.03:
        findings.append(
            Finding(
                code="ASPECT_RATIO",
                severity="warn",
                message=f"Image aspect ratio is {aspect:.2f} ({w}x{h}); YouTube expects 16:9 (1.78).",
                fix="Render at 1280x720 or 2560x1440.",
            )
        )
    if w < 1280 or h < 720:
        findings.append(
            Finding(
                code="RESOLUTION_LOW",
                severity="warn",
                message=f"Resolution {w}x{h} is below recommended 1280x720 minimum.",
                fix="Export at 1280x720 (or 2560x1440 for crisp scaling).",
            )
        )

    edge_density = compute_edge_density(rgb)
    saliency = compute_saliency_map(rgb)
    clusters = estimate_focal_clusters(saliency)
    harmony = classify_color_harmony(rgb)
    contrast_est = _estimate_global_contrast(rgb)
    vb = _compute_void_and_border_metrics(rgb)
    total_sal = float(np.sum(saliency))
    top_half_sal_ratio = float(np.sum(saliency[: h // 2, :]) / total_sal) if total_sal > 1e-6 else 0.5

    if edge_density > EDGE_CLUTTER_WARN_THRESHOLD:
        findings.append(
            Finding(
                code="PIXEL_CLUTTER_HIGH",
                severity="warn",
                message=f"High edge density ({edge_density:.1%}); thumbnail may feel visually cluttered at mobile feed scale.",
                fix="Simplify busy background texture and isolate the main subject with contrast or a subtle scrim.",
            )
        )
    if len(clusters) > 3:
        findings.append(
            Finding(
                code="FOCAL_CLUSTERS_HIGH",
                severity="warn",
                message=f"Detected {len(clusters)} salient focal clusters (target: ≤3).",
                fix="Merge or dim secondary objects so the eye jumps cleanly between 1–2 anchors.",
            )
        )
    if contrast_est < 3.0:
        findings.append(
            Finding(
                code="LOW_GLOBAL_CONTRAST",
                severity="warn",
                message=f"Low luminance separation ({contrast_est:.1f}:1 between P5 and P95).",
                fix="Boost subject/background luminance separation and add a gradient scrim behind text.",
            )
        )
    if top_half_sal_ratio < 0.38:
        findings.append(
            Finding(
                code="TV_TOP_HALF_ENERGY",
                severity="warn",
                message=f"Only {top_half_sal_ratio:.0%} of visual saliency sits in the top 50% (TV crop risk).",
                fix="Move faces, primary focal object, or hook text higher into the top half.",
            )
        )
    if vb["foreground_coverage"] < EMPTY_VOID_FG_MIN or (
        vb["dark_void_ratio"] > DARK_VOID_RATIO_MAX and edge_density < DARK_VOID_EDGE_MAX
    ):
        findings.append(
            Finding(
                code="EMPTY_VOID_HIGH",
                severity="warn",
                message=(
                    f"Sparse canvas / empty void detected (foreground coverage {vb['foreground_coverage']:.1%}, "
                    f"dark void {vb['dark_void_ratio']:.1%}, edge density {edge_density:.1%})."
                ),
                fix="Scale up the hero subject, add purposeful lighting/environment depth, or tighten composition framing.",
            )
        )
    if (
        vb["border_contrast_light"] < BORDER_LIGHT_CONTRAST_MIN
        and vb["border_rgb_dist_light"] < BORDER_LIGHT_RGB_DIST_MAX
        and vb["border_near_light_ratio"] >= BORDER_NEAR_THEME_FRAC_MAX
    ):
        findings.append(
            Finding(
                code="THEME_BORDER_LIGHT_INVISIBLE",
                severity="warn",
                message=(
                    f"Outer edge ({vb['border_contrast_light']:.2f}:1 vs #FFFFFF, {vb['border_near_light_ratio']:.0%} near-white) "
                    "blends invisibly into YouTube Light Mode."
                ),
                fix="Add subtle edge shading, saturated border contrast, or a crisp 1–2px inner keyline.",
            )
        )
    if (
        vb["border_contrast_dark"] < BORDER_DARK_CONTRAST_MIN
        and vb["border_rgb_dist_dark"] < BORDER_DARK_RGB_DIST_MAX
        and vb["border_near_dark_ratio"] >= BORDER_NEAR_THEME_FRAC_MAX
    ):
        findings.append(
            Finding(
                code="THEME_BORDER_DARK_INVISIBLE",
                severity="warn",
                message=(
                    f"Outer edge ({vb['border_contrast_dark']:.2f}:1 vs #0F0F0F, {vb['border_near_dark_ratio']:.0%} near-black) "
                    "bleeds invisibly into YouTube Dark Mode."
                ),
                fix="Lift outer edge luminance slightly or add a subtle 1–2px rim/keyline stroke for card separation.",
            )
        )

    dom_metrics: dict[str, Any] | None = None
    if dom_metrics_path is not None:
        explicit = Path(dom_metrics_path)
        if not explicit.exists():
            raise FileNotFoundError(f"DOM metrics file not found: {explicit}")
        dom_metrics = json.loads(explicit.read_text(encoding="utf-8"))
    else:
        sidecar = img_path.with_suffix(".dom.json")
        if sidecar.exists():
            dom_metrics = json.loads(sidecar.read_text(encoding="utf-8"))

    metrics: dict[str, Any] = {
        "width": w,
        "height": h,
        "bytes": file_bytes,
        "edge_density": round(edge_density, 4),
        "focal_cluster_count": len(clusters),
        "focal_clusters": clusters,
        "contrast_estimate": round(contrast_est, 2),
        "top_half_saliency_ratio": round(top_half_sal_ratio, 3),
        "color_harmony": harmony,
        **vb,
    }

    audit_mode = "pixel"
    if dom_metrics is not None:
        audit_mode = "dom+pixel"
        badge_ov = float(dom_metrics.get("badge_overlap_ratio", 0.0))
        tv_ratio = float(dom_metrics.get("tv_top_half_text_ratio", 1.0))
        min_mobile_120 = float(dom_metrics.get("min_mobile_text_px_at_120", 0.0))
        primary_mobile_120 = float(dom_metrics.get("primary_mobile_text_px_at_120") or min_mobile_120)

        # Compute exact 160x90 primary/min mobile heights from text_boxes when present, else scale from 120px
        text_boxes = dom_metrics.get("text_boxes") or []
        prim_160_list = []
        if text_boxes and any(float(tb.get("font_size_px") or 0.0) > 0 for tb in text_boxes):
            all_160 = [float(tb["font_size_px"]) * (160.0 / 1280.0) for tb in text_boxes if float(tb.get("font_size_px") or 0.0) > 0]
            prim_160_list = [
                float(tb["font_size_px"]) * (160.0 / 1280.0)
                for tb in text_boxes
                if tb.get("role") == "primary" and float(tb.get("font_size_px") or 0.0) > 0
            ]
            min_mobile_160 = min(all_160) if all_160 else 0.0
            primary_mobile_160 = max(prim_160_list) if prim_160_list else (max(all_160) if all_160 else 0.0)
        else:
            min_mobile_160 = float(dom_metrics.get("min_mobile_text_px_at_160") or (min_mobile_120 * (160.0 / 120.0)))
            primary_mobile_160 = float(
                dom_metrics.get("primary_mobile_text_px_at_160") or (primary_mobile_120 * (160.0 / 120.0))
            )

        contrasts = [float(x) for x in (dom_metrics.get("text_contrast_ratios") or [])]
        min_contrast = min(contrasts) if contrasts else contrast_est

        metrics["dom_badge_overlap_ratio"] = round(badge_ov, 4)
        metrics["dom_tv_top_half_text_ratio"] = round(tv_ratio, 4)
        metrics["dom_min_mobile_px"] = round(min_mobile_120, 2)
        metrics["dom_primary_mobile_px"] = round(primary_mobile_120, 2)
        metrics["dom_min_mobile_px_at_120"] = round(min_mobile_120, 2)
        metrics["dom_primary_mobile_px_at_120"] = round(primary_mobile_120, 2)
        metrics["dom_min_mobile_px_at_160"] = round(min_mobile_160, 2)
        metrics["dom_primary_mobile_px_at_160"] = round(primary_mobile_160, 2)
        metrics["dom_min_contrast"] = round(min_contrast, 2)

        if badge_ov > 0.05:
            findings.append(
                Finding(
                    code="DOM_BADGE_OVERLAP",
                    severity="fail",
                    message=f"Exact DOM check: text overlaps bottom-right duration badge ({badge_ov:.0%} of box).",
                    fix="Reposition text outside x>1050, y>598.",
                )
            )
        if dom_metrics.get("has_status_copy"):
            findings.append(Finding(
                code="DOM_STATUS_COPY", severity="warn",
                message="A quota or usage label is visible in the design.",
                fix="Remove status copy, including text inside mock interfaces. Keep the hook accurate on its own.",
            ))
        words = dom_metrics.get("visible_word_count")
        if isinstance(words, int):
            metrics["dom_visible_word_count"] = words
            if words > 12:
                findings.append(Finding(
                    code="DOM_COPY_DENSITY", severity="warn",
                    message=f"Found about {words} words across the design, including UI labels.",
                    fix="Keep one hook and its strongest visual clue. Cut captions, repeated caveats and step lists. Check essential UI at feed size.",
                ))
        least_visible, hidden_focals = review.tv_visibility(dom_metrics)
        metrics["dom_tv_min_primary_visible"] = round(least_visible, 4) if least_visible is not None else None
        metrics["dom_tv_hidden_focals"] = hidden_focals
        # Aggregate area can hide the loss of a whole word or a second line.
        if tv_ratio < 0.50 or (least_visible is not None and least_visible < 0.85):
            detail = f"Visible text area in the top half is {tv_ratio:.0%}."
            if least_visible is not None:
                detail += f" The least visible primary line retains {least_visible:.0%}."
            findings.append(Finding(
                code="DOM_TV_TOP_HALF", severity="warn", message=detail,
                fix="Inspect the top-half preview and lift or shorten any clipped headline.",
            ))
        if hidden_focals:
            findings.append(Finding(
                code="DOM_TV_FOCAL_HIDDEN", severity="warn",
                message="Less than a quarter of these focal regions survives the TV crop: "
                        + ", ".join(hidden_focals[:4]),
                fix="Move essential visual proof higher or confirm that the remaining hook stands alone.",
            ))
        smallest_primary = min(prim_160_list, default=primary_mobile_160)
        metrics["dom_smallest_primary_px_at_160"] = round(smallest_primary, 2)
        if 0.0 < smallest_primary < 6.0:
            findings.append(
                Finding(
                    code="DOM_MOBILE_READABILITY",
                    severity="warn",
                    message=(
                        f"Smallest primary font is ~{smallest_primary:.1f}px at 160×90 mobile "
                        f"(~{smallest_primary * 0.75:.1f}px at 120×68 sidebar; aim ≥6.0px at 160px / ≥48px canvas)."
                    ),
                    fix="Increase headline font size or cut word count so glyphs read instantly on phones.",
                )
            )
        if contrasts and min_contrast < 4.5:
            findings.append(
                Finding(
                    code="DOM_TEXT_CONTRAST",
                    severity="fail" if min_contrast < 3.0 else "warn",
                    message=f"Estimated backdrop contrast drops to {min_contrast:.1f}:1 (target ≥4.5:1).",
                    fix="Add a darker scrim, switch ink polarity, or strengthen the pill backing behind low-contrast text.",
                )
            )

        # DOM canvas + element overflow/clipping detection
        seen_overflow: set[str] = set()
        for ov in list(dom_metrics.get("overflow_warnings") or []) + list(dom_metrics.get("element_overflow_warnings") or []):
            msg = str(ov).strip()
            if msg and msg not in seen_overflow:
                seen_overflow.add(msg)
                findings.append(
                    Finding(
                        code="DOM_CANVAS_OVERFLOW",
                        severity="fail",
                        message=msg,
                        fix="Shrink headline, wrap diagram nodes inside their container, or tighten canvas margins.",
                    )
                )
        for box in list(text_boxes) + list(dom_metrics.get("focal_boxes") or []):
            bx, by = float(box.get("x", 0.0)), float(box.get("y", 0.0))
            bw, bh = float(box.get("w", 0.0)), float(box.get("h", 0.0))
            label = str(box.get("text") or box.get("role") or "element")[:40]
            if bx < -2.0 or by < -2.0 or (bx + bw) > 1282.0 or (by + bh) > 722.0:
                msg = f"Element '{label}' extends outside 1280x720 canvas ({bx:.0f},{by:.0f} {bw:.0f}x{bh:.0f})."
                if not any(label in s for s in seen_overflow):
                    seen_overflow.add(msg)
                    sev = "fail" if (bx < -8 or by < -8 or bx + bw > 1288 or by + bh > 728) else "warn"
                    findings.append(
                        Finding(
                            code="DOM_CANVAS_OVERFLOW",
                            severity=sev,
                            message=msg,
                            fix="Scale or reposition element cleanly inside the 1280×720 canvas.",
                        )
                    )

    score = 100
    has_fail = False
    has_warn = False
    for f in findings:
        if f.severity == "fail":
            has_fail = True
            score -= 22
        elif f.severity == "warn":
            has_warn = True
            score -= 9
    score = max(0, min(100, score))
    status = "fail" if has_fail else ("warn" if has_warn else "pass")

    return {
        "img": img,
        "saliency": saliency,
        "clusters": clusters,
        "metrics": metrics,
        "findings": findings,
        "score": score,
        "status": status,
        "audit_mode": audit_mode,
        "dom_metrics": dom_metrics,
    }


def _dummy_thumb_svg(bg_a: str, bg_b: str, accent: str, label: str) -> str:
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 180">'
        f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="{bg_a}"/><stop offset="100%" stop-color="{bg_b}"/>'
        f"</linearGradient></defs>"
        f'<rect width="320" height="180" fill="url(#g)"/>'
        f'<circle cx="242" cy="88" r="54" fill="{accent}" fill-opacity="0.28"/>'
        f'<rect x="22" y="102" width="132" height="12" rx="6" fill="rgba(255,255,255,0.22)"/>'
        f'<rect x="22" y="124" width="94" height="10" rx="5" fill="rgba(255,255,255,0.14)"/>'
        f'<text x="22" y="76" fill="rgba(255,255,255,0.72)" font-family="Arial,sans-serif" font-size="22" font-weight="700">{html.escape(label)}</text>'
        f"</svg>"
    )
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def _yt_card_html(
    *,
    thumb_uri: str,
    title: str,
    channel: str,
    meta: str,
    duration: str,
    avatar_bg: str,
    active: bool = False,
) -> str:
    initial = html.escape((channel or "C")[:1].upper())
    active_cls = " yt-active" if active else ""
    return (
        f'<div class="yt-card{active_cls}">'
        f'<div class="yt-thumb"><img src="{thumb_uri}" /><span class="yt-dur">{html.escape(duration)}</span></div>'
        f'<div class="yt-info">'
        f'<div class="yt-avatar" style="background:{avatar_bg}">{initial}</div>'
        f'<div class="yt-text">'
        f'<div class="yt-meta-t">{html.escape(title)}</div>'
        f'<div class="yt-meta-s">{html.escape(channel)}</div>'
        f'<div class="yt-meta-s">{html.escape(meta)}</div>'
        f"</div></div></div>"
    )


def _sidebar_item_html(
    *,
    thumb_uri: str,
    title: str,
    channel: str,
    meta: str,
    duration: str,
    active: bool = False,
) -> str:
    active_cls = " sb-active" if active else ""
    return (
        f'<div class="sb-item{active_cls}">'
        f'<div class="sb-thumb"><img src="{thumb_uri}" /><span class="yt-dur">{html.escape(duration)}</span></div>'
        f'<div class="sb-meta">'
        f'<div class="sb-title">{html.escape(title)}</div>'
        f'<div class="sb-sub">{html.escape(channel)}</div>'
        f'<div class="sb-sub">{html.escape(meta)}</div>'
        f"</div></div>"
    )


def _build_review_sheet_html(
    *,
    title: str,
    channel: str,
    views: str,
    duration: str,
    report: dict[str, Any],
    guides_img: Image.Image,
    heat_img: Image.Image,
    thumb_img: Image.Image,
) -> str:
    guides_uri = _img_to_data_uri(guides_img, "JPEG")
    heat_uri = _img_to_data_uri(heat_img, "JPEG")
    thumb_uri = _img_to_data_uri(thumb_img.resize((640, 360), Image.Resampling.LANCZOS), "JPEG")
    thumb_320 = _img_to_data_uri(thumb_img.resize((320, 180), Image.Resampling.LANCZOS), "JPEG")
    thumb_160 = _img_to_data_uri(thumb_img.resize((160, 90), Image.Resampling.LANCZOS), "JPEG")
    thumb_120 = _img_to_data_uri(thumb_img.resize((120, 68), Image.Resampling.LANCZOS), "JPEG")

    comp_a = _dummy_thumb_svg("#1e293b", "#0f172a", "#38bdf8", "SYSTEMS")
    comp_b = _dummy_thumb_svg("#3f3f46", "#18181b", "#f97316", "DESK TOUR")
    comp_c = _dummy_thumb_svg("#1f2937", "#111827", "#a78bfa", "NOTES")
    comp_d = _dummy_thumb_svg("#292524", "#0c0a09", "#10b981", "FIELD LOG")

    metrics = report["metrics"]
    status = report["status"].upper()
    status_color = {"PASS": "#22c55e", "WARN": "#f59e0b", "FAIL": "#ef4444"}.get(status, "#94a3b8")
    mode_label = "DOM + PIXEL AUDIT" if report["audit_mode"] == "dom+pixel" else "PIXEL-ONLY AUDIT"

    finding_rows = []
    for f in report["findings"][:10]:
        sev = f["severity"].upper()
        badge_bg = {"PASS": "#14532d", "WARN": "#78350f", "FAIL": "#7f1d1d"}.get(sev, "#1e293b")
        badge_fg = {"PASS": "#86efac", "WARN": "#fde68a", "FAIL": "#fca5a5"}.get(sev, "#cbd5e1")
        finding_rows.append(
            f'<div class="finding">'
            f'<span class="f-badge" style="background:{badge_bg};color:{badge_fg}">{html.escape(sev)}</span>'
            f'<div class="f-body"><strong>{html.escape(f["code"])}</strong> — {html.escape(f["message"])}</div>'
            f"</div>"
        )
    if not finding_rows:
        finding_rows.append(
            '<div class="finding"><span class="f-badge" style="background:#14532d;color:#86efac">PASS</span>'
            '<div class="f-body">All automated DOM/pixel checks cleared. Visually inspect the rendered surfaces above.</div></div>'
        )

    dom_kpis = ""
    if metrics.get("dom_badge_overlap_ratio") is not None:
        h160 = metrics.get("dom_primary_mobile_px_at_160", 0.0)
        h120 = metrics.get("dom_primary_mobile_px_at_120", metrics.get("dom_primary_mobile_px", 0.0))
        dom_kpis = (
            f'<div class="kpi"><span>Badge Overlap</span><strong>{metrics["dom_badge_overlap_ratio"]:.1%}</strong></div>'
            f'<div class="kpi"><span>TV Top-Half Text</span><strong>{metrics["dom_tv_top_half_text_ratio"]:.0%}</strong></div>'
            f'<div class="kpi"><span>Headline @160px</span><strong>{h160:.1f}px</strong></div>'
            f'<div class="kpi"><span>Headline @120px</span><strong>{h120:.1f}px</strong></div>'
            f'<div class="kpi"><span>Min Text Contrast</span><strong>{metrics["dom_min_contrast"]:.1f}:1</strong></div>'
        )

    safe_title = html.escape(title or "Untitled Draft Video")

    dark_cards = "".join(
        [
            _yt_card_html(thumb_uri=comp_a, title="Why Most Projects Stall After Week 2", channel="Build Notes", meta="94K views · 5 days ago", duration="14:22", avatar_bg="#0284c7"),
            _yt_card_html(thumb_uri=thumb_uri, title=title or "Untitled Draft Video", channel=channel, meta=views, duration=duration, avatar_bg="#e11d48", active=True),
            _yt_card_html(thumb_uri=comp_b, title="Simple Desk Lighting Under $150", channel="Studio Craft", meta="210K views · 2 weeks ago", duration="09:48", avatar_bg="#ea580c"),
        ]
    )
    light_cards = "".join(
        [
            _yt_card_html(thumb_uri=comp_c, title="How I Plan a Month of Deep Work", channel="Field Journal", meta="63K views · 4 days ago", duration="11:05", avatar_bg="#7c3aed"),
            _yt_card_html(thumb_uri=thumb_uri, title=title or "Untitled Draft Video", channel=channel, meta=views, duration=duration, avatar_bg="#e11d48", active=True),
            _yt_card_html(thumb_uri=comp_d, title="Testing Budget Microphones Outdoors", channel="Signal Lab", meta="128K views · 1 month ago", duration="16:40", avatar_bg="#059669"),
        ]
    )
    sidebar_dark = "".join(
        [
            _sidebar_item_html(thumb_uri=comp_a, title="Inside the Minimal Editing Stack", channel="Build Notes", meta="48K views · 3 days ago", duration="12:10"),
            _sidebar_item_html(thumb_uri=thumb_uri, title=title or "Untitled Draft Video", channel=channel, meta=views, duration=duration, active=True),
            _sidebar_item_html(thumb_uri=comp_b, title="One Light Setup for Small Rooms", channel="Studio Craft", meta="305K views · 3 weeks ago", duration="08:54"),
        ]
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <style>
    {_load_base_css()}
    html, body {{
      width: 1680px;
      height: 1640px;
      background: #0a0f1c;
      color: #e2e8f0;
      font-family: "Inter", system-ui, sans-serif;
    }}
    .sheet {{
      width: 1680px;
      height: 1640px;
      padding: 22px 26px;
      display: grid;
      grid-template-rows: 62px 412px 308px 380px 330px 28px;
      gap: 12px;
      background: linear-gradient(180deg, #0b1220 0%, #070b14 100%);
      box-sizing: border-box;
    }}
    .header {{ display: flex; align-items: center; justify-content: space-between; border-bottom: 1px solid rgba(148,163,184,0.2); padding-bottom: 8px; }}
    .brand {{ display: flex; align-items: center; gap: 14px; }}
    .brand h1 {{ margin: 0; font-family: "Barlow Condensed", sans-serif; font-size: 38px; letter-spacing: 0.02em; text-transform: uppercase; color: #f8fafc; }}
    .mode-pill {{ padding: 6px 12px; border-radius: 999px; background: #1e293b; border: 1px solid #334155; font-size: 12px; font-weight: 800; color: #38bdf8; letter-spacing: 0.06em; }}
    .score-pill {{ display: flex; align-items: center; gap: 12px; padding: 6px 18px; border-radius: 12px; background: #111827; border: 2px solid {status_color}; }}
    .score-pill .num {{ font-size: 28px; font-weight: 900; color: {status_color}; line-height: 1; }}
    .score-pill .lbl-wrap {{ display: flex; flex-direction: column; }}
    .score-pill .lbl {{ font-size: 12px; font-weight: 800; color: #f8fafc; letter-spacing: 0.05em; }}
    .score-pill .sub {{ font-size: 10px; color: #94a3b8; }}
    .card {{ background: #111827; border: 1px solid rgba(148,163,184,0.18); border-radius: 14px; padding: 12px 14px; overflow: hidden; display: flex; flex-direction: column; }}
    .card-title {{ font-size: 11px; font-weight: 800; letter-spacing: 0.09em; text-transform: uppercase; color: #94a3b8; margin-bottom: 8px; flex: 0 0 auto; }}
    .row-top {{ display: grid; grid-template-columns: 688px 1fr; gap: 14px; }}
    .guides-img {{ width: 100%; height: 356px; object-fit: contain; border-radius: 8px; background: #000; }}
    .top-right-grid {{ display: grid; grid-template-columns: 380px 1fr; gap: 14px; align-items: start; }}
    .tv-wrap {{ position: relative; width: 380px; height: 214px; border-radius: 8px; overflow: hidden; background: #000; }}
    .tv-wrap img {{ width: 100%; height: 100%; object-fit: contain; }}
    .tv-mask {{ position: absolute; left: 0; right: 0; bottom: 0; height: 50%; background: rgba(2,6,23,0.92); border-top: 2px dashed #facc15; display: flex; align-items: center; justify-content: center; text-align: center; padding: 0 12px; font-size: 12px; font-weight: 800; color: #fde047; letter-spacing: 0.05em; }}
    .size-strip {{ display: flex; flex-direction: column; gap: 10px; }}
    .size-row {{ display: flex; align-items: flex-end; gap: 14px; }}
    .stamp-col {{ display: flex; flex-direction: column; gap: 4px; font-size: 11px; color: #cbd5e1; }}
    .stamp-320 {{ width: 320px; height: 180px; border-radius: 6px; object-fit: cover; border: 1px solid rgba(148,163,184,0.28); }}
    .stamp-160 {{ width: 160px; height: 90px; border-radius: 5px; object-fit: cover; border: 1px solid rgba(148,163,184,0.28); }}
    .stamp-120 {{ width: 120px; height: 68px; border-radius: 4px; object-fit: cover; border: 1px solid rgba(148,163,184,0.28); }}
    .size-meta {{ font-size: 12px; color: #cbd5e1; line-height: 1.4; }}
    .row-feeds {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
    .feed-dark {{ background: #0f0f0f; color: #f1f1f1; border-radius: 10px; padding: 12px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; flex: 1; }}
    .feed-light {{ background: #ffffff; color: #0f0f0f; border-radius: 10px; padding: 12px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; flex: 1; }}
    .yt-card {{ display: flex; flex-direction: column; gap: 8px; min-width: 0; }}
    .yt-thumb {{ position: relative; width: 100%; aspect-ratio: 16/9; border-radius: 10px; overflow: hidden; background: #1e293b; }}
    .yt-thumb img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    .yt-dur {{ position: absolute; right: 6px; bottom: 6px; background: rgba(0,0,0,0.84); color: #fff; font-size: 10px; font-weight: 700; padding: 2px 5px; border-radius: 4px; }}
    .yt-info {{ display: flex; gap: 8px; align-items: flex-start; }}
    .yt-avatar {{ width: 28px; height: 28px; border-radius: 999px; flex: 0 0 28px; display: flex; align-items: center; justify-content: center; font-size: 12px; font-weight: 800; color: #fff; }}
    .yt-text {{ min-width: 0; flex: 1; }}
    .yt-meta-t {{ font-size: 12.5px; font-weight: 700; line-height: 1.25; margin-bottom: 2px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }}
    .yt-meta-s {{ font-size: 10.5px; opacity: 0.7; line-height: 1.28; }}
    .yt-active .yt-thumb {{ outline: 2px solid #38bdf8; outline-offset: 2px; }}
    .row-mid2 {{ display: grid; grid-template-columns: 540px 1fr; gap: 14px; }}
    .heat-img {{ width: 100%; height: 268px; object-fit: contain; border-radius: 8px; background: #070b14; }}
    .sidebar-panel {{ background: #0f0f0f; border-radius: 10px; padding: 10px 12px; display: flex; flex-direction: column; gap: 6px; flex: 1; justify-content: space-between; }}
    .sb-item {{ display: flex; gap: 10px; align-items: center; padding: 3px 6px; border-radius: 8px; }}
    .sb-active {{ background: rgba(56,189,248,0.08); outline: 1px solid rgba(56,189,248,0.65); }}
    .sb-thumb {{ position: relative; width: 168px; height: 94px; flex: 0 0 168px; border-radius: 7px; overflow: hidden; background: #1e293b; }}
    .sb-thumb img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    .sb-meta {{ display: flex; flex-direction: column; gap: 3px; min-width: 0; }}
    .sb-title {{ font-size: 13px; font-weight: 700; color: #f1f1f1; line-height: 1.25; }}
    .sb-sub {{ font-size: 11px; color: #aaaaaa; }}
    .kpis {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 8px; margin-bottom: 10px; }}
    .kpi {{ background: #0f172a; border: 1px solid #1e293b; border-radius: 8px; padding: 6px 9px; display: flex; flex-direction: column; gap: 1px; }}
    .kpi span {{ font-size: 10px; color: #94a3b8; font-weight: 700; text-transform: uppercase; letter-spacing: 0.03em; }}
    .kpi strong {{ font-size: 15px; color: #f8fafc; font-weight: 800; }}
    .findings {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px; }}
    .finding {{ display: flex; align-items: flex-start; gap: 8px; background: #0b1220; border: 1px solid rgba(148,163,184,0.12); border-radius: 8px; padding: 6px 9px; font-size: 11.5px; color: #cbd5e1; line-height: 1.32; }}
    .f-badge {{ flex: 0 0 46px; text-align: center; padding: 2px 5px; border-radius: 5px; font-size: 9.5px; font-weight: 900; letter-spacing: 0.05em; margin-top: 1px; }}
    .f-body {{ white-space: normal; word-break: break-word; overflow-wrap: anywhere; }}
    .footer {{ font-size: 11px; color: #94a3b8; display: flex; align-items: center; justify-content: space-between; border-top: 1px solid rgba(148,163,184,0.14); padding-top: 4px; }}
  </style>
</head>
<body>
  <div class="sheet">
    <div class="header">
      <div class="brand">
        <h1>open-thumbnail Audit Review</h1>
        <span class="mode-pill">{mode_label}</span>
      </div>
      <div class="score-pill">
        <span class="num">{report["score"]}</span>
        <div class="lbl-wrap">
          <span class="lbl">{status} / 100</span>
          <span class="sub">Deterministic heuristic (not CTR)</span>
        </div>
      </div>
    </div>

    <div class="row-top">
      <div class="card">
        <div class="card-title">1280×720 Master — Safe Zones, Rule of Thirds &amp; DOM Boxes</div>
        <img class="guides-img" src="{guides_uri}" />
      </div>
      <div class="card">
        <div class="card-title">TV 50% Crop Test &amp; Exact Multi-Size Previews (320×180 / 160×90 / 120×68)</div>
        <div class="top-right-grid">
          <div style="display:flex;flex-direction:column;gap:8px;">
            <div class="tv-wrap">
              <img src="{thumb_uri}" />
              <div class="tv-mask">BOTTOM 50% HIDDEN ON TV UNTIL SCROLL ↓</div>
            </div>
            <div class="size-meta">
              <strong style="color:#f8fafc">{safe_title}</strong><br />
              <span>{html.escape(channel)} · {html.escape(views)}</span><br />
              <span style="color:#94a3b8">Harmony: <strong style="color:#38bdf8">{html.escape(metrics["color_harmony"]["scheme"])}</strong></span>
            </div>
          </div>
          <div class="size-strip">
            <div class="stamp-col"><img class="stamp-320" src="{thumb_320}" /><span>320×180 feed card</span></div>
            <div class="size-row">
              <div class="stamp-col"><img class="stamp-160" src="{thumb_160}" /><span>160×90 mobile</span></div>
              <div class="stamp-col"><img class="stamp-120" src="{thumb_120}" /><span>120×68 sidebar</span></div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="row-feeds">
      <div class="card">
        <div class="card-title">Simulated YouTube Dark Mode Homepage Grid (#0F0F0F)</div>
        <div class="feed-dark">{dark_cards}</div>
      </div>
      <div class="card">
        <div class="card-title">Simulated YouTube Light Mode Homepage Grid (#FFFFFF)</div>
        <div class="feed-light">{light_cards}</div>
      </div>
    </div>

    <div class="row-mid2">
      <div class="card">
        <div class="card-title">Saliency Focal Clusters &amp; Visual Weight</div>
        <img class="heat-img" src="{heat_uri}" />
      </div>
      <div class="card">
        <div class="card-title">Simulated Suggested Sidebar Preview (168×94 Horizontal Rows)</div>
        <div class="sidebar-panel">{sidebar_dark}</div>
      </div>
    </div>

    <div class="card">
      <div class="card-title">Metrics &amp; Wrapped Actionable Findings (No Truncation)</div>
      <div class="kpis">
        <div class="kpi"><span>Edge Clutter</span><strong>{metrics["edge_density"]:.1%}</strong></div>
        <div class="kpi"><span>Focal Clusters</span><strong>{metrics["focal_cluster_count"]}</strong></div>
        <div class="kpi"><span>Contrast (P5–P95)</span><strong>{metrics["contrast_estimate"]:.1f}:1</strong></div>
        <div class="kpi"><span>Top-50% Energy</span><strong>{metrics["top_half_saliency_ratio"]:.0%}</strong></div>
        <div class="kpi"><span>Fg Coverage</span><strong>{metrics["foreground_coverage"]:.0%}</strong></div>
        <div class="kpi"><span>Border L / D</span><strong>{metrics["border_contrast_light"]:.2f} / {metrics["border_contrast_dark"]:.2f}</strong></div>
        {dom_kpis}
      </div>
      <div class="findings">{''.join(finding_rows)}</div>
    </div>

    <div class="footer">
      <span>{html.escape(SCORE_MEANING)}</span>
      <span>Visual inspection of rendered PNG required before publishing.</span>
    </div>
  </div>
</body>
</html>"""


def _build_review_sheet_pillow(
    *,
    title: str,
    report: dict[str, Any],
    guides_img: Image.Image,
    heat_img: Image.Image,
    thumb_img: Image.Image,
) -> Image.Image:
    """Zero-browser fallback multi-surface review sheet using pure Pillow."""
    canvas = Image.new("RGB", (1560, 1080), (11, 18, 32))
    draw = ImageDraw.Draw(canvas)
    draw.text(
        (24, 16),
        f"open-thumbnail Audit ({report['audit_mode']}) — Deterministic heuristic score {report['score']}/100 [{report['status'].upper()}] (NOT a CTR prediction)",
        fill=(248, 250, 252),
    )
    canvas.paste(guides_img.resize((720, 405), Image.Resampling.LANCZOS), (24, 48))
    canvas.paste(heat_img.resize((720, 405), Image.Resampling.LANCZOS), (768, 48))

    # TV 50% crop
    tv = thumb_img.resize((380, 214), Image.Resampling.LANCZOS).convert("RGBA")
    mask = Image.new("RGBA", (380, 214), (0, 0, 0, 0))
    ImageDraw.Draw(mask).rectangle((0, 107, 380, 214), fill=(2, 6, 23, 225))
    canvas.paste(Image.alpha_composite(tv, mask).convert("RGB"), (24, 480))
    draw.text((24, 462), "TV 50% CROP TEST", fill=(250, 204, 21))

    # 320x180, 160x90, 120x68 exact sizes
    canvas.paste(thumb_img.resize((320, 180), Image.Resampling.LANCZOS), (426, 480))
    draw.text((426, 666), "320x180 feed", fill=(148, 163, 184))
    canvas.paste(thumb_img.resize((160, 90), Image.Resampling.LANCZOS), (426, 692))
    draw.text((426, 788), "160x90 mobile", fill=(148, 163, 184))
    canvas.paste(thumb_img.resize((120, 68), Image.Resampling.LANCZOS), (606, 692))
    draw.text((606, 766), "120x68 sidebar", fill=(148, 163, 184))

    # Dark / Light swatches
    draw.rectangle((768, 480, 1128, 720), fill=(15, 15, 15))
    canvas.paste(thumb_img.resize((320, 180), Image.Resampling.LANCZOS), (788, 496))
    draw.text((788, 686), (title or "Dark Mode")[:42], fill=(241, 241, 241))

    draw.rectangle((1148, 480, 1508, 720), fill=(255, 255, 255))
    canvas.paste(thumb_img.resize((320, 180), Image.Resampling.LANCZOS), (1168, 496))
    draw.text((1168, 686), (title or "Light Mode")[:42], fill=(15, 15, 15))

    y = 824
    for f in report["findings"][:8]:
        color = {"pass": (134, 239, 172), "warn": (253, 224, 71), "fail": (248, 113, 113)}.get(f["severity"], (203, 213, 225))
        draw.text((24, y), f"[{f['severity'].upper()}] {f['code']}: {f['message'][:155]}", fill=color)
        y += 28
    draw.text((24, 1052), AUDIT_DISCLAIMER, fill=(148, 163, 184))
    return canvas


def _check_report_paths(sources: list[Path], sheet: Path, report: Path, *extras: Path) -> None:
    """Reserve fallback files too, before writing any review assets."""
    targets = [sheet, report, *extras]
    if sheet.suffix.lower() == ".png":
        targets.append(sheet.with_suffix(".jpg"))
    known = {source.resolve() for source in sources}
    for target in targets:
        if target.resolve() in known or target.is_symlink() or target.is_dir():
            raise ValueError("Review inputs and outputs must use separate regular files.")
        if target.exists() and target.stat().st_nlink > 1:
            raise ValueError("Review outputs must not be hard links.")
        known.add(target.resolve())


def _write_report(path: Path, report: dict[str, Any]) -> None:
    """Use portable references on disk, keeping local paths in the CLI response only."""
    base = path.parent.resolve()

    def reference(raw: str) -> str:
        file = Path(raw).resolve()
        return file.relative_to(base).as_posix() if file.is_relative_to(base) else file.name

    saved = dict(report)
    for key in ("report_json", "image", "review_sheet", "comparison_sheet", "blind_sheet"):
        if key in saved:
            saved[key] = reference(saved[key])
    if "variants" in saved:
        saved["variants"] = [{**v, "image": reference(v["image"])} for v in saved["variants"]]
    if "sheet_fallback_reason" in saved:
        saved["sheet_fallback_reason"] = "Browser sheet unavailable. See local command output for details."
    path.write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8", newline="\n")


def audit_thumbnail(
    image_path: Path,
    *,
    title: str = "",
    channel: str = "Your Channel",
    views: str = "142K views · 3 days ago",
    duration: str = "12:34",
    dom_metrics_path: Path | None = None,
    output_sheet: Path | None = None,
    output_json: Path | None = None,
    use_browser_sheet: bool = True,
) -> dict[str, Any]:
    """Run pixel (+ optional DOM) multi-surface audit and save review sheet PNG + JSON report."""
    img_path = Path(image_path)
    analysis = _analyze_thumbnail(img_path, dom_metrics_path=dom_metrics_path)
    img: Image.Image = analysis["img"]
    saliency: np.ndarray = analysis["saliency"]
    clusters: list[dict[str, float]] = analysis["clusters"]
    metrics: dict[str, Any] = analysis["metrics"]
    findings: list[Finding] = analysis["findings"]
    dom_metrics: dict[str, Any] | None = analysis["dom_metrics"]

    out_sheet = Path(output_sheet) if output_sheet is not None else img_path.with_name(f"{img_path.stem}_audit_sheet.png")
    out_json = Path(output_json) if output_json is not None else img_path.with_name(f"{img_path.stem}_audit_report.json")
    sidecar = Path(dom_metrics_path) if dom_metrics_path else img_path.with_suffix(".dom.json")
    _check_report_paths([img_path, sidecar], out_sheet, out_json)
    out_sheet.parent.mkdir(parents=True, exist_ok=True)
    out_json.parent.mkdir(parents=True, exist_ok=True)

    report: dict[str, Any] = {
        "image": img_path.as_posix(),
        "title": title,
        "audit_mode": analysis["audit_mode"],
        "status": analysis["status"],
        "score": analysis["score"],
        "score_meaning": SCORE_MEANING,
        "disclaimer": AUDIT_DISCLAIMER,
        "visual_inspection_required": True,
        "metrics": metrics,
        "findings": [f.to_dict() for f in findings],
        "review_sheet": out_sheet.as_posix(),
        "report_json": out_json.as_posix(),
    }

    guides_img = _annotated_guides_image(img, duration, dom_metrics)
    heat_img = _saliency_heatmap_image(img, saliency, clusters)

    rendered_via_browser = False
    fallback_reason: str | None = None
    if use_browser_sheet:
        try:
            sheet_html = _build_review_sheet_html(
                title=title,
                channel=channel,
                views=views,
                duration=duration,
                report=report,
                guides_img=guides_img,
                heat_img=heat_img,
                thumb_img=img,
            )
            res = render_html_to_png(
                sheet_html,
                output_path=out_sheet,
                width=1680,
                height=1640,
                scale=1,
                max_bytes=8_000_000,
                extract_dom=False,
            )
            out_sheet = Path(str(res["output_path"]))
            report["review_sheet"] = out_sheet.as_posix()
            rendered_via_browser = True
        except Exception as exc:
            fallback_reason = str(exc)
            rendered_via_browser = False

    if not rendered_via_browser:
        sheet_img = _build_review_sheet_pillow(
            title=title,
            report=report,
            guides_img=guides_img,
            heat_img=heat_img,
            thumb_img=img,
        )
        sheet_img.save(out_sheet, format="PNG")

    report["sheet_renderer"] = "playwright" if rendered_via_browser else "pillow-fallback"
    if fallback_reason:
        report["sheet_fallback_reason"] = fallback_reason
    _write_report(out_json, report)
    return report


def _build_compare_sheet_html(
    analyzed: list[dict[str, Any]],
    *,
    channel: str,
    views: str,
    duration: str,
) -> str:
    cols = len(analyzed)
    hero_cards: list[str] = []
    light_cards: list[str] = []
    dark_cards: list[str] = []
    mobile_cells: list[str] = []
    tv_cells: list[str] = []

    for item in analyzed:
        m = item["metrics"]
        img: Image.Image = item["img"]
        label = html.escape(item["label"])
        title = item["title"] or item["label"]
        status = item["status"].upper()
        sc = {"PASS": "#22c55e", "WARN": "#f59e0b", "FAIL": "#ef4444"}.get(status, "#94a3b8")
        hero_uri = _img_to_data_uri(img.resize((640, 360), Image.Resampling.LANCZOS), "JPEG")
        mob_uri = _img_to_data_uri(img.resize((160, 90), Image.Resampling.LANCZOS), "JPEG")

        h160_str = f"{m['dom_primary_mobile_px_at_160']:.1f}px" if m.get("dom_primary_mobile_px_at_160") else "—"
        hero_cards.append(
            f'<div class="col-card">'
            f'<div class="col-head"><span class="col-lbl">{label}</span>'
            f'<span class="col-badge" style="border-color:{sc};color:{sc}">{item["score"]} {status}</span></div>'
            f'<img class="hero-img" src="{hero_uri}" />'
            f'<div class="mini-kpis">'
            f'<span>Clutter: <b>{m["edge_density"]:.1%}</b></span>'
            f'<span>Contrast: <b>{m["contrast_estimate"]:.1f}:1</b></span>'
            f'<span>Focals: <b>{m["focal_cluster_count"]}</b></span>'
            f'<span>@160px: <b>{h160_str}</b></span>'
            f'<span>Border L/D: <b>{m["border_contrast_light"]:.2f}/{m["border_contrast_dark"]:.2f}</b></span>'
            f"</div></div>"
        )
        light_cards.append(
            _yt_card_html(thumb_uri=hero_uri, title=title, channel=channel, meta=views, duration=duration, avatar_bg="#e11d48")
        )
        dark_cards.append(
            _yt_card_html(thumb_uri=hero_uri, title=title, channel=channel, meta=views, duration=duration, avatar_bg="#0284c7")
        )
        mobile_cells.append(
            f'<div class="mob-cell"><img src="{mob_uri}" /><span>{label} · 160×90</span></div>'
        )
        tv_cells.append(
            f'<div class="tv-cell"><div class="tv-box"><img src="{hero_uri}" />'
            f'<div class="tv-cut">HIDDEN ON TV (BOTTOM 50%)</div></div><span>{label}</span></div>'
        )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <style>
    {_load_base_css()}
    html, body {{ width: 1680px; height: 1360px; background: #0a0f1c; color: #e2e8f0; font-family: "Inter", system-ui, sans-serif; }}
    .sheet {{ width: 1680px; height: 1360px; padding: 22px 26px; display: grid; grid-template-rows: 58px 350px 314px 314px 168px 28px; gap: 12px; background: linear-gradient(180deg, #0b1220 0%, #070b14 100%); box-sizing: border-box; }}
    .header {{ display: flex; align-items: center; justify-content: space-between; border-bottom: 1px solid rgba(148,163,184,0.2); padding-bottom: 8px; }}
    .header h1 {{ margin: 0; font-family: "Barlow Condensed", sans-serif; font-size: 36px; text-transform: uppercase; letter-spacing: 0.02em; color: #f8fafc; }}
    .hdr-note {{ font-size: 12px; color: #94a3b8; }}
    .row-grid {{ display: grid; grid-template-columns: repeat({cols}, 1fr); gap: 14px; }}
    .col-card {{ background: #111827; border: 1px solid rgba(148,163,184,0.18); border-radius: 12px; padding: 10px 12px; display: flex; flex-direction: column; gap: 8px; }}
    .col-head {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; }}
    .col-lbl {{ font-size: 14px; font-weight: 800; color: #f8fafc; }}
    .col-badge {{ font-size: 11px; font-weight: 800; border: 1.5px solid #94a3b8; border-radius: 999px; padding: 2px 9px; }}
    .hero-img {{ width: min(100%, 455px); align-self: center; aspect-ratio: 16/9; object-fit: contain; border-radius: 8px; }}
    .mini-kpis {{ display: flex; flex-wrap: wrap; gap: 10px; font-size: 11px; color: #94a3b8; }}
    .mini-kpis b {{ color: #e2e8f0; }}
    .surface-box {{ border-radius: 12px; padding: 12px 14px; display: flex; flex-direction: column; gap: 8px; }}
    .surface-lbl {{ font-size: 11px; font-weight: 800; letter-spacing: 0.09em; text-transform: uppercase; opacity: 0.72; }}
    .light-box {{ background: #ffffff; color: #0f0f0f; }}
    .dark-box {{ background: #0f0f0f; color: #f1f1f1; border: 1px solid rgba(148,163,184,0.2); }}
    .yt-card {{ display: flex; flex-direction: column; gap: 6px; min-width: 0; align-items: center; }}
    .yt-thumb {{ position: relative; width: 356px; height: 200px; max-width: 100%; border-radius: 10px; overflow: hidden; background: #000; }}
    .yt-thumb img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
    .yt-dur {{ position: absolute; right: 6px; bottom: 6px; background: rgba(0,0,0,0.84); color: #fff; font-size: 10px; font-weight: 700; padding: 2px 5px; border-radius: 4px; }}
    .yt-info {{ display: flex; gap: 8px; width: 356px; max-width: 100%; }}
    .yt-avatar {{ width: 26px; height: 26px; border-radius: 999px; flex: 0 0 26px; display: flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 800; color: #fff; }}
    .yt-text {{ min-width: 0; flex: 1; }}
    .yt-meta-t {{ font-size: 12.5px; font-weight: 700; line-height: 1.25; }}
    .yt-meta-s {{ font-size: 10.5px; opacity: 0.68; }}
    .bottom-strip {{ display: grid; grid-template-columns: 1fr 1.35fr; gap: 14px; }}
    .strip-card {{ background: #111827; border: 1px solid rgba(148,163,184,0.18); border-radius: 12px; padding: 10px 14px; display: flex; flex-direction: column; gap: 8px; }}
    .mob-row {{ display: flex; justify-content: space-around; align-items: center; flex: 1; gap: 10px; }}
    .mob-cell {{ display: flex; flex-direction: column; align-items: center; gap: 4px; font-size: 11px; color: #cbd5e1; }}
    .mob-cell img {{ width: 160px; height: 90px; border-radius: 5px; object-fit: cover; border: 1px solid rgba(148,163,184,0.3); }}
    .tv-row {{ display: flex; justify-content: space-around; align-items: center; flex: 1; gap: 12px; }}
    .tv-cell {{ display: flex; flex-direction: column; align-items: center; gap: 4px; font-size: 11px; color: #cbd5e1; }}
    .tv-box {{ position: relative; width: 192px; height: 108px; border-radius: 6px; overflow: hidden; background: #000; }}
    .tv-box img {{ width: 100%; height: 100%; object-fit: cover; }}
    .tv-cut {{ position: absolute; left: 0; right: 0; bottom: 0; height: 50%; background: rgba(2,6,23,0.92); border-top: 2px dashed #facc15; display: flex; align-items: center; justify-content: center; font-size: 8.5px; font-weight: 800; color: #fde047; text-align: center; }}
    .footer {{ font-size: 11px; color: #94a3b8; display: flex; align-items: center; justify-content: space-between; border-top: 1px solid rgba(148,163,184,0.14); padding-top: 4px; }}
  </style>
</head>
<body>
  <div class="sheet">
    <div class="header">
      <h1>A/B/C Thumbnail Comparison</h1>
      <span class="hdr-note">{cols} variants side-by-side · Deterministic heuristic (no CTR prediction)</span>
    </div>
    <div class="row-grid">{''.join(hero_cards)}</div>
    <div class="surface-box light-box">
      <div class="surface-lbl">YouTube Light Mode (#FFFFFF)</div>
      <div class="row-grid">{''.join(light_cards)}</div>
    </div>
    <div class="surface-box dark-box">
      <div class="surface-lbl">YouTube Dark Mode (#0F0F0F)</div>
      <div class="row-grid">{''.join(dark_cards)}</div>
    </div>
    <div class="bottom-strip">
      <div class="strip-card">
        <div class="surface-lbl" style="color:#94a3b8">160×90 Mobile Feed Scale</div>
        <div class="mob-row">{''.join(mobile_cells)}</div>
      </div>
      <div class="strip-card">
        <div class="surface-lbl" style="color:#94a3b8">TV 50% Crop Test</div>
        <div class="tv-row">{''.join(tv_cells)}</div>
      </div>
    </div>
    <div class="footer">
      <span>{html.escape(SCORE_MEANING)}</span>
      <span>Pick winner visually + verify in YouTube Test &amp; Compare.</span>
    </div>
  </div>
</body>
</html>"""


def _build_compare_sheet_pillow(analyzed: list[dict[str, Any]]) -> Image.Image:
    cols = max(1, len(analyzed))
    col_w = 460
    width = 48 + cols * col_w + (cols - 1) * 16
    height = 980
    canvas = Image.new("RGB", (width, height), (11, 18, 32))
    draw = ImageDraw.Draw(canvas)
    draw.text((24, 16), f"A/B/C Comparison Sheet — {SCORE_MEANING}", fill=(248, 250, 252))

    for i, item in enumerate(analyzed):
        x = 24 + i * (col_w + 16)
        img: Image.Image = item["img"]
        # Hero
        draw.text((x, 48), f"{item['label']} — deterministic heuristic {item['score']}/100 (not CTR) [{item['status'].upper()}]", fill=(248, 250, 252))
        canvas.paste(img.resize((440, 248), Image.Resampling.LANCZOS), (x, 70))

        # Light Mode strip
        draw.rectangle((x, 336, x + 440, 540), fill=(255, 255, 255))
        canvas.paste(img.resize((300, 169), Image.Resampling.LANCZOS), (x + 14, 352))
        draw.text((x + 14, 524), "Light #FFFFFF", fill=(15, 15, 15))

        # Dark Mode strip
        draw.rectangle((x, 556, x + 440, 760), fill=(15, 15, 15))
        canvas.paste(img.resize((300, 169), Image.Resampling.LANCZOS), (x + 14, 572))
        draw.text((x + 14, 744), "Dark #0F0F0F", fill=(241, 241, 241))

        # 160x90 & TV 50% crop
        canvas.paste(img.resize((160, 90), Image.Resampling.LANCZOS), (x, 784))
        draw.text((x, 880), "160x90 mobile", fill=(148, 163, 184))

        tv = img.resize((240, 135), Image.Resampling.LANCZOS).convert("RGBA")
        mask = Image.new("RGBA", (240, 135), (0, 0, 0, 0))
        ImageDraw.Draw(mask).rectangle((0, 68, 240, 135), fill=(2, 6, 23, 225))
        canvas.paste(Image.alpha_composite(tv, mask).convert("RGB"), (x + 184, 784))
        draw.text((x + 184, 924), "TV 50% crop", fill=(250, 204, 21))

    draw.text((24, 952), AUDIT_DISCLAIMER, fill=(148, 163, 184))
    return canvas


def compare_variants(
    variants: list[dict[str, Any]],
    *,
    output_sheet: Path,
    output_json: Path | None = None,
    channel: str = "Your Channel",
    views: str = "142K views · 3 days ago",
    duration: str = "12:34",
    use_browser_sheet: bool = True,
) -> dict[str, Any]:
    """Generate a single A/B/C side-by-side comparison PNG across Light, Dark, 160x90, and TV 50% crop."""
    if not variants:
        raise ValueError("Provide at least 1 variant image to compare.")
    if len(variants) > 4:
        raise ValueError(f"compare_variants supports up to 4 variants side-by-side (got {len(variants)}).")

    analyzed: list[dict[str, Any]] = []
    for idx, entry in enumerate(variants, start=1):
        img_path = Path(entry["image"])
        dom_path = Path(entry["dom_metrics_path"]) if entry.get("dom_metrics_path") else None
        res = _analyze_thumbnail(img_path, dom_metrics_path=dom_path)
        label = str(entry.get("label") or entry.get("id") or f"Variant {chr(64 + idx)}")
        analyzed.append(
            {
                "id": str(entry.get("id") or f"variant_{chr(96 + idx)}"),
                "label": label,
                "image": img_path.as_posix(),
                "title": str(entry.get("title") or ""),
                **res,
            }
        )

    out_sheet = Path(output_sheet)
    out_json = Path(output_json) if output_json is not None else out_sheet.with_name(f"{out_sheet.stem}_report.json")
    blind_path = out_sheet.with_name(f"{out_sheet.stem}_blind.png")
    sources = [Path(item["image"]) for item in analyzed]
    sources.extend(Path(v.get("dom_metrics_path") or Path(v["image"]).with_suffix(".dom.json")) for v in variants)
    _check_report_paths(sources, out_sheet, out_json, blind_path)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_sheet.parent.mkdir(parents=True, exist_ok=True)
    rendered_via_browser = False
    fallback_reason: str | None = None

    if use_browser_sheet:
        try:
            sheet_html = _build_compare_sheet_html(analyzed, channel=channel, views=views, duration=duration)
            render_res = render_html_to_png(
                sheet_html,
                output_path=out_sheet,
                width=1680,
                height=1360,
                scale=1,
                max_bytes=8_000_000,
                extract_dom=False,
            )
            out_sheet = Path(str(render_res["output_path"]))
            rendered_via_browser = True
        except Exception as exc:
            fallback_reason = str(exc)
            rendered_via_browser = False

    if not rendered_via_browser:
        _build_compare_sheet_pillow(analyzed).save(out_sheet, format="PNG")

    variant_reports = [
        {
            "id": item["id"],
            "label": item["label"],
            "image": item["image"],
            "title": item["title"],
            "audit_mode": item["audit_mode"],
            "status": item["status"],
            "score": item["score"],
            "metrics": item["metrics"],
            "findings": [f.to_dict() for f in item["findings"]],
        }
        for item in analyzed
    ]
    review.blind_sheet(analyzed, blind_path)
    summary: dict[str, Any] = {
        "blind_sheet": blind_path.as_posix(),
        "design_pairs": review.compare_designs(analyzed),
        "creative_review": {
            "status": "pending",
            "steps": [
                "Inspect the blind sheet first. Name the subject and the question each image raises.",
                "Reveal the titles. Check whether the promise is credible and the opening delivers it.",
                "Rank the options with concrete visual reasons. Specify one revision per weak option.",
            ],
        },
        "comparison_sheet": out_sheet.as_posix(),
        "report_json": out_json.as_posix(),
        "sheet_renderer": "playwright" if rendered_via_browser else "pillow-fallback",
        "score_meaning": SCORE_MEANING,
        "disclaimer": AUDIT_DISCLAIMER,
        "visual_inspection_required": True,
        "variants": variant_reports,
    }
    if fallback_reason:
        summary["sheet_fallback_reason"] = fallback_reason
    _write_report(out_json, summary)
    return summary
