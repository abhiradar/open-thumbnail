from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from open_thumbnail import exporter


def test_export_bundle_creates_variants_and_packaging_md(tmp_path: Path):
    assets = tmp_path / "renders"
    assets.mkdir()
    for name, color in [
        ("a.png", (20, 30, 50)),
        ("b.png", (60, 20, 20)),
        ("c.png", (20, 60, 30)),
    ]:
        Image.new("RGB", (1280, 720), color).save(assets / name)

    bundle = tmp_path / "bundle.json"
    bundle.write_text(
        json.dumps(
            {
                "name": "retention-mistakes",
                "first_30s_payoff": "Show the retention cliff drop in seconds 0-15.",
                "variants": [
                    {
                        "id": "variant_a",
                        "image": str(assets / "a.png"),
                        "title": "5 Editing Mistakes Killing Retention",
                        "text": "FIX\nTHIS",
                        "dominant_emotion": "curiosity",
                        "variation_type": "primary",
                        "angle": "mistake-warning",
                    },
                    {
                        "id": "variant_b",
                        "image": str(assets / "b.png"),
                        "title": "Why Viewers Leave in 30 Seconds",
                        "text": "THEY QUIT HERE",
                        "dominant_emotion": "fear",
                        "variation_type": "design",
                        "angle": "mistake-warning",
                    },
                    {
                        "id": "variant_c",
                        "image": str(assets / "c.png"),
                        "title": "How I Fixed My Intro Retention",
                        "text": "BEFORE vs AFTER",
                        "dominant_emotion": "desire",
                        "variation_type": "concept",
                        "angle": "transformation",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    out_dir = tmp_path / "export"
    result = exporter.export_bundle(bundle, out_dir)
    assert len(result["variants"]) == 3
    for item in result["variants"]:
        p = Path(item["path"])
        assert p.exists()
        assert p.stat().st_size < 2_000_000
    pkg = (out_dir / "packaging.md").read_text(encoding="utf-8")
    assert "variant_a" in pkg
    assert "variant_c" in pkg
    assert "FIX / THIS" in pkg
    assert "Show the retention cliff drop" in pkg


def test_export_bundle_compresses_oversized_noisy_png(tmp_path: Path):
    rng = np.random.default_rng(7)
    noisy = rng.integers(0, 256, size=(720, 1280, 3), dtype=np.uint8)
    big_png = tmp_path / "big.png"
    Image.fromarray(noisy, mode="RGB").save(big_png)
    assert big_png.stat().st_size > 2_000_000

    bundle = tmp_path / "bundle.json"
    bundle.write_text(
        json.dumps(
            {
                "name": "noisy-test",
                "variants": [
                    {"id": "variant_a", "image": str(big_png), "title": "A", "dominant_emotion": "curiosity"}
                ],
            }
        ),
        encoding="utf-8",
    )
    result = exporter.export_bundle(bundle, tmp_path / "out")
    out_file = Path(result["variants"][0]["path"])
    assert out_file.exists()
    assert out_file.stat().st_size < 2_000_000


def test_export_bundle_raises_on_missing_image(tmp_path: Path):
    bundle = tmp_path / "bundle.json"
    bundle.write_text(
        json.dumps(
            {
                "name": "broken",
                "variants": [
                    {"id": "variant_a", "image": str(tmp_path / "missing.png"), "title": "A"}
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(FileNotFoundError):
        exporter.export_bundle(bundle, tmp_path / "out")


def test_export_bundle_rejects_path_traversal_variant_id(tmp_path: Path):
    src = tmp_path / "a.png"
    Image.new("RGB", (1280, 720), (10, 20, 30)).save(src)
    bundle = tmp_path / "bundle.json"
    bundle.write_text(
        json.dumps(
            {
                "name": "evil",
                "variants": [{"id": "../../escaped", "image": str(src), "title": "X"}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="variant id"):
        exporter.export_bundle(bundle, tmp_path / "out")


def test_export_bundle_rejects_non_16_9_or_tiny_dimensions(tmp_path: Path):
    src = tmp_path / "tiny.png"
    Image.new("RGB", (300, 300), (10, 20, 30)).save(src)
    bundle = tmp_path / "bundle.json"
    bundle.write_text(
        json.dumps(
            {
                "name": "bad-dims",
                "variants": [{"id": "variant_a", "image": str(src), "title": "X"}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="1280x720|16:9|dimensions"):
        exporter.export_bundle(bundle, tmp_path / "out")


def test_export_bundle_escapes_markdown_handles_zero_text_and_text_variations(tmp_path: Path):
    src = tmp_path / "a.png"
    Image.new("RGB", (1280, 720), (20, 40, 80)).save(src)
    bundle = tmp_path / "bundle.json"
    bundle.write_text(
        json.dumps(
            {
                "name": "pipe | test\nline2",
                "promise": "Win | learn\nfast",
                "first_30s_payoff": "Proof | frame\nnow",
                "text_variations": ["TRY THIS | NOW", "STOP"],
                "variants": [
                    {
                        "id": "variant_a",
                        "image": "a.png",
                        "title": "A | B\nC",
                        "text": "",
                        "text_variations": ["ALT 1 | YES", "ALT 2"],
                        "dominant_emotion": "curiosity|tension\n",
                        "variation_type": "primary|main",
                        "angle": "mistake|warn\nhook",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"
    res = exporter.export_bundle(bundle, out_dir, compare=True, use_browser_sheet=False)
    pkg_path = out_dir / "packaging.md"
    raw = pkg_path.read_bytes()
    assert b"\r\n" not in raw
    pkg = raw.decode("utf-8")
    assert "pipe \\| test line2" in pkg
    assert "A \\| B C" in pkg
    assert "curiosity\\|tension" in pkg
    assert "mistake\\|warn hook" in pkg
    assert "— (zero-text visual)" in pkg
    assert "## Text Variations to Test" in pkg
    assert "ALT 1 \\| YES" in pkg
    assert Path(res["comparison_sheet"]).exists()
    assert Path(res["comparison_json"]).exists()


def test_export_bundle_rejects_relative_image_traversal(tmp_path: Path):
    outside = tmp_path / "outside.png"
    Image.new("RGB", (1280, 720), (10, 20, 30)).save(outside)
    sub = tmp_path / "sub"
    sub.mkdir()
    bundle = sub / "bundle.json"
    bundle.write_text(
        json.dumps(
            {
                "name": "traversal",
                "variants": [{"id": "variant_a", "image": "../outside.png", "title": "X"}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="escapes bundle directory"):
        exporter.export_bundle(bundle, sub / "out")
