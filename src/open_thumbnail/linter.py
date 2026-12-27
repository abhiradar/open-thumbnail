"""Concept linting against YouTube thumbnail psychology rules, zero-text support, and optional brand kit."""

from __future__ import annotations

import math
import re
import unicodedata

from open_thumbnail.colors import hex_to_rgb
from open_thumbnail.models import BundleSpec, ChannelProfile, Finding, LintReport, ThumbnailSpec

STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "but",
        "by",
        "for",
        "from",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "me",
        "my",
        "of",
        "on",
        "or",
        "our",
        "so",
        "that",
        "the",
        "their",
        "this",
        "to",
        "up",
        "us",
        "was",
        "we",
        "what",
        "when",
        "who",
        "why",
        "with",
        "you",
        "your",
    }
)

TOP_HALF_ZONES = frozenset({"top", "top-left", "top-center", "top-right", "upper-left", "upper-right"})
BADGE_RISK_ZONES = frozenset({"bottom-right", "lower-right", "corner-br"})
VALID_EMOTIONS = frozenset(
    {
        "curiosity",
        "fear",
        "surprise",
        "desire",
        "excitement",
        "empathy",
        "frustration",
        "disappointment",
        "trust",
        "tension",
        "awe",
        "urgency",
    }
)
VALID_TRIGGERS = frozenset(
    {"face", "contrast", "pattern-interrupt", "risk", "threat", "loss", "reward", "desire", "familiarity", "stakes"}
)

_HOOK_SIGNAL_RE = re.compile(
    r"(\d|[?!]|\b(?:mistake|mistakes|wrong|kill|killing|stop|never|don't|dont|why|how|secret|truth|real|worst|best|vs\.?|versus|before|after|fixed|fix|made|built|tested|tried|bought|lost|broke|illegal|wait|actually|ruin|costing|cheat|hack|crash|win|won|first|last|only|hidden|nobody|everyone|quit|failed|changed|saved)\b)",
    flags=re.IGNORECASE,
)
_FLAT_TITLE_PREFIX_RE = re.compile(
    r"^(?:my video(?: about)?|video about|update|vlog\b|episode\s*\d*|part\s*\d*|introduction to|intro to|overview of|basics of)\b",
    flags=re.IGNORECASE,
)
_AMBIGUOUS_ZERO_TEXT_RE = re.compile(
    r"\b(?:tutorials?|guides?|walkthroughs?|how[-\s]+to|set[-\s]?up|install(?:ing|ation)?|"
    r"configur(?:e|ing|ation)|apis?|cli|sdks?|plug[- ]?ins?|mcp|free[-\s]+tier|"
    r"(?:api|access|auth|ai)\s+tokens?|workflows?|prompt\s+engineering|"
    r"(?:browser|editor)\s+extensions?|software|frameworks?|coding|developers?|open[-\s]?source)\b",
    flags=re.IGNORECASE,
)
_STATUS_COPY_RE = re.compile(
    r"\b(?:quota(?:s)?|(?:real|usage|rate|daily|monthly|token|hard|soft)\s+caps?|"
    r"(?:hit|reached|exceeded|usage|rate|daily|monthly|token)\s+(?:the\s+)?limits?|"
    r"(?:limit|cap)\s+(?:reached|exceeded)|limited\s+(?:keys?|access|usage)|terms apply|"
    r"capped|rate\s+limited|usage\s+resets?|(?:credits?|requests?|tokens?)\s+(?:left|remaining))\b"
    r"|^paused$",
    re.IGNORECASE,
)
_COPY_WORD_RE = re.compile(r"[^\W_]+(?:['’][^\W_]+|(?<=\d)[.,:]\d+)*")


def _copy_words(text: str) -> list[str]:
    return _COPY_WORD_RE.findall(unicodedata.normalize("NFC", text))


def copy_metrics(text: str) -> tuple[int, bool]:
    """Count textual copy and flag English quota labels, including split lines."""
    words = _copy_words(text)
    return len(words), bool(_STATUS_COPY_RE.search(" ".join(words)))


def _strip_suffix(word: str) -> str:
    """Conservative English inflections only. Keep acronyms, numbers and short roots intact."""
    if word in {"using", "used"}:
        return "use"
    if len(word) <= 3 or not word.isascii() or not word.isalpha():
        return word
    if word.endswith(("ss", "us", "is", "news", "series", "species", "eed")):
        return word
    if word.endswith(("ies", "ied")) and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "sses", "xes", "zzes")):
        return word[:-2]
    if word.endswith("s"):
        return word[:-1]
    for suffix in ("ing", "ed"):
        if word.endswith(suffix) and len(word) >= len(suffix) + 3:
            stem = word[:-len(suffix)]
            if stem[-1] == stem[-2] and stem[-1] in "bdgmnprt":
                return stem[:-1]
            if stem in {"hous", "mak", "tak", "lov", "liv", "mistak", "guid", "chang",
                        "tim", "cod", "sav", "mov", "writ", "creat", "charg", "shar"}:
                return stem + "e"
            return stem
    return word


def tokenize_normalized(text: str) -> set[str]:
    """Normalize Unicode text into non-stopword stem tokens (preserving numbers & accents)."""
    lowered = unicodedata.normalize("NFC", text).lower().replace("’", "'")
    lowered = re.sub(r"\b(?:don|doesn|didn|won|wouldn|couldn|shouldn|can|isn|aren|wasn|weren)'t\b", " ", lowered)
    lowered = re.sub(r"'s\b|'(?:re|ve|ll|d|m)\b", "", lowered)
    raw_tokens = re.findall(r"[^\W_]+", lowered, flags=re.UNICODE)
    tokens: set[str] = set()
    for tok in raw_tokens:
        if tok in STOPWORDS:
            continue
        if len(tok) == 1 and not tok.isdigit():
            continue
        tokens.add(_strip_suffix(tok))
    return tokens


def compute_overlap(title: str, thumb_text: str) -> tuple[float, list[str]]:
    """Return (overlap_ratio, sorted shared tokens). Ratio measures thumbnail token coverage."""
    title_tokens = tokenize_normalized(title)
    thumb_tokens = tokenize_normalized(thumb_text)
    if not title_tokens or not thumb_tokens:
        return 0.0, []
    shared = sorted(title_tokens & thumb_tokens)
    coverage = len(shared) / len(thumb_tokens)
    return coverage, shared


def _color_distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _suggest_trimmed_copy(text: str) -> str:
    """Produce a concrete 2–3 word draft trimmed from overlong thumbnail copy."""
    raw_words = _copy_words(text)
    kept = [w.upper() for w in raw_words if w.lower() not in STOPWORDS]
    if len(kept) < 2:
        kept = [w.upper() for w in raw_words]
    return " ".join(kept[:3]) if kept else "FIX THIS"


def _suggest_non_overlapping_copy(title: str, text: str, shared: list[str]) -> list[str]:
    """Generate concrete non-overlapping thumbnail text rewrites to turn 1+1=1 into 1+1=3."""
    shared_set = set(shared)
    unique_thumb = [
        w.upper()
        for w in _copy_words(text)
        if _strip_suffix(w.lower()) not in shared_set and w.lower() not in STOPWORDS
    ]
    suggestions: list[str] = []
    if unique_thumb:
        suggestions.append(" ".join(unique_thumb[:3]))
    for preset in ("WAIT... WHAT?", "WRONG MOVE", "HUGE MISTAKE", "(or go zero-text)"):
        if preset not in suggestions:
            suggestions.append(preset)
        if len(suggestions) >= 3:
            break
    return suggestions


def _is_weak_title(title: str) -> bool:
    cleaned = title.strip()
    if not cleaned:
        return False
    if _FLAT_TITLE_PREFIX_RE.match(cleaned) and not _HOOK_SIGNAL_RE.search(cleaned):
        return True
    words = _copy_words(cleaned)
    if len(words) <= 2 and not _HOOK_SIGNAL_RE.search(cleaned):
        return True
    if not _HOOK_SIGNAL_RE.search(cleaned) and re.search(r"\b(?:tutorial|guide|walkthrough|review|demo|basics|tips)\b", cleaned, re.I):
        return True
    return False


def suggest_title_reframes(topic: str, title: str) -> list[str]:
    """Generate 5 packaging reframe prompts turning neutral topics into curiosity/stakes titles."""
    subject = " ".join((title or topic or "this topic").split()).rstrip(".!?")
    if len(subject.split()) > 4 or re.match(r"^(why|how|what|when|who|where|can|should|does)\b", subject, re.I):
        lead = subject
    else:
        lead = f"A Practical Guide to {subject}"
    return [
        f"{lead} — The mistake to avoid",
        f"{lead} — What beginners miss",
        f"{lead} — What to check first",
        f"{lead} — [demonstrated method] in [verified timeframe]",
        f"{lead} — [observed result] and what caused it",
    ]


def suggest_ab_variants(spec: ThumbnailSpec) -> list[dict[str, str]]:
    """Propose 3 A/B test slots enforcing at least 1 concept-level alternative."""
    base_template = spec.template or "action-consequence"
    alt_template = "before-after" if base_template != "before-after" else "minimalist-shocker"
    return [
        {
            "id": "variant_a",
            "variation_type": "primary",
            "template": base_template,
            "hypothesis": f"Lead with dominant emotion '{spec.dominant_emotion}' and concise hook text '{spec.text or '(zero-text visual)'}'.",
        },
        {
            "id": "variant_b",
            "variation_type": "concept",
            "template": base_template,
            "hypothesis": "Freeze the decision just before the reveal. What will happen next?",
        },
        {
            "id": "variant_c",
            "variation_type": "concept",
            "template": alt_template,
            "hypothesis": "Show an unexpected contrast in one frame. What changed between the two states?",
        },
    ]


def _check_brand_consistency(spec: ThumbnailSpec, profile: ChannelProfile) -> list[Finding]:
    """Emit non-blocking brand-consistency notes against ChannelProfile (channel.json)."""
    notes: list[Finding] = []
    if profile.palette:
        pal_rgbs = [rgb for c in profile.palette if (rgb := hex_to_rgb(c)) is not None]
        if pal_rgbs:
            spec_accent = hex_to_rgb(spec.accent_color)
            if spec_accent is not None and min(_color_distance(spec_accent, p) for p in pal_rgbs) > 52.0:
                notes.append(
                    Finding(
                        code="BRAND_PALETTE_DRIFT",
                        severity="warn",
                        message=(
                            f"Accent color {spec.accent_color.upper()} drifts from channel '{profile.name}' "
                            f"palette ({', '.join(profile.palette[:5])}). Non-blocking — fine if intentional."
                        ),
                        fix=f"Consider reusing a brand accent from {', '.join(profile.palette[:4])} for feed recognition.",
                    )
                )

    expected_display = (profile.font_pairing or {}).get("display", "").strip()
    if not spec.no_text and expected_display and spec.font_display.strip().lower() != expected_display.lower():
        notes.append(
            Finding(
                code="BRAND_FONT_DRIFT",
                severity="warn",
                message=(
                    f"Display font '{spec.font_display}' differs from channel '{profile.name}' "
                    f"pairing ('{expected_display}'). Non-blocking note."
                ),
                fix=f"Switch font_display to '{expected_display}' if maintaining series consistency.",
            )
        )
    return notes


def _status_and_score(findings: list[Finding]) -> tuple[str, int]:
    score = 100
    has_fail = False
    has_warn = False
    for f in findings:
        if f.severity == "fail":
            has_fail = True
            score -= 22
        elif f.severity == "warn":
            has_warn = True
            score -= 3 if f.code.startswith("BRAND_") else 10
    score = max(0, min(100, score))
    status = "fail" if has_fail else ("warn" if has_warn else "pass")
    return status, score


def lint_spec(
    spec: ThumbnailSpec,
    *,
    channel_profile: ChannelProfile | None = None,
) -> LintReport:
    """Validate a single thumbnail + title concept spec against psychology, layout, and optional brand rules."""
    findings: list[Finding] = []

    # 1. Text word & line caps (<= 5 words, <= 2 lines). Zero-text thumbnails are explicitly allowed!
    text_clean = spec.text.strip()
    if text_clean:
        lines = [ln.strip() for ln in text_clean.splitlines() if ln.strip()]
        words = _copy_words(text_clean)
        if len(words) > 5:
            trimmed = _suggest_trimmed_copy(text_clean)
            findings.append(
                Finding(
                    code="TEXT_WORD_COUNT",
                    severity="fail",
                    message=f"Thumbnail text has {len(words)} words (limit: ≤5 words for single-glance reading).",
                    fix=f"Try cutting to 2–3 words, e.g. '{trimmed}' (or let the image speak with zero text).",
                )
            )
        if len(lines) > 2:
            findings.append(
                Finding(
                    code="TEXT_LINE_COUNT",
                    severity="fail",
                    message=f"Thumbnail text spans {len(lines)} lines (limit: ≤2 lines).",
                    fix=f"Condense into 1–2 stacked display lines (e.g. '{_suggest_trimmed_copy(text_clean)}').",
                )
            )
    else:
        context_text = f"{spec.title} {spec.topic}".strip()
        if not spec.no_text and not spec.badge_text.strip() and context_text and _AMBIGUOUS_ZERO_TEXT_RE.search(context_text):
            findings.append(
                Finding(
                    code="ZERO_TEXT_AMBIGUOUS_TOPIC",
                    severity="warn",
                    message=(
                        "Zero-text concept on a tool/tutorial/abstract topic may leave scrolling viewers "
                        "unsure what the video covers without a title."
                    ),
                    fix=(
                        "Enlarge the result or show a surprising detail. If words help, try one short hook."
                    ),
                )
            )

    badge_clean = spec.badge_text.strip()
    if badge_clean:
        badge_words = _copy_words(badge_clean)
        if len(badge_words) > 3:
            findings.append(
                Finding(
                    code="BADGE_WORD_COUNT",
                    severity="warn",
                    message=f"Value/status badge has {len(badge_words)} words (recommended: ≤3 words).",
                    fix="Try removing the badge. Keep a short label only if the image needs it.",
                )
            )

    visible_copy = [text_clean, spec.subtext, badge_clean, spec.callout_text, *spec.diagram_steps]
    if any(copy_metrics(line)[1] for line in visible_copy):
        findings.append(Finding(
            code="STATUS_COPY", severity="warn",
            message="Usage details compete with the main hook.",
            fix="Remove the status label. If a condition changes the promise, rewrite the hook to stand on its own.",
        ))
    if text_clean and sum(bool(v.strip()) for v in (spec.subtext, spec.badge_text, spec.callout_text)) >= 2:
        findings.append(Finding(
            code="COMPETING_COPY", severity="warn",
            message="Multiple secondary captions compete with the main hook.",
            fix="Try the headline alone. Let the title and opening explain how it works.",
        ))

    # 2. Informational asymmetry (1 + 1 = 3, never 1 + 1 = 1)
    overlap_ratio, shared = compute_overlap(spec.title, spec.text)
    if spec.title.strip() and text_clean and overlap_ratio >= 0.45:
        rewrites = _suggest_non_overlapping_copy(spec.title, text_clean, shared)
        findings.append(
            Finding(
                code="TITLE_TEXT_OVERLAP",
                severity="fail" if overlap_ratio >= 0.65 else "warn",
                message=(
                    f"Thumbnail text repeats the title ({overlap_ratio:.0%} overlap; "
                    f"shared stems: {', '.join(shared)}). Avoid 1+1=1 duplication."
                ),
                fix=f"Drop repeated words and test an emotional/contrast complement such as: {', '.join(repr(r) for r in rewrites)}.",
            )
        )

    # 3. Exactly 1 dominant emotion
    emotions = [e.strip().lower() for e in re.split(r"[,/;&]+|\band\b", spec.dominant_emotion, flags=re.I) if e.strip()]
    if len(emotions) != 1:
        findings.append(
            Finding(
                code="DOMINANT_EMOTION_COUNT",
                severity="fail",
                message=f"Specify exactly 1 dominant emotion (got {len(emotions)}: {spec.dominant_emotion!r}).",
                fix="Pick a single flavor (e.g. curiosity, fear, desire, surprise, tension) so signals don't cancel out.",
            )
        )
    elif emotions[0] not in VALID_EMOTIONS:
        findings.append(
            Finding(
                code="DOMINANT_EMOTION_UNKNOWN",
                severity="warn",
                message=f"Unrecognized dominant emotion '{emotions[0]}'.",
                fix=f"Use a standard emotion such as: {', '.join(sorted(VALID_EMOTIONS))}.",
            )
        )

    # 4. 1-2 emotional triggers max
    triggers = [t.strip().lower() for t in spec.emotional_triggers if t.strip()]
    if len(triggers) > 2:
        findings.append(
            Finding(
                code="EMOTIONAL_TRIGGERS_CAP",
                severity="fail",
                message=f"Too many emotional triggers ({len(triggers)} > 2): {', '.join(triggers)}.",
                fix="Keep 1 primary trigger + at most 1 supporting trigger (e.g. face + risk).",
            )
        )
    elif len(triggers) == 0:
        findings.append(
            Finding(
                code="EMOTIONAL_TRIGGERS_EMPTY",
                severity="warn",
                message="No emotional trigger declared.",
                fix="Declare 1-2 triggers (face, contrast, pattern-interrupt, risk, reward).",
            )
        )

    # 5. <= 3 focal points
    focals = [fp.strip() for fp in spec.focal_points if fp.strip()]
    if len(focals) > 3:
        findings.append(
            Finding(
                code="FOCAL_POINTS_CAP",
                severity="fail",
                message=f"Too many focal points ({len(focals)} > 3): {', '.join(focals)}.",
                fix="Trim supporting elements so the eye locks onto 1-2 (max 3) anchors.",
            )
        )
    elif len(focals) == 0:
        findings.append(
            Finding(
                code="FOCAL_POINTS_EMPTY",
                severity="warn",
                message="No focal points declared.",
                fix="Name the main character/focal point plus optional supporting anchor.",
            )
        )

    # 6. Duration badge safe zone & TV top-50% check
    zone = spec.text_zone.strip().lower()
    if (text_clean and zone in BADGE_RISK_ZONES) or not spec.badge_safe:
        findings.append(
            Finding(
                code="DURATION_BADGE_ZONE",
                severity="fail",
                message=f"Text zone '{spec.text_zone}' collides with YouTube's bottom-right duration badge.",
                fix="Move hook copy to top-left, top-center, or upper-right safe zone.",
            )
        )
    if text_clean and zone not in TOP_HALF_ZONES and spec.tv_viewer_share >= 0.10:
        findings.append(
            Finding(
                code="TV_TOP_HALF_TEXT",
                severity="warn",
                message=f"Text zone '{spec.text_zone}' sits outside the top 50% visible on YouTube TV rows.",
                fix="Place headline copy in the top half so TV viewers see the hook before scrolling down.",
            )
        )

    # 7. Title presence & weak/flat title coaching
    reframes = suggest_title_reframes(spec.topic, spec.title)
    if not spec.title.strip():
        findings.append(
            Finding(
                code="TITLE_MISSING",
                severity="warn",
                message="No paired title provided; cannot verify 1+1=3 informational asymmetry.",
                fix="Add the draft video title to test complementarity.",
            )
        )
    elif _is_weak_title(spec.title):
        findings.append(
            Finding(
                code="TITLE_WEAK_HOOK",
                severity="warn",
                message=f"Title '{spec.title}' reads like a flat topic label without curiosity, stakes, or specificity.",
                fix=f"Reframe with tension/stakes, e.g. '{reframes[0]}' or '{reframes[2]}'.",
            )
        )

    # 8. Optional non-blocking brand consistency notes
    if channel_profile is not None:
        findings.extend(_check_brand_consistency(spec, channel_profile))

    status, score = _status_and_score(findings)
    return LintReport(
        status=status,
        score=score,
        findings=findings,
        overlap_ratio=overlap_ratio,
        overlap_tokens=shared,
        title_reframes=reframes,
        ab_suggestions=suggest_ab_variants(spec),
    )


def lint_bundle(
    bundle: BundleSpec,
    *,
    channel_profile: ChannelProfile | None = None,
) -> LintReport:
    """Check declared story angles separately for concept and refinement tests."""
    if len(bundle.variants) == 1:
        return lint_spec(bundle.variants[0], channel_profile=channel_profile)

    all_findings: list[Finding] = []
    max_overlap = 0.0
    shared_all: set[str] = set()

    if len(bundle.variants) < 3:
        all_findings.append(
            Finding(
                code="AB_VARIANT_COUNT",
                severity="warn",
                message=f"Bundle has {len(bundle.variants)} variant(s); aim for 3 for YouTube Test & Compare.",
                fix="Supply three alternatives appropriate to the current testing phase.",
            )
        )

    angles: set[str] = set()
    for variant in bundle.variants:
        if variant.angle.strip():
            angles.add(variant.angle.strip().lower())

        rep = lint_spec(variant, channel_profile=channel_profile)
        if rep.overlap_ratio > max_overlap:
            max_overlap = rep.overlap_ratio
        shared_all.update(rep.overlap_tokens)
        for f in rep.findings:
            all_findings.append(
                Finding(
                    code=f.code,
                    severity=f.severity,
                    message=f"[{variant.id}] {f.message}",
                    fix=f.fix,
                )
            )

    if bundle.phase == "micro" and len(angles) > 1:
        all_findings.append(Finding(
            code="AB_MICRO_ANGLE_DRIFT", severity="warn",
            message="A refinement test changes the story angle.",
            fix="Keep the premise fixed and change one visible detail per variant.",
        ))
    if bundle.phase == "macro" and len(angles) < 2:
        all_findings.append(
            Finding(
                code="AB_CONCEPT_ALTERNATIVE",
                severity="fail",
                message="Bundle needs two distinct declared story angles for a concept test.",
                fix="Set different angle values for different stories, or use phase=micro for refinements.",
            )
        )

    first = bundle.variants[0] if bundle.variants else ThumbnailSpec(title="", topic=bundle.name)
    status, score = _status_and_score(all_findings)
    suggestions = suggest_ab_variants(first)
    if bundle.phase == "micro":
        for suggestion, change in zip(suggestions[1:], ("headline wording", "subject crop"), strict=True):
            suggestion.update(
                variation_type="design", template=first.template,
                hypothesis=f"Change only the {change} while keeping the premise and title fixed.",
            )
    return LintReport(
        status=status,
        score=score,
        findings=all_findings,
        overlap_ratio=max_overlap,
        overlap_tokens=sorted(shared_all),
        title_reframes=suggest_title_reframes(first.topic, first.title),
        ab_suggestions=suggestions,
    )
