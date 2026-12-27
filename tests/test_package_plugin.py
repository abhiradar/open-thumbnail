"""Exercise the public packaging command on a working tree, without Git or the CLI."""

import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = {".codex-plugin/plugin.json", ".claude-plugin/plugin.json",
             ".claude-plugin/marketplace.json", "plugin.json"}


@pytest.fixture
def checkout(tmp_path):
    root = tmp_path / "clean checkout"
    for path in MANIFESTS | {"assets/logo.svg", "LICENSE", "scripts/package_plugin.py"}:
        (root / path).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(ROOT / path, root / path)
    shutil.copytree(ROOT / "skills", root / "skills")
    return root


def run_pack(root, *, check=True):
    return subprocess.run(
        [sys.executable, "-I", "-S", str(root / "scripts/package_plugin.py")],
        cwd=root.parent, capture_output=True, text=True, check=check,
    )


def test_archive_is_repeatable_and_includes_only_public_working_files(checkout):
    extra = [
        "skills/thumbnail/modes/private.md", "skills/open-thumbnail/references/notes.md",
        "skills/thumbnail/agents/local.yaml", "skills/open-thumbnail/.env", "secrets.json",
        "skills/other/SKILL.md", "skills/thumbnail/photo.jpg", ".git/config", "transcripts.md",
        ".venv/lib/cached.py", "assets/private.png", "outputs/last.png", "tests/routing.md",
    ]
    for path in extra:
        (checkout / path).parent.mkdir(exist_ok=True, parents=True)
        (checkout / path).write_text("private", encoding="utf-8")
    mode = checkout / "skills/thumbnail/modes/prompt.md"
    with mode.open("a", encoding="utf-8") as stream:
        stream.write("\nLocal change\n")
    run_pack(checkout)
    archive = checkout / "outputs/open-thumbnail.zip"
    first = archive.read_bytes()
    run_pack(checkout)
    assert archive.read_bytes() == first
    with ZipFile(archive) as z:
        names = z.namelist()
        assert z.testzip() is None
        assert len(names) == len(set(names))
        expected = MANIFESTS | {"assets/logo.svg", "LICENSE"}
        expected.update(p.relative_to(ROOT).as_posix() for p in (ROOT / "skills").rglob("*")
                        if p.is_file() and p.suffix in {".md", ".yaml"})
        assert set(names) == expected
        for name in names:
            assert z.read(name) == (checkout / name).read_bytes()


@pytest.mark.parametrize("target", [
    "missing.md", "../../../LICENSE", "../../transcripts.md", "/LICENSE",
    "modes/ABC.md", "modes/abc.md#missing", "../open-thumbnail-cli/SKILL.md",
])
def test_broken_or_escaping_link_fails_before_replacing_archive(checkout, target):
    run_pack(checkout)
    archive = checkout / "outputs/open-thumbnail.zip"
    original = archive.read_bytes()
    (checkout / "transcripts.md").write_text("private", encoding="utf-8")
    with (checkout / "skills/thumbnail/SKILL.md").open("a", encoding="utf-8") as md:
        md.write(f"\n[bad link]({target})\n")
    result = run_pack(checkout, check=False)
    assert result.returncode != 0 and target in result.stderr
    assert archive.read_bytes() == original


def test_missing_resource_stops_packaging(checkout):
    (checkout / "skills/open-thumbnail/cli.md").unlink()
    assert run_pack(checkout, check=False).returncode != 0
    assert not (checkout / "outputs/open-thumbnail.zip").exists()


@pytest.mark.parametrize("link", ["hardlink_to", "symlink_to"])
def test_link_cannot_substitute_a_private_file(checkout, link):
    logo = checkout / "assets/logo.svg"
    logo.unlink()
    private = checkout / "secret"
    private.write_text("private data", encoding="utf-8")
    try:
        getattr(logo, link)(private)
    except OSError as exc:
        if getattr(exc, "winerror", None) in {5, 1314}:
            pytest.skip(f"Windows denied {link} in the temporary directory")
        raise
    assert run_pack(checkout, check=False).returncode != 0
    assert not (checkout / "outputs/open-thumbnail.zip").exists()


@pytest.mark.parametrize("kind", ["redirect", "hardlink"])
def test_redirected_input_rejected_without_link_privileges(checkout, monkeypatch, kind):
    """Exercise both guards even on Windows where links cannot always be created."""
    from scripts import package_plugin

    monkeypatch.setattr(package_plugin, "ROOT", checkout)
    logo = checkout / "assets/logo.svg"
    if kind == "redirect":
        resolve = Path.resolve

        def redirect(path, *args, **kwargs):
            return checkout / "secret" if path == logo else resolve(path, *args, **kwargs)

        monkeypatch.setattr(Path, "resolve", redirect)
    else:
        stat = Path.stat

        def linked(path, *args, **kwargs):
            result = stat(path, *args, **kwargs)
            if path != logo:
                return result
            fields = list(result)
            fields[3] = 2  # st_nlink
            return type(result)(fields)

        monkeypatch.setattr(Path, "stat", linked)
    with pytest.raises(ValueError, match="redirected plugin file"):
        package_plugin.build()
    assert not (checkout / "outputs/open-thumbnail.zip").exists()
