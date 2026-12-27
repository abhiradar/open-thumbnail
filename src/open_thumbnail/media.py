"""Optional ffmpeg wrapper extracting sharpest pose/video frames via pure-NumPy Laplacian variance."""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw


def score_sharpness_laplacian(image: Image.Image) -> float:
    """Compute variance of the discrete 2D Laplacian (higher = sharper, less motion blur)."""
    gray = np.asarray(image.convert("L"), dtype=np.float64)
    if gray.shape[0] < 3 or gray.shape[1] < 3:
        return 0.0
    lap = (
        gray[:-2, 1:-1]
        + gray[2:, 1:-1]
        + gray[1:-1, :-2]
        + gray[1:-1, 2:]
        - 4.0 * gray[1:-1, 1:-1]
    )
    return float(np.var(lap))


def extract_sharpest_frames(
    video_path: Path,
    output_dir: Path,
    *,
    sample_fps: float = 2.0,
    top_k: int = 8,
) -> dict[str, Any]:
    """Sample candidate frames from a video/pose clip with ffmpeg and keep the top_k sharpest."""
    if not math.isfinite(sample_fps) or sample_fps <= 0:
        raise ValueError(f"sample_fps must be a finite number > 0 (got {sample_fps}).")
    if top_k < 1:
        raise ValueError(f"top_k must be >= 1 (got {top_k}).")
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError(
            "ffmpeg not found on PATH. Install ffmpeg to use extract-frames (see: open-thumbnail doctor)."
        )
    src = Path(video_path)
    if not src.exists():
        raise FileNotFoundError(f"Video file not found: {src}")

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    selected: list[dict[str, Any]] = []
    thumbs: list[tuple[Image.Image, str]] = []

    with tempfile.TemporaryDirectory(prefix="ot_frames_") as tmp_str:
        raw_dir = Path(tmp_str)
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(src),
                "-vf",
                f"fps={sample_fps}",
                str(raw_dir / "frame_%05d.png"),
            ],
            check=True,
        )

        candidates = sorted(raw_dir.glob("frame_*.png"))
        if not candidates:
            raise RuntimeError(f"No frames extracted from {src}.")

        scored: list[tuple[float, Path]] = []
        for path in candidates:
            with Image.open(path) as im:
                scored.append((score_sharpness_laplacian(im), path))
        scored.sort(key=lambda item: item[0], reverse=True)
        winners = scored[: max(1, top_k)]

        for rank, (sharpness, src_frame) in enumerate(winners, start=1):
            dest = out_dir / f"top_{rank:02d}_{src_frame.name}"
            shutil.copy2(src_frame, dest)
            selected.append({"rank": rank, "path": str(dest), "sharpness": round(sharpness, 2)})
            with Image.open(dest) as im:
                thumbs.append((im.convert("RGB").resize((320, 180), Image.Resampling.LANCZOS), f"#{rank} ({sharpness:.0f})"))

    cols = min(4, len(thumbs))
    rows = math.ceil(len(thumbs) / cols)
    sheet = Image.new("RGB", (cols * 336 + 16, rows * 212 + 16), (11, 18, 32))
    draw = ImageDraw.Draw(sheet)
    for idx, (thumb, label) in enumerate(thumbs):
        r, c = divmod(idx, cols)
        x = 16 + c * 336
        y = 16 + r * 212
        sheet.paste(thumb, (x, y))
        draw.text((x + 6, y + 184), label, fill=(226, 232, 240))
    sheet_path = out_dir / "contact_sheet.png"
    sheet.save(sheet_path, format="PNG")

    return {
        "video": str(src),
        "sample_fps": sample_fps,
        "frames": selected,
        "contact_sheet": str(sheet_path),
    }
