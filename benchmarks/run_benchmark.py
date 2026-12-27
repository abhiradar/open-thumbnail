"""Run the 10-case open-thumbnail benchmark and build a labeled 5x2 comparison grid."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BENCH_DIR = Path(__file__).resolve().parent
CASES_PATH = BENCH_DIR / "cases.json"


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = [
        "segoeuib.ttf" if bold else "segoeui.ttf",
        "arialbd.ttf" if bold else "arial.ttf",
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def build_contact_sheet(
    items: list[tuple[dict, Path]],
    out_path: Path,
    *,
    header_title: str,
    header_subtitle: str,
    cols: int = 2,
    rows: int = 5,
) -> Path:
    tile_w, tile_h = 640, 360
    label_h = 64
    pad = 20
    header_h = 84

    canvas_w = pad + cols * (tile_w + pad)
    canvas_h = header_h + pad + rows * (tile_h + label_h + pad)
    canvas = Image.new("RGB", (canvas_w, canvas_h), (10, 14, 22))
    draw = ImageDraw.Draw(canvas)

    f_title = _load_font(34, bold=True)
    f_sub = _load_font(18, bold=False)
    f_case = _load_font(18, bold=True)
    f_meta = _load_font(15, bold=False)

    draw.text((pad, 16), header_title, fill=(248, 250, 252), font=f_title)
    draw.text((pad, 56), header_subtitle, fill=(148, 163, 184), font=f_sub)
    draw.line([(pad, header_h - 4), (canvas_w - pad, header_h - 4)], fill=(51, 65, 85), width=2)

    for idx, (case, img_path) in enumerate(items):
        r = idx // cols
        c = idx % cols
        x = pad + c * (tile_w + pad)
        y = header_h + pad + r * (tile_h + label_h + pad)

        # Card frame
        draw.rounded_rectangle((x - 2, y - 2, x + tile_w + 2, y + tile_h + label_h + 2), radius=10, fill=(17, 24, 39), outline=(51, 65, 85), width=2)
        with Image.open(img_path) as im:
            thumb = im.convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        canvas.paste(thumb, (x, y))

        # Case badge overlaid neatly on footer bar (never obstructing the thumbnail image)
        fy = y + tile_h
        tpl = case["spec"].get("template", "custom-html")
        header_line = f"#{case['case_num']:02d}  {case['niche']}  ·  [{tpl}]"
        title_snippet = case["spec"]["title"]
        if len(title_snippet) > 68:
            title_snippet = title_snippet[:65] + "..."
        draw.text((x + 12, fy + 8), header_line, fill=(56, 189, 248), font=f_case)
        draw.text((x + 12, fy + 34), title_snippet, fill=(226, 232, 240), font=f_meta)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    return out_path


def run(mode: str, skip_fixtures: bool = False) -> None:
    from open_thumbnail import auditor, linter, models, renderer

    # Keep serialized paths portable, independent of the caller's current directory.
    if Path.cwd() != BENCH_DIR.parent:
        raise ValueError("Run the benchmark from the repository root.")
    bench = Path("benchmarks")
    if not skip_fixtures:
        from generate_fixtures import generate_all

        generate_all()

    data = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    cases = data["cases"]
    out_dir = bench / f"{mode}_cases"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(models.SCORE_MEANING)
    rendered_items: list[tuple[dict, Path]] = []
    summary_rows: list[dict] = []

    for case in cases:
        spec = models.ThumbnailSpec.from_dict(case["spec"])
        out_png = out_dir / f"{case['id']}.png"

        render_res = renderer.render_thumbnail(
            spec=spec,
            output_path=out_png,
            scale=1,
            extract_dom=True,
            base_dir=BENCH_DIR,
        )
        final_img = Path(render_res["output_path"])
        lint_rep = linter.lint_spec(spec)
        audit_rep = auditor.audit_thumbnail(
            final_img,
            title=spec.title,
            dom_metrics_path=Path(render_res["dom_report_path"]) if render_res.get("dom_report_path") else None,
            output_sheet=out_dir / f"{case['id']}_sheet.png",
            output_json=out_dir / f"{case['id']}_audit.json",
            use_browser_sheet=False,
        )
        rendered_items.append((case, final_img))
        summary_rows.append(
            {
                "case_num": case["case_num"],
                "id": case["id"],
                "niche": case["niche"],
                "template": spec.template,
                "lint_status": lint_rep.status,
                "lint_score": lint_rep.score,
                "audit_status": audit_rep["status"],
                "audit_score": audit_rep["score"],
                "bytes": render_res["bytes"],
                "audit_findings": [f["code"] for f in audit_rep["findings"]],
                "lint_findings": [f.code for f in lint_rep.findings],
            }
        )
        print(
            f"[{mode}] #{case['case_num']:02d} {case['id']}: "
            f"lint={lint_rep.status}/{lint_rep.score} audit={audit_rep['status']}/{audit_rep['score']} "
            f"({render_res['bytes']:,}B)"
        )

    grid_path = BENCH_DIR / f"{mode}_10up.png"
    label = "Baseline" if mode == "before" else "Upgraded Suite"
    build_contact_sheet(
        rendered_items,
        grid_path,
        header_title=f"open-thumbnail 10-Case Eval Grid — {mode.upper()} ({label})",
        header_subtitle="2x5 deterministic synthetic benchmark across 10 video niches · 1280x720 source renders scaled to 640x360",
        cols=2,
        rows=5,
    )
    report_path = BENCH_DIR / f"{mode}_summary.json"
    report_path.write_text(
        json.dumps(
            {
                "mode": mode,
                "grid": grid_path.relative_to(BENCH_DIR.parent).as_posix(),
                "score_meaning": models.SCORE_MEANING,
                "cases": summary_rows,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Wrote grid: {grid_path}")
    print(f"Wrote summary: {report_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run open-thumbnail 10-case benchmark.")
    parser.add_argument("--mode", choices=("before", "after"), default="after")
    parser.add_argument("--skip-fixtures", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(BENCH_DIR))
    run(args.mode, skip_fixtures=args.skip_fixtures)


if __name__ == "__main__":
    main()
