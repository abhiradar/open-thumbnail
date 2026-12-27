"""Editable layered project export, selective layer replacement, versioning, and transparent asset helpers."""

from __future__ import annotations

import hashlib
import html as html_lib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from open_thumbnail import renderer
from open_thumbnail.models import ThumbnailSpec

LAYER_NAMES: tuple[str, ...] = tuple(name for name, _ in renderer.LAYER_ORDER)
_LAYER_FILE_MAP: dict[str, str] = dict(renderer.LAYER_ORDER)
_LAYER_ALIASES: dict[str, str] = {
    "lighting_scrims": "lighting",
    "scrims": "lighting",
    "scrim": "lighting",
    "callout": "callouts",
    "overlay": "callouts",
    "fg": "subject",
    "bg": "background",
}
_SAFE_LABEL_RE = re.compile(r"[^a-zA-Z0-9._-]+")
_IMG_SRC_RE = re.compile(r"""(<img\b[^>]*?\ssrc\s*=\s*)(["'])(.*?)\2""", re.I | re.S)
_CSS_URL_RE = re.compile(r"""\burl\(\s*(?:"([^"]*)"|'([^']*)'|([^()'"]+))\s*\)""", re.I)
_FONT_TYPES = {".woff2", ".woff", ".ttf", ".otf"}
_IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif", ".bmp", ".ico"}
_VOID_TAGS = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"})


def _normalize_layer_name(raw: str) -> str:
    cleaned = raw.strip().lower()
    cleaned = _LAYER_ALIASES.get(cleaned, cleaned)
    if cleaned not in _LAYER_FILE_MAP:
        raise ValueError(f"Unknown layer '{raw}'. Choose one of: {', '.join(LAYER_NAMES)}")
    return cleaned


def _sanitize_label(label: str) -> str:
    cleaned = _SAFE_LABEL_RE.sub("-", label.strip()).strip("-.")
    if not cleaned:
        raise ValueError(f"Invalid version label: {label!r}")
    return cleaned


def _next_version_label(project_dir: Path) -> str:
    versions_dir = project_dir / "versions"
    if not versions_dir.exists():
        return "v1"
    nums: list[int] = []
    for child in versions_dir.iterdir():
        if child.is_dir():
            m = re.fullmatch(r"v(\d+)", child.name)
            if m:
                nums.append(int(m.group(1)))
    return f"v{(max(nums) + 1) if nums else 1}"


def _write_json_lf(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")


def _project_path(project: Path, relative: str) -> Path:
    """Reject redirected writes, including symlinked parent directories."""
    target = project / relative
    if target.resolve() != target.absolute() or not target.resolve().is_relative_to(project.resolve()):
        raise ValueError(f"Unsafe project path: {relative}")
    return target


def _version_label(project: Path, version_label: str | None) -> str:
    label = _sanitize_label(version_label) if version_label else _next_version_label(project)
    if _project_path(project, f"versions/{label}").exists():
        raise FileExistsError(f"Version '{label}' already exists")
    return label


def _copy_asset(src: Path, project: Path) -> dict[str, str]:
    suffix = src.suffix.lower()
    if suffix not in _IMAGE_TYPES | _FONT_TYPES:
        raise ValueError(f"Expected an image or font asset: {src.name}")
    assets = _project_path(project, "assets")
    assets.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    if src.parent == assets and _SAFE_LABEL_RE.search(src.name) is None:
        name = src.name
    else:
        stem = _SAFE_LABEL_RE.sub("_", src.stem).strip("_.")[:80] or "asset"
        name = f"{stem}_{digest[:16]}{suffix}"
        target = _project_path(project, f"assets/{name}")
        if not target.exists():
            shutil.copyfile(src, target)
        elif src.read_bytes() != target.read_bytes():
            raise FileExistsError(f"Asset collision: {name}")

    if src.parent == renderer.FONTS_DIR and suffix in _FONT_TYPES:
        for notice in renderer.FONTS_DIR.glob("OFL-*.txt"):
            dest = _project_path(project, f"assets/{notice.name}")
            if not dest.exists():
                shutil.copyfile(notice, dest)
    kind = "font" if suffix in _FONT_TYPES else "image"
    return {"path": f"assets/{name}", "kind": kind, "source_name": src.name, "sha256": digest}


def _localize_assets(
    html_content: str,
    project_dir: Path,
    *,
    base_dir: Path | None = None,
) -> tuple[str, list[dict[str, str]]]:
    """Localize image and CSS references once per source, retaining SVG fragments."""
    base = (base_dir or project_dir).resolve()
    copied: dict[Path, dict[str, str]] = {}

    def localize(value: str) -> str | None:
        val = value.strip()
        if not val or val.lower().startswith(("http:", "https:", "data:", "#")):
            return None
        parsed = urlsplit(val)
        path = unquote(parsed.path, errors="strict").replace("\\", "/")
        if parsed.netloc or path.startswith("//") or (parsed.scheme and parsed.scheme != "file"):
            raise ValueError("Network paths and unsupported asset schemes are blocked.")
        if re.match(r"^/[a-zA-Z]:/", path):
            path = path[1:]
        candidate = Path(path)
        src = (base / candidate).resolve()
        if not candidate.is_absolute() and not src.is_relative_to(base):
            raise ValueError("Relative asset escapes its source directory.")
        if not src.is_file():
            raise FileNotFoundError(f"Missing local asset: {src}")
        if src not in copied:
            copied[src] = _copy_asset(src, project_dir)
        return copied[src]["path"] + ("#" + parsed.fragment if parsed.fragment else "")

    def sub_img(match: re.Match[str]) -> str:
        prefix, quote, url = match.groups()
        updated = localize(html_lib.unescape(url))
        return f"{prefix}{quote}{html_lib.escape(updated, quote=True)}{quote}" if updated else match[0]

    def sub_css(match: re.Match[str]) -> str:
        url = next(part for part in match.groups() if part is not None)
        updated = localize(html_lib.unescape(url))
        if not updated:
            return match[0]
        quote = '"' if match[1] is not None else "'" if match[2] is not None else ""
        return f"url({quote}{updated}{quote})"

    # A visible headline such as "url(example)" is copy, not a file reference.
    styles = re.compile(r"""<style\b[^>]*>.*?</style\s*>|\sstyle\s*=\s*(?:"[^"]*"|'[^']*')""", re.I | re.S)
    updated = styles.sub(lambda m: _CSS_URL_RE.sub(sub_css, m[0]), _IMG_SRC_RE.sub(sub_img, html_content))
    return updated, list({item["path"]: item for item in copied.values()}.values())


def _record_artwork(result: dict[str, Any], assets: list[dict[str, str]]) -> None:
    if result.get("dom_metrics") is not None:
        result["dom_metrics"]["image_sha256"] = sorted({
            a["sha256"] for a in assets if a["kind"] == "image"
        })


def _portable_spec(spec: ThumbnailSpec | None, assets: list[dict[str, str]]) -> dict[str, Any] | None:
    if spec is None:
        return None
    data = spec.to_dict()
    paths = {asset["source_name"]: asset["path"] for asset in assets}
    for key in ("image", "subject_image", "background_image", "before_image", "after_image"):
        if data.get(key):
            data[key] = paths.get(Path(data[key]).name, "")
    if data.get("html_path"):
        data["html_path"] = "source.html"
    return data


def _save_version_snapshot(
    project_dir: Path,
    version_label: str,
    scene: dict[str, Any],
    source_html: str,
    rendered_png: Path,
) -> Path:
    safe_label = _sanitize_label(version_label)
    version_dir = project_dir / "versions" / safe_label
    if version_dir.exists():
        raise FileExistsError(f"Version '{safe_label}' already exists under {project_dir / 'versions'}")
    version_dir.mkdir(parents=True, exist_ok=False)
    source_html = re.sub(r'(\bsrc\s*=\s*["\x27]|url\(["\x27]?)assets/', r"\g<1>../../assets/", source_html, flags=re.I)
    (version_dir / "source.html").write_text(source_html, encoding="utf-8", newline="\n")
    _write_json_lf(version_dir / "scene.json", scene)
    render_dest = version_dir / rendered_png.name
    shutil.copy2(rendered_png, render_dest)
    return version_dir


def _extract_colors_and_fonts(spec: ThumbnailSpec | None, html_content: str) -> tuple[dict[str, str], list[str]]:
    colors: dict[str, str] = {}
    fonts: list[str] = []
    if spec is not None:
        colors = {
            "background": spec.bg_color,
            "accent": spec.accent_color,
            "accent_secondary": spec.accent_secondary,
        }
        if spec.font_display:
            fonts.append(spec.font_display)
    for m in re.finditer(r'font-family\s*:\s*"([^"]+)"', html_content):
        fam = m.group(1)
        if fam not in fonts:
            fonts.append(fam)
    return (colors, fonts)


def export_layered_project(
    html_content: str,
    output_image: Path,
    project_dir: Path,
    *,
    spec: ThumbnailSpec | None = None,
    base_dir: Path | None = None,
    export_layers: bool = True,
    version_label: str | None = None,
    scale: int = 1,
    max_bytes: int = 2_000_000,
    extract_dom: bool = True,
    allow_remote: bool = False,
) -> dict[str, Any]:
    """Export a self-contained editable project (source.html, assets/, scene.json, optional layers/ and version snapshot)."""
    project_dir = Path(project_dir).resolve()
    project_dir.mkdir(parents=True, exist_ok=True)
    output_image = Path(output_image)

    label = _version_label(project_dir, version_label)
    localized_html, assets_manifest = _localize_assets(html_content, project_dir, base_dir=base_dir)
    source_html_path = _project_path(project_dir, "source.html")

    layers_dir = _project_path(project_dir, "layers") if export_layers else None
    render_res = renderer.render_html_to_png(
        localized_html,
        output_path=output_image,
        width=1280,
        height=720,
        scale=scale,
        max_bytes=max_bytes,
        extract_dom=extract_dom,
        base_dir=project_dir,
        capture_layers_dir=layers_dir,
        allow_remote=allow_remote,
    )

    final_render_path = Path(render_res["output_path"]).resolve()
    project_render_copy = _project_path(project_dir, f"render{final_render_path.suffix.lower()}")
    if final_render_path != project_render_copy.resolve():
        shutil.copy2(final_render_path, project_render_copy)

    _record_artwork(render_res, assets_manifest)
    colors, fonts = _extract_colors_and_fonts(spec, localized_html)
    layer_records = render_res.get("layers") or []
    scene: dict[str, Any] = {
        "schema_version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "version_label": label,
        "canvas": {"width": render_res["width"], "height": render_res["height"], "scale": scale},
        "source_html": "source.html",
        "render_file": project_render_copy.name,
        "fonts": fonts,
        "colors": colors,
        "assets": assets_manifest,
        "layers_dir": "layers" if export_layers else None,
        "layers": [
            {
                **rec,
                "path": f"layers/{rec['file']}",
            }
            for rec in layer_records
        ],
        "spec": _portable_spec(spec, assets_manifest),
        "dom_metrics": render_res.get("dom_metrics"),
    }

    scene_path = _project_path(project_dir, "scene.json")
    if render_res.get("dom_metrics") is not None:
        _write_json_lf(_project_path(project_dir, "render.dom.json"), render_res["dom_metrics"])
    source_html_path.write_text(localized_html, encoding="utf-8", newline="\n")
    _write_json_lf(scene_path, scene)

    version_dir = _save_version_snapshot(project_dir, label, scene, localized_html, project_render_copy)

    render_res["project_dir"] = str(project_dir)
    render_res["source_html_path"] = str(source_html_path)
    render_res["scene_path"] = str(scene_path)
    render_res["version_label"] = label
    render_res["version_dir"] = str(version_dir)
    return render_res


def _find_layer_spans(doc: str, layer_name: str) -> list[tuple[int, int, str]]:
    """Locate outer HTML element spans carrying data-ot-layer='<layer_name>'."""
    tag_re = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9-]*)\b([^>]*)>", flags=re.DOTALL)
    attr_re = re.compile(r'\bdata-ot-layer\s*=\s*(["\'])([^"\']+)\1', flags=re.IGNORECASE)

    spans: list[tuple[int, int, str]] = []
    pos = 0
    while pos < len(doc):
        m = tag_re.search(doc, pos)
        if not m:
            break
        closing, tag_name, attrs = m.groups()
        tag_lower = tag_name.lower()
        if closing:
            pos = m.end()
            continue

        attr_m = attr_re.search(attrs)
        if not attr_m:
            pos = m.end()
            continue
        raw_layer = attr_m.group(2).strip().lower()
        norm_layer = _LAYER_ALIASES.get(raw_layer, raw_layer)
        if norm_layer != layer_name:
            pos = m.end()
            continue

        start = m.start()
        self_closing = attrs.rstrip().endswith("/") or tag_lower in _VOID_TAGS
        if self_closing:
            end = m.end()
            spans.append((start, end, tag_lower))
            pos = end
            continue

        depth = 1
        scan = m.end()
        end = len(doc)
        while depth > 0:
            inner_m = tag_re.search(doc, scan)
            if not inner_m:
                break
            in_close, in_name, in_attrs = inner_m.groups()
            in_lower = in_name.lower()
            if in_lower == tag_lower and not (in_attrs.rstrip().endswith("/") or in_lower in _VOID_TAGS):
                if in_close:
                    depth -= 1
                    if depth == 0:
                        end = inner_m.end()
                        break
                else:
                    depth += 1
            scan = inner_m.end()
        if depth:
            raise ValueError(f"Unclosed layer element: {tag_lower}")
        spans.append((start, end, tag_lower))
        pos = end
    return spans


def _default_element_for_asset(layer_name: str, rel_asset_path: str) -> str:
    esc = html_lib.escape(rel_asset_path, quote=True)
    if layer_name == "background":
        return f'<img class="ot-bg-img" src="{esc}" alt="background" data-ot-layer="background" />'
    if layer_name == "subject":
        return f'<img class="ot-subject-cutout" src="{esc}" alt="subject" data-ot-layer="subject" data-ot-focal="subject" />'
    return (
        f'<img src="{esc}" alt="{layer_name}" data-ot-layer="{layer_name}" '
        f'style="position:absolute;inset:0;width:100%;height:100%;object-fit:contain;pointer-events:none;" />'
    )


def _insert_into_canvas(doc: str, snippet: str, layer_name: str) -> str:
    """Insert a new layer snippet inside .ot-canvas at approximate semantic z-order."""
    canvas_open = re.search(r'<div\b[^>]*class\s*=\s*["\'][^"\']*\bot-canvas\b[^"\']*["\'][^>]*>', doc, flags=re.IGNORECASE)
    if not canvas_open:
        if re.search(r"</body>", doc, flags=re.IGNORECASE):
            return re.sub(r"</body>", lambda _: snippet + "\n</body>", doc, count=1, flags=re.IGNORECASE)
        return doc + "\n" + snippet

    target_idx = LAYER_NAMES.index(layer_name)
    # Insert right after the last existing element belonging to an earlier layer, or right after canvas open
    insert_pos = canvas_open.end()
    for earlier_name in LAYER_NAMES[:target_idx]:
        spans = _find_layer_spans(doc, earlier_name)
        if spans:
            insert_pos = max(insert_pos, spans[-1][1])
    return doc[:insert_pos] + "\n    " + snippet + doc[insert_pos:]


def replace_layer(
    project_dir: Path,
    layer_name: str,
    *,
    asset_path: Path | None = None,
    html_snippet: str | None = None,
    out_image: Path | None = None,
    version_label: str | None = None,
    export_layers: bool = True,
    allow_remote: bool = False,
) -> dict[str, Any]:
    """Swap a single semantic layer in an exported project and re-render without regenerating unchanged assets."""
    project_dir = Path(project_dir).resolve()
    scene_path = project_dir / "scene.json"
    source_html_path = project_dir / "source.html"
    if not scene_path.exists() or not source_html_path.exists():
        raise FileNotFoundError(f"Not an open-thumbnail layered project (missing scene.json or source.html): {project_dir}")
    if (asset_path is None) == (html_snippet is None):
        raise ValueError("Specify exactly one of asset_path or html_snippet.")

    norm_layer = _normalize_layer_name(layer_name)
    scene = json.loads(scene_path.read_text(encoding="utf-8"))
    doc = source_html_path.read_text(encoding="utf-8")

    label = _version_label(project_dir, version_label)
    spans = _find_layer_spans(doc, norm_layer)
    if asset_path is not None:
        src = Path(asset_path).resolve()
        if not src.is_file():
            raise FileNotFoundError(f"Replacement asset not found: {src}")
        if src.suffix.lower() not in _IMAGE_TYPES:
            raise ValueError("Replacement asset must be an image.")
        asset = _copy_asset(src, project_dir)
        rel = asset["path"]
        snippet = _default_element_for_asset(norm_layer, rel)
        if len(spans) == 1:
            start, end, _ = spans[0]
            block = doc[start:end]
            if len(_IMG_SRC_RE.findall(block)) == 1:
                snippet = _IMG_SRC_RE.sub(lambda m: f'{m[1]}"{rel}"', block)
        additions = [asset]
    else:
        assert html_snippet is not None
        snippet = html_snippet.strip()
        names = re.findall(r"""\bdata-ot-layer\s*=\s*["']([^"']+)["']""", snippet, re.I)
        if any(_normalize_layer_name(name) != norm_layer for name in names):
            raise ValueError("Snippet names a different layer.")
        if not names:
            snippet = f'<div data-ot-layer="{norm_layer}">{snippet}</div>'
        snippet, additions = _localize_assets(snippet, project_dir)

    # Both replacement modes own the whole semantic layer, including disjoint spans.
    if spans:
        for start, end, _ in reversed(spans[1:]):
            doc = doc[:start] + doc[end:]
        start, end, _ = spans[0]
        doc = doc[:start] + snippet + doc[end:]
    else:
        doc = _insert_into_canvas(doc, snippet, norm_layer)
    scene["last_modified_layer"] = norm_layer
    scene["assets"] = list(scene.get("assets") or []) + additions
    return _render_revision(
        project_dir, scene, doc, output_path=out_image, export_layers=export_layers,
        label=label, scale=int((scene.get("canvas") or {}).get("scale", 1)),
        allow_remote=allow_remote,
    )


def rerender_project(
    project_dir: Path,
    *,
    output_path: Path | None = None,
    export_layers: bool = False,
    version_label: str | None = None,
    scale: int | None = None,
    max_bytes: int = 2_000_000,
    extract_dom: bool = True,
    allow_remote: bool = False,
) -> dict[str, Any]:
    """Re-render an existing layered project directory from source.html and save a new immutable version snapshot."""
    project_dir = Path(project_dir).resolve()
    scene_path = project_dir / "scene.json"
    source_html_path = project_dir / "source.html"
    if not scene_path.exists() or not source_html_path.exists():
        raise FileNotFoundError(f"Not an open-thumbnail layered project (missing scene.json or source.html): {project_dir}")

    scene = json.loads(scene_path.read_text(encoding="utf-8"))
    source_html = source_html_path.read_text(encoding="utf-8")
    if scale is None:
        scale = int((scene.get("canvas") or {}).get("scale", 1))
    return _render_revision(
        project_dir, scene, source_html, output_path=output_path, export_layers=export_layers,
        label=_version_label(project_dir, version_label), scale=scale, max_bytes=max_bytes,
        extract_dom=extract_dom, allow_remote=allow_remote,
    )


def _render_revision(
    project_dir: Path, scene: dict[str, Any], source_html: str, *, output_path: Path | None,
    export_layers: bool, label: str, scale: int, allow_remote: bool,
    max_bytes: int = 2_000_000, extract_dom: bool = True,
) -> dict[str, Any]:
    if scale not in (1, 2):
        raise ValueError("Invalid project scale.")
    source_html_path = _project_path(project_dir, "source.html")
    scene_path = _project_path(project_dir, "scene.json")
    render_name = str(scene.get("render_file") or "render.png")
    if render_name not in {"render.png", "render.jpeg", "render.jpg"}:
        raise ValueError("Unsafe render_file in scene.json")
    target_out = Path(output_path) if output_path else _project_path(project_dir, render_name)
    source_html, active = _localize_assets(source_html, project_dir)
    known = {a["path"]: a for a in scene.get("assets", [])}
    for asset in active:
        previous = known.get(asset["path"])
        if previous and previous.get("source_name"):
            asset["source_name"] = previous["source_name"]
    scene["assets"] = active
    layers_dir = _project_path(project_dir, "layers") if export_layers else None

    render_res = renderer.render_html_to_png(
        source_html,
        output_path=target_out,
        width=1280,
        height=720,
        scale=scale,
        max_bytes=max_bytes,
        extract_dom=extract_dom,
        base_dir=project_dir,
        capture_layers_dir=layers_dir,
        allow_remote=allow_remote,
    )

    final_render_path = Path(render_res["output_path"]).resolve()
    project_render_copy = _project_path(project_dir, f"render{final_render_path.suffix.lower()}")
    if final_render_path != project_render_copy.resolve():
        shutil.copy2(final_render_path, project_render_copy)

    _record_artwork(render_res, active)
    renderer.write_dom_sidecar(render_res)
    if final_render_path != project_render_copy and render_res.get("dom_metrics") is not None:
        _write_json_lf(_project_path(project_dir, "render.dom.json"), render_res["dom_metrics"])

    scene["updated_at"] = datetime.now(timezone.utc).isoformat()
    scene["version_label"] = label
    scene["render_file"] = project_render_copy.name
    scene["canvas"] = {"width": render_res["width"], "height": render_res["height"], "scale": scale}
    if export_layers and render_res.get("layers") is not None:
        scene["layers_dir"] = "layers"
        scene["layers"] = [{**rec, "path": f"layers/{rec['file']}"} for rec in render_res["layers"]]
    else:
        scene["layers_dir"] = None
        scene["layers"] = []
    scene["dom_metrics"] = render_res.get("dom_metrics")

    source_html_path.write_text(source_html, encoding="utf-8", newline="\n")
    _write_json_lf(scene_path, scene)
    version_dir = _save_version_snapshot(project_dir, label, scene, source_html, project_render_copy)

    render_res["project_dir"] = str(project_dir)
    render_res["source_html_path"] = str(source_html_path)
    render_res["scene_path"] = str(scene_path)
    render_res["version_label"] = label
    render_res["version_dir"] = str(version_dir)
    return render_res


def list_versions(project_dir: Path) -> list[dict[str, Any]]:
    """Return ordered metadata records for every immutable version snapshot inside project_dir/versions/."""
    project_dir = Path(project_dir).resolve()
    versions_dir = project_dir / "versions"
    if not versions_dir.exists():
        return []

    records: list[dict[str, Any]] = []
    for child in sorted(versions_dir.iterdir(), key=lambda p: p.stat().st_mtime):
        if not child.is_dir():
            continue
        scene_file = child / "scene.json"
        meta: dict[str, Any] = {
            "version_label": child.name,
            "version_dir": str(child),
            "source_html_path": str(child / "source.html"),
            "scene_path": str(scene_file),
        }
        if scene_file.exists():
            try:
                scene = json.loads(scene_file.read_text(encoding="utf-8"))
                meta["created_at"] = scene.get("updated_at") or scene.get("created_at")
                meta["last_modified_layer"] = scene.get("last_modified_layer")
                render_name = scene.get("render_file") or "render.png"
                meta["render_path"] = str(child / render_name)
            except Exception:
                pass
        records.append(meta)
    return records


def export_transparent_asset(
    html_or_spec: ThumbnailSpec | str | Path,
    layer_name: str,
    output_path: Path,
    *,
    base_dir: Path | None = None,
    width: int = 1280,
    height: int = 720,
    scale: int = 1,
    allow_remote: bool = False,
) -> Path:
    """Capture a single semantic layer (e.g. 'subject', 'text', 'callouts') as a transparent RGBA PNG."""
    norm_layer = _normalize_layer_name(layer_name)
    out_path = Path(output_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    effective_base = base_dir
    if isinstance(html_or_spec, ThumbnailSpec):
        html_doc = renderer.build_template_html(html_or_spec, base_dir=base_dir, allow_remote=allow_remote)
    elif isinstance(html_or_spec, Path):
        html_doc = renderer.prepare_custom_html(html_or_spec)
        effective_base = html_or_spec.resolve().parent
    elif isinstance(html_or_spec, str):
        possible_path = Path(html_or_spec)
        if "\n" not in html_or_spec and "<" not in html_or_spec and possible_path.exists():
            html_doc = renderer.prepare_custom_html(possible_path)
            effective_base = possible_path.resolve().parent
        else:
            html_doc = html_or_spec
    else:
        raise TypeError(f"Unsupported html_or_spec type: {type(html_or_spec)!r}")

    import tempfile

    with tempfile.TemporaryDirectory(prefix="ot-layer-asset-") as tmp_dir:
        tmp_path = Path(tmp_dir)
        res = renderer.render_html_to_png(
            html_doc,
            output_path=tmp_path / "_composite.png",
            width=width,
            height=height,
            scale=scale,
            extract_dom=False,
            base_dir=effective_base,
            capture_layers_dir=tmp_path / "layers",
            only_layer=norm_layer,
            allow_remote=allow_remote,
        )
        records = res.get("layers") or []
        if not records:
            raise RuntimeError(f"Failed to capture layer '{norm_layer}'.")
        captured = tmp_path / "layers" / records[0]["file"]
        shutil.copy2(captured, out_path)
    return out_path
