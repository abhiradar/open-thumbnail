from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFilter

from open_thumbnail import media


def test_score_sharpness_ranks_sharp_above_blurred():
    sharp = Image.new("RGB", (640, 360), (20, 20, 20))
    draw = ImageDraw.Draw(sharp)
    for x in range(40, 600, 40):
        draw.rectangle((x, 60, x + 16, 300), fill=(255, 255, 255))
    blurred = sharp.filter(ImageFilter.GaussianBlur(radius=8))

    assert media.score_sharpness_laplacian(sharp) > media.score_sharpness_laplacian(blurred) * 5


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_extract_sharpest_frames_on_synthetic_video(tmp_path: Path):
    clip = tmp_path / "sample.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=duration=1:size=640x360:rate=10",
            "-pix_fmt",
            "yuv420p",
            str(clip),
        ],
        check=True,
        capture_output=True,
    )
    result = media.extract_sharpest_frames(clip, tmp_path / "frames", sample_fps=4.0, top_k=3)
    assert len(result["frames"]) == 3
    assert Path(result["contact_sheet"]).exists()
    assert result["frames"][0]["sharpness"] >= result["frames"][-1]["sharpness"]


@pytest.mark.parametrize("bad_fps", [0.0, -1.0, float("nan"), float("inf"), float("-inf")])
def test_extract_sharpest_frames_rejects_invalid_sample_fps(tmp_path: Path, bad_fps: float):
    with pytest.raises(ValueError, match="sample_fps"):
        media.extract_sharpest_frames(tmp_path / "clip.mp4", tmp_path / "out", sample_fps=bad_fps)


def test_extract_sharpest_frames_rejects_invalid_top_k(tmp_path: Path):
    with pytest.raises(ValueError, match="top_k"):
        media.extract_sharpest_frames(tmp_path / "clip.mp4", tmp_path / "out", sample_fps=1.0, top_k=0)
