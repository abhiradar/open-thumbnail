"""Export verified YouTube-compliant A/B bundles (<2MB) with packaging.md and optional comparison sheet."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from PIL import Image

from open_thumbnail.models import BundleSpec, load_bundle
from open_thumbnail.renderer import ensure_under_max_bytes

_SAFE_VARIANT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_URI_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")


def _md_escape(value: object, *, multiline_sep: str = " ") -> str:
    """Escape Markdown table pipes, newlines, and control line breaks."""
    raw = str(value or "")
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    parts = [part.strip() for part in raw.split("\n") if part.strip()]
    joined = multiline_sep.join(parts)
    return joined.replace("|", "\\|").replace("`", "\\`")


def _md_text_line(value: object) -> str:
    """Escape single/multi-line prose headings/fields safely without breaking Markdown."""
    raw = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    parts = [part.strip() for part in raw.split("\n") if part.strip()]
    return " ".join(parts).replace("|", "\\|")


def _resolve_variant_image(raw_image: str, bundle_dir: Path, vid: str) -> Path:
    cleaned = raw_image.strip()
    if not cleaned:
        raise FileNotFoundError(f"Variant '{vid}' has no image path set.")
    if _URI_SCHEME_RE.match(cleaned) or cleaned.lower().startswith("data:"):
        raise ValueError(f"Variant '{vid}' image must be a local file path, not a URI: {cleaned}")

    candidate = Path(cleaned)
    if not candidate.is_absolute():
        resolved_base = bundle_dir.resolve()
        src = (resolved_base / candidate).resolve()
        if not src.is_relative_to(resolved_base):
            raise ValueError(f"Variant '{vid}' relative image path escapes bundle directory: {cleaned}")
    else:
        src = candidate.resolve()

    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"Variant '{vid}' image not found: {src}")
    return src


def variant_ids(bundle: BundleSpec) -> list[str]:
    """Validate all names before writing. IDs must also work on case-insensitive filesystems."""
    ids = [(v.id or f"variant_{chr(97 + i)}").strip() for i, v in enumerate(bundle.variants)]
    seen = {"comparison_sheet", "comparison_sheet_blind"}
    for vid in ids:
        if not _SAFE_VARIANT_ID_RE.fullmatch(vid):
            raise ValueError(f"Invalid variant id '{vid}'. Use letters, digits, '_' or '-'.")
        if vid.casefold() in seen or re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", vid, re.I):
            raise ValueError(f"Duplicate or reserved variant id '{vid}'.")
        seen.add(vid.casefold())
    return ids


def export_bundle(
    bundle_path: Path,
    output_dir: Path,
    *,
    max_bytes: int = 2_000_000,
    compare: bool = False,
    use_browser_sheet: bool = True,
) -> dict[str, Any]:
    """Verify and copy/compress A/B variants into output_dir plus packaging.md (and optional comparison sheet)."""
    b_path = Path(bundle_path).resolve()
    bundle = load_bundle(b_path)
    if not bundle.variants:
        raise ValueError(f"Bundle '{bundle.name}' contains no variants.")

    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    exported: list[dict[str, Any]] = []

    dom_sources: dict[str, Path] = {}
    if compare and len(bundle.variants) > 4:
        raise ValueError("Comparison supports up to four variants.")
    for vid, variant in zip(variant_ids(bundle), bundle.variants, strict=True):
        src = _resolve_variant_image(variant.image, b_path.parent, vid)

        if compare and src.with_suffix(".dom.json").is_file():
            dom_sources[vid] = src.with_suffix(".dom.json")
        with Image.open(src) as check_im:
            cw, ch = check_im.size
        aspect = cw / max(1, ch)
        if cw < 1280 or ch < 720 or abs(aspect - (16.0 / 9.0)) > 0.03:
            raise ValueError(
                f"Variant '{vid}' dimensions {cw}x{ch} do not meet YouTube 16:9 minimum (1280x720)."
            )

        target = (out_dir / f"{vid}{src.suffix.lower() or '.png'}").resolve()
        if not target.is_relative_to(out_dir):
            raise ValueError(f"Resolved export path escapes output_dir for variant id '{vid}'.")
        final_path = ensure_under_max_bytes(src.read_bytes(), target, max_bytes=max_bytes)
        with Image.open(final_path) as im:
            w, h = im.size
        size = final_path.stat().st_size
        exported.append(
            {
                "id": vid,
                "path": final_path.as_posix(),
                "width": w,
                "height": h,
                "bytes": size,
                "title": variant.title,
                "text": variant.text,
                "text_variations": [str(tv) for tv in variant.text_variations if str(tv).strip()],
                "dominant_emotion": variant.dominant_emotion,
                "variation_type": variant.variation_type,
                "angle": variant.angle,
                "template": variant.template,
            }
        )

    lines: list[str] = [
        f"# Packaging Brief: {_md_text_line(bundle.name)}",
        "",
        f"**Core promise:** {_md_text_line(bundle.promise) or '(fill in one-sentence viewer payoff)'}",
        f"**First 30 seconds payoff:** {_md_text_line(bundle.first_30s_payoff) or '(show direct proof of thumbnail/title premise within 0:00–0:30)'}",
        "",
        "## A/B Test Matrix",
        "",
        "| Variant | Type | File | Size | Dimensions | Paired Title | Thumb Text | Dominant Emotion | Angle |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for item in exported:
        fname = _md_escape(Path(item["path"]).name)
        kb = item["bytes"] / 1024.0
        raw_text = str(item["text"] or "").strip()
        thumb_text_cell = _md_escape(raw_text, multiline_sep=" / ") if raw_text else "— (zero-text visual)"
        title_cell = _md_escape(item["title"]) or "—"
        lines.append(
            f"| `{_md_escape(item['id'])}` | {_md_escape(item['variation_type'])} | `{fname}` | {kb:.0f} KB | "
            f"{item['width']}×{item['height']} | {title_cell} | {thumb_text_cell} | "
            f"{_md_escape(item['dominant_emotion'])} | {_md_escape(item['angle'] or item['template'])} |"
        )

    # Optional text variations matrix (bundle-level and per-variant)
    has_variant_tvs = any(item["text_variations"] for item in exported)
    if bundle.text_variations or has_variant_tvs:
        lines.extend(["", "## Text Variations to Test", ""])
        if bundle.text_variations:
            lines.append("**Shared copy candidates:**")
            lines.append("")
            for tv in bundle.text_variations:
                lines.append(f"- {_md_text_line(tv)}")
            lines.append("")
        for item in exported:
            if item["text_variations"]:
                lines.append(f"**`{_md_escape(item['id'])}`:**")
                lines.append("")
                for tv in item["text_variations"]:
                    lines.append(f"- {_md_text_line(tv)}")
                lines.append("")

    comparison_info: dict[str, Any] | None = None
    if compare:
        from open_thumbnail import auditor

        compare_sheet = out_dir / "comparison_sheet.png"
        compare_json = out_dir / "comparison_report.json"
        compare_inputs = [
            {
                "id": item["id"],
                "label": f"{item['id']} ({item['variation_type']})",
                "image": Path(item["path"]),
                "dom_metrics_path": dom_sources.get(item["id"]),
                "title": item["title"],
            }
            for item in exported
        ]
        comparison_info = auditor.compare_variants(
            compare_inputs,
            output_sheet=compare_sheet,
            output_json=compare_json,
            use_browser_sheet=use_browser_sheet,
        )
        lines.extend(
            [
                "## Comparison Sheet",
                "",
                f"- Review first with titles hidden in `{Path(comparison_info['blind_sheet']).name}`.",
                f"- Side-by-side preview: `{compare_sheet.name}`",
                f"- Metrics report: `{compare_json.name}` *(deterministic rule-compliance metrics only — NOT a CTR prediction)*",
                "",
            ]
        )

    lines.extend(
        [
            "## Pre-Publish Checklist",
            "",
            "- [ ] Rank the designs from the blind preview and document the strongest reason against each.",
            "- [ ] Select the final variants for a viewer test.",
            "- [ ] Confirm none of the thumbnail headlines duplicate their paired title (`1 + 1 = 3`).",
            "- [ ] Verify core hook survives TV 50% crop, 160×90 mobile, 120×68 sidebar, Light Mode, and Dark Mode.",
            "- [ ] Deliver on the winning promise directly inside the first 30 seconds.",
            "",
        ]
    )
    if bundle.notes.strip():
        lines.extend(["## Notes", "", bundle.notes.strip(), ""])

    pkg_path = out_dir / "packaging.md"
    pkg_path.write_text("\n".join(lines), encoding="utf-8", newline="\n")

    result: dict[str, Any] = {
        "name": bundle.name,
        "output_dir": out_dir.as_posix(),
        "packaging_md": pkg_path.as_posix(),
        "variants": exported,
    }
    if comparison_info is not None:
        result["blind_sheet"] = comparison_info["blind_sheet"]
        result["design_pairs"] = comparison_info["design_pairs"]
        result["comparison_sheet"] = comparison_info["comparison_sheet"]
        result["comparison_json"] = comparison_info["report_json"]
    return result
