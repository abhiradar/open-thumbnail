from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"
TRANSCRIPTS_PATH = ROOT / "transcripts.md"


def _parse_frontmatter(md_text: str) -> dict[str, str]:
    start, metadata, body = md_text.split("---\n", 2)
    assert start == "" and body.strip()
    return yaml.safe_load(metadata)


def _strip_fenced_code_blocks(md_text: str) -> str:
    return re.sub(r"```.*?```", "", md_text, flags=re.DOTALL)


def _normalize_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def test_skill_frontmatter_and_picker_metadata():
    labels = {"thumbnail": "Thumbnail", "open-thumbnail": "Studio"}
    entries = {p.relative_to(SKILLS_DIR).as_posix() for p in SKILLS_DIR.rglob("SKILL.md")}
    assert entries == {f"{name}/SKILL.md" for name in labels}
    for name, label in labels.items():
        folder = SKILLS_DIR / name
        fm = _parse_frontmatter((folder / "SKILL.md").read_text(encoding="utf-8"))
        assert fm["name"] == name
        assert fm["description"].startswith("Use when ")
        assert 30 <= len(fm["description"]) <= 1024
        assert len(f"open-thumbnail:{name}") <= 64
        agent = yaml.safe_load((folder / "agents/openai.yaml").read_text(encoding="utf-8"))
        assert agent["interface"]["display_name"] == label
        assert agent["interface"]["short_description"].strip()
        implicit = agent.get("policy", {}).get("allow_implicit_invocation", True)
        assert implicit is (name == "thumbnail")
        prompt = agent["interface"]["default_prompt"]
        assert prompt.startswith("/thumbnail studio") is (name == "open-thumbnail")


def test_thumbnail_routes_are_lightweight_and_documented() -> None:
    entry = SKILLS_DIR / "thumbnail" / "SKILL.md"
    text = entry.read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.startswith("| `/thumbnail")]
    assert len(rows) == 6
    assert len(text.split()) < 500
    assert "native image" in _parse_frontmatter(text)["description"]
    assert "unavailable vision" in text.lower()
    assert "generation is unavailable" in text.lower()

    routes = {}
    for row in rows:
        request, result, guide = (cell.strip() for cell in row.strip("|").split("|"))
        shortcut = request.split("`", 2)[1]
        shortcut = f"`{shortcut}`"
        assert " or " in request and shortcut in readme
        routes[shortcut] = (result, guide)
    assert ".md" not in routes["`/thumbnail`"][1]
    assert "../open-thumbnail/SKILL.md" in routes["`/thumbnail studio`"][1]
    assert "./stages/" not in text and "open-thumbnail-cli" not in text
    assert "`/open-thumbnail`" in readme

    for mode in ("abc", "critique", "prompt", "remix"):
        path = f"./modes/{mode}.md"
        assert path in routes[f"`/thumbnail {mode}`"][1]
        guide = (entry.parent / path).read_text(encoding="utf-8")
        assert len(guide.split()) < 250
        assert not re.search(r"open-thumbnail-cli|/stages/|playwright|pip install|\.psd\b", guide, re.I)
        if mode == "critique":
            assert re.findall(r"\]\(([^)]+)\)", guide) == ["../../open-thumbnail/references/mistakes-and-workflow.md"]
            assert "no image generation" in guide.lower()
        else:
            assert "creative direction" in guide.lower()


def _reference_triggers(markdown: str) -> dict[str, str]:
    """Read the actual trigger bullets so a bare directory link cannot satisfy the checks."""
    return {
        name: line.partition("→")[0].lower()
        for line in markdown.splitlines()
        if line.startswith("- ") and "→" in line
        for name in re.findall(r"/references/([\w-]+)\.md\)", line)
    }


def test_fast_direction_covers_identity_ui_copy_and_review():
    fast = (SKILLS_DIR / "thumbnail/SKILL.md").read_text(encoding="utf-8")
    triggers = _reference_triggers(fast)
    for topic, reference in [
        ("portrait", "emotional-expression"),
        ("coding", "niche-conventions"),
        ("wording", "typography-and-copy"),
        ("contrast", "color-and-contrast"),
        ("hook", "hook-mechanisms"),
        ("layout", "composition-and-hierarchy"),
        ("transformation", "visual-storytelling"),
        ("title", "title-thumbnail-relationship"),
    ]:
        assert topic in triggers[reference]
    for constraint in (
        "no visible faces", "creator photo", "faceless", "dummy bars", "stickmen", "mascots",
        "pricing", "api keys", "1+1=3", "mobile", "punctuation", "currency", "no text", "top half", "bottom-right",
    ):
        assert constraint in fast.lower()


def test_full_entry_owns_stages_with_and_without_studio():
    root = SKILLS_DIR / "open-thumbnail"
    text = (root / "SKILL.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 80
    gate, production = text.split("## Choose tools")
    assert "../thumbnail/SKILL.md" in gate and "../thumbnail/SKILL.md" not in production
    assert "doctor" not in gate
    assert "handoff" in gate and "plugin mention" in gate
    assert "./cli.md" in production
    for shortcut in ("/open-thumbnail", "/thumbnail studio"):
        assert shortcut in _parse_frontmatter(text)["description"]
    for step in (
        "open-thumbnail doctor --json", "python.ok", "core_packages.*.installed",
        "browser.available", "fonts.ok", "open-thumbnail build", "--layers",
        "comparison_sheet_blind.png", "open-thumbnail layer psd", "native", "text-only",
    ):
        assert step.lower() in text.lower()

    stages = re.findall(r"\]\(\./stages/([\w-]+)\.md\)", text)
    assert stages == ["creative-director", "designer", "critic"]
    covered = set()
    for stage, required in zip(stages, ("hook-mechanisms", "composition-and-hierarchy", "mistakes-and-workflow"), strict=True):
        guide = (root / "stages" / f"{stage}.md").read_text(encoding="utf-8")
        reads = guide.split("## Required reads\n", 1)[1].split("\n## ", 1)[0]
        triggers = _reference_triggers(reads)
        assert "always" in triggers[required]
        if stage == "creative-director":
            assert "software" in triggers["niche-conventions"]
            assert "access" in triggers["visual-storytelling"]
        covered.update(triggers)
    assert len(covered) == 13
    assert covered == {p.stem for p in (root / "references").glob("*.md")}


def test_reference_section_numbers_resolve():
    """A path can still resolve after a guide silently loses a required section."""
    for source in SKILLS_DIR.rglob("*.md"):
        text = source.read_text(encoding="utf-8")
        for label, path in re.findall(r"\[([^\]]*§[^\]]*)\]\(([^)]+)\)", text):
            guide = (source.parent / path).read_text(encoding="utf-8")
            sections = set(re.findall(r"^## (\d+)\.", guide, re.M))
            requested = set(re.findall(r"\d+", label.split("§", 1)[1]))
            assert requested and requested <= sections, (source, label, path)


def test_dry_runs_use_available_routes_and_reference_sections():
    """Validate the manual traces against the real guide graph, without a second router."""
    manual = (ROOT / "tests/routing.md").read_text(encoding="utf-8")
    entry = (SKILLS_DIR / "thumbnail/SKILL.md").read_text(encoding="utf-8")
    cases = [line for line in manual.splitlines() if re.match(r"^\| [A-M] \|", line)]
    assert len(cases) == 13
    for expected, row in zip("ABCDEFGHIJKLM", cases, strict=True):
        case, request, route, reads, result = (s.strip() for s in row.strip("|").split("|"))
        assert case == expected and request and result
        if case in "DE":
            assert route.endswith("Studio") and "Build" in result
            continue
        assert route.startswith("Thumbnail") and "Build" not in result
        available = entry
        if route != "Thumbnail":
            mode = f"./modes/{route.split()[1]}.md"
            assert mode in entry
            available += (SKILLS_DIR / "thumbnail" / mode).read_text(encoding="utf-8")
        for part in reads.split(", "):
            name = part.split()[0]
            assert f"/references/{name}.md" in available, case
            reference = (SKILLS_DIR / "open-thumbnail/references" / f"{name}.md").read_text(encoding="utf-8")
            for section in re.findall(r"\d+", part):
                assert f"## {section}." in reference, case


def test_all_relative_markdown_links_resolve() -> None:
    md_files = [ROOT / "README.md", ROOT / "tests/routing.md", *SKILLS_DIR.rglob("*.md")]
    assert len(md_files) >= 15
    link_re = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
    broken: list[str] = []
    for md_path in md_files:
        body = _strip_fenced_code_blocks(md_path.read_text(encoding="utf-8"))
        for raw_target in link_re.findall(body):
            target = raw_target.strip().split()[0].strip("<>")
            if not target or target.startswith(("#", "http://", "https://", "mailto:", "file://")):
                continue
            path_part = target.split("#", 1)[0]
            if not path_part:
                continue
            resolved = (md_path.parent / path_part).resolve()
            if not resolved.exists():
                broken.append(f"{md_path.relative_to(ROOT)} -> {raw_target}")
    assert not broken, "Broken relative markdown links:\n" + "\n".join(broken)


def test_no_superpowers_swarm_or_machine_paths_in_shipped_skills() -> None:
    forbidden = re.compile(r"\b(superpowers|swarm)\b|(?:[a-z]:)?[\\/]+(?:users|home)[\\/]+", flags=re.IGNORECASE)
    hits: list[str] = []
    for md_path in sorted(SKILLS_DIR.rglob("*.md")):
        content = md_path.read_text(encoding="utf-8")
        for m in forbidden.finditer(content):
            line_no = content.count("\n", 0, m.start()) + 1
            hits.append(f"{md_path.relative_to(ROOT)}:{line_no} matched {m.group(0)!r}")
    assert not hits, "Forbidden internal/machine references found in skills/:\n" + "\n".join(hits)


def test_honesty_and_no_vision_disclosures_present() -> None:
    main_text = (SKILLS_DIR / "open-thumbnail" / "SKILL.md").read_text(encoding="utf-8").lower()
    critic_text = (SKILLS_DIR / "open-thumbnail" / "stages" / "critic.md").read_text(encoding="utf-8").lower()
    assert "score/100" in main_text and "heuristic" in main_text
    assert "vision" in main_text and "unavailable" in main_text
    assert "vision is unavailable" in critic_text
    assert "ctr prediction" in critic_text


def test_no_verbatim_large_chunks_from_transcripts() -> None:
    if not TRANSCRIPTS_PATH.is_file():
        pytest.skip("transcripts.md not present; skipping verbatim n-gram overlap check")

    n = 10
    src_words = _normalize_words(TRANSCRIPTS_PATH.read_text(encoding="utf-8"))
    if len(src_words) < n:
        pytest.skip("transcripts.md shorter than n-gram window")

    src_ngrams = {tuple(src_words[i : i + n]) for i in range(len(src_words) - n + 1)}
    overlaps: list[str] = []
    for md_path in sorted(SKILLS_DIR.rglob("*.md")):
        words = _normalize_words(md_path.read_text(encoding="utf-8"))
        for i in range(len(words) - n + 1):
            gram = tuple(words[i : i + n])
            if gram in src_ngrams:
                overlaps.append(f"{md_path.relative_to(ROOT)}: {' '.join(gram)}")
                break
    assert not overlaps, "Verbatim 10-word overlap with transcripts.md found:\n" + "\n".join(overlaps)


def test_internal_cli_guide_avoids_bare_pypi_install() -> None:
    cli_skill = (SKILLS_DIR / "open-thumbnail" / "cli.md").read_text(encoding="utf-8")
    assert "pip install open-thumbnail\n" not in cli_skill
    assert "pip install open-thumbnail`" not in cli_skill
    assert "git+https://github.com/abhiradar/open-thumbnail.git" in cli_skill
    for required_cmd in (
        "doctor",
        "brief",
        "--context",
        "--font",
        "--reference",
        "--no-text",
        "--ask",
        "lint",
        "channel init",
        "channel show",
        "channel record",
        "build",
        "layer psd",
        "channel analyze-refs",
        "render",
        "--layers",
        "layer replace",
        "layer rerender",
        "layer versions",
        "audit",
        "compare",
        "extract-frames",
        "cutout",
        "generate",
        "fetch-image",
        "export",
    ):
        assert required_cmd in cli_skill, f"CLI skill missing command documentation: {required_cmd}"
