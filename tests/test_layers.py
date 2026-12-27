from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from open_thumbnail import layers, models, renderer


def _make_image(path: Path, color: tuple[int, int, int], size: tuple[int, int] = (400, 400), alpha: bool = False) -> Path:
    mode = "RGBA" if alpha else "RGB"
    fill = (*color, 255) if alpha else color
    im = Image.new(mode, size, fill)
    if alpha:
        # Leave border transparent so subject behaves like a real cutout
        canvas = Image.new("RGBA", size, (0, 0, 0, 0))
        canvas.paste(im.crop((60, 40, size[0] - 60, size[1])), (60, 40))
        canvas.save(path, format="PNG")
    else:
        im.save(path, format="PNG")
    return path


def test_render_thumbnail_exports_layered_project_and_transparent_stack(tmp_path: Path):
    bg = _make_image(tmp_path / "bg.png", (18, 34, 62), size=(1280, 720))
    subj = _make_image(tmp_path / "subj.png", (255, 110, 60), size=(420, 600), alpha=True)
    spec = models.ThumbnailSpec(
        title="Layered Project Test",
        template="action-consequence",
        badge_text="LAYER TEST",
        text="SWAP ONE\nLAYER",
        subtext="KEEP THE REST",
        background_image=str(bg),
        subject_image=str(subj),
        callout_author="@editor",
        callout_text="Clean non-destructive stack.",
    )
    proj = tmp_path / "proj"
    out = tmp_path / "out.png"

    res = renderer.render_thumbnail(
        spec=spec,
        output_path=out,
        project_dir=proj,
        export_layers=True,
        version_label="v1",
    )

    assert Path(res["output_path"]).exists()
    assert (proj / "source.html").exists()
    assert (proj / "scene.json").exists()
    assert (proj / "versions" / "v1" / "scene.json").exists()
    assert (proj / "versions" / "v1" / "source.html").exists()
    assert (proj / "versions" / "v1" / "render.png").exists()

    # scene.json uses LF newlines and portable relative asset paths
    scene_bytes = (proj / "scene.json").read_bytes()
    assert b"\r\n" not in scene_bytes
    scene = json.loads(scene_bytes.decode("utf-8"))
    assert scene["version_label"] == "v1"
    assert len(scene["layers"]) == 6
    assert any(a["path"].startswith("assets/") for a in scene["assets"])

    source_html = (proj / "source.html").read_text(encoding="utf-8")
    assert "assets/" in source_html
    assert str(tmp_path) not in source_html
    assert tmp_path.name not in json.dumps(scene)
    assert (proj / scene["spec"]["background_image"]).is_file()
    assert len(list((proj / "assets").glob("OFL-*.txt"))) == 3
    assert len(list((proj / "assets").glob("*.woff2"))) == 7
    snapshot = (proj / "versions/v1/source.html").read_text(encoding="utf-8")
    assert "../../assets/" in snapshot

    # Overlay layers are genuine RGBA PNGs with transparent pixels
    layers_dir = proj / "layers"
    expected_files = [
        "01_background.png",
        "02_midground.png",
        "03_subject.png",
        "04_lighting_scrims.png",
        "05_text.png",
        "06_callouts.png",
    ]
    for fname in expected_files:
        fpath = layers_dir / fname
        assert fpath.exists(), f"missing {fname}"
        with Image.open(fpath) as im:
            assert im.size == (1280, 720)
            arr = np.asarray(im.convert("RGBA"))
            if fname == "04_lighting_scrims.png":
                # Full-frame scrims/grain use genuine alpha translucency (low alpha on lit side)
                assert int(np.count_nonzero(arr[:, :, 3] < 128)) > 100_000, f"{fname} lacks scrim translucency"
            elif fname != "01_background.png":
                # Discrete overlay layers MUST have alpha == 0 in empty space
                assert int(np.count_nonzero(arr[:, :, 3] == 0)) > 100_000, f"{fname} lacks transparency"
            if fname in {"03_subject.png", "05_text.png", "06_callouts.png"}:
                assert int(np.count_nonzero(arr[:, :, 3] > 0)) > 1_000, f"{fname} is unexpectedly blank"


def test_replace_layer_and_version_history_keep_other_assets(tmp_path: Path):
    bg = _make_image(tmp_path / "bg1.png", (20, 40, 80), size=(1280, 720))
    bg2 = _make_image(tmp_path / "bg2.png", (180, 40, 50), size=(1280, 720))
    spec = models.ThumbnailSpec(
        title="Swap Test",
        template="action-consequence",
        text="ORIGINAL\nCOPY",
        background_image=str(bg),
    )
    proj = tmp_path / "swap_proj"
    res1 = renderer.render_thumbnail(spec=spec, output_path=tmp_path / "r1.png", project_dir=proj, export_layers=True)
    assert res1["version_label"] == "v1"

    assets_before = {p.name: p.read_bytes() for p in (proj / "assets").iterdir()}

    # Swap background image -> creates v2, leaves old assets untouched
    res2 = layers.replace_layer(proj, "background", asset_path=bg2, export_layers=False)
    assert res2["version_label"] == "v2"
    for name, content in assets_before.items():
        assert (proj / "assets" / name).read_bytes() == content

    # Swap text snippet -> creates v3
    res3 = layers.replace_layer(
        proj,
        "text",
        html_snippet='<div class="hook-wrap" data-ot-layer="text"><h1 class="ot-headline hook" data-ot-text="primary">NEW HOOK</h1></div>',
        export_layers=False,
    )
    assert res3["version_label"] == "v3"
    metrics = json.loads((proj / "render.dom.json").read_bytes())
    assert any(box["text"] == "NEW HOOK" for box in metrics["text_boxes"])
    assert "NEW HOOK" in (proj / "source.html").read_text(encoding="utf-8")
    assert "ORIGINAL" in (proj / "versions" / "v1" / "source.html").read_text(encoding="utf-8")

    versions = layers.list_versions(proj)
    assert [v["version_label"] for v in versions] == ["v1", "v2", "v3"]

    # Render image pixels genuinely shifted red after bg2 swap
    with Image.open(proj / "versions" / "v1" / "render.png") as im1, Image.open(proj / "versions" / "v2" / "render.png") as im2:
        mean1 = np.asarray(im1.convert("RGB")).mean(axis=(0, 1))
        mean2 = np.asarray(im2.convert("RGB")).mean(axis=(0, 1))
        assert mean2[0] > mean1[0] + 40


def test_export_transparent_asset_outputs_alpha_png(tmp_path: Path):
    spec = models.ThumbnailSpec(
        title="Transparent Text Export",
        template="minimalist-shocker",
        text="PURE ALPHA",
        subtext="ISOLATED",
        accent_color="#F59E0B",
    )
    out = layers.export_transparent_asset(spec, "text", tmp_path / "text_only.png")
    assert out.exists()
    with Image.open(out) as im:
        assert im.size == (1280, 720)
        assert im.mode == "RGBA"
        alpha = np.asarray(im)[:, :, 3]
        assert int(np.count_nonzero(alpha == 0)) > 400_000
        assert int(np.count_nonzero(alpha > 0)) > 10_000


def test_render_export_layers_without_project_dir(tmp_path: Path):
    spec = models.ThumbnailSpec(
        title="Standalone Layers",
        template="pause-play",
        badge_text="LIVE",
        text="1 HP",
    )
    out = tmp_path / "game.png"
    res = renderer.render_thumbnail(spec=spec, output_path=out, export_layers=True)
    assert Path(res["layers_dir"]).name == "layers"
    assert (tmp_path / "layers" / "05_text.png").exists()
    assert (tmp_path / "layers" / "06_callouts.png").exists()
    # Callouts layer was empty -> clean transparent PNG recorded with has_content=False
    callout_rec = next(r for r in res["layers"] if r["name"] == "callouts")
    assert callout_rec["has_content"] is False


def test_localize_assets_copies_relative_assets_subdir_from_base_dir(tmp_path: Path):
    src_dir = tmp_path / "src_html"
    src_assets = src_dir / "assets"
    src_assets.mkdir(parents=True)
    img_path = src_assets / "hero_bg.png"
    _make_image(img_path, (20, 140, 200), size=(1280, 720))

    html_file = src_dir / "custom.html"
    html_file.write_text(
        '<!doctype html><html><body><div class="ot-canvas">'
        '<img data-ot-layer="background" src="assets/hero_bg.png" style="width:1280px;height:720px" />'
        "</div></body></html>",
        encoding="utf-8",
    )

    proj = tmp_path / "exported_proj"
    out = tmp_path / "rendered.png"
    res = renderer.render_thumbnail(
        html_path=html_file,
        output_path=out,
        project_dir=proj,
        export_layers=True,
    )
    assert Path(res["output_path"]).exists()
    copied_images = list((proj / "assets").glob("hero_bg_*.png"))
    assert len(copied_images) == 1, "Relative assets/ image from base_dir must be copied into project_dir/assets/"
    with Image.open(res["output_path"]) as im:
        center = im.convert("RGB").getpixel((640, 360))
        assert center[2] > 150 and center[1] > 100


def test_localization_query_spaces_fragment_and_idempotence(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    asset = _make_image(tmp_path / "a (one) & two.png", (0, 30, 140))
    doc = """<style>h1{background:url( 'a%20(one)%20%26%20two.png?v=1#mark' )}</style>
    <img data-src="ignore" src="a (one) &amp; two.png?x=2"><img src="https://example.org/?a&amp;b">"""
    updated, assets = layers._localize_assets(doc, project, base_dir=tmp_path)
    assert len(assets) == 1
    assert updated.count(assets[0]["path"]) == 2
    assert "#mark" in updated and "?v=" not in updated
    assert "a&amp;b" in updated
    assert (project / assets[0]["path"]).read_bytes() == asset.read_bytes()
    assert layers._localize_assets(updated, project)[0] == updated
    _make_image(asset, (255, 0, 10))
    _, next_assets = layers._localize_assets(doc, project, base_dir=tmp_path)
    assert next_assets[0]["path"] != assets[0]["path"]


@pytest.mark.parametrize("url", ["../private.png", "%2e%2e/private.png", "file://network/path", "//server/share", "private.key"])
def test_blocked_assets(tmp_path, url):
    (tmp_path / "private.key").write_text("fixture")
    with pytest.raises(ValueError):
        layers._localize_assets(f'<img src="{url}">', tmp_path)


def test_whole_layer_replacement_and_duplicate_version_guard(tmp_path, monkeypatch):
    source = tmp_path / "source.html"
    scene = tmp_path / "scene.json"
    source.write_text('<div data-ot-layer="midground">old</div><div data-ot-layer="text">keep</div>'
                      '<img data-ot-layer="midground" src="old.png">')
    scene.write_text("{}")
    asset = _make_image(tmp_path / "new.png", (12, 40, 70))
    def fake_render(html, output_path, **kwargs):
        return {"output_path": _make_image(output_path, (10, 20, 30)), "width": 400, "height": 400}
    monkeypatch.setattr(renderer, "render_html_to_png", fake_render)
    layers.replace_layer(tmp_path, "midground", asset_path=asset)
    doc = source.read_text()
    assert "old" not in doc and "keep" in doc and doc.count("midground") == 2
    before = scene.read_bytes()
    with pytest.raises(FileExistsError):
        layers.replace_layer(tmp_path, "midground", html_snippet="ignored", version_label="v1")
    assert source.read_text() == doc and scene.read_bytes() == before
    layers.replace_layer(tmp_path, "midground", html_snippet='<img src="new.png">')
    assert len(json.loads(scene.read_bytes())["assets"]) == 1
    assert len(list((tmp_path / "assets").glob("*.png"))) == 1


def test_untrusted_scene_render_path_and_unclosed_markup(tmp_path):
    (tmp_path / "source.html").write_text("<div></div>")
    (tmp_path / "scene.json").write_text('{"render_file":"../other.png"}')
    with pytest.raises(ValueError, match="render_file"):
        layers.rerender_project(tmp_path)
    with pytest.raises(ValueError, match="Unclosed"):
        layers._find_layer_spans('<div data-ot-layer="text">unfinished', "text")
