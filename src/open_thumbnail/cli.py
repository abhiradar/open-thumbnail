"""Typer CLI entry point for open-thumbnail."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import typer

from open_thumbnail import (
    __version__,
    auditor,
    channel,
    cutout,
    doctor,
    exporter,
    linter,
    media,
    models,
    providers,
    renderer,
    stock,
)

app = typer.Typer(
    name="open-thumbnail",
    help="Zero-API-key YouTube thumbnail studio for AI coding agents (design, render, audit, export).",
    no_args_is_help=True,
)
channel_app = typer.Typer(
    name="channel",
    help="Manage channel brand kit (channel.json) and reference thumbnail style profiles.",
    no_args_is_help=True,
)
layer_app = typer.Typer(
    name="layer",
    help="Edit, re-render, and inspect versioned layered thumbnail projects.",
    no_args_is_help=True,
)
app.add_typer(channel_app, name="channel")
app.add_typer(layer_app, name="layer")


def _emit_json(payload: object) -> None:
    typer.echo(json.dumps(payload, indent=2))


def _load_optional_channel(channel_path: Path | None) -> models.ChannelProfile | None:
    if channel_path is None:
        return None
    return channel.load_channel_profile(channel_path)


@app.callback(invoke_without_command=True)
def _root_callback(
    version: bool = typer.Option(False, "--version", help="Print open-thumbnail version and exit.", is_eager=True),
) -> None:
    if version:
        typer.echo(f"open-thumbnail {__version__}")
        raise typer.Exit()


@app.command("doctor")
def cmd_doctor(
    as_json: bool = typer.Option(False, "--json", help="Emit structured JSON output."),
    browser_probe: bool = typer.Option(True, "--browser-probe/--no-browser-probe", help="Launch-test Chrome/Edge/Chromium."),
) -> None:
    """Check Python deps, browser engines, bundled OFL fonts, optional tools, and API key presence."""
    report = doctor.run_doctor(probe_browser=browser_probe)
    if as_json:
        _emit_json(report)
    else:
        typer.echo(doctor.format_doctor_report(report))


@app.command("brief")
def cmd_brief(
    topic: str = typer.Option("", "--topic", help="Video topic, optional with --title or --script."),
    script: Path | None = typer.Option(None, "--script", help="Path to script/transcript/outline file for starter HookBrief."),
    title: str = typer.Option("", "--title", help="Paired video title. Can be used without --topic."),
    context: str = typer.Option("", "--context", help="What happens in the video and what the viewer gains."),
    font: str | None = typer.Option(None, "--font", help="Anton, Barlow Condensed or Inter."),
    no_text: bool = typer.Option(False, "--no-text", help="Make the concept visual only, with no added copy."),
    reference: list[Path] = typer.Option(None, "--reference", help="Local style inspiration. Repeat for more images."),
    ask: bool = typer.Option(False, "--ask", help="Ask for missing title, context, type and reference preferences."),
    channel_path: Path | None = typer.Option(None, "--channel", help="Optional channel.json brand kit."),
    emotion: str | None = typer.Option(None, "--emotion", help="Single dominant emotion."),
    text: str | None = typer.Option(None, "--text", help="Short thumbnail hook text (<=5 words, empty allowed)."),
    template: str = typer.Option("action-consequence", "--template", help="Archetype template name."),
    out: Path | None = typer.Option(None, "--out", help="Optional path to write starter spec/brief JSON."),
    as_json: bool = typer.Option(False, "--json", help="Emit structured JSON output."),
) -> None:
    """Start from the title and payoff, with an optional interactive design brief."""
    try:
        profile = _load_optional_channel(channel_path)
        title, context, topic = title.strip(), context.strip(), topic.strip()
        no_text = no_text or (text is not None and not text.strip())
        if ask:
            if not title and not topic and not script:
                title = typer.prompt("Video title", err=True).strip()
            if not context and not script:
                context = typer.prompt("What happens or changes for the viewer?", default="", err=True).strip()
            if not no_text and not font:
                choices = "auto / Anton / Barlow Condensed / Inter"
                if text is None:
                    choices += " / none for no text"
                choice = typer.prompt(f"Headline style ({choices})", default="auto", err=True).strip()
                if choice.casefold() == "none":
                    no_text = True
                elif choice.casefold() != "auto":
                    font = choice
            if not reference:
                ref = typer.prompt("Reference image path (optional)", default="", err=True).strip().strip('"')
                if ref:
                    reference = [Path(ref)]
        if no_text and (font or (text and text.strip())):
            raise ValueError("Choose either --no-text or a headline and font.")
        if not (title or topic or script):
            raise ValueError("Pass --title, --topic or --script, or use --ask.")
        display = renderer.display_font(font) if font else (
            profile.font_pairing.get("display") if profile and profile.font_pairing else None
        ) or "Barlow Condensed"
        if out is not None:
            inputs = [script, channel_path, *(reference or [])]
            if channel_path:
                inputs.append(channel_path.with_suffix(".results.json"))
            if (out.is_symlink() or (out.exists() and out.stat().st_nlink > 1)
                    or any(out.resolve() == source.resolve() for source in inputs if source)):
                raise ValueError("Choose a separate output file for the brief.")
        style = channel.extract_style_profile_from_images(reference) if reference else None
        accent = "#FF5232"
        if profile and len(profile.palette) > 1:
            accent = profile.palette[1]
        elif style and style.dominant_palette:
            accent = max(style.dominant_palette, key=channel.color_spread)

        paired_title = title or (channel.starter_title(topic) if topic else "")
        # Only the script may supply fallback public metadata. Additional notes
        # stay in the private planning brief, including when no title is given.
        script_hook = None
        if script is not None:
            try:
                script_text = script.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                raise ValueError("Could not read the script as UTF-8.") from None
            script_hook = channel.extract_hook_brief_from_script(script_text, title=paired_title, channel=profile)
            paired_title = paired_title or script_hook.hook_candidates[0]["title_pair_idea"]
        hook = script_hook
        if context:
            material = f"{context}\n\n{script_text}" if script is not None else context
            hook = channel.extract_hook_brief_from_script(material, title=paired_title, channel=profile)
        if ask and not no_text and text is None:
            suggestions = script_hook or hook
            suggestion = suggestions.hook_candidates[0]["thumbnail_hook_hint"] if suggestions else ""
            text = typer.prompt("Short hook to show", default=suggestion, err=True).strip()
            no_text = not text
        if hook:
            for concept in hook.hook_candidates:
                if no_text or text is not None:
                    concept["thumbnail_hook_hint"] = "" if no_text else text
                concept["no_text"] = no_text
                if not no_text:
                    concept["font_display"] = display

        # The agent chooses the final hook. Do not publish arbitrary words from a script.
        spec = models.ThumbnailSpec(
            title=paired_title,
            topic=topic or paired_title,
            template=template,
            dominant_emotion=emotion or (hook.target_emotion if hook else "curiosity"),
            emotional_triggers=["contrast"],
            focal_points=["main subject", "decisive detail"],
            text="" if no_text else (text or ""),
            no_text=no_text,
            text_zone="top-left",
            promise=script_hook.promise if script_hook else "",
            accent_color=accent,
            font_display=display,
        )
        rep = linter.lint_spec(spec, channel_profile=profile)
        payload: dict[str, object] = {"spec": spec.to_dict(), "lint": rep.to_dict()}
        if hook:
            payload["hook_brief"] = hook.to_dict()
        if style:
            # Only derived observations leave this step, never file paths or reference names.
            observations = style.to_dict()
            observations.pop("sources", None)
            payload["reference_style"] = observations

        if channel_path is not None:
            payload["channel_results"] = channel.channel_results(channel_path)[-5:]

        if out is not None:
            out.parent.mkdir(parents=True, exist_ok=True)
            out_data = payload["hook_brief"] if script is not None and "hook_brief" in payload else spec.to_dict()
            out.write_text(json.dumps(out_data, indent=2) + "\n", encoding="utf-8", newline="\n")
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if as_json or script is None:
        _emit_json(payload)
    else:
        hb = payload["hook_brief"]
        assert isinstance(hb, dict)
        typer.echo(f"Starter HookBrief — target emotion: {hb['target_emotion']}")
        typer.echo(f"  Summary:  {hb['summary']}")
        typer.echo(f"  Why care: {hb['why_care']}")
        typer.echo(f"  Promise:  {hb['promise']}")
        typer.echo(f"  Candidates: {len(hb['hook_candidates'])} (run with --json for full brief)")
        if out is not None:
            typer.echo(f"  Saved:    {out}")


@app.command("lint")
def cmd_lint(
    spec_path: Path = typer.Argument(..., help="Path to ThumbnailSpec or BundleSpec JSON file."),
    channel_path: Path | None = typer.Option(None, "--channel", help="Optional channel.json for non-blocking brand checks."),
    as_json: bool = typer.Option(False, "--json", help="Emit structured JSON output."),
) -> None:
    """Validate concept psychology, <=5 words/<=2 lines (zero-text allowed), 1+1=3 overlap, safe zones, and A/B diversity."""
    try:
        profile = _load_optional_channel(channel_path)
        raw = json.loads(spec_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and "variants" in raw:
            report = linter.lint_bundle(models.BundleSpec.from_dict(raw), channel_profile=profile)
        else:
            report = linter.lint_spec(models.ThumbnailSpec.from_dict(raw), channel_profile=profile)
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if as_json:
        _emit_json(report.to_dict())
    else:
        typer.echo(f"Lint status: {report.status.upper()} (deterministic heuristic {report.score}/100, not CTR, overlap {report.overlap_ratio:.0%})")
        for f in report.findings:
            typer.echo(f"  [{f.severity.upper()}] {f.code}: {f.message}")
            if f.fix:
                typer.echo(f"         Fix: {f.fix}")
        typer.echo("\nTitle reframes:")
        for line in report.title_reframes:
            typer.echo(f"  - {line}")
    if report.status == "fail":
        raise typer.Exit(code=1)


# ---------- Channel Brand Kit & Reference Analysis ----------


@channel_app.command("init")
def cmd_channel_init(
    name: str = typer.Option(..., "--name", help="Channel display name."),
    niche: str = typer.Option("", "--niche", help="Channel niche (e.g. developer tutorials, documentary)."),
    palette: str = typer.Option("", "--palette", help="Comma-separated hex colors (e.g. '#0B1220,#FF5232,#00D1FF')."),
    display_font: str = typer.Option("Barlow Condensed", "--display-font", help="Preferred display font."),
    body_font: str = typer.Option("Inter", "--body-font", help="Preferred body font."),
    tone: str = typer.Option("", "--tone", help="Brand voice/visual tone."),
    motifs: str = typer.Option("", "--motifs", help="Comma-separated recurring visual motifs."),
    pose_library: str = typer.Option("", "--pose-library", help="Path to creator pose library folder."),
    audience_level: str = typer.Option("", "--audience-level", help="Target audience level (e.g. intermediate builders)."),
    out: Path = typer.Option(Path("channel.json"), "--out", "-o", help="Destination path for channel.json."),
    as_json: bool = typer.Option(False, "--json", help="Emit structured JSON output."),
) -> None:
    """Create a starter channel.json brand kit."""
    try:
        pal_list = [c.strip() for c in palette.split(",") if c.strip()] if palette.strip() else None
        motif_list = [m.strip() for m in motifs.split(",") if m.strip()] if motifs.strip() else None
        profile = channel.init_channel_profile(
            name=name,
            niche=niche,
            palette=pal_list,
            font_pairing={"display": display_font, "body": body_font},
            tone=tone,
            recurring_motifs=motif_list,
            pose_library_path=pose_library,
            audience_level=audience_level,
        )
        saved = channel.save_channel_profile(profile, out)
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if as_json:
        _emit_json({"path": saved.as_posix(), "channel": profile.to_dict()})
    else:
        typer.echo(f"Saved channel profile '{profile.name}' -> {saved.as_posix()}")


@channel_app.command("show")
def cmd_channel_show(
    channel_path: Path = typer.Argument(Path("channel.json"), help="Path to channel.json."),
    as_json: bool = typer.Option(False, "--json", help="Emit structured JSON output."),
) -> None:
    """Display a saved channel.json brand kit."""
    try:
        profile = channel.load_channel_profile(channel_path)
        results = channel.channel_results(channel_path)
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if as_json:
        _emit_json({**profile.to_dict(), "channel_results": results})
    else:
        typer.echo(f"Channel:  {profile.name}")
        if profile.niche:
            typer.echo(f"Niche:    {profile.niche}")
        typer.echo(f"Palette:  {', '.join(profile.palette) or '(none)'}")
        typer.echo(f"Fonts:    {profile.font_pairing}")
        if profile.tone:
            typer.echo(f"Tone:     {profile.tone}")
        if profile.recurring_motifs:
            typer.echo(f"Motifs:   {', '.join(profile.recurring_motifs)}")
        if profile.pose_library_path:
            typer.echo(f"Poses:    {profile.pose_library_path}")
        if profile.audience_level:
            typer.echo(f"Audience: {profile.audience_level}")
        for row in results[-5:]:
            typer.echo(f"  {row['test_id']} / {row['angle']} — {row['watch_share']}% watch time ({row['outcome']})")


@channel_app.command("record")
def cmd_channel_record(
    channel_path: Path = typer.Argument(..., help="Existing channel profile."),
    test_id: str = typer.Option(..., "--test-id", help="Local ID for the viewer test."),
    angle: str = typer.Option(..., "--angle", help="Distinct variant or angle label within this test."),
    watch_share: float = typer.Option(..., "--watch-share", help="Observed watch time share in percent."),
    outcome: str = typer.Option("inconclusive", "--outcome", help="winner, lost or inconclusive."),
    note: str = typer.Option("", "--note", help="Optional observation."),
) -> None:
    """Log an observed viewer test result privately for later briefs."""
    try:
        path = channel.record_result(channel_path, test_id=test_id, angle=angle, watch_share=watch_share,
                                     outcome=outcome, note=note)
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"Recorded local observation in {path}")


@channel_app.command("analyze-refs")
def cmd_channel_analyze_refs(
    images: list[Path] = typer.Argument(..., help="1–15 reference thumbnail image paths."),
    out: Path = typer.Option(Path("style-profile.json"), "--out", "-o", help="Output style-profile.json path."),
    as_json: bool = typer.Option(False, "--json", help="Emit structured JSON output."),
) -> None:
    """Extract quantitative traits from 1–15 reference thumbnails into style-profile.json."""
    try:
        style = channel.extract_style_profile_from_images(images)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(style.to_dict(), indent=2) + "\n", encoding="utf-8", newline="\n")
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if as_json:
        _emit_json(style.to_dict())
    else:
        typer.echo(f"Analyzed {len(style.sources)} reference(s) -> {out.as_posix()}")
        typer.echo(f"  Palette:  {', '.join(style.dominant_palette)}")
        typer.echo(f"  Mood:     {style.luminance_mood}")
        typer.echo(f"  Harmony:  {', '.join(style.color_harmony_modes)}")
        typer.echo(f"  Edges:    {style.edge_density_range}")
        typer.echo("  Note:     vision_interpretation_required=True (inspect refs visually for storytelling rules)")


# ---------- Media / Cutout / Optional Providers ----------


@app.command("extract-frames")
def cmd_extract_frames(
    video: Path = typer.Argument(..., help="Source video or 60fps pose clip path."),
    out_dir: Path = typer.Option(Path("outputs/frames"), "--out-dir", help="Destination folder for sharpest frames."),
    sample_fps: float = typer.Option(2.0, "--sample-fps", help="Sampling rate in frames per second."),
    top_k: int = typer.Option(8, "--top-k", help="Number of sharpest frames to keep."),
    as_json: bool = typer.Option(False, "--json", help="Emit structured JSON output."),
) -> None:
    """Extract sharpest candidate frames ranked by Laplacian variance (requires ffmpeg)."""
    try:
        res = media.extract_sharpest_frames(video, out_dir, sample_fps=sample_fps, top_k=top_k)
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    if as_json:
        _emit_json(res)
    else:
        typer.echo(f"Extracted {len(res['frames'])} sharpest frame(s) -> {res['contact_sheet']}")


@app.command("cutout")
def cmd_cutout(
    input_image: Path = typer.Argument(..., help="Input portrait/subject image path."),
    output: Path = typer.Option(Path("outputs/cutout.png"), "--out", "-o", help="Transparent cutout PNG path."),
    feather: float = typer.Option(0.0, "--feather", min=0.0, help="Optional Pillow alpha edge feather radius (px)."),
) -> None:
    """Remove background locally using optional rembg (open-thumbnail[cutout], downloads ~170 MB U-2-Net weights)."""
    try:
        out_path = cutout.remove_background(input_image, output, feather_radius=feather)
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(str(out_path))


@app.command("generate")
def cmd_generate(
    prompt: str = typer.Argument(..., help="Scene/background generation prompt."),
    output: Path = typer.Option(Path("outputs/generated.png"), "--out", "-o", help="Output image path."),
    provider: str = typer.Option("gemini", "--provider", help="BYO-key provider: gemini or openai."),
    model: str | None = typer.Option(None, "--model", help="Optional image model ID for this provider."),
    input_image: Path | None = typer.Option(None, "--input-image", help="Zero-key passthrough for host-supplied image."),
) -> None:
    """Optional BYO-key background generator (or copy a host-agent/local image with --input-image)."""
    try:
        out_path = providers.generate_background(prompt, output, provider=provider, input_image=input_image, model=model)
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(str(out_path))


@app.command("fetch-image")
def cmd_fetch_image(
    query: str = typer.Argument(..., help="Public search terms sent to the selected image provider."),
    out_dir: Path = typer.Option(Path("assets"), "--out-dir", help="Local destination folder for downloaded images."),
    source: str = typer.Option("auto", "--source", help="Image source: auto, wikimedia, openverse, or pexels (BYO key)."),
    limit: int = typer.Option(5, "--limit", min=1, max=20, help="Number of candidates to retrieve."),
    pick: int = typer.Option(1, "--pick", min=1, help="Start at this 1-based candidate and try later results on download failure."),
    allow_nc: bool = typer.Option(False, "--allow-nc", help="Include non-commercial CC-BY-NC licenses."),
    search_only: bool = typer.Option(False, "--search-only", help="List candidate metadata without downloading."),
    credits_file: Path | None = typer.Option(None, "--credits-file", help="Custom provenance JSON path (default: <out-dir>/credits.json)."),
    as_json: bool = typer.Option(False, "--json", help="Emit structured JSON output."),
) -> None:
    """Search online and save a license-filtered image locally (zero-key Wikimedia/Openverse, optional PEXELS_API_KEY)."""
    try:
        if search_only:
            candidates = stock.search_stock_images(query, source=source, limit=limit, allow_nc=allow_nc)
            payload: dict[str, object] = {
                "query": query,
                "source": source,
                "count": len(candidates),
                "candidates": [c.to_dict() for c in candidates],
            }
            if as_json:
                _emit_json(payload)
            else:
                if not candidates:
                    typer.echo(f"No matching license labels found for '{query}' (source={source}).")
                    return
                for idx, c in enumerate(candidates, start=1):
                    attr_tag = " [attribution required]" if c.attribution_required else ""
                    typer.echo(f"  {idx}. [{c.source}] {c.title} ({c.width}x{c.height}, {c.license.upper()}){attr_tag}")
                    typer.echo(f"     {c.page_url or c.url}")
            return

        res = stock.fetch_stock_image(
            query,
            out_dir,
            source=source,
            limit=limit,
            pick=pick,
            allow_nc=allow_nc,
            credits_file=credits_file,
        )
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if as_json:
        _emit_json(res)
    else:
        credit = res["credit"]
        typer.echo(
            f"Fetched candidate #{res['candidate_index']}: {res['output_path']} ({res['width']}x{res['height']}, {res['bytes']:,} bytes, "
            f"{credit['source']}/{str(credit['license']).upper()})"
        )
        if credit["attribution_required"]:
            typer.echo(f"Attribution required: {credit['attribution']}")
        typer.echo(f"Credits logged: {res['credits_file']}")


# ---------- Render & Editable Layer Operations ----------


@app.command("build")
def cmd_build(
    bundle_path: Path = typer.Argument(..., help="Bundle with source specs or html_path per variant."),
    out: Path = typer.Option(Path("outputs/build"), "--out-dir", "-o", help="New or empty build directory."),
    layers: bool = typer.Option(False, "--layers", help="Capture six editable PNG layers per design."),
    browser_sheet: bool = typer.Option(True, "--browser-sheet/--no-browser-sheet"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Lint, render, audit, compare and package up to four local source designs."""
    from open_thumbnail.pipeline import build_bundle

    try:
        result = build_bundle(bundle_path, out, layers=layers, use_browser_sheet=browser_sheet)
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    if as_json:
        _emit_json(result)
    else:
        typer.echo(f"Blind review first: {result['blind_sheet']}")
        typer.echo(f"Packaging brief: {result['packaging_md']}")
        typer.echo(f"Lint: {result['lint_status']}. Creative review pending.")
        for vid, audit in result["audits"].items():
            typer.echo(f"  {vid}: {audit['status']} ({audit['report']})")
        _print_reuse(result)
    if result["has_failures"]:
        raise typer.Exit(code=1)


def _print_reuse(result: dict) -> None:
    for pair in result.get("design_pairs", []):
        if pair["flags"]:
            typer.echo(f"  Review {'/'.join(pair['pair'])}: {', '.join(pair['flags'])}")


@app.command("render")
def cmd_render(
    spec_path: Path | None = typer.Argument(None, help="ThumbnailSpec JSON path (omit when using --html)."),
    html_path: Path | None = typer.Option(None, "--html", help="Freeform custom HTML file (injects _base.css & OFL fonts)."),
    output: Path = typer.Option(Path("outputs/thumbnail.png"), "--out", "-o", help="Output PNG/JPG path."),
    scale: int = typer.Option(1, "--scale", min=1, max=2, help="1=1280x720, 2=2560x1440."),
    extract_dom: bool = typer.Option(True, "--dom-probe/--no-dom-probe", help="Emit exact DOM bounding-box sidecar."),
    project_dir: Path | None = typer.Option(None, "--project-dir", help="Export editable layered project directory."),
    export_layers: bool = typer.Option(False, "--layers", help="Capture semantic transparent PNG stack under layers/."),
    version_label: str | None = typer.Option(None, "--version-label", help="Snapshot version label under versions/<label>/."),
    as_json: bool = typer.Option(False, "--json", help="Emit structured JSON output."),
) -> None:
    """Render an archetype template or freeform HTML file via Playwright Chromium."""
    try:
        extra_kwargs: dict[str, object] = {}
        if project_dir is not None:
            extra_kwargs["project_dir"] = project_dir
        if export_layers:
            extra_kwargs["export_layers"] = True
        if version_label is not None:
            extra_kwargs["version_label"] = version_label

        if html_path is not None:
            result = renderer.render_thumbnail(
                html_path=html_path,
                output_path=output,
                scale=scale,
                extract_dom=extract_dom,
                **extra_kwargs,
            )
        elif spec_path is not None:
            spec = models.load_spec(spec_path)
            result = renderer.render_thumbnail(
                spec=spec,
                output_path=output,
                scale=scale,
                extract_dom=extract_dom,
                base_dir=spec_path.resolve().parent,
                **extra_kwargs,
            )
        else:
            raise ValueError("Pass either a spec JSON path or --html <file.html>.")
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if as_json:
        _emit_json(result)
    else:
        typer.echo(f"Rendered: {result['output_path']} ({result['width']}×{result['height']}, {result['bytes']:,} bytes)")
        if result.get("dom_report_path"):
            typer.echo(f"DOM sidecar: {result['dom_report_path']}")
        if result.get("project_dir"):
            typer.echo(f"Project dir: {result['project_dir']}")
        if result.get("layers_dir"):
            typer.echo(f"Layers dir:  {result['layers_dir']}")


@layer_app.command("replace")
def cmd_layer_replace(
    project_dir: Path = typer.Argument(..., help="Layered project directory containing scene.json and source.html."),
    layer_name: str = typer.Argument(..., help="Layer name: background|midground|subject|lighting|text|callouts."),
    asset: Path | None = typer.Option(None, "--asset", help="Replacement image asset path."),
    html_snippet: str | None = typer.Option(None, "--html-snippet", help="Replacement HTML markup for the layer."),
    out: Path | None = typer.Option(None, "--out", "-o", help="Optional output PNG path."),
    version_label: str | None = typer.Option(None, "--version-label", help="Snapshot label under versions/."),
    export_layers: bool = typer.Option(True, "--layers/--no-layers", help="Refresh transparent layer stack PNGs."),
    as_json: bool = typer.Option(False, "--json", help="Emit structured JSON output."),
) -> None:
    """Replace a single semantic layer in an editable project and re-render without regenerating other layers."""
    try:
        from open_thumbnail import layers

        res = layers.replace_layer(
            project_dir,
            layer_name,
            asset_path=asset,
            html_snippet=html_snippet,
            out_image=out,
            version_label=version_label,
            export_layers=export_layers,
        )
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if as_json:
        _emit_json(res)
    else:
        typer.echo(f"Replaced layer '{layer_name}' -> {res.get('output_path', project_dir)}")
        if res.get("version_label"):
            typer.echo(f"Snapshot: {res['version_label']}")


@layer_app.command("rerender")
def cmd_layer_rerender(
    project_dir: Path = typer.Argument(..., help="Layered project directory containing source.html and scene.json."),
    out: Path | None = typer.Option(None, "--out", "-o", help="Optional output PNG path."),
    export_layers: bool = typer.Option(False, "--layers", help="Regenerate transparent PNG stack under layers/."),
    version_label: str | None = typer.Option(None, "--version-label", help="Snapshot label under versions/."),
    as_json: bool = typer.Option(False, "--json", help="Emit structured JSON output."),
) -> None:
    """Re-render a layered project's edited source.html cleanly."""
    try:
        from open_thumbnail import layers

        res = layers.rerender_project(
            project_dir,
            output_path=out,
            export_layers=export_layers,
            version_label=version_label,
        )
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if as_json:
        _emit_json(res)
    else:
        typer.echo(f"Re-rendered: {res.get('output_path', project_dir)}")


@layer_app.command("psd")
def cmd_layer_psd(
    project: Path = typer.Argument(..., help="Annotated project rendered with --layers."),
    out: Path | None = typer.Option(None, "--out", "-o", help="New .psd file (default: project/render.psd)."),
) -> None:
    """Export a Photoshop document with six raster layers and a merged preview."""
    from open_thumbnail.psd import export_psd

    try:
        result = export_psd(project, out or project / "render.psd")
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"Saved raster layers to {result}")


@layer_app.command("versions")
def cmd_layer_versions(
    project_dir: Path = typer.Argument(..., help="Layered project directory."),
    as_json: bool = typer.Option(False, "--json", help="Emit structured JSON output."),
) -> None:
    """List saved immutable version snapshots inside a layered project."""
    try:
        from open_thumbnail import layers

        versions = layers.list_versions(project_dir)
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if as_json:
        _emit_json({"project_dir": project_dir.as_posix(), "versions": versions})
    else:
        if not versions:
            typer.echo(f"No saved versions found in {project_dir}")
            return
        for v in versions:
            typer.echo(f"  - {v.get('version_label') or v.get('label') or v}")


# ---------- Audit, Preview, Compare & Export ----------


def _run_audit_cmd(
    image: Path,
    title: str,
    channel_name: str,
    views: str,
    duration: str,
    dom_json: Path | None,
    out_dir: Path | None,
    browser_sheet: bool,
    as_json: bool,
) -> None:
    sheet_path = (out_dir / f"{image.stem}_audit_sheet.png") if out_dir else None
    json_path = (out_dir / f"{image.stem}_audit_report.json") if out_dir else None
    try:
        report = auditor.audit_thumbnail(
            image,
            title=title,
            channel=channel_name,
            views=views,
            duration=duration,
            dom_metrics_path=dom_json,
            output_sheet=sheet_path,
            output_json=json_path,
            use_browser_sheet=browser_sheet,
        )
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if as_json:
        _emit_json(report)
    else:
        typer.echo(f"Audit ({report['audit_mode']}): {report['status'].upper()} (deterministic heuristic score {report['score']}/100 — NOT a CTR prediction)")
        typer.echo(f"Review sheet: {report['review_sheet']}")
        typer.echo(f"JSON report:  {report['report_json']}")
        for f in report["findings"]:
            typer.echo(f"  [{f['severity'].upper()}] {f['code']}: {f['message']}")


@app.command("preview", help="Alias for audit. Generate a multi-surface review sheet and JSON report.")
@app.command("audit")
def cmd_audit(
    image: Path = typer.Argument(..., help="Rendered thumbnail PNG/JPG to audit."),
    title: str = typer.Option("", "--title", help="Paired YouTube video title for feed previews."),
    channel_name: str = typer.Option("Your Channel", "--channel", help="Channel display name in feed mockups."),
    views: str = typer.Option("142K views · 3 days ago", "--views", help="View metadata string in mockups."),
    duration: str = typer.Option("12:34", "--duration", help="Duration badge string."),
    dom_json: Path | None = typer.Option(None, "--dom-json", help="Explicit DOM metrics sidecar JSON."),
    out_dir: Path | None = typer.Option(None, "--out-dir", help="Output folder for review sheet & JSON report."),
    browser_sheet: bool = typer.Option(True, "--browser-sheet/--no-browser-sheet", help="Render sheet via Playwright HTML."),
    as_json: bool = typer.Option(False, "--json", help="Emit structured JSON output."),
) -> None:
    """Generate a composite multi-surface review sheet PNG + structured audit JSON."""
    _run_audit_cmd(image, title, channel_name, views, duration, dom_json, out_dir, browser_sheet, as_json)


@app.command("compare")
def cmd_compare(
    images: list[Path] = typer.Argument(..., help="2–4 variant thumbnail PNG/JPG paths (e.g. A B C)."),
    titles: str = typer.Option("", "--titles", help="Optional pipe-separated paired titles (e.g. 'Title A|Title B|Title C')."),
    channel_name: str = typer.Option("Your Channel", "--channel", help="Channel display name in mockups."),
    views: str = typer.Option("142K views · 3 days ago", "--views", help="View metadata string in mockups."),
    duration: str = typer.Option("12:34", "--duration", help="Duration badge string."),
    out: Path = typer.Option(Path("outputs/comparison_sheet.png"), "--out", "-o", help="Output comparison sheet PNG."),
    out_json: Path | None = typer.Option(None, "--out-json", help="Optional JSON metrics report path."),
    browser_sheet: bool = typer.Option(True, "--browser-sheet/--no-browser-sheet", help="Render sheet via Playwright HTML."),
    as_json: bool = typer.Option(False, "--json", help="Emit structured JSON output."),
) -> None:
    """Generate a single A/B/C side-by-side comparison PNG across Light, Dark, 160×90, and TV 50% crop."""
    try:
        split_titles = [t.strip() for t in titles.split("|")] if titles.strip() else []
        variant_inputs = [
            {
                "id": f"variant_{chr(97 + idx)}",
                "label": f"Variant {chr(65 + idx)}",
                "image": img_path,
                "title": split_titles[idx] if idx < len(split_titles) else "",
            }
            for idx, img_path in enumerate(images)
        ]
        summary = auditor.compare_variants(
            variant_inputs,
            output_sheet=out,
            output_json=out_json,
            channel=channel_name,
            views=views,
            duration=duration,
            use_browser_sheet=browser_sheet,
        )
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if as_json:
        _emit_json(summary)
    else:
        typer.echo(f"Inspect first: {summary['blind_sheet']}")
        _print_reuse(summary)
        typer.echo(f"Comparison sheet: {summary['comparison_sheet']}")
        typer.echo(f"JSON report:      {summary['report_json']} (factual rule metrics only — NOT a CTR prediction)")
        for v in summary["variants"]:
            typer.echo(f"  - {v['label']}: {v['status'].upper()} (deterministic heuristic {v['score']}/100, not CTR)")


@app.command("export")
def cmd_export(
    bundle_path: Path = typer.Argument(..., help="Path to A/B bundle JSON."),
    out_dir: Path = typer.Option(Path("outputs/export"), "--out-dir", "-o", help="Export destination directory."),
    compare: bool = typer.Option(False, "--compare", help="Also generate comparison_sheet.png + comparison_report.json."),
    browser_sheet: bool = typer.Option(True, "--browser-sheet/--no-browser-sheet", help="Render comparison sheet via Playwright HTML."),
    as_json: bool = typer.Option(False, "--json", help="Emit structured JSON output."),
) -> None:
    """Bundle verified <2MB A/B thumbnails + packaging.md handoff report (and optional comparison sheet)."""
    try:
        res = exporter.export_bundle(bundle_path, out_dir, compare=compare, use_browser_sheet=browser_sheet)
    except Exception as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if as_json:
        _emit_json(res)
    else:
        typer.echo(f"Exported {len(res['variants'])} variant(s) -> {res['output_dir']}")
        typer.echo(f"Packaging brief: {res['packaging_md']}")
        if res.get("comparison_sheet"):
            typer.echo(f"Blind review first: {res['blind_sheet']}")
            _print_reuse(res)
            typer.echo(f"Comparison sheet: {res['comparison_sheet']}")


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    app()


if __name__ == "__main__":
    main()
