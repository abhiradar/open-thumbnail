"""Build a reviewable, offline package from a bundle of source designs."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from open_thumbnail import auditor, exporter, linter, models, renderer


def build_bundle(
    source: Path,
    destination: Path,
    *,
    layers: bool = False,
    use_browser_sheet: bool = True,
) -> dict[str, Any]:
    """Keep source designs separate from the manifest of finished variant images."""
    bundle = models.load_bundle(source)
    if not 1 <= len(bundle.variants) <= 4:
        raise ValueError("Build requires one to four designs.")
    ids = exporter.variant_ids(bundle)
    if any(v.image and not v.html_path for v in bundle.variants):
        raise ValueError("Use subject_image for an input photo. Use export for finished images.")
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise FileExistsError("Choose an empty output directory to preserve previous builds.")
    destination.mkdir(parents=True, exist_ok=True)
    report = linter.lint_bundle(bundle)
    (destination / "lint.json").write_text(json.dumps(report.to_dict(), indent=2) + "\n", encoding="utf-8")
    rendered = []
    audits = {}
    for vid, design in zip(ids, bundle.variants, strict=True):
        project = destination / "projects" / vid
        result = renderer.render_thumbnail(
            spec=design, base_dir=source.resolve().parent,
            output_path=project / "render.png", project_dir=project, export_layers=layers,
        )
        image = Path(result["output_path"])
        audit = auditor.audit_thumbnail(image, title=design.title, use_browser_sheet=use_browser_sheet)
        audits[vid] = {"status": audit["status"], "report": audit["report_json"]}
        portable = json.loads((project / "scene.json").read_text(encoding="utf-8"))["spec"]
        portable.update(id=vid, image=f"projects/{vid}/{image.name}", html_path=f"projects/{vid}/source.html")
        for key in ("background_image", "subject_image", "before_image", "after_image"):
            portable[key] = ""
        rendered.append(models.ThumbnailSpec.from_dict(portable))

    manifest = destination / "bundle.json"
    ready = replace(bundle, variants=rendered)
    manifest.write_text(json.dumps(ready.to_dict(), indent=2) + "\n", encoding="utf-8")
    package = exporter.export_bundle(manifest, destination / "export", compare=True,
                                     use_browser_sheet=use_browser_sheet)
    return {
        "manifest": manifest.as_posix(),
        "lint_status": report.status,
        "audits": audits,
        "creative_review": "pending",
        "has_failures": report.status == "fail" or any(a["status"] == "fail" for a in audits.values()),
        **package,
    }
