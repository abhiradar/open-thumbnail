from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from open_thumbnail import channel


def test_init_save_load_channel_profile(tmp_path: Path):
    profile = channel.init_channel_profile(
        name="Signal Lab",
        niche="AI & engineering",
        palette=["#0b1220", "#ff5232", "#00d1ff"],
        font_pairing={"display": "Anton", "body": "Inter"},
        tone="direct and curious",
        recurring_motifs=["high-contrast split light"],
        pose_library_path="poses/",
        audience_level="builders",
        outlier_learnings=["Question hooks beat feature lists"],
    )
    dest = tmp_path / "brand" / "channel.json"
    saved = channel.save_channel_profile(profile, dest)
    assert saved.exists()
    raw_bytes = saved.read_bytes()
    assert b"\r\n" not in raw_bytes

    loaded = channel.load_channel_profile(dest)
    assert loaded.name == "Signal Lab"
    assert loaded.palette == ["#0B1220", "#FF5232", "#00D1FF"]
    assert loaded.font_pairing["display"] == "Anton"
    assert loaded.recurring_motifs == ["high-contrast split light"]


def test_extract_style_profile_from_images(tmp_path: Path):
    refs: list[Path] = []
    for idx, (bg, accent) in enumerate([((20, 30, 50), (255, 110, 30)), ((15, 25, 45), (0, 190, 255))], start=1):
        img = Image.new("RGB", (1280, 720), bg)
        draw = ImageDraw.Draw(img)
        draw.rectangle((140, 80, 620, 360), fill=accent)
        p = tmp_path / f"ref_{idx}.png"
        img.save(p)
        refs.append(p)

    style = channel.extract_style_profile_from_images(refs)
    assert style.sources == ["ref_1.png", "ref_2.png"]
    assert len(style.dominant_palette) >= 2
    assert style.luminance_mood in {"dark", "balanced", "bright", "mixed"}
    assert len(style.edge_density_range) == 2
    assert style.edge_density_range[0] <= style.edge_density_range[1]
    assert 0.0 <= style.top_half_saliency_avg <= 1.0
    assert style.aspect_ratios == [1.778]
    assert style.vision_interpretation_required is True
    assert "Vision interpretation required" in style.typography_notes


def test_extract_style_profile_validates_count_and_missing(tmp_path: Path):
    with pytest.raises(ValueError, match="at least 1"):
        channel.extract_style_profile_from_images([])

    too_many = [tmp_path / f"r{i}.png" for i in range(16)]
    with pytest.raises(ValueError, match="15"):
        channel.extract_style_profile_from_images(too_many)

    with pytest.raises(FileNotFoundError):
        channel.extract_style_profile_from_images([tmp_path / "missing.png"])


def test_extract_hook_brief_from_script():
    script = (
        "Most developers waste 4 hours debugging a subtle async bug. "
        "I benchmarked 5 real repos and the slowest step actually shocked me! "
        "Look at the red latency graph spiking right after startup. "
        "This one mistake cost the team 42% throughput before we fixed it."
    )
    ch = channel.init_channel_profile(name="DevBench", niche="backend performance", audience_level="intermediate")
    brief = channel.extract_hook_brief_from_script(script, title="Why Async Servers Freeze Under Load", channel=ch)
    assert brief.summary
    assert brief.credibility_cues
    assert brief.emotional_moments
    assert brief.target_emotion in {"fear", "tension", "surprise", "desire", "curiosity"}
    assert brief.audience == "developers"
    assert len(brief.hook_candidates) == 3
    assert any(c["variation_type"] == "concept" for c in brief.hook_candidates)
    assert "Starter structural extraction" in brief.disclaimer


def test_extract_hook_brief_rejects_empty():
    with pytest.raises(ValueError):
        channel.extract_hook_brief_from_script("   ", title="")


def test_hook_hints_use_adjacent_words_in_original_order():
    brief = channel.extract_hook_brief_from_script("Accidentally after power failure. Battery warning.", title="Power")
    assert brief.hook_candidates[0]["thumbnail_hook_hint"] == "BATTERY WARNING"


@pytest.mark.parametrize("detail", ["Real cap", "Hit limit", "Quota cap", "Limited usage"])
def test_hook_picks_payoff_over_service_status(detail):
    brief = channel.extract_hook_brief_from_script(f"{detail}. A free key. Quota reached.", title="Before You Pay")
    assert brief.promise == "A free key."
    assert brief.hook_candidates[0]["thumbnail_hook_hint"] == "FREE KEY"
    assert all(detail.upper() not in c["thumbnail_hook_hint"] for c in brief.hook_candidates)


@pytest.mark.parametrize("text", [
    "You don’t get a free key.", "Users won't get a free key.",
    "The free key expired.", "Free key? That offer was withdrawn.",
    "Usage resets daily.", "500 requests per day.", "10 credits left.",
])
def test_uncertain_offers_and_usage_conditions_are_not_suggested(text):
    brief = channel.extract_hook_brief_from_script(text, title="How it works")
    assert not any(c["thumbnail_hook_hint"] for c in brief.hook_candidates)
