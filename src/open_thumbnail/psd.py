"""Small PSD v1 writer for the six full-canvas raster layers of a local project."""

from __future__ import annotations

import json
from pathlib import Path
from struct import pack
from typing import BinaryIO

from PIL import Image

from open_thumbnail.layers import _project_path
from open_thumbnail.renderer import LAYER_ORDER


def _layer_record(name: str, width: int, height: int) -> bytes:
    # A Pascal string padded to a four-byte boundary follows the empty mask and blend ranges.
    encoded = name.encode("ascii")
    label = bytes([len(encoded)]) + encoded
    extra = bytes(8) + label + bytes(-len(label) % 4)
    channels = b"".join(pack(">hI", band, 2 + width * height) for band in (0, 1, 2, -1))
    return (
        pack(">iiiiH", 0, 0, height, width, 4)
        + channels
        + b"8BIMnorm\xff\x00\x00\x00"
        + pack(">I", len(extra)) + extra
    )


def _write_stack(file: BinaryIO, project: Path, composite: Image.Image) -> None:
    width, height = composite.size
    count = len(LAYER_ORDER)
    records = b"".join(_layer_record(name, width, height) for name, _ in LAYER_ORDER)
    # All supported canvases have even dimensions. Each raw plane starts with two zero bytes.
    info_size = 2 + len(records) + count * 4 * (2 + width * height)
    file.write(pack(">4sH6xHIIHH", b"8BPS", 1, 3, height, width, 8, 3))
    file.write(bytes(8))  # empty color mode and image resources
    file.write(pack(">IIh", 8 + info_size, info_size, count))
    file.write(records)
    for _, filename in LAYER_ORDER:
        path = _project_path(project, f"layers/{filename}")
        with Image.open(path, formats=("PNG",)) as layer:
            if layer.size != composite.size:
                raise ValueError(f"Canvas size mismatch for {filename}. Rerender with --layers.")
            for plane in layer.convert("RGBA").split():
                file.write(bytes(2))
                file.write(plane.tobytes())
    file.write(bytes(4))  # empty global layer mask
    file.write(bytes(2))  # raw composite
    for plane in composite.convert("RGB").split():
        file.write(plane.tobytes())


def export_psd(project: Path, destination: Path) -> Path:
    """Preserve the browser render as the merged preview. Text stays rasterized."""
    project = project.resolve()
    scene = json.loads(_project_path(project, "scene.json").read_text(encoding="utf-8"))
    name = scene.get("render_file")
    if name not in {"render.png", "render.jpg", "render.jpeg"}:
        raise ValueError("Invalid project render_file.")
    records = scene.get("layers") or []
    if (scene.get("layers_dir") != "layers"
            or [r.get("file") for r in records] != [f for _, f in LAYER_ORDER]
            or not all(r.get("annotated") for r in records)):
        raise ValueError("Annotate the design with data-ot-layer and rerender with --layers first.")
    if destination.suffix.lower() != ".psd" or destination.is_symlink():
        raise ValueError("Choose a new .psd file.")
    with Image.open(_project_path(project, name), formats=("PNG", "JPEG")) as composite:
        if composite.size not in {(1280, 720), (2560, 1440)}:
            raise ValueError("Unexpected project canvas size.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        stream = destination.open("xb")
        try:
            with stream:
                _write_stack(stream, project, composite)
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
    return destination
