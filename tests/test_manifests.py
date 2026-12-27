from __future__ import annotations

import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ANTIGRAVITY_ALLOWED_KEYS = {
    "name",
    "displayName",
    "version",
    "description",
    "author",
    "homepage",
    "repository",
    "logo",
    "suggestedPrompts",
    "disabled",
}


def test_root_plugin_json_strict_antigravity_schema():
    manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    extra = set(manifest.keys()) - ANTIGRAVITY_ALLOWED_KEYS
    assert not extra, f"Disallowed top-level keys in root plugin.json: {extra}"
    assert manifest["name"] == "open-thumbnail"
    assert "abhiradar/open-thumbnail" in str(manifest["repository"])
    assert (ROOT / manifest["logo"]).exists()
    assert len(manifest["suggestedPrompts"]) == 3


def test_claude_manifests_valid():
    plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert plugin["name"] == "open-thumbnail"
    assert isinstance(market.get("owner"), dict) and market["owner"].get("name")
    assert market["plugins"][0]["name"] == "open-thumbnail"
    assert market["plugins"][0]["source"] == "./"
    assert "version" not in market["plugins"][0]  # avoid shadowing the Claude plugin version


def test_all_manifests_share_version_and_routes():
    root = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    claude = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    codex = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    assert root["version"] == claude["version"] == codex["version"]
    assert market["version"] == root["version"]
    for manifest in (root, claude, codex, market, market["plugins"][0]):
        assert manifest["name"] == root["name"]
        assert manifest["description"] == root["description"]
        assert 0 < len(manifest["description"]) <= 1024
    assert root["description"].index("native") < root["description"].index("Studio")


def test_codex_plugin_exposes_thumbnail_and_resolves_marketplace():
    codex = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert codex["name"] == "open-thumbnail"
    assert codex["skills"] == "./skills/"
    assert (ROOT / codex["skills"] / "thumbnail" / "SKILL.md").is_file()
    assert (ROOT / codex["interface"]["logo"].lstrip("./")).exists()

    # Codex also supports the shared .claude-plugin catalog when no native catalog is shipped.
    # https://developers.openai.com/plugins/build/plugins#how-local-marketplaces-work
    catalog = ROOT / ".agents" / "plugins" / "marketplace.json"
    if catalog.exists():
        expected_source = {"source": "local", "path": "./"}
    else:
        catalog = ROOT / ".claude-plugin" / "marketplace.json"
        expected_source = "./"
    market = json.loads(catalog.read_text(encoding="utf-8"))
    entries = [entry for entry in market["plugins"] if entry["name"] == codex["name"]]
    assert len(entries) == 1 and entries[0]["source"] == expected_source
    assert entries[0].get("version", codex["version"]) == codex["version"]


def test_plugin_starters_default_to_one_native_thumbnail():
    root = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    codex = json.loads((ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
    for prompts in (root["suggestedPrompts"], codex["interface"]["defaultPrompt"]):
        assert "thumbnail" in prompts[0].lower()
        assert not re.search(r"\b(three|3|audit|studio|cli|install|layers)\b", prompts[0], re.I)


def test_codex_listing_and_icons():
    manifest = json.loads((ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
    ui = manifest["interface"]
    assert ui["category"] == "Creativity"
    assert 0 < len(ui["shortDescription"]) <= 30
    assert 0 < len(ui["displayName"]) <= 30
    assert 0 < len(ui["longDescription"]) <= 4000
    assert 1 <= len(ui["defaultPrompt"]) <= 3
    assert all(0 < len(p) <= 128 for p in ui["defaultPrompt"])
    for icon in (ui["composerIcon"], ui["logo"]):
        assert icon.startswith("./assets/")
        svg = ET.parse(ROOT / icon).getroot()
        _, _, width, height = map(float, svg.attrib["viewBox"].split())
        assert width == height >= 48


def test_transcripts_md_is_gitignored_and_not_tracked():
    check_ignore = subprocess.run(
        ["git", "check-ignore", "transcripts.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert check_ignore.returncode == 0
    ls_files = subprocess.run(
        ["git", "ls-files", "transcripts.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert ls_files.stdout.strip() == ""


def test_private_inputs_scratch_and_keys_stay_out_of_index():
    private = [
        "transcripts.md", "sample/photo.jpg", "outputs/run/scene.json", ".venv/bin/python",
        ".env", ".env.local", ".env.example", "dev.env", "private.pem", "private.key",
        "credentials.json", "secrets.json", "scratch/trial.png", "assets/download.png",
        "assets/credits.json", ".pytest_cache/data", ".ruff_cache/data", "tmp/file",
        "project.psd", "channel.results.json", "channel.results.json.lock/file",
    ]
    ignored = subprocess.check_output(["git", "check-ignore", "--no-index", *private], cwd=ROOT, text=True)
    assert set(ignored.splitlines()) == set(private)
    assert not subprocess.check_output(["git", "ls-files", "-ci", "--exclude-standard"], cwd=ROOT)


def test_portable_shipped_files_and_bundled_font_notices():
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    private = re.compile(rb"(?i)(?:[a-z]:[\\/]+users[\\/]+|/(?:users|home)/)[a-z0-9._-]+[\\/]+")
    for rel in paths:
        if rel and (ROOT / rel).is_file():
            assert not private.search((ROOT / rel).read_bytes()), rel
    fonts = ROOT / "src/open_thumbnail/templates/fonts"
    assert len(list(fonts.glob("*.woff2"))) == 7
    for family in ("Inter", "Anton", "BarlowCondensed"):
        notice = (fonts / f"OFL-{family}.txt").read_text(encoding="utf-8")
        assert "Copyright" in notice and "SIL OPEN FONT LICENSE Version 1.1" in notice
        assert "DISCLAIMER" in notice


def test_public_author_labels_use_project_identity():
    label = "Open Thumbnail contributors"
    for path in ("plugin.json", ".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
        manifest = json.loads((ROOT / path).read_text(encoding="utf-8"))
        assert manifest["author"]["name"] == label
        if "interface" in manifest:
            assert manifest["interface"]["developerName"] == label
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    assert market["owner"]["name"] == label
    assert f'authors = [{{ name = "{label}" }}]' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
