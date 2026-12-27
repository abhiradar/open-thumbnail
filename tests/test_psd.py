from __future__ import annotations

import json

import pytest
from PIL import Image
from typer.testing import CliRunner

from open_thumbnail.cli import app
from open_thumbnail.psd import export_psd
from open_thumbnail.renderer import LAYER_ORDER


@pytest.fixture
def project(tmp_path):
    stack = tmp_path / "layers"
    stack.mkdir()
    Image.new("RGB", (1280, 720), (14, 52, 90)).save(tmp_path / "render.png")
    records = []
    for index, (_, filename) in enumerate(LAYER_ORDER):
        Image.new("RGBA", (1280, 720), (index, 22, 56, 128)).save(stack / filename)
        records.append({"file": filename, "annotated": True})
    scene = {"render_file": "render.png", "layers_dir": "layers", "layers": records}
    (tmp_path / "scene.json").write_text(json.dumps(scene))
    return tmp_path


def test_layer_stack_and_composite_round_trip(project):
    out = project / "render.psd"
    result = CliRunner().invoke(app, ["layer", "psd", str(project)])
    assert result.exit_code == 0, result.output
    with Image.open(out) as psd:
        assert psd.format == "PSD"
        assert psd.getpixel((1279, 719)) == (14, 52, 90)
        assert [row[0] for row in psd.layers] == [name for name, _ in LAYER_ORDER]
    with Image.open(out) as psd:
        # Pillow opens on the composite but initially reports frame 1. Seek away first.
        psd.seek(2)
        for index in range(6):
            psd.seek(index + 1)
            assert psd.getpixel((1279, 719)) == (index, 22, 56, 128)
    with pytest.raises(FileExistsError):
        export_psd(project, out)


def test_layer_export_rejects_invalid_and_incomplete_projects(project):
    out = project / "stack.psd"
    (project / "layers" / LAYER_ORDER[-1][1]).unlink()
    with pytest.raises(FileNotFoundError):
        export_psd(project, out)
    assert not out.exists()
    for render, message in [("../render.png", "render_file"), ("render.png", "annotate|Annotate")]:
        (project / "scene.json").write_text(json.dumps({"render_file": render}))
        with pytest.raises(ValueError, match=message):
            export_psd(project, out)
    assert not out.exists()
