from __future__ import annotations

import json
from pathlib import Path

from open_thumbnail import models


def test_thumbnail_spec_text_variations_roundtrip(tmp_path: Path):
    raw = {
        "title": "I Tested 3 Desk Lights",
        "text": "BIG DIFFERENCE",
        "text_variations": ["DON'T BUY THIS", "WORTH IT?", ""],
        "unknown_future_field": 123,
    }
    spec = models.ThumbnailSpec.from_dict(raw)
    assert spec.text_variations == ["DON'T BUY THIS", "WORTH IT?", ""]
    d = spec.to_dict()
    assert d["text_variations"] == ["DON'T BUY THIS", "WORTH IT?", ""]

    spec_none = models.ThumbnailSpec.from_dict({"title": "X", "text_variations": None})
    assert spec_none.text_variations == []

    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(raw), encoding="utf-8")
    loaded = models.load_spec(spec_file)
    assert loaded.title == "I Tested 3 Desk Lights"


def test_bundle_spec_text_variations_roundtrip():
    bundle = models.BundleSpec.from_dict(
        {
            "name": "lights-bundle",
            "text_variations": ["DAY VS NIGHT", " ", "FIX LIGHT"],
            "variants": [{"id": "a", "title": "Lights", "text": "WAIT"}],
        }
    )
    assert bundle.text_variations == ["DAY VS NIGHT", "FIX LIGHT"]
    assert bundle.to_dict()["text_variations"] == ["DAY VS NIGHT", "FIX LIGHT"]


def test_channel_style_and_hook_models_roundtrip():
    ch = models.ChannelProfile.from_dict(
        {
            "name": "Build Lab",
            "niche": "tech",
            "palette": ["#112233", "#FF5500"],
            "font_pairing": {"display": "Anton", "body": "Inter"},
            "tone": "sharp",
            "recurring_motifs": ["clean blueprint grid"],
            "pose_library_path": "assets/poses",
            "audience_level": "intermediate",
            "outlier_learnings": ["Before/after outperforms listicles"],
            "ignored": True,
        }
    )
    assert ch.name == "Build Lab"
    assert ch.to_dict()["font_pairing"]["display"] == "Anton"

    sp = models.StyleProfile.from_dict(
        {
            "sources": ["ref1.png"],
            "dominant_palette": ["#112233"],
            "luminance_mood": "dark",
            "edge_density_range": [0.03, 0.08],
            "top_half_saliency_avg": 0.56,
            "color_harmony_modes": ["complementary"],
            "aspect_ratios": [1.778],
            "vision_interpretation_required": True,
        }
    )
    assert sp.vision_interpretation_required is True
    assert sp.to_dict()["luminance_mood"] == "dark"

    hb = models.HookBrief.from_dict(
        {
            "summary": "Tested 3 setups.",
            "target_emotion": "curiosity",
            "hook_candidates": [{"id": "concept_a"}],
        }
    )
    assert hb.target_emotion == "curiosity"
    assert "Starter structural extraction" in hb.disclaimer
