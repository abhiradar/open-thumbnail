"""Calibration tests verifying benchmark integrity and bad-vs-good audit/lint separation."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
BENCH_DIR = REPO_ROOT / "benchmarks"
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

import calibration_fixtures as cal  # noqa: E402
import generate_fixtures  # noqa: E402
import run_benchmark  # noqa: E402

from open_thumbnail import auditor, linter, models, renderer  # noqa: E402


def _border_contrast_against(img_path: Path, bg_rgb: tuple[int, int, int]) -> float:
    arr = np.asarray(Image.open(img_path).convert("RGB"), dtype=np.float64)
    band = 12
    pixels = np.concatenate(
        [
            arr[:band, :, :].reshape(-1, 3),
            arr[-band:, :, :].reshape(-1, 3),
            arr[:, :band, :].reshape(-1, 3),
            arr[:, -band:, :].reshape(-1, 3),
        ],
        axis=0,
    )
    edge_med = np.median(pixels, axis=0)
    return auditor.compute_contrast_ratio(edge_med, np.asarray(bg_rgb, dtype=np.float64))


def test_benchmark_cases_render_from_source(tmp_path: Path, monkeypatch):
    manifest = json.loads((BENCH_DIR / "cases.json").read_text(encoding="utf-8"))
    cases = manifest["cases"]
    assert len(cases) == 10
    niches = {c["niche"] for c in cases}
    assert len(niches) == 10

    bench = tmp_path / "benchmarks"
    monkeypatch.setattr(generate_fixtures, "FIXTURES_DIR", bench / "fixtures")
    generate_fixtures.generate_all()
    shutil.copytree(REPO_ROOT / "examples/demo_assets", tmp_path / "examples/demo_assets")
    rendered = []
    for case in cases:
        spec = case["spec"]
        for key in ("background_image", "subject_image", "before_image", "after_image"):
            rel = spec.get(key)
            if rel:
                asset_path = (bench / rel).resolve()
                assert asset_path.exists(), f"Missing fixture for {case['id']} ({key}): {asset_path}"

        result = renderer.render_thumbnail(
            spec=models.ThumbnailSpec.from_dict(spec),
            output_path=bench / f"{case['id']}.png",
            base_dir=bench,
            extract_dom=False,
        )
        png = Path(result["output_path"])
        rendered.append((case, png))
        assert png.stat().st_size < 2_000_000
        with Image.open(png) as im:
            assert im.size == (1280, 720)

    assert len({png for _, png in rendered}) == 10
    sheet = run_benchmark.build_contact_sheet(
        rendered, bench / "grid.png", header_title="Benchmark", header_subtitle="Ten cases"
    )
    with Image.open(sheet) as im:
        im.verify()


def test_calibration_cluttered_collage_edge_ratio(tmp_path: Path):
    good_img, _ = cal.make_strong_reference(tmp_path / "good.png")
    bad_img = cal.make_cluttered_collage(tmp_path / "bad_clutter.png")

    good_edge = auditor.compute_edge_density(np.asarray(Image.open(good_img).convert("RGB")))
    bad_edge = auditor.compute_edge_density(np.asarray(Image.open(bad_img).convert("RGB")))
    assert bad_edge > good_edge * 5.0


def test_calibration_auditor_flags_cluttered_collage(tmp_path: Path):
    good_img, good_dom = cal.make_strong_reference(tmp_path / "good.png")
    bad_img = cal.make_cluttered_collage(tmp_path / "bad_clutter.png")

    good_rep = auditor.audit_thumbnail(good_img, dom_metrics_path=good_dom, use_browser_sheet=False)
    bad_rep = auditor.audit_thumbnail(bad_img, use_browser_sheet=False)
    bad_codes = {f["code"] for f in bad_rep["findings"]}
    assert "PIXEL_CLUTTER_HIGH" in bad_codes or "FOCAL_CLUSTERS_HIGH" in bad_codes
    assert bad_rep["score"] < good_rep["score"]


def test_calibration_duration_badge_overlap_vs_strong(tmp_path: Path):
    good_img, good_dom = cal.make_strong_reference(tmp_path / "good.png")
    bad_img, bad_dom = cal.make_duration_badge_overlap(tmp_path / "bad_badge.png")

    good_rep = auditor.audit_thumbnail(good_img, dom_metrics_path=good_dom, use_browser_sheet=False)
    bad_rep = auditor.audit_thumbnail(bad_img, dom_metrics_path=bad_dom, use_browser_sheet=False)
    findings_by_code = {f["code"]: f for f in bad_rep["findings"]}
    assert "DOM_BADGE_OVERLAP" in findings_by_code
    assert findings_by_code["DOM_BADGE_OVERLAP"]["severity"] == "fail"
    assert bad_rep["score"] < good_rep["score"]


def test_calibration_tv_bottom_50_loss_vs_strong(tmp_path: Path):
    good_img, good_dom = cal.make_strong_reference(tmp_path / "good.png")
    bad_img, bad_dom = cal.make_tv_bottom_50_loss(tmp_path / "bad_tv.png")

    good_rep = auditor.audit_thumbnail(good_img, dom_metrics_path=good_dom, use_browser_sheet=False)
    bad_rep = auditor.audit_thumbnail(bad_img, dom_metrics_path=bad_dom, use_browser_sheet=False)
    bad_codes = {f["code"] for f in bad_rep["findings"]}
    assert "DOM_TV_TOP_HALF" in bad_codes
    assert "TV_TOP_HALF_ENERGY" in bad_codes
    assert bad_rep["score"] < good_rep["score"]


def test_calibration_unreadable_text_vs_strong(tmp_path: Path):
    good_img, good_dom = cal.make_strong_reference(tmp_path / "good.png")
    bad_img, bad_dom = cal.make_unreadable_text(tmp_path / "bad_contrast.png")

    good_rep = auditor.audit_thumbnail(good_img, dom_metrics_path=good_dom, use_browser_sheet=False)
    bad_rep = auditor.audit_thumbnail(bad_img, dom_metrics_path=bad_dom, use_browser_sheet=False)
    findings_by_code = {f["code"]: f for f in bad_rep["findings"]}
    assert "DOM_TEXT_CONTRAST" in findings_by_code
    assert findings_by_code["DOM_TEXT_CONTRAST"]["severity"] == "fail"
    assert "LOW_GLOBAL_CONTRAST" in findings_by_code
    assert bad_rep["score"] < good_rep["score"]


def test_calibration_microscopic_mobile_text_160_and_320(tmp_path: Path):
    good_img, good_dom = cal.make_strong_reference(tmp_path / "good.png")
    bad_img, bad_dom = cal.make_microscopic_mobile_text(tmp_path / "bad_tiny.png")

    bad_dom_data = json.loads(bad_dom.read_text(encoding="utf-8"))
    fs = bad_dom_data["text_boxes"][0]["font_size_px"]
    # Confirm microscopic physical glyph height at all mobile preview widths
    assert fs * (120.0 / 1280.0) < 2.2
    assert fs * (160.0 / 1280.0) < 3.0
    assert fs * (320.0 / 1280.0) < 6.0

    good_rep = auditor.audit_thumbnail(good_img, dom_metrics_path=good_dom, use_browser_sheet=False)
    bad_rep = auditor.audit_thumbnail(bad_img, dom_metrics_path=bad_dom, use_browser_sheet=False)
    bad_codes = {f["code"] for f in bad_rep["findings"]}
    assert "DOM_MOBILE_READABILITY" in bad_codes
    assert bad_rep["score"] < good_rep["score"]


def test_calibration_title_repetition_one_plus_one_equals_one():
    strong = models.ThumbnailSpec(
        title="I Made Claude and GPT Play Chess",
        topic="AI chess",
        template="action-consequence",
        dominant_emotion="tension",
        emotional_triggers=["contrast", "stakes"],
        focal_points=["opposing kings", "blunder arc"],
        text="ILLEGAL\nMOVE?!",
        text_zone="top-left",
    )
    repetitive = models.ThumbnailSpec(
        title="I Made Claude and GPT Play Chess",
        topic="AI chess",
        template="action-consequence",
        dominant_emotion="tension",
        emotional_triggers=["contrast", "stakes"],
        focal_points=["opposing kings", "blunder arc"],
        text="CLAUDE GPT PLAY CHESS",
        text_zone="top-left",
    )
    good_rep = linter.lint_spec(strong)
    bad_rep = linter.lint_spec(repetitive)
    assert good_rep.status == "pass"
    assert bad_rep.status == "fail"
    assert "TITLE_TEXT_OVERLAP" in {f.code for f in bad_rep.findings}
    assert bad_rep.overlap_ratio >= 0.65
    assert bad_rep.score < good_rep.score


def test_calibration_theme_invisible_border_fixture_geometry(tmp_path: Path):
    white_path, black_path = cal.make_theme_invisible_borders(tmp_path)
    # Near-white blends into YouTube Light Mode (#FFFFFF); near-black blends into Dark Mode (#0F0F0F)
    assert _border_contrast_against(white_path, (255, 255, 255)) < 1.05
    assert _border_contrast_against(black_path, (15, 15, 15)) < 1.05


def test_calibration_auditor_flags_theme_invisible_borders(tmp_path: Path):
    white_path, black_path = cal.make_theme_invisible_borders(tmp_path)
    w_rep = auditor.audit_thumbnail(white_path, use_browser_sheet=False)
    b_rep = auditor.audit_thumbnail(black_path, use_browser_sheet=False)
    w_codes = {f["code"].upper() for f in w_rep["findings"]}
    b_codes = {f["code"].upper() for f in b_rep["findings"]}
    assert any("BORDER" in c or "LIGHT" in c or "THEME" in c or "EDGE" in c for c in w_codes)
    assert any("BORDER" in c or "DARK" in c or "THEME" in c or "EDGE" in c for c in b_codes)
