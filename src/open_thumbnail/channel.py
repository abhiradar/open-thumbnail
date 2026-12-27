"""Channel brand kit, reference thumbnail style analysis, and starter script hook extraction."""

from __future__ import annotations

import json
import math
import re
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from open_thumbnail import auditor, linter
from open_thumbnail.colors import hex_to_rgb
from open_thumbnail.models import ChannelProfile, HookBrief, StyleProfile

_CREDIBILITY_RE = re.compile(
    r"(\$\s?\d|\d+\s?%|\b\d+\s+(?:days?|hours?|mins?|minutes?|weeks?|months?|years?|times?|x|views?|subscribers?|tests?|steps?|mistakes?)\b"
    r"|\b(?:tested|built|measured|analyzed|benchmarked|spent|lost|earned|proven|data|results?)\b)",
    flags=re.IGNORECASE,
)
_EMOTION_CUE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("fear", re.compile(r"\b(?:mistake|wrong|ruin|kill|destroy|danger|warning|never|stop|fail(?:ed|ure)?|lost|broke|costing|crash)\b", re.I)),
    ("tension", re.compile(r"\b(?:risk|trap|illegal|deadline|before|until|suddenly|fight|battle|vs\.?|versus|caught|almost)\b", re.I)),
    ("surprise", re.compile(r"\b(?:shocked|unexpected|actually|secret|truth|wait|impossible|turned out|reveal|hidden|finally)\b", re.I)),
    ("desire", re.compile(r"\b(?:fixed|upgrade|faster|simple|best|master|transform|before\s+and\s+after|saved|doubled|won)\b", re.I)),
    ("curiosity", re.compile(r"\b(?:why|how|what if|mystery|weird|strange|nobody|everyone|wonder)\b|\?", re.I)),
]
_VISUAL_CUE_RE = re.compile(
    r"\b(?:saw|show|shown|screen|camera|graph|chart|drop|spike|explode|broke|burned|red|glow|split|zoom|pause|face|desk|build|chess|board|engine|result|before|after)\b",
    flags=re.IGNORECASE,
)
_AUDIENCE_RE = re.compile(
    r"\b(beginners?|developers?|engineers?|creators?|designers?|filmmakers?|students?|gamers?|founders?|editors?|photographers?|youtubers?)\b",
    flags=re.IGNORECASE,
)


def init_channel_profile(
    name: str,
    *,
    niche: str = "",
    palette: list[str] | None = None,
    font_pairing: dict[str, str] | None = None,
    tone: str = "",
    recurring_motifs: list[str] | None = None,
    pose_library_path: str = "",
    audience_level: str = "",
    outlier_learnings: list[str] | None = None,
) -> ChannelProfile:
    """Create a typed ChannelProfile brand kit with clean defaults."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Channel name must not be empty.")
    return ChannelProfile(
        name=clean_name,
        niche=niche.strip(),
        palette=[c.strip().upper() for c in (palette or ["#0B1220", "#FF5232", "#00D1FF"]) if c.strip()],
        font_pairing=dict(font_pairing or {"display": "Barlow Condensed", "body": "Inter"}),
        tone=tone.strip(),
        recurring_motifs=[m.strip() for m in (recurring_motifs or []) if m.strip()],
        pose_library_path=pose_library_path.strip(),
        audience_level=audience_level.strip(),
        outlier_learnings=[o.strip() for o in (outlier_learnings or []) if o.strip()],
    )


def load_channel_profile(path: Path) -> ChannelProfile:
    """Load a ChannelProfile from channel.json."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Channel profile not found: {p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in channel profile: {p}")
    return ChannelProfile.from_dict(data)


def save_channel_profile(profile: ChannelProfile, path: Path) -> Path:
    """Persist a ChannelProfile as UTF-8 LF JSON."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(profile.to_dict(), indent=2) + "\n", encoding="utf-8", newline="\n")
    return p


def channel_results(profile: Path) -> list[dict]:
    """Read private viewer-test observations, kept apart from the portable brand kit."""
    path = profile.with_suffix(".results.json")
    if path.is_symlink():
        raise ValueError("Use a regular results file.")
    if not path.exists():
        return []
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not all(
        isinstance(r, dict) and isinstance(r.get("test_id"), str) and isinstance(r.get("angle"), str)
        and isinstance(r.get("watch_share"), (float, int)) and 0 <= r["watch_share"] <= 100
        and r.get("outcome") in ("winner", "lost", "inconclusive") for r in rows
    ):
        raise ValueError("Invalid channel results. Expected a list of recorded observations.")
    return rows


def record_result(
    profile: Path, *, test_id: str, angle: str, watch_share: float,
    outcome: str = "inconclusive", note: str = "",
) -> Path:
    """Append one observed result without inferring winners or changing the profile."""
    load_channel_profile(profile)
    path = profile.with_suffix(".results.json")
    test_id, angle = test_id.strip(), angle.strip()
    if not test_id or not angle or not 0 <= watch_share <= 100:
        raise ValueError("Supply a test ID, angle and watch time share between 0 and 100.")
    if outcome not in {"winner", "lost", "inconclusive"}:
        raise ValueError("Choose winner, lost or inconclusive.")
    lock = path.with_name(path.name + ".lock")
    lock.mkdir()
    temp = None
    try:
        rows = channel_results(profile)
        if any(r["test_id"].casefold() == test_id.casefold() and r["angle"].casefold() == angle.casefold()
               for r in rows):
            raise ValueError("This test and angle already have a result.")
        rows.append({"test_id": test_id, "angle": angle, "watch_share": watch_share,
                     "outcome": outcome, "note": note.strip()})
        with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as stream:
            temp = Path(stream.name)
            stream.write((json.dumps(rows, indent=2, allow_nan=False) + "\n").encode())
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
        lock.rmdir()
    return path


def color_spread(color: str) -> int:
    """Prefer a colorful swatch to the neutral background when picking an accent."""
    rgb = hex_to_rgb(color) or (0, 0, 0)
    return max(rgb) - min(rgb)


def _rgb_dist(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _extract_dominant_hex_palette(images: list[Image.Image], max_colors: int = 6) -> list[str]:
    """Aggregate median-cut palette clusters across 1–15 reference thumbnails."""
    weighted: list[tuple[tuple[int, int, int], int]] = []
    for im in images:
        small = im.convert("RGB").resize((160, 90), Image.Resampling.BILINEAR)
        quant = small.quantize(colors=6, method=Image.Quantize.MEDIANCUT)
        raw_pal = quant.getpalette() or []
        counts = quant.getcolors() or []
        for count, idx in counts:
            base = idx * 3
            if base + 2 < len(raw_pal):
                rgb = (int(raw_pal[base]), int(raw_pal[base + 1]), int(raw_pal[base + 2]))
                weighted.append((rgb, int(count)))

    weighted.sort(key=lambda item: item[1], reverse=True)
    merged: list[tuple[tuple[int, int, int], int]] = []
    for rgb, count in weighted:
        placed = False
        for i, (m_rgb, m_count) in enumerate(merged):
            if _rgb_dist(rgb, m_rgb) < 28.0:
                total = m_count + count
                avg = (
                    int(round((m_rgb[0] * m_count + rgb[0] * count) / total)),
                    int(round((m_rgb[1] * m_count + rgb[1] * count) / total)),
                    int(round((m_rgb[2] * m_count + rgb[2] * count) / total)),
                )
                merged[i] = (avg, total)
                placed = True
                break
        if not placed:
            merged.append((rgb, count))
    merged.sort(key=lambda item: item[1], reverse=True)
    return [f"#{r:02X}{g:02X}{b:02X}" for (r, g, b), _ in merged[:max_colors]]


def extract_style_profile_from_images(paths: list[Path]) -> StyleProfile:
    """Extract quantitative visual traits from 1–15 reference thumbnails (plus vision-review slots)."""
    if not paths:
        raise ValueError("Provide at least 1 reference thumbnail image (up to 15).")
    if len(paths) > 15:
        raise ValueError(f"Too many reference thumbnails ({len(paths)}); limit is 15.")

    resolved: list[Path] = []
    for index, raw in enumerate(paths, 1):
        p = Path(raw)
        if not p.is_file():
            raise FileNotFoundError(f"Reference {index} is missing or is not a file.")
        resolved.append(p)

    pil_images: list[Image.Image] = []
    mean_lums: list[float] = []
    edges: list[float] = []
    top_ratios: list[float] = []
    harmonies: set[str] = set()
    aspects: set[float] = set()

    for index, p in enumerate(resolved, 1):
        try:
            with Image.open(p) as im:
                rgb_im = im.convert("RGB")
        except (OSError, ValueError, Image.DecompressionBombError):
            raise ValueError(f"Reference {index} could not be decoded safely.") from None
        pil_images.append(rgb_im)
        w, h = rgb_im.size
        aspects.add(round(w / max(1, h), 3))
        arr = np.asarray(rgb_im, dtype=np.uint8)
        lum = 0.2126 * (arr[..., 0] / 255.0) + 0.7152 * (arr[..., 1] / 255.0) + 0.0722 * (arr[..., 2] / 255.0)
        mean_lums.append(float(np.mean(lum)))
        edges.append(auditor.compute_edge_density(arr))
        sal = auditor.compute_saliency_map(arr)
        total_sal = float(np.sum(sal))
        top_ratios.append(float(np.sum(sal[: h // 2, :]) / total_sal) if total_sal > 1e-6 else 0.5)
        harmony = auditor.classify_color_harmony(arr)
        harmonies.add(str(harmony["scheme"]))

    palette = _extract_dominant_hex_palette(pil_images, max_colors=6)
    avg_lum = float(np.mean(mean_lums))
    lum_spread = float(max(mean_lums) - min(mean_lums))
    if len(mean_lums) > 1 and lum_spread > 0.28:
        mood = "mixed"
    elif avg_lum < 0.34:
        mood = "dark"
    elif avg_lum > 0.62:
        mood = "bright"
    else:
        mood = "balanced"

    edge_min = round(min(edges), 4)
    edge_max = round(max(edges), 4)
    top_avg = round(float(np.mean(top_ratios)), 3)

    return StyleProfile(
        sources=[p.name for p in resolved],
        dominant_palette=palette,
        luminance_mood=mood,
        edge_density_range=[edge_min, edge_max],
        top_half_saliency_avg=top_avg,
        color_harmony_modes=sorted(harmonies),
        aspect_ratios=sorted(aspects),
        composition_notes=(
            f"Quantitative baseline: avg top-half saliency is {top_avg:.0%} across {len(resolved)} ref(s). "
            "Vision interpretation required to identify focal placement, framing, and negative-space rules."
        ),
        typography_notes=(
            "Vision interpretation required: record headline word count, weight/slant, placement zone, and scrim style."
        ),
        hierarchy_notes=(
            f"Quantitative baseline: edge density spans {edge_min:.1%}–{edge_max:.1%}. "
            "Vision interpretation required to document primary-to-secondary eye path."
        ),
        lighting_notes=(
            f"Quantitative baseline: luminance mood is '{mood}' (mean {avg_lum:.2f}). "
            "Vision interpretation required to note rim lights, shadows, and subject separation."
        ),
        storytelling_mechanisms=[],
        transferable_rules=[
            f"Match visual density roughly within {edge_min:.1%}–{edge_max:.1%} without cloning literal layouts.",
            f"Keep primary visual energy balanced toward top half (reference average: {top_avg:.0%}).",
        ],
        vision_interpretation_required=True,
    )


def _split_sentences(script_text: str) -> list[str]:
    normalized = re.sub(r"\r\n|\r", "\n", script_text)
    raw_chunks = re.split(r"(?<=[.!?])\s+|\n{2,}", normalized)
    cleaned: list[str] = []
    for chunk in raw_chunks:
        line = re.sub(r"\s+", " ", chunk).strip(" -*#\t")
        if line:
            cleaned.append(line)
    return cleaned


def _infer_emotion(sentences: list[str]) -> tuple[str, list[str]]:
    scores: dict[str, int] = {name: 0 for name, _ in _EMOTION_CUE_PATTERNS}
    emotional_moments: list[str] = []
    for sent in sentences:
        matched_any = False
        for name, pat in _EMOTION_CUE_PATTERNS:
            hits = len(pat.findall(sent))
            if hits:
                scores[name] += hits
                matched_any = True
        if matched_any or "!" in sent or "?" in sent:
            emotional_moments.append(sent)

    best_emotion = max(scores.items(), key=lambda kv: kv[1])[0]
    if scores[best_emotion] == 0:
        best_emotion = "curiosity"
    return best_emotion, emotional_moments[:5]


def starter_title(topic: str) -> str:
    """Preserve question and sentence topics without inventing a result or an audience."""
    clean = " ".join(topic.split())
    if not clean:
        raise ValueError("Provide a topic or a title.")
    if clean[-1] in ".!?" or re.match(
        r"^(?:why|how|who|what|when|where|which|can|could|do|does|did|is|are|was|will|should|i|we|\d+)\b",
        clean, re.I,
    ):
        return clean[0].upper() + clean[1:]
    if len(clean.split()) <= 4:
        return f"A Practical Guide to {clean}"
    return clean[0].upper() + clean[1:]


_UNSAFE_HINT_RE = re.compile(
    r"\b(?:never|no|not|cannot|\w+n['’]t|without|unlimited|withdrawn|revoked|"
    r"expired|discontinued|unavailable|rumou?red|supposedly|fake|maybe|might|used to)\b",
    re.I,
)
_USAGE_AMOUNT_RE = re.compile(r"\b\d[\d,.]*\s+(?:requests?|credits?|tokens?|calls?)\b", re.I)


def _hook_phrases(sentences: list[str], title_tokens: set[str]) -> list[str]:
    """Keep adjacent source words together. Never join alphabetically sorted stems."""
    fillers = {
        "after", "before", "almost", "during", "through", "over", "under", "then", "about",
        "cap", "caps", "quota", "quotas", "capped", "limit", "limits", "limited", "terms",
    }
    phrases = []
    candidates = []
    for sentence in sentences:
        # Keep conditions in the planning brief. Avoid turning a caveat or a negation
        # into a decontextualized caption.
        if _UNSAFE_HINT_RE.search(sentence) or sentence.rstrip().endswith("?"):
            continue
        # A payoff can precede a condition in the same sentence. Drop the
        # condition rather than offering its first two words as a headline.
        for clause in re.split(r"[,;]|\b(?:with|but|subject to)\b", sentence, flags=re.I):
            if linter.copy_metrics(clause)[1] or _USAGE_AMOUNT_RE.search(clause):
                continue
            candidates.append(clause)
    for sentence in candidates:
        for pair in re.finditer(r"(?u)(?=\b([^\W_]{3,})\s+([^\W_]{3,})\b)", sentence):
            words = pair.groups()
            if any(word.lower() in fillers or word.lower().endswith("ly") for word in words):
                continue
            phrase = " ".join(words)
            if len(linter.tokenize_normalized(phrase) - title_tokens) == 2:
                phrases.append(phrase.upper())
    return sorted(dict.fromkeys(phrases), key=lambda p: not p.startswith(("FREE ", "FIRST ", "LAST ", "HIDDEN ", "MISSING ")))


def extract_hook_brief_from_script(
    script_text: str,
    title: str = "",
    *,
    channel: ChannelProfile | None = None,
) -> HookBrief:
    """Deterministic starter HookBrief extracted from a script/outline (no heavy NLP/ML deps)."""
    sentences = _split_sentences(script_text)
    if not sentences and not title.strip():
        raise ValueError("Provide non-empty script text or a draft title to extract a HookBrief.")

    summary = " ".join(sentences[:2]) if sentences else title.strip()
    credibility_cues = [s for s in sentences if _CREDIBILITY_RE.search(s)][:5]
    target_emotion, emotional_moments = _infer_emotion(sentences)

    # Audience inference
    aud_match = _AUDIENCE_RE.search(script_text)
    if aud_match:
        audience = aud_match.group(1).lower()
    elif channel is not None and (channel.audience_level or channel.niche):
        audience = " ".join(x for x in (channel.audience_level, channel.niche) if x).strip()
    else:
        audience = "General curious viewers (specify exact persona during Creative Director review)"

    # Why care / promise / visual moment
    # Keep the conditions in the full brief, but prefer the payoff for the hook.
    focus = [s for s in sentences if not linter.copy_metrics(s)[1]] or sentences
    why_care = next((s for s in emotional_moments if s in focus), focus[0] if focus else title.strip())
    strongest_visual_moment = next((s for s in focus if _VISUAL_CUE_RE.search(s)), why_care)
    promise = next((s for s in credibility_cues if s in focus), focus[0] if focus else summary)

    # Title reveals vs thumbnail withholds (1+1=3 starter split)
    title_tokens = sorted(linter.tokenize_normalized(title)) if title.strip() else []
    title_set = set(title_tokens)
    withholds: list[str] = []
    for moment in emotional_moments + credibility_cues:
        moment_tokens = sorted(linter.tokenize_normalized(moment) - title_set)
        if moment_tokens:
            snippet = " ".join(moment.split()[:10]).rstrip(".,;:")
            if snippet not in withholds:
                withholds.append(snippet)
        if len(withholds) >= 4:
            break

    # 3 distinct starter concept candidates
    phrases = _hook_phrases(sentences, title_set)
    paired_title = title.strip() or summary[:70]
    candidates = [
        {
            "id": "concept_a",
            "variation_type": "primary",
            "angle": "payoff-first",
            "emotion": target_emotion,
            "thumbnail_hook_hint": phrases[0] if phrases else "",
            "visual_direction": strongest_visual_moment or "Show the most desirable visible result.",
            "viewer_question": "How did they get that result?",
            "title_pair_idea": paired_title,
        },
        {
            "id": "concept_b",
            "variation_type": "concept",
            "angle": "unresolved-moment",
            "emotion": "tension",
            "thumbnail_hook_hint": phrases[1] if len(phrases) > 1 else "",
            "visual_direction": "Freeze the decisive action one beat before the outcome. Leave the answer for the video.",
            "viewer_question": "What happens next?",
            "title_pair_idea": paired_title,
        },
        {
            "id": "concept_c",
            "variation_type": "concept",
            "angle": "unexpected-contrast",
            "emotion": "surprise",
            "thumbnail_hook_hint": "",
            "visual_direction": "Isolate the one surprising difference in a matched comparison. Try it without words.",
            "viewer_question": "Why are these so different?",
            "title_pair_idea": paired_title,
        },
    ]

    return HookBrief(
        summary=summary,
        why_care=why_care,
        audience=audience,
        strongest_visual_moment=strongest_visual_moment,
        promise=promise,
        emotional_moments=emotional_moments,
        target_emotion=target_emotion,
        credibility_cues=credibility_cues,
        title_reveals=title_tokens,
        thumbnail_withholds=withholds,
        hook_candidates=candidates,
    )
