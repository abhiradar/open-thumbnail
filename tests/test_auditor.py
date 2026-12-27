from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from open_thumbnail import auditor


def test_flat_solid_image_metrics_have_no_nan_or_div_zero(tmp_path: Path):
    img_path = tmp_path / "flat.png"
    Image.new("RGB", (1280, 720), (40, 40, 40)).save(img_path)

    report = auditor.audit_thumbnail(
        img_path,
        title="Flat Test",
        output_sheet=tmp_path / "sheet.png",
        output_json=tmp_path / "report.json",
    )
    assert Path(report["review_sheet"]).exists()
    assert Path(report["report_json"]).exists()
    assert np.isfinite(report["metrics"]["edge_density"])
    assert np.isfinite(report["metrics"]["contrast_estimate"])
    assert report["metrics"]["edge_density"] == 0.0


def test_non_16_9_image_emits_aspect_ratio_warning(tmp_path: Path):
    img_path = tmp_path / "square.png"
    Image.new("RGB", (600, 600), (20, 60, 120)).save(img_path)

    report = auditor.audit_thumbnail(img_path, title="Square Test", use_browser_sheet=False)
    codes = {f["code"] for f in report["findings"]}
    assert "ASPECT_RATIO" in codes


def test_checkerboard_clutter_scores_higher_than_clean_composition():
    y, x = np.indices((720, 1280))
    checker = (((x // 16) + (y // 16)) % 2 * 255).astype(np.uint8)
    cluttered_rgb = np.stack([checker, checker, checker], axis=-1)

    clean_rgb = np.full((720, 1280, 3), (18, 28, 52), dtype=np.uint8)
    clean_rgb[120:520, 120:520] = (255, 92, 56)

    assert auditor.compute_edge_density(cluttered_rgb) > auditor.compute_edge_density(clean_rgb) * 5


def test_saliency_focal_clusters_detects_two_distinct_spots():
    img = Image.new("RGB", (1280, 720), (20, 24, 34))
    draw = ImageDraw.Draw(img)
    draw.ellipse((140, 180, 360, 400), fill=(255, 210, 40))
    draw.ellipse((860, 180, 1080, 400), fill=(0, 220, 255))
    rgb = np.asarray(img, dtype=np.uint8)

    saliency = auditor.compute_saliency_map(rgb)
    clusters = auditor.estimate_focal_clusters(saliency)
    assert len(clusters) == 2
    assert clusters[0]["x"] != clusters[1]["x"]


def test_color_harmony_classifies_complementary_orange_blue():
    rgb = np.zeros((720, 1280, 3), dtype=np.uint8)
    rgb[:, :640] = (255, 115, 20)  # orange (~25 deg)
    rgb[:, 640:] = (20, 145, 255)  # blue (~208 deg)

    harmony = auditor.classify_color_harmony(rgb)
    assert harmony["scheme"] == "complementary"


def test_dom_metrics_merged_into_audit_findings(tmp_path: Path):
    img_path = tmp_path / "thumb.png"
    Image.new("RGB", (1280, 720), (15, 20, 35)).save(img_path)

    dom_path = tmp_path / "thumb.dom.json"
    dom_path.write_text(
        json.dumps(
            {
                "badge_overlap_ratio": 0.42,
                "tv_top_half_text_ratio": 0.15,
                "min_mobile_text_px_at_120": 3.5,
                "text_contrast_ratios": [2.4],
                "text_boxes": [{"x": 1000, "y": 600, "w": 240, "h": 90, "text": "OVERLAP"}],
                "focal_boxes": [],
                "overflow_warnings": [],
            }
        ),
        encoding="utf-8",
    )

    report = auditor.audit_thumbnail(
        img_path,
        title="Test Title",
        dom_metrics_path=dom_path,
        use_browser_sheet=False,
    )
    codes = {f["code"] for f in report["findings"]}
    assert report["audit_mode"] == "dom+pixel"
    assert "DOM_BADGE_OVERLAP" in codes
    assert "DOM_TV_TOP_HALF" in codes
    assert "DOM_MOBILE_READABILITY" in codes
    assert "DOM_TEXT_CONTRAST" in codes


def test_audit_raises_when_explicit_dom_json_missing(tmp_path: Path):
    import pytest

    img_path = tmp_path / "thumb.png"
    Image.new("RGB", (1280, 720), (15, 20, 35)).save(img_path)
    with pytest.raises(FileNotFoundError, match="DOM metrics"):
        auditor.audit_thumbnail(
            img_path,
            dom_metrics_path=tmp_path / "does_not_exist.dom.json",
            use_browser_sheet=False,
        )


def test_audit_handles_tiny_1x1_and_2x2_images(tmp_path: Path):
    for size in ((1, 1), (2, 2)):
        img_path = tmp_path / f"tiny_{size[0]}.png"
        Image.new("RGB", size, (100, 120, 140)).save(img_path)
        report = auditor.audit_thumbnail(img_path, use_browser_sheet=False)
        assert np.isfinite(report["metrics"]["edge_density"])
        assert np.isfinite(report["metrics"]["contrast_estimate"])
        codes = {f["code"] for f in report["findings"]}
        assert "RESOLUTION_LOW" in codes


def test_audit_reports_honesty_metadata_and_160_mobile_metrics(tmp_path: Path):
    img_path = tmp_path / "thumb.png"
    img = Image.new("RGB", (1280, 720), (20, 40, 80))
    ImageDraw.Draw(img).rectangle((720, 120, 1140, 560), fill=(255, 110, 40))
    img.save(img_path)

    dom_path = tmp_path / "thumb.dom.json"
    dom_path.write_text(
        json.dumps(
            {
                "text_boxes": [
                    {"role": "primary", "text": "WAIT", "x": 80, "y": 80, "w": 360, "h": 120, "font_size_px": 100.0},
                    {"role": "secondary", "text": "TAG", "x": 80, "y": 220, "w": 160, "h": 36, "font_size_px": 24.0},
                    {"role": "primary", "text": "CLIPPED", "x": 80, "y": 660, "w": 300, "h": 120, "font_size_px": 80.0},
                ],
                "focal_boxes": [],
                "badge_overlap_ratio": 0.0,
                "tv_top_half_text_ratio": 0.7,
                "min_mobile_text_px_at_120": 2.25,
                "primary_mobile_text_px_at_120": 9.38,
                "text_contrast_ratios": [12.0],
                "overflow_warnings": [],
                "element_overflow_warnings": ["Diagram node 'Step 4' overflows .diagram-board"],
            }
        ),
        encoding="utf-8",
    )

    report = auditor.audit_thumbnail(img_path, title="Test", dom_metrics_path=dom_path, use_browser_sheet=False)
    assert report["visual_inspection_required"] is True
    assert "NOT a CTR prediction" in report["score_meaning"]
    assert "do not predict CTR" in report["disclaimer"]
    assert report["metrics"]["dom_primary_mobile_px_at_160"] == 12.5
    assert report["metrics"]["dom_min_mobile_px_at_160"] == 3.0
    codes = {f["code"] for f in report["findings"]}
    # Secondary badge at 24px must NOT trigger DOM_MOBILE_READABILITY because primary is 100px
    assert "DOM_MOBILE_READABILITY" not in codes
    assert "DOM_CANVAS_OVERFLOW" in codes
    # Verify LF newlines in report JSON
    assert b"\r\n" not in Path(report["report_json"]).read_bytes()


def test_audit_flags_empty_dark_void_and_theme_invisible_borders(tmp_path: Path):
    dark_void = tmp_path / "dark_void.png"
    Image.new("RGB", (1280, 720), (14, 14, 15)).save(dark_void)
    d_rep = auditor.audit_thumbnail(dark_void, use_browser_sheet=False)
    d_codes = {f["code"] for f in d_rep["findings"]}
    assert "EMPTY_VOID_HIGH" in d_codes
    assert "THEME_BORDER_DARK_INVISIBLE" in d_codes

    white_void = tmp_path / "white_void.png"
    Image.new("RGB", (1280, 720), (253, 253, 253)).save(white_void)
    w_rep = auditor.audit_thumbnail(white_void, use_browser_sheet=False)
    w_codes = {f["code"] for f in w_rep["findings"]}
    assert "EMPTY_VOID_HIGH" in w_codes
    assert "THEME_BORDER_LIGHT_INVISIBLE" in w_codes


def test_compare_variants_generates_side_by_side_sheet_and_json(tmp_path: Path):
    paths: list[Path] = []
    for name, color in (("a.png", (30, 60, 120)), ("b.png", (180, 60, 40)), ("c.png", (30, 130, 90))):
        p = tmp_path / name
        im = Image.new("RGB", (1280, 720), color)
        ImageDraw.Draw(im).rectangle((120, 120, 520, 440), fill=(255, 220, 60))
        im.save(p)
        paths.append(p)

    out_sheet = tmp_path / "compare.png"
    out_json = tmp_path / "compare.json"
    summary = auditor.compare_variants(
        [
            {"id": "variant_a", "label": "Variant A", "image": paths[0], "title": "Title A"},
            {"id": "variant_b", "label": "Variant B", "image": paths[1], "title": "Title B"},
            {"id": "variant_c", "label": "Variant C", "image": paths[2], "title": "Title C"},
        ],
        output_sheet=out_sheet,
        output_json=out_json,
        use_browser_sheet=False,
    )
    assert out_sheet.exists()
    assert out_json.exists()
    assert len(summary["variants"]) == 3
    assert summary["visual_inspection_required"] is True
    assert "NOT a CTR prediction" in summary["score_meaning"]
    assert b"\r\n" not in out_json.read_bytes()
