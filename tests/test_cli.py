from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image
from typer.testing import CliRunner

from open_thumbnail import __version__, cutout, providers
from open_thumbnail.cli import app

runner = CliRunner()


def test_cli_version_without_a_subcommand():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == f"open-thumbnail {__version__}"


def test_cli_help_lists_core_commands():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for cmd in ("doctor", "brief", "lint", "channel", "layer", "extract-frames", "cutout", "generate", "fetch-image", "render", "audit", "preview", "compare", "export"):
        assert cmd in result.stdout


def test_cli_doctor_json_runs():
    result = runner.invoke(app, ["doctor", "--json", "--no-browser-probe"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert "python" in payload
    assert "fonts" in payload


def test_cli_lint_reads_spec_and_emits_json(tmp_path: Path):
    spec = tmp_path / "spec.json"
    spec.write_text(
        json.dumps(
            {
                "title": "5 Mistakes Killing Retention",
                "topic": "YouTube retention",
                "template": "action-consequence",
                "dominant_emotion": "curiosity",
                "emotional_triggers": ["face", "risk"],
                "focal_points": ["creator", "graph"],
                "text": "FIX THIS",
                "text_zone": "top-left",
            }
        ),
        encoding="utf-8",
    )
    result = runner.invoke(app, ["lint", str(spec), "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["status"] == "pass"


def test_cutout_missing_rembg_gives_clear_install_hint(monkeypatch, tmp_path: Path):
    src = tmp_path / "in.png"
    Image.new("RGB", (64, 64), (10, 20, 30)).save(src)
    monkeypatch.setattr(cutout, "_import_rembg", lambda: None)
    try:
        cutout.remove_background(src, tmp_path / "out.png")
    except RuntimeError as exc:
        assert "open-thumbnail[cutout]" in str(exc)
    else:
        raise AssertionError("Expected RuntimeError when rembg is unavailable")


def test_generate_passthrough_copies_local_image(tmp_path: Path):
    src = tmp_path / "host_supplied.png"
    Image.new("RGB", (128, 72), (100, 120, 200)).save(src)
    out = tmp_path / "dest.png"
    result_path = providers.generate_background("unused", out, input_image=src)
    assert result_path.exists()
    assert Image.open(result_path).size == (128, 72)


def test_cli_preview_aliases_audit(tmp_path: Path):
    img = tmp_path / "thumb.png"
    Image.new("RGB", (1280, 720), (20, 30, 60)).save(img)
    result = runner.invoke(
        app,
        ["preview", str(img), "--title", "Alias Test", "--out-dir", str(tmp_path / "audit"), "--no-browser-sheet", "--json"],
    )
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert Path(payload["review_sheet"]).exists()


def test_cli_brief_preserves_question_and_explicit_title():
    topic = "Why cheap studio desks look expensive on camera"
    for extra, expected in [([], topic), (["--title", "My own title"], "My own title")]:
        result = runner.invoke(app, ["brief", "--topic", topic, "--json", *extra])
        assert result.exit_code == 0, result.output
        spec = json.loads(result.stdout)["spec"]
        assert spec["title"] == expected
        assert spec["text"] == ""


def test_cli_brief_command_writes_spec(tmp_path: Path):
    spec_out = tmp_path / "brief.json"
    result = runner.invoke(
        app,
        ["brief", "--topic", "desk lighting", "--out", str(spec_out)],
    )
    assert result.exit_code == 0
    assert spec_out.exists()
    data = json.loads(spec_out.read_text(encoding="utf-8"))
    assert data["topic"] == "desk lighting"


def test_cutout_missing_rembg_mentions_u2net_weights_and_feathering_works(monkeypatch, tmp_path: Path):
    src = tmp_path / "rgba.png"
    im = Image.new("RGBA", (64, 64), (255, 100, 50, 0))
    for y in range(16, 48):
        for x in range(16, 48):
            im.putpixel((x, y), (255, 100, 50, 255))
    im.save(src)

    monkeypatch.setattr(cutout, "_import_rembg", lambda: None)
    try:
        cutout.remove_background(src, tmp_path / "out.png")
    except RuntimeError as exc:
        msg = str(exc)
        assert "Apache-2.0" in msg
        assert "170 MB" in msg
    else:
        raise AssertionError("Expected RuntimeError when rembg is unavailable")

    feathered = cutout.feather_alpha_edges(src, tmp_path / "feathered.png", radius=2.0, erode_px=1)
    assert feathered.exists()
    out_im = Image.open(feathered)
    assert out_im.mode == "RGBA"
    # Edge pixel should now have soft partial alpha instead of hard 0/255 step
    alpha_vals = {out_im.getpixel((17, 32))[3], out_im.getpixel((16, 32))[3]}
    assert any(0 < a < 255 for a in alpha_vals)


def test_cli_channel_init_show_and_analyze_refs(tmp_path: Path):
    ch_path = tmp_path / "channel.json"
    init_res = runner.invoke(
        app,
        [
            "channel",
            "init",
            "--name",
            "Build Lab",
            "--niche",
            "tech",
            "--palette",
            "#0B1220,#00D1FF",
            "--display-font",
            "Anton",
            "--out",
            str(ch_path),
            "--json",
        ],
    )
    assert init_res.exit_code == 0
    assert ch_path.exists()

    show_res = runner.invoke(app, ["channel", "show", str(ch_path), "--json"])
    assert show_res.exit_code == 0
    assert json.loads(show_res.stdout)["name"] == "Build Lab"

    ref = tmp_path / "ref1.png"
    Image.new("RGB", (1280, 720), (20, 40, 80)).save(ref)
    style_out = tmp_path / "style-profile.json"
    an_res = runner.invoke(app, ["channel", "analyze-refs", str(ref), "--out", str(style_out), "--json"])
    assert an_res.exit_code == 0
    payload = json.loads(an_res.stdout)
    assert payload["vision_interpretation_required"] is True
    assert style_out.exists()


def test_cli_brief_script_and_lint_channel(tmp_path: Path):
    ch_path = tmp_path / "channel.json"
    ch_path.write_text(
        json.dumps(
            {
                "name": "Lab",
                "niche": "dev",
                "palette": ["#111827", "#00D1FF"],
                "font_pairing": {"display": "Anton", "body": "Inter"},
            }
        ),
        encoding="utf-8",
    )
    script_path = tmp_path / "script.txt"
    script_path.write_text(
        "Developers often lose 3 hours debugging this one async mistake. "
        "I benchmarked 4 runtimes and the chart shocked everyone!",
        encoding="utf-8",
    )
    brief_out = tmp_path / "hook_brief.json"
    res = runner.invoke(
        app,
        ["brief", "--script", str(script_path), "--title", "Why Async Code Freezes", "--channel", str(ch_path), "--out", str(brief_out), "--json"],
    )
    assert res.exit_code == 0
    data = json.loads(res.stdout)
    assert "hook_brief" in data
    assert brief_out.exists()

    spec = tmp_path / "spec.json"
    spec.write_text(
        json.dumps(
            {
                "title": "Why Async Code Freezes",
                "dominant_emotion": "curiosity",
                "emotional_triggers": ["contrast"],
                "focal_points": ["latency chart"],
                "text": "",
                "accent_color": "#FF00AA",
                "font_display": "Barlow Condensed",
            }
        ),
        encoding="utf-8",
    )
    lint_res = runner.invoke(app, ["lint", str(spec), "--channel", str(ch_path), "--json"])
    assert lint_res.exit_code == 0
    codes = {f["code"] for f in json.loads(lint_res.stdout)["findings"]}
    assert "BRAND_PALETTE_DRIFT" in codes
    assert "BRAND_FONT_DRIFT" in codes


def test_cli_compare_and_export_compare(tmp_path: Path):
    imgs: list[Path] = []
    for name, color in (("a.png", (30, 50, 90)), ("b.png", (120, 40, 30)), ("c.png", (20, 100, 70))):
        p = tmp_path / name
        Image.new("RGB", (1280, 720), color).save(p)
        imgs.append(p)

    cmp_out = tmp_path / "cmp.png"
    res = runner.invoke(
        app,
        ["compare", str(imgs[0]), str(imgs[1]), str(imgs[2]), "--titles", "A|B|C", "-o", str(cmp_out), "--no-browser-sheet", "--json"],
    )
    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    assert cmp_out.exists()
    assert len(payload["variants"]) == 3

    bundle = tmp_path / "bundle.json"
    bundle.write_text(
        json.dumps(
            {
                "name": "cli-export",
                "variants": [
                    {"id": "variant_a", "image": str(imgs[0]), "title": "A", "dominant_emotion": "curiosity"},
                    {"id": "variant_b", "image": str(imgs[1]), "title": "B", "dominant_emotion": "fear"},
                ],
            }
        ),
        encoding="utf-8",
    )
    out_dir = tmp_path / "exp"
    exp_text = runner.invoke(app, ["export", str(bundle), "--out-dir", str(out_dir), "--compare", "--no-browser-sheet"])
    assert exp_text.exit_code == 0
    assert "Exported 2 variant(s)" in exp_text.stdout
    assert (out_dir / "comparison_sheet.png").exists()


def test_cli_layer_help_lists_subcommands():
    res = runner.invoke(app, ["layer", "--help"])
    assert res.exit_code == 0
    for sub in ("replace", "rerender", "versions"):
        assert sub in res.stdout


def test_cli_fetch_image_search_only_and_download(monkeypatch, tmp_path: Path):
    import io

    from open_thumbnail import stock

    buf = io.BytesIO()
    Image.new("RGB", (640, 360), (40, 70, 110)).save(buf, format="PNG")
    png_bytes = buf.getvalue()

    def fake_search(query: str, **_kwargs):
        return [
            stock.StockCandidate(
                source="openverse",
                title=f"Photo for {query}",
                url="https://images.example.org/demo.png",
                page_url="https://openverse.org/image/demo",
                author="Riley",
                license="cc0",
                license_url="https://creativecommons.org/publicdomain/zero/1.0/",
                attribution_required=False,
                attribution="Photo for desk (CC0)",
                width=640,
                height=360,
                mime_type="image/png",
            )
        ]

    monkeypatch.setattr(stock, "search_stock_images", fake_search)
    search_res = runner.invoke(app, ["fetch-image", "desk", "--search-only", "--json"])
    assert search_res.exit_code == 0
    search_payload = json.loads(search_res.stdout)
    assert search_payload["count"] == 1
    assert search_payload["candidates"][0]["license"] == "cc0"

    monkeypatch.setattr(
        stock,
        "_default_image_fetcher",
        lambda _url, _headers, **_options: (png_bytes, "image/png"),
    )
    fetch_res = runner.invoke(app, ["fetch-image", "desk", "--out-dir", str(tmp_path / "assets"), "--json"])
    assert fetch_res.exit_code == 0
    fetch_payload = json.loads(fetch_res.stdout)
    assert Path(fetch_payload["output_path"]).exists()
    assert Path(fetch_payload["credits_file"]).exists()


def test_brief_respects_explicit_zero_text_and_labels_lint_score():
    response = runner.invoke(app, ["brief", "--topic", "Stargazing", "--text", "", "--json"])
    assert response.exit_code == 0
    payload = json.loads(response.stdout)
    assert payload["spec"]["text"] == ""
    assert "heuristic" in payload["lint"]["score_meaning"]
    assert "NOT a CTR prediction" in payload["lint"]["score_meaning"]


def test_channel_record_keeps_observations_private(tmp_path):
    profile = tmp_path / "channel.json"
    profile.write_text('{"name":"Local","unknown":"keep"}')
    original = profile.read_bytes()
    args = ["channel", "record", str(profile), "--test-id", "pilot", "--angle", "split", "--watch-share"]
    for invalid in ("nan", "-0.1", "101"):
        assert runner.invoke(app, [*args, invalid]).exit_code != 0
    assert not (tmp_path / "channel.results.json").exists()
    assert runner.invoke(app, [*args, "54.6"]).exit_code == 0
    assert runner.invoke(app, [*args, "40"]).exit_code == 1
    show = runner.invoke(app, ["channel", "show", str(profile), "--json"])
    results = json.loads(show.stdout)["channel_results"]
    assert len(results) == 1
    assert results[0]["outcome"] == "inconclusive"
    assert results[0]["watch_share"] == 54.6
    out = tmp_path / "brief.json"
    brief = runner.invoke(app, ["brief", "--topic", "lens", "--channel", str(profile), "--out", str(out), "--json"])
    assert json.loads(brief.stdout)["channel_results"] == results
    assert "pilot" not in out.read_text()
    assert profile.read_bytes() == original
    path = tmp_path / "channel.results.json"
    path.write_text("{}")
    assert runner.invoke(app, [*args, "65"]).exit_code == 1
    assert path.read_text() == "{}"


def test_payoff_brief_respects_font_and_context_without_publishing_notes(tmp_path):
    source = tmp_path / "inspiration.png"
    Image.new("RGB", (160, 90), "#41bc82").save(source)
    out = tmp_path / "starter.json"
    result = runner.invoke(app, [
        "brief", "--title", "Before You Subscribe", "--context",
        "I share a free key. The usage cap resets daily.", "--reference", str(source),
        "--font", "anton", "--out", str(out), "--json",
    ])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert source.name not in result.stdout
    assert payload["reference_style"]["vision_interpretation_required"]
    spec = json.loads(out.read_text())
    assert spec["title"] == "Before You Subscribe"
    assert spec["font_display"] == "Anton"
    assert spec["accent_color"].lower() == "#41bc82"
    assert spec["badge_text"] == spec["text"] == ""
    assert "usage cap" not in out.read_text().lower()
    brief = payload["hook_brief"]
    assert "free key" in brief["promise"]
    assert brief["hook_candidates"][0]["thumbnail_hook_hint"] == "FREE KEY"
    assert len({c["viewer_question"] for c in brief["hook_candidates"]}) == 3
    assert all(c["title_pair_idea"] == spec["title"] for c in brief["hook_candidates"])


def test_interactive_brief_skips_supplied_details_and_respects_no_text(tmp_path):
    out = tmp_path / "brief.json"
    result = runner.invoke(app, [
        "brief", "--ask", "--title", "How I Automated My Editor", "--out", str(out),
    ], input="I show a live API demo.\nnone\n\n")
    assert result.exit_code == 0, result.output
    assert "Video title" not in result.output
    assert "Reference image" in result.output
    assert "ZERO_TEXT_AMBIGUOUS_TOPIC" not in result.output
    spec = json.loads(out.read_text())
    assert spec["no_text"] and not spec["text"]


def test_brief_no_text_overrides_script_suggestions(tmp_path):
    script = tmp_path / "plan.md"
    script.write_text("We demonstrate access with a free key. A usage cap applies.")
    res = runner.invoke(app, ["brief", "--script", str(script), "--no-text", "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.stdout)
    assert data["spec"]["no_text"] is True
    assert all(c["no_text"] and not c["thumbnail_hook_hint"] for c in data["hook_brief"]["hook_candidates"])


def test_brief_fails_for_conflicting_or_unknown_type_choices():
    for args in (["--no-text", "--text", "YES"], ["--no-text", "--font", "Anton"], ["--font", "missing"]):
        result = runner.invoke(app, ["brief", "--title", "Before You Subscribe", *args])
        assert result.exit_code == 1
        assert "--no-text" in result.output


def test_ask_can_confirm_a_suggested_hook_with_a_font(tmp_path):
    out = tmp_path / "brief.json"
    result = runner.invoke(app, [
        "brief", "--ask", "--title", "Before You Subscribe", "--context",
        "Get a free key with a daily usage cap.", "--out", str(out),
    ], input="Inter\n\n\n")
    assert result.exit_code == 0, result.output
    assert "What happens or changes for the viewer?" not in result.output
    spec = json.loads(out.read_text())
    assert spec["text"] == "FREE KEY" and spec["font_display"] == "Inter"
    assert not spec["badge_text"] and not spec["subtext"]


@pytest.mark.parametrize("args", [[], ["--title", "Public title"]])
def test_brief_keeps_private_context_and_script_filename_out_of_spec(tmp_path, args):
    script = tmp_path / "private-draft.md"
    script.write_text("I tested a small travel camera.", encoding="utf-8")
    result = runner.invoke(app, [
        "brief", "--script", str(script), "--context", "PrivateNote measured 42 times.",
        "--json", *args,
    ])
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert "PrivateNote" in data["hook_brief"]["summary"]
    assert "PrivateNote" not in json.dumps(data["spec"])
    assert script.stem not in json.dumps(data["spec"])
    assert data["spec"]["title"] == (args[-1] if args else "I tested a small travel camera.")
    assert data["spec"]["promise"] == "I tested a small travel camera."


@pytest.mark.parametrize("corrupt", [False, True])
def test_reference_errors_are_path_free(tmp_path, corrupt):
    picture = tmp_path / "private-input.png"
    if corrupt:
        picture.write_bytes(b"invalid")
    result = runner.invoke(app, ["brief", "--title", "Test", "--reference", str(picture)])
    assert result.exit_code == 1
    assert "reference 1" in result.output.lower()
    assert picture.name not in result.output and str(tmp_path) not in result.output


def test_brief_never_overwrites_input(tmp_path):
    reference = tmp_path / "example.png"
    Image.new("RGB", (160, 90), "orange").save(reference)
    original = reference.read_bytes()
    result = runner.invoke(app, [
        "brief", "--title", "Test", "--reference", str(reference), "--out", str(reference),
    ])
    assert result.exit_code == 1
    assert reference.read_bytes() == original


def test_ask_does_not_suggest_the_opposite_claim(tmp_path):
    dest = tmp_path / "brief.json"
    result = runner.invoke(app, [
        "brief", "--ask", "--title", "How access works", "--font", "Anton",
        "--context", "You won't get a free key.", "--out", str(dest),
    ], input="\n\n")
    assert result.exit_code == 0
    assert json.loads(dest.read_text())["text"] == ""
