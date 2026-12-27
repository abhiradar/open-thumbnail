"""Playwright Chromium HTML/CSS → YouTube-ready PNG/JPG renderer with exact DOM probe and semantic layer capture."""

from __future__ import annotations

import html
import io
import json
import re
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from open_thumbnail.colors import compute_contrast_ratio, contrast_ratios, hex_to_rgb
from open_thumbnail.doctor import BROWSER_INSTALL_HINT
from open_thumbnail.linter import copy_metrics
from open_thumbnail.models import ThumbnailSpec

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
FONTS_DIR = TEMPLATES_DIR / "fonts"
BASE_CSS_PATH = TEMPLATES_DIR / "_base.css"
CALLOUT_PATH = TEMPLATES_DIR / "overlays" / "callout-card.html"

TEMPLATE_NAMES: tuple[str, ...] = (
    "action-consequence",
    "reaction-direct",
    "before-after",
    "pause-play",
    "minimalist-shocker",
    "diagram-explainer",
)

LAYER_ORDER: tuple[tuple[str, str], ...] = (
    ("background", "01_background.png"),
    ("midground", "02_midground.png"),
    ("subject", "03_subject.png"),
    ("lighting", "04_lighting_scrims.png"),
    ("text", "05_text.png"),
    ("callouts", "06_callouts.png"),
)

# Canonical allowlist matching bundled SIL OFL woff2 weights in templates/fonts/
_FONT_ALLOWLIST: dict[str, tuple[str, int, float]] = {
    "inter": ("Inter", 900, 0.64),
    "barlow condensed": ("Barlow Condensed", 900, 0.48),
    "anton": ("Anton", 400, 0.52),
}

_TEMPLATE_DEFAULT_FONTS: dict[str, str] = {
    "action-consequence": "Barlow Condensed",
    "reaction-direct": "Inter",
    "before-after": "Barlow Condensed",
    "pause-play": "Barlow Condensed",
    "minimalist-shocker": "Anton",
    "diagram-explainer": "Barlow Condensed",
}

_TEMPLATE_HEADLINE_BOX: dict[str, tuple[int, int, int]] = {
    # (base_px, max_width_px, max_height_px)
    "action-consequence": (118, 630, 320),
    "reaction-direct": (120, 620, 310),
    "before-after": (104, 1020, 220),
    "pause-play": (122, 590, 310),
    "minimalist-shocker": (126, 1060, 240),
    "diagram-explainer": (92, 760, 140),
}

# YouTube bottom-right duration pill exclusion zone on 1280x720 canvas (~18% W x ~17% H)
DURATION_BADGE_BOX = (1050.0, 598.0, 1280.0, 720.0)

_DATA_IMAGE_RE = re.compile(r"^data:image/(?:png|jpeg|jpg|webp|gif|svg\+xml);base64,", re.IGNORECASE)
_SCHEME_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]+):")


def _load_base_css() -> str:
    css = BASE_CSS_PATH.read_text(encoding="utf-8")
    font_uri = FONTS_DIR.resolve().as_uri().rstrip("/")
    return css.replace("{{FONT_BASE_URI}}", font_uri)


def _validate_hex_color(value: str, fallback: str) -> str:
    cleaned = (value or fallback).strip()
    if hex_to_rgb(cleaned) is None:
        raise ValueError(f"Invalid CSS hex color '{value}'. Expected #RGB, #RRGGBB, or #RRGGBBAA.")
    return cleaned


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _accessible_pill_colors(hex_color: str, min_ratio: float = 4.8) -> tuple[str, str]:
    """Return (bg_hex, ink_hex) guaranteeing crisp WCAG contrast for any accent pill color."""
    rgb = hex_to_rgb(hex_color)
    if rgb is None:
        raise ValueError("Invalid pill color")
    dark_ink = (11, 18, 32)
    light_ink = (255, 255, 255)
    rgb_arr = np.asarray(rgb, dtype=np.float64)
    dark_ratio = compute_contrast_ratio(dark_ink, rgb_arr)
    light_ratio = compute_contrast_ratio(light_ink, rgb_arr)
    if max(dark_ratio, light_ratio) >= min_ratio:
        return (_rgb_to_hex(rgb), _rgb_to_hex(dark_ink if dark_ratio >= light_ratio else light_ink))

    # Gently shift backing luminance until contrast meets min_ratio
    prefer_dark_ink = dark_ratio >= light_ratio
    target = np.asarray((255, 255, 255) if prefer_dark_ink else (0, 0, 0), dtype=np.float64)
    ink = dark_ink if prefer_dark_ink else light_ink
    for step in range(1, 20):
        alpha = step * 0.05
        blended = np.clip(rgb_arr * (1.0 - alpha) + target * alpha, 0, 255).round().astype(np.uint8)
        if compute_contrast_ratio(ink, blended.astype(np.float64)) >= min_ratio:
            return (_rgb_to_hex((int(blended[0]), int(blended[1]), int(blended[2]))), _rgb_to_hex(ink))
    return (_rgb_to_hex(ink if not prefer_dark_ink else (248, 250, 252)), _rgb_to_hex(dark_ink if prefer_dark_ink else light_ink))


def display_font(raw: str) -> str:
    """Canonicalize a font selected explicitly during briefing."""
    entry = _FONT_ALLOWLIST.get(raw.strip().lower())
    if entry is None:
        raise ValueError("Choose Anton, Barlow Condensed or Inter, or use --no-text.")
    return entry[0]


def _resolve_display_font(raw_font: str, template_name: str) -> tuple[str, str, int, float]:
    """Validate requested font against bundled SIL OFL fonts with safe fallback."""
    cleaned = raw_font.strip().strip('"').strip("'").lower()
    if not cleaned:
        cleaned = _TEMPLATE_DEFAULT_FONTS.get(template_name, "Barlow Condensed").lower()
    entry = _FONT_ALLOWLIST.get(cleaned)
    if entry is None:
        fallback_name = _TEMPLATE_DEFAULT_FONTS.get(template_name, "Barlow Condensed")
        entry = _FONT_ALLOWLIST[fallback_name.lower()]
    family, weight, width_factor = entry
    css_stack = f'"{family}", "Barlow Condensed", "Anton", "Inter", system-ui, sans-serif'
    return (family, css_stack, weight, width_factor)


def _fit_headline_px(text: str, template_name: str, width_factor: float) -> int:
    """Choose the largest clean headline font size so multi-line or long copy never clips off 1280x720."""
    lines_raw = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines_raw:
        base_px, _, _ = _TEMPLATE_HEADLINE_BOX.get(template_name, (116, 630, 310))
        return base_px

    base_px, max_w, max_h = _TEMPLATE_HEADLINE_BOX.get(template_name, (116, 630, 310))
    effective_factor = width_factor * (1.06 if template_name == "minimalist-shocker" else 1.0)
    line_h_ratio = 0.96

    for size in range(base_px, 44, -2):
        chars_per_line = max(4, int(max_w / max(1.0, size * effective_factor)))
        total_lines = 0
        longest_word_ok = True
        for raw_ln in lines_raw:
            words = raw_ln.split()
            if not words:
                continue
            cur = 0
            ln_count = 1
            for w in words:
                if len(w) * size * effective_factor > max_w * 1.03:
                    longest_word_ok = False
                    break
                if cur == 0:
                    cur = len(w)
                elif cur + 1 + len(w) <= chars_per_line:
                    cur += 1 + len(w)
                else:
                    ln_count += 1
                    cur = len(w)
            total_lines += ln_count
            if not longest_word_ok:
                break
        if longest_word_ok and total_lines * size * line_h_ratio <= max_h:
            return size
    return 44


def _single_pass_replace(template: str, mapping: dict[str, str]) -> str:
    pattern = re.compile("|".join(re.escape(k) for k in mapping))
    return pattern.sub(lambda m: mapping[m.group(0)], template)


def _resolve_asset_uri(
    raw: str,
    base_dir: Path | None = None,
    *,
    allow_remote: bool = False,
) -> str:
    cleaned = raw.strip()
    if not cleaned:
        return ""

    if cleaned.lower().startswith("data:"):
        if not _DATA_IMAGE_RE.match(cleaned):
            raise ValueError("Unsupported data URI. Only base64 data:image/(png|jpeg|webp|gif|svg+xml) URIs are allowed.")
        return cleaned

    if cleaned.lower().startswith(("http://", "https://")):
        if not allow_remote:
            raise ValueError(
                f"Remote asset URL blocked by default (pass allow_remote=True to permit): {cleaned}"
            )
        return cleaned

    if cleaned.replace("\\", "/").startswith("//"):
        raise ValueError("Network paths are blocked.")
    scheme_match = _SCHEME_RE.match(cleaned)
    if scheme_match:
        raise ValueError(
            f"Unsupported URI scheme '{scheme_match.group(1)}://'. Use a local file path or data:image/ URI."
        )

    candidate = Path(cleaned)
    if not candidate.is_absolute() and base_dir is not None:
        candidate = (base_dir / candidate).resolve()
    else:
        candidate = candidate.resolve()
    if not candidate.exists():
        raise FileNotFoundError(f"Asset not found: {candidate}")
    return candidate.as_uri()


def _img_tag(
    src: str,
    cls: str = "ot-bg-img",
    alt: str = "",
    base_dir: Path | None = None,
    *,
    layer: str = "",
    focal: str = "",
    allow_remote: bool = False,
) -> str:
    uri = _resolve_asset_uri(src, base_dir, allow_remote=allow_remote)
    if not uri:
        return ""
    attrs = [f'class="{cls}"' if cls else "", f'src="{html.escape(uri, quote=True)}"', f'alt="{html.escape(alt, quote=True)}"']
    if layer:
        attrs.append(f'data-ot-layer="{layer}"')
    if focal:
        attrs.append(f'data-ot-focal="{focal}"')
    return "<img " + " ".join(a for a in attrs if a) + " />"


def _headline_html(text: str) -> str:
    lines = [html.escape(ln.strip()) for ln in text.splitlines() if ln.strip()]
    return "<br />".join(lines)


def _build_callout_html(spec: ThumbnailSpec) -> str:
    if not spec.callout_text.strip():
        return ""
    tpl = CALLOUT_PATH.read_text(encoding="utf-8")
    author = spec.callout_author.strip() or "@viewer"
    initial = author.lstrip("@")[:1].upper() or "V"
    return _single_pass_replace(
        tpl,
        {
            "{{CALLOUT_INITIAL}}": html.escape(initial),
            "{{CALLOUT_AUTHOR}}": html.escape(author),
            "{{CALLOUT_TEXT}}": html.escape(spec.callout_text.strip()),
            "{{CALLOUT_META}}": html.escape(spec.callout_meta.strip()),
        },
    )


def _build_diagram_steps(steps: list[str]) -> tuple[str, str]:
    items = [s.strip() for s in steps if s.strip()]
    items = items[:4]
    parts: list[str] = []
    for idx, label in enumerate(items, start=1):
        active = " active" if idx == len(items) else ""
        parts.append(
            f'<div class="step-node{active}">'
            f'<div class="step-num">{idx}</div>'
            f'<div class="step-label">{html.escape(label)}</div>'
            f"</div>"
        )
        if idx < len(items):
            parts.append('<div class="step-arrow" aria-hidden="true">→</div>')
    return ("\n".join(parts), f"steps-{len(items)}")


def _build_procedural_art(template_name: str, accent: str, accent_2: str) -> str:
    """Emit crisp geometric studio artwork when no photo/subject is provided so canvases never read as empty voids."""
    a1 = html.escape(accent, quote=True)
    a2 = html.escape(accent_2, quote=True)
    if template_name == "action-consequence":
        return (
            '<svg data-ot-focal="procedural-art" viewBox="0 0 1280 720" width="1280" height="720" '
            'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
            '<defs>'
            f'<linearGradient id="acG1" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="{a1}" stop-opacity="0.85"/><stop offset="100%" stop-color="{a2}" stop-opacity="0.15"/></linearGradient>'
            f'<radialGradient id="acGlow" cx="76%" cy="48%" r="36%"><stop offset="0%" stop-color="{a1}" stop-opacity="0.42"/><stop offset="65%" stop-color="{a2}" stop-opacity="0.12"/><stop offset="100%" stop-color="#0b111c" stop-opacity="0"/></radialGradient>'
            '</defs>'
            '<rect width="1280" height="720" fill="url(#acGlow)"/>'
            '<g transform="translate(690,40)">'
            '<rect x="30" y="70" width="490" height="540" rx="28" fill="#0f172a" fill-opacity="0.62" stroke="rgba(255,255,255,0.14)" stroke-width="2"/>'
            '<circle cx="275" cy="300" r="190" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="2" stroke-dasharray="10 10"/>'
            '<circle cx="275" cy="300" r="130" fill="none" stroke="url(#acG1)" stroke-width="5"/>'
            # Dramatic rise-and-cliff trend curve evoking "day 14 trap" / consequence
            f'<path d="M 80 430 L 175 340 L 250 185 L 315 160 L 355 470 L 470 500" fill="none" stroke="{a1}" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<path d="M 80 430 L 175 340 L 250 185 L 315 160" fill="none" stroke="{a2}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" opacity="0.85"/>'
            f'<circle cx="315" cy="160" r="16" fill="#ffffff" stroke="{a1}" stroke-width="6"/>'
            f'<circle cx="355" cy="470" r="12" fill="{a1}"/>'
            '<line x1="80" y1="520" x2="470" y2="520" stroke="rgba(255,255,255,0.2)" stroke-width="2"/>'
            '<line x1="80" y1="240" x2="470" y2="240" stroke="rgba(255,255,255,0.08)" stroke-width="1.5" stroke-dasharray="6 8"/>'
            '<line x1="80" y1="380" x2="470" y2="380" stroke="rgba(255,255,255,0.08)" stroke-width="1.5" stroke-dasharray="6 8"/>'
            '<polygon points="315,190 365,245 265,245" fill="rgba(255,255,255,0.04)"/>'
            '</g>'
            '</svg>'
        )
    if template_name == "reaction-direct":
        return (
            '<svg data-ot-focal="procedural-art" viewBox="0 0 1280 720" width="1280" height="720" '
            'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
            '<g transform="translate(940,360)">'
            f'<circle r="240" fill="none" stroke="{a2}" stroke-opacity="0.35" stroke-width="3"/>'
            f'<circle r="175" fill="none" stroke="{a1}" stroke-opacity="0.5" stroke-width="8" stroke-dasharray="28 18"/>'
            f'<circle r="112" fill="{a2}" fill-opacity="0.16" stroke="#ffffff" stroke-opacity="0.45" stroke-width="4"/>'
            '<path d="M -32 -54 L 54 0 L -32 54 Z" fill="#ffffff" fill-opacity="0.9"/>'
            '</g></svg>'
        )
    if template_name == "pause-play":
        return (
            '<svg data-ot-focal="procedural-art" viewBox="0 0 1280 720" width="1280" height="720" '
            'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
            '<g stroke="rgba(255,255,255,0.1)" stroke-width="1.5" fill="none">'
            '<circle cx="794" cy="374" r="240"/><circle cx="794" cy="374" r="170" stroke-dasharray="14 10"/>'
            '<line x1="794" y1="80" x2="794" y2="668"/><line x1="500" y1="374" x2="1088" y2="374"/>'
            '</g>'
            f'<path d="M 640 500 L 794 374 L 980 260" stroke="{a1}" stroke-width="4" stroke-dasharray="8 8" fill="none" opacity="0.7"/>'
            '</svg>'
        )
    if template_name == "minimalist-shocker":
        return (
            '<svg data-ot-focal="procedural-art" viewBox="0 0 1280 720" width="1280" height="720" '
            'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
            '<defs>'
            f'<radialGradient id="msOrb" cx="50%" cy="62%" r="32%"><stop offset="0%" stop-color="{a1}" stop-opacity="0.55"/><stop offset="100%" stop-color="#0d0c0b" stop-opacity="0"/></radialGradient>'
            '</defs>'
            '<rect width="1280" height="720" fill="url(#msOrb)"/>'
            '<circle cx="640" cy="468" r="190" fill="none" stroke="rgba(248,244,236,0.22)" stroke-width="2"/>'
            f'<circle cx="640" cy="468" r="128" fill="#181613" stroke="{a1}" stroke-width="5"/>'
            '<rect x="628" y="390" width="24" height="106" rx="12" fill="#f8f4ec"/>'
            '<circle cx="640" cy="526" r="15" fill="#f8f4ec"/>'
            '</svg>'
        )
    if template_name == "diagram-explainer":
        return (
            '<svg data-ot-focal="procedural-art" viewBox="0 0 1280 720" width="1280" height="720" '
            'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
            '<g transform="translate(950,300)" fill="none">'
            f'<ellipse rx="260" ry="110" stroke="{a2}" stroke-opacity="0.45" stroke-width="3"/>'
            f'<ellipse rx="185" ry="76" stroke="{a1}" stroke-opacity="0.55" stroke-width="2.5"/>'
            '<circle r="48" fill="#0f172a" fill-opacity="0.9"/>'
            f'<circle cx="185" cy="0" r="14" fill="{a1}"/>'
            '</g></svg>'
        )
    return ""


def build_template_html(
    spec: ThumbnailSpec,
    base_dir: Path | None = None,
    *,
    allow_remote: bool = False,
) -> str:
    """Compile a built-in archetype template with ThumbnailSpec fields into standalone layered HTML."""
    tpl_name = spec.template.strip()
    if tpl_name not in TEMPLATE_NAMES:
        raise FileNotFoundError(
            f"Unknown template '{tpl_name}'. Choose one of: {', '.join(TEMPLATE_NAMES)} "
            "or pass a custom --html path."
        )
    tpl_file = TEMPLATES_DIR / f"{tpl_name}.html"
    doc = tpl_file.read_text(encoding="utf-8")

    bg_color = _validate_hex_color(spec.bg_color, "#0B1220")
    accent_color = _validate_hex_color(spec.accent_color, "#FF5232")
    accent_secondary = _validate_hex_color(spec.accent_secondary, "#00D1FF")
    accent_pill_bg, accent_pill_ink = _accessible_pill_colors(accent_color)
    accent2_pill_bg, accent2_pill_ink = _accessible_pill_colors(accent_secondary)

    font_name, font_css, font_weight, width_factor = _resolve_display_font(spec.font_display, tpl_name)

    text_clean = spec.text.strip()
    subtext_clean = spec.subtext.strip()
    badge_clean = spec.badge_text.strip()
    is_zero_text = not (
        text_clean or subtext_clean or badge_clean or spec.callout_text.strip()
        or any(step.strip() for step in spec.diagram_steps)
    )

    headline_px = _fit_headline_px(text_clean, tpl_name, width_factor)
    headline_html = _headline_html(text_clean)

    badge_block = (
        f'<div class="ot-pill kicker" data-ot-text="badge">{html.escape(badge_clean)}</div>'
        if badge_clean
        else ""
    )
    headline_block = (
        f'<h1 class="ot-headline hook" data-ot-text="primary">{headline_html}</h1>'
        if text_clean
        else ""
    )
    subtext_block = (
        f'<div class="ot-subhead sub-pill" data-ot-text="secondary">{html.escape(subtext_clean)}</div>'
        if subtext_clean
        else ""
    )
    hook_inner_html = "\n".join(part for part in (badge_block, headline_block, subtext_block) if part)

    subject_src = (spec.subject_image or spec.image).strip()
    bg_src = spec.background_image.strip()
    before_src = spec.before_image.strip()
    after_src = spec.after_image.strip()

    has_subject = bool(subject_src)
    has_bg = bool(bg_src)
    has_photo = (bool(before_src) or bool(after_src)) if tpl_name == "before-after" else (has_subject or has_bg)

    bg_focal = "backdrop" if (has_bg and not has_subject) else ""
    bg_image_tag = _img_tag(
        bg_src,
        "ot-bg-img",
        "background",
        base_dir,
        layer="background",
        focal=bg_focal,
        allow_remote=allow_remote,
    )
    before_image_tag = _img_tag(before_src, "", "before", base_dir, allow_remote=allow_remote)
    after_image_tag = _img_tag(after_src, "", "after", base_dir, allow_remote=allow_remote)

    subject_block = (
        f'<img class="ot-subject-cutout" data-ot-layer="subject" data-ot-focal="subject" '
        f'src="{html.escape(_resolve_asset_uri(subject_src, base_dir, allow_remote=allow_remote), quote=True)}" alt="subject" />'
        if has_subject
        else ""
    )
    center_subject_tag = (
        f'<img src="{html.escape(_resolve_asset_uri(subject_src, base_dir, allow_remote=allow_remote), quote=True)}" alt="hero" />'
        if has_subject
        else ""
    )
    creator_tag = (
        f'<img src="{html.escape(_resolve_asset_uri(subject_src, base_dir, allow_remote=allow_remote), quote=True)}" alt="creator" />'
        if has_subject
        else ""
    )

    procedural_art = "" if has_photo else _build_procedural_art(tpl_name, accent_color, accent_secondary)
    steps_html, step_count_cls = _build_diagram_steps(spec.diagram_steps)

    canvas_attrs: list[str] = []
    if steps_html:
        canvas_attrs.append('data-ot-steps="true"')
    if is_zero_text:
        canvas_attrs.append('data-ot-zero-text="true"')
    if not has_photo:
        canvas_attrs.append('data-ot-no-photo="true"')
    canvas_attrs.append(f'data-ot-font="{html.escape(font_name, quote=True)}"')

    before_label_block = (
        ""
        if is_zero_text
        else f'<div class="label-pill label-before" data-ot-text="pill-before" data-ot-layer="text">{html.escape(spec.before_label or "BEFORE")}</div>'
    )
    after_label_block = (
        ""
        if is_zero_text
        else f'<div class="label-pill label-after" data-ot-text="pill-after" data-ot-layer="text">{html.escape(spec.after_label or "AFTER")}</div>'
    )

    replacements = {
        "{{BASE_CSS}}": _load_base_css(),
        "{{BG_COLOR}}": bg_color,
        "{{ACCENT_COLOR}}": accent_color,
        "{{ACCENT_PILL_BG}}": accent_pill_bg,
        "{{ACCENT_PILL_INK}}": accent_pill_ink,
        "{{ACCENT_SECONDARY}}": accent_secondary,
        "{{ACCENT_SECONDARY_PILL_BG}}": accent2_pill_bg,
        "{{ACCENT_SECONDARY_PILL_INK}}": accent2_pill_ink,
        "{{FONT_DISPLAY_CSS}}": font_css,
        "{{FONT_DISPLAY_WEIGHT}}": str(font_weight),
        "{{HEADLINE_FONT_PX}}": str(headline_px),
        "{{CANVAS_DATA_ATTRS}}": " ".join(canvas_attrs),
        "{{BG_IMAGE_TAG}}": bg_image_tag,
        "{{PROCEDURAL_ART_BLOCK}}": procedural_art,
        "{{BEFORE_IMAGE_TAG}}": before_image_tag,
        "{{AFTER_IMAGE_TAG}}": after_image_tag,
        "{{BEFORE_LABEL}}": html.escape(spec.before_label or "BEFORE"),
        "{{AFTER_LABEL}}": html.escape(spec.after_label or "AFTER"),
        "{{BEFORE_LABEL_BLOCK}}": before_label_block,
        "{{AFTER_LABEL_BLOCK}}": after_label_block,
        "{{BADGE_BLOCK}}": badge_block,
        "{{HEADLINE_HTML}}": headline_html,
        "{{HEADLINE_BLOCK}}": headline_block,
        "{{SUBTEXT_BLOCK}}": subtext_block,
        "{{HOOK_INNER_HTML}}": hook_inner_html,
        "{{SUBJECT_BLOCK}}": subject_block,
        "{{CENTER_SUBJECT_TAG}}": center_subject_tag,
        "{{CREATOR_IMAGE_TAG}}": creator_tag,
        "{{CALLOUT_BLOCK}}": _build_callout_html(spec),
        "{{DIAGRAM_STEPS_HTML}}": steps_html,
        "{{DIAGRAM_STEP_COUNT_CLASS}}": step_count_cls,
        "{{DIAGRAM_CREATOR_CLASS}}": " has-creator" if has_subject else "",
    }
    return _single_pass_replace(doc, replacements)


def prepare_custom_html(html_path: Path) -> str:
    """Load a freeform custom .html file and inject bundled _base.css + SIL OFL @font-face before user styles."""
    path = Path(html_path)
    if not path.exists():
        raise FileNotFoundError(f"Custom HTML file not found: {path}")
    if not path.is_file():
        raise ValueError(f"Custom HTML path is not a file: {path}")
    if path.suffix.lower() not in {".html", ".htm"}:
        raise ValueError(f"Expected an .html or .htm file, got: {path}")

    doc = path.read_text(encoding="utf-8")
    if 'id="ot-base-tokens"' not in doc:
        base_css = _load_base_css()
        style_tag = f'\n<style id="ot-base-tokens">\n{base_css}\n</style>\n'
        if re.search(r"<head[^>]*>", doc, flags=re.IGNORECASE):
            doc = re.sub(
                r"<head[^>]*>",
                lambda m: m.group(0) + style_tag,
                doc,
                count=1,
                flags=re.IGNORECASE,
            )
        else:
            doc = style_tag + doc
    return doc


def ensure_under_max_bytes(image_bytes: bytes, output_path: Path, max_bytes: int = 2_000_000) -> Path:
    """Write image bytes under YouTube's max byte budget, honoring requested PNG/JPEG extension."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    ext = output_path.suffix.lower()

    if ext == ".png" and len(image_bytes) < max_bytes:
        with Image.open(io.BytesIO(image_bytes)) as src_im:
            if (src_im.format or "").upper() == "PNG":
                output_path.write_bytes(image_bytes)
                return output_path

    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")

    if ext == ".png":
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        if buf.tell() < max_bytes:
            output_path.write_bytes(buf.getvalue())
            return output_path
        jpg_path = output_path.with_suffix(".jpg")
    else:
        jpg_path = output_path if ext in {".jpg", ".jpeg"} else output_path.with_suffix(".jpg")

    for quality in (92, 86, 80, 74, 68, 60, 50, 40):
        try:
            img.save(jpg_path, format="JPEG", quality=quality, optimize=True, subsampling=1)
        except OSError:
            img.save(jpg_path, format="JPEG", quality=quality, optimize=False, subsampling=2)
        if jpg_path.stat().st_size < max_bytes:
            return jpg_path

    raise RuntimeError(
        f"Could not compress image under {max_bytes:,} bytes even at JPEG quality=40 "
        f"(got {jpg_path.stat().st_size:,} bytes)."
    )


def _text_contrast(color: str, background: np.ndarray, opacity: float) -> float | None:
    """Estimate the low end of contrast across the box, including translucent ink."""
    if not color.startswith(("rgb(", "rgba(")):
        return None
    channels = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", color)]
    if len(channels) not in (3, 4):
        return None
    alpha = opacity * (channels[3] if len(channels) == 4 else 1.0)
    # Sample a bounded grid so large headlines don't allocate several full-frame arrays.
    bg = background[::1 + background.shape[0] // 128, ::1 + background.shape[1] // 128]
    ink = np.asarray(channels[:3]) * alpha + bg * (1 - alpha)
    return round(float(np.percentile(contrast_ratios(ink, bg), 10)), 2)


def _rect_intersection_area(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix0 = max(a[0], b[0])
    iy0 = max(a[1], b[1])
    ix1 = min(a[2], b[2])
    iy1 = min(a[3], b[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    return (ix1 - ix0) * (iy1 - iy0)


_DOM_PROBE_JS = """
() => {
  const vw = 1280, vh = 720;
  let textEls = Array.from(document.querySelectorAll('[data-ot-text]'));
  if (textEls.length === 0) {
    textEls = Array.from(document.querySelectorAll('h1, h2, .ot-headline, .ot-subhead, .ot-pill'));
  }
  const text_boxes = textEls.map((el) => {
    const r = el.getBoundingClientRect();
    const cs = window.getComputedStyle(el);
    const range = document.createRange();
    range.selectNodeContents(el);
    const lines = Array.from(range.getClientRects())
      .filter(rect => rect.width > 1 && rect.height > 1)
      .map(rect => ({ y: rect.top, h: rect.height }));
    return {
      lines,
      role: el.getAttribute('data-ot-text') || el.tagName.toLowerCase(),
      text: (el.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 80),
      x: Math.round(r.left * 10) / 10,
      y: Math.round(r.top * 10) / 10,
      w: Math.round(r.width * 10) / 10,
      h: Math.round(r.height * 10) / 10,
      font_size_px: parseFloat(cs.fontSize) || 0,
      opacity: parseFloat(cs.opacity),
      color: cs.color || 'rgb(255,255,255)',
    };
  }).filter((b) => b.w > 1 && b.h > 1 && b.text.length > 0);

  const focalEls = Array.from(document.querySelectorAll('[data-ot-focal]'));
  const focal_boxes = focalEls.map((el) => {
    const r = el.getBoundingClientRect();
    return {
      role: el.getAttribute('data-ot-focal') || 'focal',
      x: Math.round(r.left * 10) / 10,
      y: Math.round(r.top * 10) / 10,
      w: Math.round(r.width * 10) / 10,
      h: Math.round(r.height * 10) / 10,
    };
  }).filter((b) => b.w > 1 && b.h > 1);

  const overflow_warnings = [];
  for (const b of text_boxes) {
    if (b.x < -2 || b.y < -2 || b.x + b.w > vw + 2 || b.y + b.h > vh + 2) {
      overflow_warnings.push(`Text '${b.text}' extends outside 1280x720 canvas`);
    }
  }
  // Also catch diagram step cards overflowing their board container
  document.querySelectorAll('.diagram-board').forEach((board) => {
    const br = board.getBoundingClientRect();
    board.querySelectorAll('.step-node').forEach((node, idx) => {
      const nr = node.getBoundingClientRect();
      if (nr.right > br.right + 2 || nr.left < br.left - 2 || nr.bottom > br.bottom + 2 || nr.top < br.top - 2) {
        overflow_warnings.push(`Diagram step #${idx + 1} '${(node.innerText || '').trim().slice(0, 32)}' overflows .diagram-board`);
      }
    });
  });
  // Include labels outside data-ot-text without storing the rest of the page's text.
  const canvas = document.querySelector('[data-ot-canvas], .ot-canvas') || document.body;
  return { text_boxes, focal_boxes, overflow_warnings, canvas_text: canvas.innerText };
}
"""


def _build_dom_metrics(
    probe: dict[str, Any],
    backdrop_bytes: bytes | None,
    scale: int,
) -> dict[str, Any]:
    word_count, status_copy = copy_metrics(probe.get("canvas_text", ""))
    text_boxes = probe.get("text_boxes") or []
    focal_boxes = probe.get("focal_boxes") or []
    overflow_warnings = list(probe.get("overflow_warnings") or [])

    total_text_area = 0.0
    top_half_area = 0.0
    max_badge_overlap = 0.0
    min_mobile_px = 999.0
    contrasts: list[float] = []

    backdrop_arr: np.ndarray | None = None
    if backdrop_bytes is not None:
        backdrop_arr = np.asarray(Image.open(io.BytesIO(backdrop_bytes)).convert("RGB"), dtype=np.uint8)

    for tb in text_boxes:
        x0, y0 = float(tb["x"]), float(tb["y"])
        w, h = float(tb["w"]), float(tb["h"])
        x1, y1 = x0 + w, y0 + h
        area = max(0.0, w * h)
        total_text_area += area

        top_area = _rect_intersection_area((x0, y0, x1, y1), (0.0, 0.0, 1280.0, 360.0))
        top_half_area += top_area

        badge_area = _rect_intersection_area((x0, y0, x1, y1), DURATION_BADGE_BOX)
        if area > 0:
            max_badge_overlap = max(max_badge_overlap, badge_area / area)

        fs = float(tb.get("font_size_px") or 0.0)
        if fs > 0:
            mobile_px = fs * (120.0 / 1280.0)
            min_mobile_px = min(min_mobile_px, mobile_px)
            tb["mobile_px_at_120"] = round(mobile_px, 2)

        if backdrop_arr is not None:
            bh, bw, _ = backdrop_arr.shape
            px0, py0 = max(0, int(x0 * scale)), max(0, int(y0 * scale))
            px1, py1 = min(bw, int(x1 * scale)), min(bh, int(y1 * scale))
            if px1 > px0 and py1 > py0:
                ratio = _text_contrast(
                    str(tb.get("color", "rgb(255,255,255)")),
                    backdrop_arr[py0:py1, px0:px1],
                    float(tb.get("opacity", 1.0)),
                )
                if ratio is not None:
                    tb["contrast_ratio"] = ratio
                    contrasts.append(ratio)

    primary_mobile_px = 0.0
    primary_boxes = [tb for tb in text_boxes if tb.get("role") == "primary"]
    if primary_boxes:
        primary_mobile_px = max(float(tb.get("mobile_px_at_120") or 0.0) for tb in primary_boxes)
    elif text_boxes:
        primary_mobile_px = max(float(tb.get("mobile_px_at_120") or 0.0) for tb in text_boxes)

    return {
        "visible_word_count": word_count,
        "has_status_copy": status_copy,
        "text_boxes": text_boxes,
        "focal_boxes": focal_boxes,
        "badge_overlap_ratio": round(max_badge_overlap, 4),
        "tv_top_half_text_ratio": round(top_half_area / total_text_area, 4) if total_text_area > 0 else 1.0,
        "min_mobile_text_px_at_120": round(min_mobile_px, 2) if min_mobile_px < 999.0 else 0.0,
        "primary_mobile_text_px_at_120": round(primary_mobile_px, 2),
        "text_contrast_ratios": contrasts,
        "overflow_warnings": overflow_warnings,
    }


def _count_non_transparent_pixels(png_bytes: bytes) -> tuple[int, int, int]:
    with Image.open(io.BytesIO(png_bytes)) as im:
        rgba = im.convert("RGBA")
        arr = np.asarray(rgba, dtype=np.uint8)
        alpha = arr[:, :, 3]
        return (int(np.count_nonzero(alpha > 0)), rgba.width, rgba.height)


def _capture_semantic_layers(
    page: Any,
    layers_dir: Path,
    *,
    width: int,
    height: int,
    scale: int,
    only_layer: str | None = None,
) -> list[dict[str, Any]]:
    """Capture RGBA PNG stack isolating semantic data-ot-layer groups inside an active Chromium page."""
    layers_dir = Path(layers_dir)
    layers_dir.mkdir(parents=True, exist_ok=True)
    total_annotated = int(page.evaluate("() => document.querySelectorAll('[data-ot-layer]').length"))
    targets = (
        tuple(item for item in LAYER_ORDER if item[0] == only_layer)
        if only_layer is not None
        else LAYER_ORDER
    )

    records: list[dict[str, Any]] = []
    for layer_name, filename in targets:
        out_path = layers_dir / filename
        if total_annotated == 0:
            if layer_name == "background":
                png_bytes = page.screenshot(type="png", full_page=False, omit_background=False)
                out_path.write_bytes(png_bytes)
                non_zero, w_px, h_px = _count_non_transparent_pixels(png_bytes)
                records.append(
                    {
                        "name": layer_name,
                        "file": filename,
                        "element_count": 0,
                        "annotated": False,
                        "has_content": non_zero > 0,
                        "non_transparent_pixels": non_zero,
                        "width": w_px,
                        "height": h_px,
                        "bytes": out_path.stat().st_size,
                    }
                )
            else:
                empty = Image.new("RGBA", (width * scale, height * scale), (0, 0, 0, 0))
                empty.save(out_path, format="PNG")
                records.append(
                    {
                        "name": layer_name,
                        "file": filename,
                        "element_count": 0,
                        "annotated": False,
                        "has_content": False,
                        "non_transparent_pixels": 0,
                        "width": empty.width,
                        "height": empty.height,
                        "bytes": out_path.stat().st_size,
                    }
                )
            continue

        elem_count = int(
            page.evaluate(
                """(target) => {
                  const els = Array.from(document.querySelectorAll('[data-ot-layer]')).filter((el) => {
                    const attr = (el.getAttribute('data-ot-layer') || '').trim().toLowerCase();
                    const norm = attr === 'lighting_scrims' ? 'lighting' : attr;
                    if (norm !== target) return false;
                    const cs = window.getComputedStyle(el);
                    if (cs.display === 'none' || cs.opacity === '0') return false;
                    const r = el.getBoundingClientRect();
                    if (r.width <= 0 || r.height <= 0) return false;
                    const hasVisual =
                      el.tagName === 'IMG' ||
                      el.tagName === 'SVG' ||
                      (el.innerHTML || '').trim().length > 0 ||
                      cs.backgroundImage !== 'none' ||
                      (cs.backgroundColor !== 'rgba(0, 0, 0, 0)' && cs.backgroundColor !== 'transparent') ||
                      parseFloat(cs.borderTopWidth) > 0 ||
                      parseFloat(cs.borderLeftWidth) > 0 ||
                      parseFloat(cs.borderRightWidth) > 0 ||
                      parseFloat(cs.borderBottomWidth) > 0;
                    return hasVisual;
                  });
                  return els.length;
                }""",
                layer_name,
            )
        )

        if elem_count == 0 and layer_name != "background":
            empty = Image.new("RGBA", (width * scale, height * scale), (0, 0, 0, 0))
            empty.save(out_path, format="PNG")
            records.append(
                {
                    "name": layer_name,
                    "file": filename,
                    "element_count": 0,
                    "annotated": True,
                    "has_content": False,
                    "non_transparent_pixels": 0,
                    "width": empty.width,
                    "height": empty.height,
                    "bytes": out_path.stat().st_size,
                }
            )
            continue

        page.evaluate(
            """(target) => {
              const old = document.getElementById('ot-layer-isolate-style');
              if (old) old.remove();
              document.querySelectorAll('[data-ot-layer-visible]').forEach((el) => el.removeAttribute('data-ot-layer-visible'));

              const isBg = target === 'background';
              document.querySelectorAll('[data-ot-layer]').forEach((el) => {
                const attr = (el.getAttribute('data-ot-layer') || '').trim().toLowerCase();
                const norm = attr === 'lighting_scrims' ? 'lighting' : attr;
                if (norm === target) {
                  el.setAttribute('data-ot-layer-visible', '1');
                }
              });

              const style = document.createElement('style');
              style.id = 'ot-layer-isolate-style';
              if (isBg) {
                style.textContent = `
                  .ot-canvas::after, .ot-canvas::before { opacity: 0 !important; }
                  [data-ot-layer]:not([data-ot-layer-visible="1"]) { visibility: hidden !important; }
                  [data-ot-layer-visible="1"], [data-ot-layer-visible="1"] * { visibility: visible !important; }
                `;
              } else {
                style.textContent = `
                  html, body, .ot-canvas {
                    background: transparent !important;
                    background-image: none !important;
                    box-shadow: none !important;
                  }
                  .ot-canvas::after, .ot-canvas::before { opacity: 0 !important; }
                  [data-ot-layer] { visibility: hidden !important; }
                  [data-ot-layer-visible="1"], [data-ot-layer-visible="1"] * { visibility: visible !important; }
                `;
              }
              document.head.appendChild(style);
            }""",
            layer_name,
        )
        png_bytes = page.screenshot(
            type="png",
            full_page=False,
            omit_background=(layer_name != "background"),
        )
        page.evaluate(
            """() => {
              const old = document.getElementById('ot-layer-isolate-style');
              if (old) old.remove();
              document.querySelectorAll('[data-ot-layer-visible]').forEach((el) => el.removeAttribute('data-ot-layer-visible'));
            }"""
        )
        out_path.write_bytes(png_bytes)
        non_zero, w_px, h_px = _count_non_transparent_pixels(png_bytes)
        records.append(
            {
                "name": layer_name,
                "file": filename,
                "element_count": elem_count,
                "annotated": True,
                "has_content": non_zero > 0,
                "non_transparent_pixels": non_zero,
                "width": w_px,
                "height": h_px,
                "bytes": out_path.stat().st_size,
            }
        )
    return records


def launch_browser(playwright_obj: Any) -> tuple[Any, str | None]:
    """Launch system Chrome, system Edge, or Playwright Chromium directly on playwright_obj (no nested sync_playwright)."""
    errors: list[str] = []
    for channel in ("chrome", "msedge", None):
        kwargs: dict[str, Any] = {"headless": True}
        if channel is not None:
            kwargs["channel"] = channel
        try:
            browser = playwright_obj.chromium.launch(**kwargs)
            return browser, str(channel) if channel is not None else "chromium"
        except Exception as exc:
            label = channel if channel is not None else "chromium"
            errors.append(f"{label}: {exc}")
    raise RuntimeError(f"No Chromium-family browser available. {BROWSER_INSTALL_HINT} ({'; '.join(errors)})")


def _inject_base_href(html_content: str, base_dir: Path | None) -> str:
    if base_dir is None or re.search(r"<base\b", html_content, flags=re.IGNORECASE):
        return html_content
    base_uri = base_dir.resolve().as_uri().rstrip("/") + "/"
    base_tag = f'<base href="{html.escape(base_uri, quote=True)}" />'
    if re.search(r"<head[^>]*>", html_content, flags=re.IGNORECASE):
        return re.sub(
            r"<head[^>]*>",
            lambda m: m.group(0) + base_tag,
            html_content,
            count=1,
            flags=re.IGNORECASE,
        )
    return base_tag + html_content


def _install_route_guard(page: Any, *, allow_remote: bool) -> None:
    if allow_remote:
        return

    def _guard(route: Any) -> None:
        url = route.request.url.lower()
        if url.startswith(("file:///", "data:image/", "about:")):
            route.continue_()
        else:
            route.abort()

    page.route("**/*", _guard)


def render_html_to_png(
    html_content: str,
    output_path: Path,
    *,
    width: int = 1280,
    height: int = 720,
    scale: int = 1,
    max_bytes: int = 2_000_000,
    extract_dom: bool = True,
    base_dir: Path | None = None,
    capture_layers_dir: Path | None = None,
    only_layer: str | None = None,
    allow_remote: bool = False,
) -> dict[str, Any]:
    """Render HTML string via Playwright Chromium with optional DOM probe and semantic layer capture."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is not installed. Run: pip install playwright && playwright install chromium"
        ) from exc

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    final_html = _inject_base_href(html_content, base_dir)
    if not allow_remote:
        # Routing alone doesn't see data: loads. Only images may embed data.
        policy = (
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            'img-src file: data:; style-src \'unsafe-inline\' file:; font-src file:; '
            'base-uri file:; form-action \'none\'">'
        )
        doctype = re.match(r"\s*<!doctype\s+html\s*>", final_html, re.I)
        pos = doctype.end() if doctype else 0
        final_html = final_html[:pos] + policy + final_html[pos:]

    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        suffix=".html",
        prefix="ot-render-",
        delete=False,
    ) as tmp_f:
        tmp_f.write(final_html)
        tmp_html_path = Path(tmp_f.name)

    layer_records: list[dict[str, Any]] | None = None
    try:
        with sync_playwright() as p:
            browser, channel_label = launch_browser(p)
            try:
                page = browser.new_page(
                    viewport={"width": width, "height": height},
                    device_scale_factor=scale,
                    offline=not allow_remote,
                    service_workers="block",
                    java_script_enabled=allow_remote,
                )
                _install_route_guard(page, allow_remote=allow_remote)
                page.goto(tmp_html_path.resolve().as_uri(), wait_until="load", timeout=15000)
                page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")

                raw_png = page.screenshot(type="png", full_page=False)

                if capture_layers_dir is not None:
                    layer_records = _capture_semantic_layers(
                        page,
                        capture_layers_dir,
                        width=width,
                        height=height,
                        scale=scale,
                        only_layer=only_layer,
                    )

                dom_metrics: dict[str, Any] | None = None
                if extract_dom:
                    probe = page.evaluate(_DOM_PROBE_JS)
                    # Make glyph text transparent while KEEPING pill/badge backgrounds visible for true backdrop sampling
                    page.evaluate(
                        """() => {
                          let els = Array.from(document.querySelectorAll('[data-ot-text]'));
                          if (els.length === 0) {
                            els = Array.from(document.querySelectorAll('h1, h2, .ot-headline, .ot-subhead, .ot-pill'));
                          }
                          els.forEach((el) => {
                            el.style.color = 'transparent';
                            el.style.webkitTextFillColor = 'transparent';
                            el.style.textShadow = 'none';
                            el.querySelectorAll('*').forEach((child) => {
                              child.style.color = 'transparent';
                              child.style.webkitTextFillColor = 'transparent';
                              child.style.textShadow = 'none';
                            });
                          });
                        }"""
                    )
                    backdrop_png = page.screenshot(type="png", full_page=False)
                    dom_metrics = _build_dom_metrics(probe, backdrop_png, scale)
            finally:
                browser.close()
    finally:
        if tmp_html_path.exists():
            tmp_html_path.unlink(missing_ok=True)

    final_path = ensure_under_max_bytes(raw_png, output_path, max_bytes=max_bytes)
    with Image.open(final_path) as im:
        out_w, out_h = im.size
        out_fmt = (im.format or final_path.suffix.lstrip(".")).upper()

    result: dict[str, Any] = {
        "output_path": str(final_path),
        "width": out_w,
        "height": out_h,
        "bytes": final_path.stat().st_size,
        "format": out_fmt,
        "browser_channel": channel_label,
        "dom_metrics": dom_metrics,
    }
    if layer_records is not None:
        result["layers_dir"] = str(Path(capture_layers_dir))
        result["layers"] = layer_records
    return result


def write_dom_sidecar(result: dict[str, Any], path: Path | None = None) -> None:
    """Publish metrics beside the final (possibly compressed) image."""
    if result.get("dom_metrics") is None:
        return
    sidecar = Path(path) if path is not None else Path(result["output_path"]).with_suffix(".dom.json")
    if sidecar.is_symlink():
        raise ValueError("Refusing to write through a DOM report symlink.")
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    sidecar.write_text(json.dumps(result["dom_metrics"], indent=2) + "\n", encoding="utf-8", newline="\n")
    result["dom_report_path"] = str(sidecar)


def render_thumbnail(
    spec: ThumbnailSpec | None = None,
    *,
    html_path: Path | None = None,
    output_path: Path,
    scale: int = 1,
    max_bytes: int = 2_000_000,
    extract_dom: bool = True,
    dom_report_path: Path | None = None,
    base_dir: Path | None = None,
    project_dir: Path | None = None,
    export_layers: bool = False,
    version_label: str | None = None,
    allow_remote: bool = False,
) -> dict[str, Any]:
    """Render either a built-in archetype ThumbnailSpec or a freeform custom .html file."""
    if html_path is not None:
        html_doc = prepare_custom_html(html_path)
        effective_base = Path(html_path).resolve().parent
    elif spec is not None and spec.html_path.strip():
        custom_file = Path(spec.html_path)
        if not custom_file.is_absolute() and base_dir is not None:
            custom_file = (base_dir / custom_file).resolve()
        html_doc = prepare_custom_html(custom_file)
        effective_base = custom_file.parent
    elif spec is not None:
        html_doc = build_template_html(spec, base_dir=base_dir, allow_remote=allow_remote)
        effective_base = base_dir
    else:
        raise ValueError("Provide either a ThumbnailSpec or html_path to render.")

    out_path = Path(output_path)
    if project_dir is not None:
        from open_thumbnail import layers as layers_mod

        proj_res = layers_mod.export_layered_project(
            html_doc,
            out_path,
            Path(project_dir),
            spec=spec,
            base_dir=effective_base,
            export_layers=export_layers,
            version_label=version_label,
            scale=scale,
            max_bytes=max_bytes,
            extract_dom=extract_dom,
            allow_remote=allow_remote,
        )
        write_dom_sidecar(proj_res, dom_report_path)
        return proj_res

    layers_dir = (out_path.parent / "layers") if export_layers else None
    result = render_html_to_png(
        html_doc,
        output_path=out_path,
        width=1280,
        height=720,
        scale=scale,
        max_bytes=max_bytes,
        extract_dom=extract_dom,
        base_dir=effective_base,
        capture_layers_dir=layers_dir,
        allow_remote=allow_remote,
    )

    write_dom_sidecar(result, dom_report_path)
    return result
