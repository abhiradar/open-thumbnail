from __future__ import annotations

import json
from pathlib import Path

from open_thumbnail import linter, models


def _make_spec(**overrides) -> models.ThumbnailSpec:
    base = {
        "title": "5 Mistakes Killing Your Retention",
        "topic": "YouTube retention editing",
        "template": "action-consequence",
        "dominant_emotion": "curiosity",
        "emotional_triggers": ["face", "risk"],
        "focal_points": ["creator face", "red retention drop graph"],
        "text": "FIX THIS",
        "text_zone": "top-left",
        "badge_safe": True,
        "promise": "Identify the top 5 pacing errors driving viewers off in the first minute.",
        "first_30s_payoff": "Show the retention cliff example in the first 15 seconds.",
    }
    base.update(overrides)
    return models.ThumbnailSpec(**base)


def test_tokenize_normalized_strips_stopwords_punctuation_and_suffixes():
    tokens = linter.tokenize_normalized("I Bought My Workshop's at 22!")
    assert "i" not in tokens
    assert "my" not in tokens
    assert "at" not in tokens
    assert "bought" in tokens
    assert "workshop" in tokens
    assert "22" in tokens


def test_compute_overlap_flags_inflected_repetition():
    ratio, shared = linter.compute_overlap(
        "I Bought My Workshop at 22!",
        "Buying a workshop — 22",
    )
    assert ratio >= 0.4
    assert "workshop" in shared
    assert "22" in shared


def test_compute_overlap_handles_unicode_contractions_and_silent_e():
    ratio_uni, shared_uni = linter.compute_overlap("Café Guide Mistakes", "café mistake!")
    assert ratio_uni >= 0.9
    assert "café" in shared_uni
    assert "mistake" in shared_uni

    ratio_c, shared_c = linter.compute_overlap("Don't Do This", "Don't Wait")
    assert ratio_c == 0.0
    assert shared_c == []


def test_lint_spec_ignores_standalone_punctuation_in_word_count():
    spec = _make_spec(text="STOP — FIX THIS NOW !")
    report = linter.lint_spec(spec)
    codes = {f.code for f in report.findings}
    assert "TEXT_WORD_COUNT" not in codes


def test_compute_overlap_ignores_stopwords_only():
    ratio, shared = linter.compute_overlap("The Best of All Time", "A to the in")
    assert ratio == 0.0
    assert shared == []


def test_lint_spec_passes_strong_concept():
    report = linter.lint_spec(_make_spec())
    assert report.status == "pass"
    assert report.score >= 85
    assert len(report.title_reframes) == 5
    assert len(report.ab_suggestions) == 3


def test_lint_spec_flags_word_count_and_line_count():
    spec = _make_spec(text="ONE TWO THREE FOUR FIVE SIX\nLINE TWO\nLINE THREE")
    report = linter.lint_spec(spec)
    codes = {f.code for f in report.findings}
    assert "TEXT_WORD_COUNT" in codes
    assert "TEXT_LINE_COUNT" in codes
    assert report.status == "fail"


def test_lint_spec_flags_title_text_repetition():
    spec = _make_spec(
        title="How I Bought My Workshop at 22",
        text="BOUGHT MY WORKSHOP 22",
    )
    report = linter.lint_spec(spec)
    codes = {f.code for f in report.findings}
    assert "TITLE_TEXT_OVERLAP" in codes
    assert report.overlap_ratio >= 0.5


def test_lint_spec_enforces_emotion_trigger_and_focal_caps():
    spec = _make_spec(
        dominant_emotion="curiosity, fear",
        emotional_triggers=["face", "contrast", "risk"],
        focal_points=["face", "graph", "arrow", "badge"],
    )
    report = linter.lint_spec(spec)
    codes = {f.code for f in report.findings}
    assert "DOMINANT_EMOTION_COUNT" in codes
    assert "EMOTIONAL_TRIGGERS_CAP" in codes
    assert "FOCAL_POINTS_CAP" in codes
    assert report.status == "fail"


def test_lint_spec_checks_duration_badge_and_tv_top_half():
    spec = _make_spec(text_zone="bottom-right")
    report = linter.lint_spec(spec)
    codes = {f.code for f in report.findings}
    assert "DURATION_BADGE_ZONE" in codes
    assert "TV_TOP_HALF_TEXT" in codes


def test_single_design_build_checks_the_image_without_ab_requirements():
    for spec in (_make_spec(), _make_spec(text="ONE TWO THREE FOUR FIVE SIX")):
        bundle = models.BundleSpec.from_dict({"variants": [spec.to_dict()]})
        assert linter.lint_bundle(bundle).to_dict() == linter.lint_spec(spec).to_dict()


def test_lint_bundle_requires_concept_level_alternative(tmp_path: Path):
    base_data = {
        "title": "5 Beginner Editing Mistakes",
        "topic": "video editing",
        "template": "reaction-direct",
        "dominant_emotion": "curiosity",
        "emotional_triggers": ["face", "risk"],
        "focal_points": ["creator", "timeline"],
        "text": "STOP DOING THIS",
        "text_zone": "top-left",
        "angle": "mistake-warning",
    }
    var_b = {**base_data, "text": "DON'T CUT HERE", "variation_type": "design"}
    var_c = {**base_data, "text": "FIX YOUR PACING", "variation_type": "design"}
    bundle_path = tmp_path / "bundle.json"
    bundle_path.write_text(
        json.dumps(
            {
                "name": "demo",
                "variants": [
                    {**base_data, "id": "variant_a", "variation_type": "primary"},
                    {**var_b, "id": "variant_b"},
                    {**var_c, "id": "variant_c"},
                ],
            }
        ),
        encoding="utf-8",
    )
    bundle = models.load_bundle(bundle_path)
    report = linter.lint_bundle(bundle)
    codes = {f.code for f in report.findings}
    assert "AB_CONCEPT_ALTERNATIVE" in codes


def test_lint_spec_allows_zero_text_thumbnails():
    spec = _make_spec(text="", text_zone="bottom-right")
    report = linter.lint_spec(spec)
    assert report.status == "pass"
    assert report.score == 100
    assert report.findings == []


def test_lint_spec_gives_concrete_rewrites_for_overlap_word_count_and_weak_title():
    spec = _make_spec(
        title="Video Editing Tutorial",
        topic="video editing",
        text="VIDEO EDITING TUTORIAL FOR EVERY SINGLE BEGINNER",
    )
    report = linter.lint_spec(spec)
    by_code = {f.code: f for f in report.findings}
    assert "TITLE_TEXT_OVERLAP" in by_code
    assert "WAIT... WHAT?" in by_code["TITLE_TEXT_OVERLAP"].fix or "WRONG MOVE" in by_code["TITLE_TEXT_OVERLAP"].fix
    assert "TEXT_WORD_COUNT" in by_code
    assert "e.g." in by_code["TEXT_WORD_COUNT"].fix
    assert "TITLE_WEAK_HOOK" in by_code
    assert "Reframe" in by_code["TITLE_WEAK_HOOK"].fix


def test_lint_spec_channel_profile_is_non_blocking():
    profile = models.ChannelProfile(
        name="Test Channel",
        palette=["#111827", "#00D1FF"],
        font_pairing={"display": "Anton", "body": "Inter"},
    )
    drifting = _make_spec(accent_color="#FF00AA", font_display="Barlow Condensed")
    report = linter.lint_spec(drifting, channel_profile=profile)
    codes = {f.code for f in report.findings}
    assert "BRAND_PALETTE_DRIFT" in codes
    assert "BRAND_FONT_DRIFT" in codes
    # Non-blocking: does not fail lint and keeps high score
    assert report.status == "warn"
    assert report.score >= 90

    aligned = _make_spec(accent_color="#00D1FF", font_display="Anton")
    aligned_rep = linter.lint_spec(aligned, channel_profile=profile)
    assert aligned_rep.status == "pass"
    assert aligned_rep.score == 100


def test_lint_spec_warns_on_ambiguous_zero_text_tool_or_tutorial_topic():
    spec = _make_spec(
        title="Run a local editor on a Free API Key — Until It Caps",
        topic="a local editor CLI setup",
        text="",
        badge_text="",
    )
    report = linter.lint_spec(spec)
    codes = {f.code for f in report.findings}
    assert "ZERO_TEXT_AMBIGUOUS_TOPIC" in codes
    assert report.status == "warn"

    with_badge = _make_spec(
        title="Run a local editor on a Free API Key — Until It Caps",
        topic="a local editor CLI setup",
        text="",
        badge_text="FREE TIER",
    )
    badge_codes = {f.code for f in linter.lint_spec(with_badge).findings}
    assert "ZERO_TEXT_AMBIGUOUS_TOPIC" not in badge_codes
    assert "BADGE_WORD_COUNT" not in badge_codes

    long_badge = _make_spec(badge_text="FREE MONTHLY LIMITED API ACCESS")
    long_codes = {f.code for f in linter.lint_spec(long_badge).findings}
    assert "BADGE_WORD_COUNT" in long_codes


def test_word_counts_and_stemming_edge_cases():
    assert linter._copy_words("€2,499.99 — It’s 50% 🔥") == ["2,499.99", "It’s", "50"]
    assert linter._copy_words("A,B:C") == ["A", "B", "C"]
    assert linter.compute_overlap("Classes, running, stories, fixes, coding", "class run story fix code")[0] == 1
    assert linter.tokenize_normalized("glass status crisis news 2025") == {"glass", "status", "crisis", "news", "2025"}
    assert linter.compute_overlap("café", "cafe\u0301")[0] == 1
    assert linter.compute_overlap("class", "clas")[0] == 0


def test_zero_text_topics_and_emotion_boundaries():
    for topic in ["APIs", "open source", "plug-ins", "how-to", "installation", "set up"]:
        assert linter._AMBIGUOUS_ZERO_TEXT_RE.search(topic)
    for topic in ["free diving", "airport terminal", "board game tokens", "rapid transit", "prompt rescue"]:
        assert not linter._AMBIGUOUS_ZERO_TEXT_RE.search(topic)
    report = linter.lint_spec(_make_spec(dominant_emotion="fear AND trust"))
    assert "DOMINANT_EMOTION_COUNT" in {f.code for f in report.findings}


def test_macro_and_micro_have_different_diversity_checks():
    variants = [_make_spec(angle="result", template=tpl).to_dict() for tpl in ["before-after", "pause-play", "reaction-direct"]]
    macro = models.BundleSpec.from_dict({"variants": variants})
    assert "AB_CONCEPT_ALTERNATIVE" in {f.code for f in linter.lint_bundle(macro).findings}
    micro = models.BundleSpec.from_dict({**macro.to_dict(), "phase": "micro"})
    assert micro.to_dict()["phase"] == "micro"
    assert linter.lint_bundle(micro).status == "pass"
    micro.variants[1].angle = "mistake"
    assert "AB_MICRO_ANGLE_DRIFT" in {f.code for f in linter.lint_bundle(micro).findings}


def test_competing_copy_warns_without_forcing_text_on_tutorials():
    busy = _make_spec(badge_text="LIMITED", subtext="SEE HOW")
    assert "COMPETING_COPY" in {f.code for f in linter.lint_spec(busy).findings}
    visual = _make_spec(title="How I Automated This Setup", topic="API", text="", no_text=True)
    assert "ZERO_TEXT_AMBIGUOUS_TOPIC" not in {f.code for f in linter.lint_spec(visual).findings}


def test_repeated_quota_labels_detected_even_without_a_badge():
    for copy in ("REAL CAP", "Quota cap", "Hit\nLimit", "usage-limit", "LIMIT REACHED"):
        report = linter.lint_spec(_make_spec(subtext=copy))
        assert "STATUS_COPY" in {f.code for f in report.findings}
    for copy in ("FREE KEY", "CAPTAIN", "TAKE THE LEAD", "NO WAY"):
        assert not linter.copy_metrics(copy)[1]


def test_status_variants_and_near_misses():
    for label in ["CAPPED", "CAP REACHED", "Rate-limited", "PAUSED", "10 credits left", "Usage resets daily"]:
        assert linter.copy_metrics(label)[1], label
    for line in ["BASEBALL CAP", "Opening credits", "LIMITLESS", "FRAME RATE", "A captain paused midflight"]:
        assert not linter.copy_metrics(line)[1], line
