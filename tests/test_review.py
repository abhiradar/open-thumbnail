from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image
from typer.testing import CliRunner

from open_thumbnail import auditor, linter, models, review
from open_thumbnail.cli import app
from open_thumbnail.pipeline import build_bundle


def test_quickstart_bundle_passes_lint():
    source = Path(__file__).resolve().parents[1] / "examples" / "build.json"
    report = linter.lint_bundle(models.load_bundle(source))
    assert report.status == "pass", report.findings


def test_tv_checks_each_primary_line_and_focal_region():
    dom = {
        "text_boxes": [
            {"role": "primary", "y": 100, "h": 300,
             "lines": [{"y": 100, "h": 100}, {"y": 335, "h": 100}]},
            {"role": "secondary", "y": 500, "h": 25},
        ],
        "focal_boxes": [{"role": "proof", "y": 361, "h": 40}, {"y": 320, "h": 100}],
    }
    assert review.tv_visibility(dom) == (0.25, ["proof"])
    del dom["text_boxes"][0]["lines"]
    assert review.tv_visibility(dom) == (pytest.approx(260 / 300), ["proof"])
    assert review.tv_visibility({}) == (None, [])


def test_reuse_is_advisory_and_differentiates_recolors():
    def design(color, left):
        image = Image.new("RGB", (320, 180))
        image.paste(color, (left, 0, left + 80, 180))
        return {"img": image, "dom_metrics": {"image_sha256": ["shared", "shared"]}}

    items = [design("red", 20), design("red", 20), design("blue", 20), design("white", 150)]
    items[3].pop("dom_metrics")
    same, tint, different, *_ = review.compare_designs(items)
    assert same["flags"] == ["NEAR_DUPLICATE", "SHARED_ARTWORK"]
    assert tint["flags"] == ["SIMILAR_LAYOUT", "SHARED_ARTWORK"]
    assert tint["shared_image_count"] == 1
    assert different["flags"] == []
    assert different["shared_image_count"] is None


def test_blind_sheet_crops_and_ignores_title_and_rank(tmp_path):
    image = Image.new("RGB", (320, 180), "red")
    image.paste("blue", (0, 90, 320, 180))
    preview = tmp_path / "blind.png"
    review.blind_sheet([{"img": image, "title": "first", "score": 70}], preview)
    original = preview.read_bytes()
    review.blind_sheet([{"img": image, "title": "second", "score": 10}], preview)
    assert preview.read_bytes() == original
    with Image.open(preview) as sheet:
        assert sheet.size == (344, 568)
        assert sheet.getpixel((172, 350)) == (255, 0, 0)
        assert sheet.getpixel((172, 520)) == (0, 0, 255)


def test_comparison_cannot_overwrite_input_with_blind_preview(tmp_path):
    source = tmp_path / "preview_blind.png"
    Image.new("RGB", (1280, 720)).save(source)
    original = source.read_bytes()
    with pytest.raises(ValueError, match="separate"):
        auditor.compare_variants([{"image": source}], output_sheet=tmp_path / "preview.png")
    assert source.read_bytes() == original


@pytest.mark.parametrize("ids", [["a", "A"], ["CON"], ["comparison_sheet_blind"], ["../bad"], list("abcde")])
def test_build_rejects_invalid_ids_before_writing(tmp_path, ids):
    source = tmp_path / "input.json"
    source.write_text(json.dumps({"variants": [{"id": name, "title": "Example"} for name in ids]}))
    with pytest.raises(ValueError, match="variant id|one to four"):
        build_bundle(source, tmp_path / "out")
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("ids", ["a", "ab"])
def test_build_keeps_dom_and_requires_a_real_review(tmp_path, ids):
    src = tmp_path / "source.json"
    out = tmp_path / "build"
    Image.new("RGB", (160, 90), "orange").save(tmp_path / "input.png")
    html = """<html><body style="background:#132;font:90px Arial;color:white">
    <div data-ot-text="primary" style="position:absolute;top:200px">First<br>Second</div>
    <img data-ot-focal="proof" src="input.png" style="position:absolute;left:750px;top:420px">
    </body></html>"""
    (tmp_path / "design.html").write_text(html)
    src.write_text(json.dumps({"variants": [
        {"id": vid, "html_path": "design.html", "title": "Test", "angle": vid} for vid in ids
    ]}))
    result = CliRunner().invoke(app, ["build", str(src), "-o", str(out), "--no-browser-sheet", "--json"])
    assert result.stdout.startswith("{"), result.output
    payload = json.loads(result.stdout)
    assert result.exit_code == int(payload["has_failures"])
    assert Path(payload["blind_sheet"]).is_file()
    assert Path(payload["packaging_md"]).is_file()
    assert (out / "lint.json").is_file()
    assert (out / "projects" / "a" / "source.html").is_file()
    report = json.loads(Path(payload["comparison_json"]).read_text(encoding="utf-8"))
    assert report["comparison_sheet"] == "comparison_sheet.png"
    assert report["variants"][0]["image"] == "a.png"
    assert tmp_path.as_posix() not in json.dumps(report)
    assert report["creative_review"]["status"] == "pending"
    if len(ids) == 1:
        assert report["design_pairs"] == []
        lint = json.loads((out / "lint.json").read_text(encoding="utf-8"))
        expected = linter.lint_spec(models.load_bundle(src).variants[0])
        assert lint == expected.to_dict()
    else:
        assert report["design_pairs"][0]["flags"] == ["NEAR_DUPLICATE", "SHARED_ARTWORK"]
    first = report["variants"][0]
    assert first["audit_mode"] == "dom+pixel"
    warnings = {f["code"] for f in first["findings"]}
    assert {"DOM_TV_FOCAL_HIDDEN", "DOM_TV_TOP_HALF"} <= warnings
    with pytest.raises(FileExistsError):
        build_bundle(src, out)


def test_audit_keeps_machine_paths_out_of_saved_reports(tmp_path):
    image = tmp_path / "frame.png"
    Image.new("RGB", (1280, 720), "white").save(image)
    with pytest.raises(ValueError, match="separate"):
        auditor.audit_thumbnail(image, output_json=image, use_browser_sheet=False)
    report = auditor.audit_thumbnail(image, use_browser_sheet=False)
    assert Path(report["image"]) == image
    saved = json.loads(Path(report["report_json"]).read_text(encoding="utf-8"))
    assert saved["image"] == "frame.png"
    assert saved["review_sheet"] == "frame_audit_sheet.png"
    assert tmp_path.as_posix() not in json.dumps(saved)


def test_unmarked_ui_copy_is_counted_without_storing_the_text(tmp_path):
    from open_thumbnail import renderer

    page = tmp_path / "source.html"
    page.write_text("""<html><body><main class="ot-canvas">
        <h1 data-ot-text="primary">FREE KEY</h1>
        <p>Quota cap three four five six seven eight nine ten eleven</p>
        <div hidden>this part is not shown</div>
    </main></body></html>""")
    path = tmp_path / "render.png"
    rendered = renderer.render_thumbnail(html_path=page, output_path=path)
    assert rendered["dom_metrics"]["visible_word_count"] == 13
    assert "eleven" not in json.dumps(rendered["dom_metrics"])
    report = auditor.audit_thumbnail(path, use_browser_sheet=False)
    assert {"DOM_COPY_DENSITY", "DOM_STATUS_COPY"} <= {f["code"] for f in report["findings"]}
