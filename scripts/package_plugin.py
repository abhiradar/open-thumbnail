"""Build the skills-only plugin from an explicit list of working-tree files."""

from __future__ import annotations

import json
import posixpath
import re
import sys
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
REFERENCES = (
    "color-and-contrast", "composition-and-hierarchy", "emotional-expression",
    "exceptions-and-nuance", "hook-mechanisms", "lighting-depth-dimensionality",
    "mistakes-and-workflow", "niche-conventions", "psychology", "subject-and-separation",
    "title-thumbnail-relationship", "typography-and-copy", "visual-storytelling",
)
FILES = (
    "LICENSE", "assets/logo.svg", "plugin.json", ".codex-plugin/plugin.json",
    ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json",
    "skills/thumbnail/SKILL.md", "skills/thumbnail/agents/openai.yaml",
    "skills/open-thumbnail/SKILL.md", "skills/open-thumbnail/agents/openai.yaml",
    "skills/open-thumbnail/cli.md",
    *(f"skills/thumbnail/modes/{mode}.md" for mode in ("abc", "critique", "prompt", "remix")),
    *(f"skills/open-thumbnail/stages/{stage}.md" for stage in ("creative-director", "designer", "critic")),
    *(f"skills/open-thumbnail/references/{name}.md" for name in REFERENCES),
)


def check_links(files: dict[str, str]) -> None:
    """Check inline and reference-style Markdown links against ZIP paths, including case."""
    for name, content in files.items():
        if not name.endswith(".md"):
            continue
        body = re.sub(r"^```.*?^```", "", content, flags=re.S | re.M)
        targets = re.findall(r"\]\(<?([^\s)>]+)", body)
        targets += re.findall(r"^\s*\[[^\]]+\]:\s*<?([^\s>]+)", body, re.M)
        for target in targets:
            url = urlsplit(target)
            if url.scheme in {"https", "http", "mailto"}:
                continue
            path = unquote(url.path)
            dest = posixpath.normpath(posixpath.join(posixpath.dirname(name), path)) if path else name
            if url.scheme or url.netloc or dest not in files:
                raise ValueError(f"{name}: missing or unsafe link {target}")
            if url.fragment:
                headings = re.findall(r"^#+ (.+)$", files[dest], re.M)
                anchors = {re.sub(r"[^\w -]", "", h.lower()).strip().replace(" ", "-") for h in headings}
                if unquote(url.fragment) not in anchors:
                    raise ValueError(f"{name}: missing heading in {target}")


def build() -> Path:
    # Validate in memory before touching an existing archive. Never walk the repository.
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name in sorted(FILES):
            path = ROOT / name
            if (not path.is_file() or path.resolve() != path or path.is_symlink()
                    or path.stat().st_nlink > 1):
                raise ValueError(f"Missing or redirected plugin file: {name}")
            info = ZipInfo(name)  # fixed timestamp and permissions, independent of checkout
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, path.read_bytes(), compress_type=ZIP_DEFLATED)
    with ZipFile(buffer) as archive:
        names = archive.namelist()
        if len(set(names)) != len(FILES) or set(names) != set(FILES):
            raise ValueError("Unexpected or duplicate plugin files")
        # Reading each member also verifies its CRC.
        files = {name: archive.read(name).decode("utf-8") for name in names}
        check_links(files)
        for name in names:
            if name.endswith(".json"):
                manifest = json.loads(files[name])
                for key in ("logo", "composerIcon"):
                    asset = manifest.get("interface", manifest).get(key)
                    if asset and asset.removeprefix("./") not in files:
                        raise ValueError(f"{name}: missing asset {asset}")

    output = ROOT / "outputs" / "open-thumbnail.zip"
    if output.resolve() != output or output.is_symlink() or (output.exists() and output.stat().st_nlink > 1):
        raise ValueError("Refusing to overwrite a redirected output")
    output.parent.mkdir(exist_ok=True)
    output.write_bytes(buffer.getvalue())
    return output


if __name__ == "__main__":
    try:
        print(f"Verified {len(FILES)} files in {build()}")
    except (OSError, ValueError) as error:
        sys.exit(str(error))
