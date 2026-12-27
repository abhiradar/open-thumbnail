from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from open_thumbnail import models, renderer


def _sample_spec(template: str = "action-consequence", **overrides) -> models.ThumbnailSpec:
    data = {
        "title": "5 Mistakes Killing Your Retention",
        "topic": "YouTube retention",
        "template": template,
        "dominant_emotion": "curiosity",
        "emotional_triggers": ["face", "risk"],
        "focal_points": ["subject", "metric"],
        "text": "FIX THIS",
        "subtext": "OR LOSE 80%",
        "text_zone": "top-left",
        "accent_color": "#ff4d2e",
        "accent_secondary": "#00d4ff",
    }
    data.update(overrides)
    return models.ThumbnailSpec(**data)


@pytest.mark.parametrize(
    "template_name",
    [
        "action-consequence",
        "reaction-direct",
        "before-after",
        "pause-play",
        "minimalist-shocker",
        "diagram-explainer",
    ],
)
def test_build_template_html_renders_all_archetypes(template_name: str):
    html = renderer.build_template_html(_sample_spec(template=template_name))
    assert "FIX THIS" in html
    assert "Inter" in html or "Barlow Condensed" in html or "Anton" in html
    assert "@font-face" in html
    assert "data-ot-text" in html


def test_build_template_html_missing_template_raises():
    with pytest.raises(FileNotFoundError, match="Unknown template"):
        renderer.build_template_html(_sample_spec(template="does-not-exist"))


def test_prepare_custom_html_injects_base_css_and_fonts(tmp_path: Path):
    custom = tmp_path / "custom.html"
    custom.write_text(
        """<!doctype html>
<html><head><title>Custom</title></head>
<body><div class="ot-canvas"><h1 data-ot-text>CUSTOM HOOK</h1></div></body></html>""",
        encoding="utf-8",
    )
    prepared = renderer.prepare_custom_html(custom)
    assert "@font-face" in prepared
    assert "CUSTOM HOOK" in prepared
    assert "--ot-w" in prepared or "1280px" in prepared


def test_prepare_custom_html_missing_file_raises(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        renderer.prepare_custom_html(tmp_path / "missing.html")


def test_ensure_under_max_bytes_falls_back_to_jpeg_when_png_too_large(tmp_path: Path):
    rng = np.random.default_rng(42)
    noise = rng.integers(0, 256, size=(720, 1280, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(noise, mode="RGB").save(buf, format="PNG")
    raw_png = buf.getvalue()
    assert len(raw_png) > 2_000_000

    out_path = renderer.ensure_under_max_bytes(raw_png, tmp_path / "noisy.png", max_bytes=2_000_000)
    assert out_path.exists()
    assert out_path.stat().st_size < 2_000_000
    assert out_path.suffix.lower() in {".jpg", ".jpeg"}


def test_render_thumbnail_real_browser_and_dom_metrics(tmp_path: Path):
    custom = tmp_path / "badge_overlap.html"
    custom.write_text(
        """<!doctype html>
<html><head><style>
body { margin: 0; background: #101828; }
.ot-canvas { width: 1280px; height: 720px; position: relative; background: #101828; }
.hook { position: absolute; left: 60px; top: 48px; color: #ffffff; font: 900 120px/1 'Inter', sans-serif; }
.corner { position: absolute; right: 20px; bottom: 20px; color: #ffeb3b; font: 800 56px/1 'Inter', sans-serif; }
</style></head>
<body>
  <div class="ot-canvas">
    <div class="hook" data-ot-text="primary">STOP GUESSING</div>
    <div class="corner" data-ot-text="secondary">12:00 ZONE</div>
  </div>
</body></html>""",
        encoding="utf-8",
    )
    out = tmp_path / "rendered.png"
    result = renderer.render_thumbnail(
        html_path=custom,
        output_path=out,
        scale=1,
        extract_dom=True,
    )
    assert Path(result["output_path"]).exists()
    assert result["width"] == 1280
    assert result["height"] == 720
    assert result["bytes"] < 2_000_000
    dom = result["dom_metrics"]
    assert isinstance(dom, dict)
    assert dom["badge_overlap_ratio"] > 0.0
    assert 0.0 < dom["tv_top_half_text_ratio"] < 1.0
    assert dom["min_mobile_text_px_at_120"] > 0.0
    assert len(dom["text_contrast_ratios"]) >= 2
    assert dom["text_contrast_ratios"][0] >= 7.0


def test_dom_contrast_probe_preserves_solid_pill_background(tmp_path: Path):
    pill_html = tmp_path / "pill_contrast.html"
    pill_html.write_text(
        """<!doctype html>
<html><head><style>
body { margin: 0; background: #0b1220; }
.ot-canvas { width: 1280px; height: 720px; position: relative; background: #0b1220; }
.pill {
  position: absolute; left: 60px; top: 80px; padding: 14px 28px;
  border-radius: 12px; background: #fde047; color: #0b1220;
  font: 900 44px/1 'Inter', sans-serif;
}
</style></head>
<body><div class="ot-canvas"><div class="pill" data-ot-text="secondary">HIGH CONTRAST</div></div></body></html>""",
        encoding="utf-8",
    )
    res = renderer.render_thumbnail(html_path=pill_html, output_path=tmp_path / "pill.png", extract_dom=True)
    ratios = res["dom_metrics"]["text_contrast_ratios"]
    assert ratios and ratios[0] >= 10.0


def test_ensure_under_max_bytes_encodes_real_jpeg_for_jpg_extension(tmp_path: Path):
    buf = io.BytesIO()
    Image.new("RGB", (1280, 720), (30, 60, 120)).save(buf, format="PNG")
    out = renderer.ensure_under_max_bytes(buf.getvalue(), tmp_path / "thumb.jpg", max_bytes=2_000_000)
    assert out.suffix.lower() == ".jpg"
    with Image.open(out) as im:
        assert im.format == "JPEG"


def test_ensure_under_max_bytes_raises_when_still_over_budget(tmp_path: Path):
    rng = np.random.default_rng(123)
    noise = rng.integers(0, 256, size=(720, 1280, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(noise, mode="RGB").save(buf, format="PNG")
    with pytest.raises(RuntimeError, match="under"):
        renderer.ensure_under_max_bytes(buf.getvalue(), tmp_path / "tiny_budget.jpg", max_bytes=10_000)


def test_build_template_html_rejects_missing_local_asset():
    with pytest.raises(FileNotFoundError, match="Asset not found"):
        renderer.build_template_html(_sample_spec(background_image="nonexistent_file.png"))


def test_build_template_html_rejects_css_injection_color():
    with pytest.raises(ValueError, match="hex color"):
        renderer.build_template_html(_sample_spec(accent_color="#fff; } body { display: none"))


def test_build_template_html_prevents_placeholder_double_expansion():
    html = renderer.build_template_html(_sample_spec(text="{{SUBTEXT_BLOCK}}", subtext="SECRET_EXPANSION"))
    assert "SECRET_EXPANSION" in html
    assert html.count("SECRET_EXPANSION") == 1


def test_prepare_custom_html_injects_base_css_before_user_styles(tmp_path: Path):
    custom = tmp_path / "override.html"
    custom.write_text(
        """<!doctype html>
<html><head><style>body { background: #123456; }</style></head>
<body><div class="ot-canvas"><h1 data-ot-text>OK</h1></div></body></html>""",
        encoding="utf-8",
    )
    prepared = renderer.prepare_custom_html(custom)
    assert prepared.index("ot-base-tokens") < prepared.index("background: #123456")


def test_diagram_explainer_does_not_nest_subtext_inside_h1():
    html = renderer.build_template_html(_sample_spec(template="diagram-explainer", text="STEP MAP", subtext="EASY"))
    assert "<h1" in html and "</h1>" in html
    h1_block = html.split("<h1", 1)[1].split("</h1>", 1)[0]
    assert 'data-ot-text="secondary"' not in h1_block


def test_templates_have_distinct_visual_styles():
    rendered = {
        name: renderer.build_template_html(_sample_spec(template=name, badge_text="TAG"))
        for name in renderer.TEMPLATE_NAMES
    }
    # Distinct background signatures, border parity, and semantic layers across all 6 templates
    bg_blocks = {
        name: html.split(".scene-bg", 1)[1][:160] if ".scene-bg" in html else html.split(".split-wrap", 1)[1][:160]
        for name, html in rendered.items()
    }
    assert len(set(bg_blocks.values())) == len(renderer.TEMPLATE_NAMES)
    assert "ot-border-parity-light" in rendered["diagram-explainer"]
    assert "ot-border-parity-dark" in rendered["minimalist-shocker"]
    for name, html in rendered.items():
        assert 'data-ot-layer="text"' in html, f"missing text layer in {name}"
        assert 'data-ot-layer="lighting"' in html, f"missing lighting layer in {name}"
    # No universal yellow #fde047 pill mold stamped across templates
    yellow_count = sum("#fde047" in html.lower() for html in rendered.values())
    assert yellow_count == 0


def test_pause_play_kicker_has_accessible_contrast(tmp_path: Path):
    spec = _sample_spec(
        template="pause-play",
        badge_text="NO HIT",
        text="1 HP\nLEFT",
        subtext="FRAME PERFECT",
        accent_color="#FF2E63",
        accent_secondary="#38E8FF",
    )
    res = renderer.render_thumbnail(spec=spec, output_path=tmp_path / "gaming.png", extract_dom=True)
    dom = res["dom_metrics"]
    badge_boxes = [b for b in dom["text_boxes"] if b["role"] == "badge"]
    assert badge_boxes, "Expected .kicker badge box in DOM probe"
    assert badge_boxes[0]["contrast_ratio"] >= 4.5
    assert dom["overflow_warnings"] == []


def test_minimalist_shocker_bright_accent_pill_contrast(tmp_path: Path):
    spec = _sample_spec(
        template="minimalist-shocker",
        text="NEVER SELL",
        subtext="100-YEAR RULE",
        accent_color="#F59E0B",
        accent_secondary="#38BDF8",
    )
    res = renderer.render_thumbnail(spec=spec, output_path=tmp_path / "vault.png", extract_dom=True)
    sub_boxes = [b for b in res["dom_metrics"]["text_boxes"] if b["role"] == "secondary"]
    assert sub_boxes and sub_boxes[0]["contrast_ratio"] >= 4.5


def test_diagram_explainer_4_steps_fit_inside_board(tmp_path: Path):
    spec = _sample_spec(
        template="diagram-explainer",
        text="FALL FOREVER",
        subtext="ORBIT 101",
        diagram_steps=["Launch", "Curve", "Fall", "Miss Earth"],
        accent_color="#2563EB",
        accent_secondary="#06B6D4",
    )
    res = renderer.render_thumbnail(spec=spec, output_path=tmp_path / "orbit.png", extract_dom=True)
    dom = res["dom_metrics"]
    assert dom["overflow_warnings"] == []
    assert any(f["role"] == "diagram" for f in dom["focal_boxes"])


def test_before_after_has_no_overflow_and_has_focal_boxes(tmp_path: Path):
    spec = _sample_spec(
        template="before-after",
        text="SAME DESK.\n10X BETTER.",
        subtext="$0 NEW CAMERA",
        before_label="$900 RIG",
        after_label="$40 FIX",
    )
    res = renderer.render_thumbnail(spec=spec, output_path=tmp_path / "split.png", extract_dom=True)
    dom = res["dom_metrics"]
    assert dom["overflow_warnings"] == []
    roles = {f["role"] for f in dom["focal_boxes"]}
    assert {"before", "after"}.issubset(roles)


def test_long_headline_scales_without_clipping(tmp_path: Path):
    spec = _sample_spec(
        template="reaction-direct",
        text="I TRIED ALL 14 APPS\nAND ONLY ONE\nACTUALLY WORKED",
        subtext="FULL RANKING INSIDE",
        accent_color="#8B5CF6",
        accent_secondary="#22D3EE",
    )
    res = renderer.render_thumbnail(spec=spec, output_path=tmp_path / "long.png", extract_dom=True)
    dom = res["dom_metrics"]
    assert dom["overflow_warnings"] == []
    primary = [b for b in dom["text_boxes"] if b["role"] == "primary"][0]
    assert primary["y"] + primary["h"] <= 720
    secondary = [b for b in dom["text_boxes"] if b["role"] == "secondary"][0]
    assert secondary["y"] + secondary["h"] <= 720


def test_zero_text_renders_clean_no_title_fallback(tmp_path: Path):
    spec = _sample_spec(
        template="action-consequence",
        title="This Title Must Never Leak Into Zero Text Mode",
        text="",
        subtext="",
        badge_text="",
    )
    html = renderer.build_template_html(spec)
    assert "This Title Must Never Leak" not in html
    assert "WATCH THIS" not in html
    assert 'data-ot-zero-text="true"' in html
    assert 'data-ot-focal="procedural-art"' in html
    res = renderer.render_thumbnail(spec=spec, output_path=tmp_path / "zero.png", extract_dom=True)
    assert res["dom_metrics"]["text_boxes"] == []


def test_font_display_wired_and_sanitized():
    anton_html = renderer.build_template_html(_sample_spec(template="action-consequence", font_display="Anton"))
    assert 'data-ot-font="Anton"' in anton_html
    assert "--ot-font-display-weight: 400;" in anton_html

    inter_html = renderer.build_template_html(_sample_spec(template="action-consequence", font_display="Inter"))
    assert 'data-ot-font="Inter"' in inter_html
    assert "--ot-font-display-weight: 900;" in inter_html

    bad_html = renderer.build_template_html(_sample_spec(template="action-consequence", font_display='Evil"; body{display:none}'))
    assert "Evil" not in bad_html
    assert 'data-ot-font="Barlow Condensed"' in bad_html


def test_resolve_asset_uri_blocks_unsafe_schemes():
    with pytest.raises(ValueError, match="Remote asset URL blocked"):
        renderer._resolve_asset_uri("https://example.com/pic.png")
    with pytest.raises(ValueError, match="Unsupported data URI"):
        renderer._resolve_asset_uri("data:text/html;base64,PHNjcmlwdD4=")
    with pytest.raises(ValueError, match="Unsupported URI scheme"):
        renderer._resolve_asset_uri("javascript:alert(1)")
    with pytest.raises(ValueError, match="Unsupported URI scheme"):
        renderer._resolve_asset_uri("file:///etc/passwd")
    ok_data = "data:image/png;base64,iVBORw0KGgo="
    assert renderer._resolve_asset_uri(ok_data) == ok_data
    assert renderer._resolve_asset_uri("https://example.com/pic.png", allow_remote=True) == "https://example.com/pic.png"


def test_dom_json_uses_lf_newlines(tmp_path: Path):
    res = renderer.render_thumbnail(spec=_sample_spec(), output_path=tmp_path / "lf.png", extract_dom=True)
    raw = Path(res["dom_report_path"]).read_bytes()
    assert b"\r\n" not in raw



def test_backdrop_checks_include_alpha_and_bright_areas():
    bg = np.zeros((40, 40, 3), dtype=np.uint8)
    assert renderer._text_contrast("rgb(255,255,255)", bg, 1) == 21
    assert renderer._text_contrast("rgba(255,255,255,0.1)", bg, 1) < 2
    assert renderer._text_contrast("rgb(255,255,255)", bg, 0.1) < 2
    bg[:, :10] = 255
    assert renderer._text_contrast("rgb(255,255,255)", bg, 1) == 1


def test_default_render_disables_page_scripts_but_keeps_probes(tmp_path):
    doc = """<!doctype html><body><h1 data-ot-text="primary">STATIC</h1>
    <script>document.querySelector('h1').textContent = 'EXECUTED'</script></body>"""
    result = renderer.render_html_to_png(doc, tmp_path / "offline.png")
    assert result["dom_metrics"]["text_boxes"][0]["text"] == "STATIC"


@pytest.mark.parametrize("name", renderer.TEMPLATE_NAMES)
def test_no_text_templates_never_inject_default_labels(name):
    spec = _sample_spec(template=name, text="", subtext="", no_text=True)
    html = renderer.build_template_html(spec).split("<body>")[1]
    assert 'data-ot-zero-text="true"' in html
    assert "data-ot-text=" not in html
    assert 'class="step-label"' not in html
    assert "PAUSED" not in html


def test_no_text_conflict_and_no_fake_popularity():
    with pytest.raises(ValueError, match="no_text"):
        _sample_spec(no_text=True)
    html = renderer.build_template_html(_sample_spec(callout_text="Provided quote"))
    assert "14K likes" not in html
    assert "Provided quote" in html
