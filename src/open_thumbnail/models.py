"""Typed specs, findings, and JSON loaders for open-thumbnail."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

SCORE_MEANING = "Deterministic rule-compliance heuristic only — NOT a CTR prediction."


@dataclass
class Finding:
    code: str
    severity: str  # "pass" | "warn" | "fail"
    message: str
    fix: str = ""

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class ThumbnailSpec:
    title: str
    topic: str = ""
    template: str = "action-consequence"
    dominant_emotion: str = "curiosity"
    emotional_triggers: list[str] = field(default_factory=list)
    focal_points: list[str] = field(default_factory=list)
    text: str = ""
    subtext: str = ""
    badge_text: str = ""
    text_zone: str = "top-left"
    badge_safe: bool = True
    promise: str = ""
    first_30s_payoff: str = ""
    variation_type: str = "primary"  # "primary" | "design" | "concept"
    angle: str = ""
    id: str = "variant_a"
    image: str = ""
    subject_image: str = ""
    background_image: str = ""
    before_image: str = ""
    after_image: str = ""
    before_label: str = "BEFORE"
    after_label: str = "AFTER"
    diagram_steps: list[str] = field(default_factory=list)
    callout_author: str = ""
    callout_text: str = ""
    callout_meta: str = ""
    accent_color: str = "#FF5232"
    accent_secondary: str = "#00D1FF"
    bg_color: str = "#0B1220"
    font_display: str = "Barlow Condensed"
    tv_viewer_share: float = 0.25
    html_path: str = ""
    text_variations: list[str] = field(default_factory=list)
    no_text: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.no_text, bool):
            raise ValueError("no_text must be true or false.")
        if self.no_text and any(
            value.strip() for value in (self.text, self.subtext, self.badge_text, self.callout_text, *self.diagram_steps)
        ):
            raise ValueError("Remove headline, badge, subtext, callout and diagram copy when no_text is true.")

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ThumbnailSpec:
        known = {f for f in cls.__dataclass_fields__}
        filtered = {k: v for k, v in raw.items() if k in known}
        if "text_variations" in filtered and filtered["text_variations"] is None:
            filtered["text_variations"] = []
        return cls(**filtered)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BundleSpec:
    name: str
    variants: list[ThumbnailSpec]
    first_30s_payoff: str = ""
    promise: str = ""
    notes: str = ""
    text_variations: list[str] = field(default_factory=list)
    phase: str = "macro"

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> BundleSpec:
        phase = str(raw.get("phase", "macro")).strip().lower()
        if phase not in {"macro", "micro"}:
            raise ValueError("Bundle phase must be macro or micro.")
        variants_raw = raw.get("variants") or []
        variants = [ThumbnailSpec.from_dict(v) for v in variants_raw]
        tv_raw = raw.get("text_variations") or []
        return cls(
            name=str(raw.get("name", "thumbnail-bundle")),
            variants=variants,
            phase=phase,
            first_30s_payoff=str(raw.get("first_30s_payoff", "")),
            promise=str(raw.get("promise", "")),
            notes=str(raw.get("notes", "")),
            text_variations=[str(x) for x in tv_raw if str(x).strip()],
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "first_30s_payoff": self.first_30s_payoff,
            "promise": self.promise,
            "notes": self.notes,
            "text_variations": list(self.text_variations),
            "phase": self.phase,
            "variants": [v.to_dict() for v in self.variants],
        }


@dataclass
class ChannelProfile:
    name: str
    niche: str = ""
    palette: list[str] = field(default_factory=list)
    font_pairing: dict[str, str] = field(default_factory=dict)
    tone: str = ""
    recurring_motifs: list[str] = field(default_factory=list)
    pose_library_path: str = ""
    audience_level: str = ""
    outlier_learnings: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ChannelProfile:
        known = {f for f in cls.__dataclass_fields__}
        filtered = {k: v for k, v in raw.items() if k in known}
        return cls(**filtered)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StyleProfile:
    sources: list[str] = field(default_factory=list)
    dominant_palette: list[str] = field(default_factory=list)
    luminance_mood: str = ""
    edge_density_range: list[float] = field(default_factory=list)
    top_half_saliency_avg: float = 0.0
    color_harmony_modes: list[str] = field(default_factory=list)
    aspect_ratios: list[float] = field(default_factory=list)
    composition_notes: str = ""
    typography_notes: str = ""
    hierarchy_notes: str = ""
    lighting_notes: str = ""
    storytelling_mechanisms: list[str] = field(default_factory=list)
    transferable_rules: list[str] = field(default_factory=list)
    vision_interpretation_required: bool = True

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> StyleProfile:
        known = {f for f in cls.__dataclass_fields__}
        filtered = {k: v for k, v in raw.items() if k in known}
        return cls(**filtered)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class HookBrief:
    summary: str = ""
    why_care: str = ""
    audience: str = ""
    strongest_visual_moment: str = ""
    promise: str = ""
    emotional_moments: list[str] = field(default_factory=list)
    target_emotion: str = "curiosity"
    credibility_cues: list[str] = field(default_factory=list)
    title_reveals: list[str] = field(default_factory=list)
    thumbnail_withholds: list[str] = field(default_factory=list)
    hook_candidates: list[dict[str, Any]] = field(default_factory=list)
    disclaimer: str = (
        "Starter structural extraction only — review with full script context and Creative Director judgment."
    )

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> HookBrief:
        known = {f for f in cls.__dataclass_fields__}
        filtered = {k: v for k, v in raw.items() if k in known}
        return cls(**filtered)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LintReport:
    status: str  # "pass" | "warn" | "fail"
    score: int
    findings: list[Finding]
    overlap_ratio: float
    overlap_tokens: list[str]
    title_reframes: list[str]
    ab_suggestions: list[dict[str, str]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "score": self.score,
            "score_meaning": SCORE_MEANING,
            "findings": [f.to_dict() for f in self.findings],
            "overlap_ratio": round(self.overlap_ratio, 3),
            "overlap_tokens": self.overlap_tokens,
            "title_reframes": self.title_reframes,
            "ab_suggestions": self.ab_suggestions,
        }


def load_spec(path: Path) -> ThumbnailSpec:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in spec file: {path}")
    return ThumbnailSpec.from_dict(data)


def load_bundle(path: Path) -> BundleSpec:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in bundle file: {path}")
    return BundleSpec.from_dict(data)
