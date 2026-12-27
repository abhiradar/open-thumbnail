# open-thumbnail CLI Reference

Use only the commands needed for the requested task. Studio selects the workflow before using this guide. Read only the relevant command and section. Keep JSON output local and summarize the fields needed. Never install packages or use a network provider without a request.

When setup is requested, use `python -m pip install .` from a checkout in a virtual environment or install from GitHub:

```bash
pip install "git+https://github.com/abhiradar/open-thumbnail.git"
# or with uv:
uv pip install "git+https://github.com/abhiradar/open-thumbnail.git"
```

Core rendering detects Chrome or Edge automatically. During setup, only run `playwright install chromium` if `open-thumbnail doctor` reports no Chromium-family browser.

## Commands

| Command | Exact Usage | Notes |
| :--- | :--- | :--- |
| `doctor` | `open-thumbnail doctor [--json] [--no-browser-probe]` | Checks Python, Pillow/NumPy/Playwright, Chrome/Edge/Chromium, bundled OFL fonts, `ffmpeg`, `rembg`, and API key presence. |
| `build` | `open-thumbnail build <sources.json> -o outputs/build [--layers] [--no-browser-sheet] [--json]` | Lints, renders, audits, compares and exports 1–4 source designs into a new or empty directory. Use unique IDs, titles and local paths relative to the JSON file. Use `subject_image` for a photo or `html_path` for custom HTML. Reserve `image` for finished files in `export`. |
| `brief` | `open-thumbnail brief [--ask] [--context "..."] [--font NAME] [--no-text] [--reference FILE] [--topic "..."] [--script file.md] [--title "..."] [--channel channel.json] [--emotion curiosity] [--text "..."] [--template action-consequence] [--out file.json] [--json]` | Emits starter spec or deterministic starter `HookBrief` (when `--script` is given), lint report, title reframes, and A/B slots. |
| `lint` | `open-thumbnail lint <spec-or-bundle.json> [--channel channel.json] [--json]` | Checks ≤5 words (zero-text allowed, warns `ZERO_TEXT_AMBIGUOUS_TOPIC` on tool/tutorial/how-to topics), ≤2 lines, `1+1=3` overlap, 1 emotion, ≤2 triggers, ≤3 focal points, safe zone, TV top 50%, optional non-blocking brand notes, and A/B concept diversity. Exits `1` on `fail`. |
| `channel init` | `open-thumbnail channel init --name "..." [--niche "..."] [--palette "#hex1,#hex2"] [--display-font "..."] [--body-font "..."] [--tone "..."] [--motifs "a,b"] [--pose-library dir] [--audience-level "..."] [-o/--out channel.json] [--json]` | Writes a starter `channel.json` brand kit. |
| `channel show` | `open-thumbnail channel show [channel.json] [--json]` | Displays a saved `channel.json` brand kit. |
| `channel record` | `open-thumbnail channel record channel.json --test-id ID --angle LABEL --watch-share PERCENT [--outcome winner\|lost\|inconclusive] [--note TEXT]` | Saves measured watch time share in a private sibling results file. Each test and angle pair is unique. `brief --channel channel.json --json` includes the last five observations. |
| `channel analyze-refs` | `open-thumbnail channel analyze-refs <img1> [img2...] [-o/--out style-profile.json] [--json]` | Extracts quantitative palette/luminance/edge/harmony metrics from 1–15 reference thumbnails into `style-profile.json` (`vision_interpretation_required=true` for qualitative storytelling review). |
| `render` | `open-thumbnail render [<spec.json>] [--html custom.html] [-o/--out outputs/thumbnail.png] [--scale 1\|2] [--dom-probe/--no-dom-probe] [--project-dir dir] [--layers] [--version-label lbl] [--json]` | Renders freeform editable HTML (`--html` injects `_base.css` and bundled OFL `.woff2` fonts) OR optional built-in archetype. Exports `source.html`, `scene.json`, optional transparent `layers/`, optional `versions/<lbl>/` snapshot, and `<stem>.dom.json` sidecar under `<2 MB`. Prints concise summary unless `--json` is passed. |
| `layer replace` | `open-thumbnail layer replace <project_dir> <background\|midground\|subject\|lighting\|text\|callouts> [--asset file] [--html-snippet "<div>...</div>"] [-o/--out out.png] [--version-label lbl] [--layers/--no-layers] [--json]` | Swaps one semantic `data-ot-layer` layer and re-renders without regenerating unchanged layers (`lighting_scrims` aliases `lighting`). |
| `layer rerender` | `open-thumbnail layer rerender <project_dir> [-o/--out out.png] [--layers] [--version-label lbl] [--json]` | Re-renders a layered project after manual edits to `source.html`. |
| `layer psd` | `open-thumbnail layer psd <project_dir> [-o outputs/edit.psd]` | Exports a new layered PSD from an annotated `--layers` capture. Edit text in HTML. The PSD contains raster layers. |
| `layer versions` | `open-thumbnail layer versions <project_dir> [--json]` | Lists immutable saved snapshots under `<project_dir>/versions/`. |
| `audit` / `preview` | `open-thumbnail audit <image> [--title "..."] [--channel "..."] [--views "..."] [--duration "12:34"] [--dom-json file] [--out-dir dir] [--browser-sheet/--no-browser-sheet] [--json]` | Auto-loads `<stem>.dom.json` (`dom+pixel` mode) or runs pure-NumPy/Pillow `pixel` mode. Emits `*_audit_sheet.png` (1280×720, 320×180, 160×90, 120×68, TV 50% crop, Dark/Light grids, 168×94 suggested sidebar, wrapped findings) + `*_audit_report.json`. |
| `compare` | `open-thumbnail compare <img1> <img2> [img3...] [--titles "A\|B\|C"] [--channel "..."] [--views "..."] [--duration "12:34"] [-o/--out outputs/comparison_sheet.png] [--out-json file] [--browser-sheet/--no-browser-sheet] [--json]` | Open `*_blind.png` first, then the labeled sheet and JSON report with pairwise reuse checks. |
| `extract-frames` | `open-thumbnail extract-frames <video> [--out-dir outputs/frames] [--sample-fps 2.0] [--top-k 8] [--json]` | Requires `ffmpeg`. Ranks sharpest frames by Laplacian variance and outputs `contact_sheet.png`. |
| `cutout` | `open-thumbnail cutout <image> [-o/--out outputs/cutout.png] [--feather 0.0]` | Optional `open-thumbnail[cutout]` (`rembg`). Downloads Apache-2.0 U-2-Net model weights (~170 MB) to user cache on first run. `--feather` applies pure-Pillow alpha edge smoothing. |
| `generate` | `open-thumbnail generate "<prompt>" [-o/--out outputs/generated.png] [--provider gemini\|openai] [--model ID] [--input-image local.png]` | Zero-key passthrough with `--input-image`, or optional BYO key (`GEMINI_API_KEY` / `OPENAI_API_KEY`). |
| `fetch-image` | `open-thumbnail fetch-image "<query>" [--out-dir assets] [--source auto\|wikimedia\|openverse\|pexels] [--limit 5] [--pick 1] [--allow-nc] [--search-only] [--credits-file assets/credits.json] [--json]` | Downloads openly licensed real imagery locally into `assets/` before rendering (zero-key Wikimedia Commons + Openverse; optional BYO-key `PEXELS_API_KEY`). Filters license labels, enforces SSRF/MIME/size/dimension guards, and logs provenance + attribution in `credits.json`. |
| `export` | `open-thumbnail export <bundle.json> [-o/--out-dir outputs/export] [--compare] [--browser-sheet/--no-browser-sheet] [--json]` | Verifies `<2 MB` / dimensions, writes `packaging.md` (including `text_variations` and zero-text support), and with `--compare` emits `comparison_sheet_blind.png`, `comparison_sheet.png` + `comparison_report.json`. |

## Start with a title and context

Reuse known inputs and choose sensible defaults for optional preferences. Use `brief --ask` only for an interactive interview. In automation, pass the answers directly.

```bash
open-thumbnail brief --title "Before You Subscribe" --context "The demo shows how to get a free key." --font Anton --text "FREE KEY" --out outputs/brief.json --json
```

- Supply `--font Anton`, `--font Inter` or `--font "Barlow Condensed"` for built-in templates. Use `--no-text` for a visual-only concept. Carry these choices into custom HTML yourself.
- Repeat `--reference FILE` for up to 15 local examples. Use the returned palette and inspect the references for scale, visual tension and composition. Reference pixels stay separate from rendering.
- Choose a single reason to click from `hook_brief.hook_candidates`. Treat extracted phrases as ideas. Use `--text` to set the hook or confirm a phrase with `--ask`. Leave out status messages and secondary labels.
- Review `DOM_COPY_DENSITY` and `DOM_STATUS_COPY` warnings. These checks use HTML text. Inspect the actual 120×68 and 160×90 previews too, including any text embedded in pictures.

## Fetching and selecting images

Use public search terms only. `--search-only` also uses the network. In auto mode a configured Pexels key takes priority, followed by Openverse and Wikimedia until the list fills. `--pick` starts a forward search, so confirm the returned `candidate_index`, inspect the downloaded pixels and verify the source page before use. If a host refuses downloads, change providers. Keep the ledger with the project and include required attribution and edit notes in the handoff. CC BY-SA and Pexels have separate terms to review. Never enable `--allow-nc` for commercial work. ND stays excluded.

## Bundle tests

A single design gets individual checks. For sets, use `macro` (default) to explore concepts. Describe the viewer question in each variant's `angle`. Macro lint requires at least two distinct angles. Review the pictures for genuine differences. Use `micro` to refine a single premise and keep its angle fixed. Changing both title and image tests the package as a whole.

## Layered Project Output

With `--project-dir <dir> --layers`, `render` writes:
- `source.html` (editable freeform HTML using `data-ot-layer="background|midground|subject|lighting|text|callouts"`)
- `scene.json` (POSIX relative paths, semantic layer manifest, fonts/colors, version label)
- `layers/01_background.png` through `06_callouts.png` (transparent overlays)
- `versions/<label>/` (automatic snapshots with optional custom names, sharing project assets)

Use trusted static HTML with inline CSS. Keep relative files under the source directory. A layer replacement supersedes all matching elements. For a split layout, pass the complete replacement group as HTML. Use `--layers` on rerender to refresh the PNG stack.

Remote `http(s)://` URLs and non-image `data:` URIs are blocked by default during template/layer rendering.

## Honesty & Interpretation

- **`score/100` is a deterministic rule-compliance heuristic** (safe zones, word caps, contrast, clutter, empty void, border visibility, overlap, A/B diversity) — **never a CTR prediction** or scientifically validated view forecast.
- Audit JSON always marks `visual_inspection_required: true`. Always open and inspect the rendered PNGs visually; if vision is unavailable in your environment, disclose that explicitly and never pretend to have inspected images.

## Optional Built-in Templates (Scaffolding Only)

`action-consequence`, `reaction-direct`, `before-after`, `pause-play`, `minimalist-shocker`, `diagram-explainer` (plus optional `callout_author` / `callout_text` / `callout_meta` overlay). Prefer freeform `--html` whenever a concept deserves bespoke layout, lighting, or editorial restraint.

## Minimal Spec JSON

```json
{
  "id": "variant_a",
  "title": "5 Editing Mistakes Killing Retention",
  "topic": "YouTube editing retention",
  "template": "action-consequence",
  "dominant_emotion": "curiosity",
  "emotional_triggers": ["face", "risk"],
  "focal_points": ["camera rig", "retention drop graph"],
  "text": "",
  "text_variations": ["FIX THIS", "STOP AT 0:30", "WRONG CUT"],
  "text_zone": "top-left",
  "subject_image": "assets/hero.png",
  "accent_color": "#FF5232",
  "accent_secondary": "#00D1FF",
  "font_display": "Barlow Condensed",
  "variation_type": "primary",
  "angle": "mistake-warning"
}
```
