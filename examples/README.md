# Studio walkthrough

Start with the [Studio setup](../README.md#studio) and run these commands from the repository root. Everything here uses local inputs. The three synthetic desk photos in [demo_assets](demo_assets/) are source material for the demo and benchmarks.

## Build three designs

```sh
open-thumbnail build examples/build.json -o outputs/first-run --layers
```

Use a fresh output directory for each build. The [bundle](build.json) defines three takes on the same studio lighting video. It uses a single photo, a before-and-after pair, and a [custom HTML layout](demo_custom_c.html).

1. Open `outputs/first-run/export/comparison_sheet_blind.png` and pick the design that reads best at phone size.
2. Read `outputs/first-run/export/packaging.md` to see the intended title for each design.
3. Check the audit report in each project folder. The comparison can flag B and C for shared artwork because they reuse the same desk photo. To test a different concept, try a close-up of the lamp in one of them.

A warning lets a build finish. A failed design check can return exit code 1 while keeping the files for inspection. The checks cover legibility, layout, and image reuse. Audience testing tells you which design performs better.

## Edit and export

Change the headline or CSS in `outputs/first-run/projects/variant_a/source.html`. Keep the project’s assets folder beside the HTML. Then rebuild the image, compare the revised set, and export a PSD.

```sh
open-thumbnail layer rerender outputs/first-run/projects/variant_a --layers
open-thumbnail export outputs/first-run/bundle.json -o outputs/revised --compare
open-thumbnail layer psd outputs/first-run/projects/variant_a -o outputs/design.psd
```

The PSD contains six raster layers and a merged preview. For editable type, change the HTML and render again. For a new project, copy [build.json](build.json), give each variant a unique ID, and resolve asset paths relative to the new JSON file. A build accepts one to four variants.

## Start with one design

```sh
open-thumbnail brief --title "I Turned a Closet Into a Recording Studio" --text "SAME MIC?" --font Anton --out outputs/brief.json
open-thumbnail render outputs/brief.json -o outputs/thumbnail.png
open-thumbnail audit outputs/thumbnail.png --out-dir outputs
```

A brief gives you a starter layout. Add artwork by setting `subject_image` in the JSON, relative to that file. For an image without lettering, replace `--text "SAME MIC?" --font Anton` with `--no-text`. Use `--ask` for interactive choices. You can also render the standalone [single-photo](demo_spec_a.json) and [before-and-after](demo_spec_b.json) designs directly.

## Use custom HTML

The renderer adds its base stylesheet and bundled fonts. Use `data-ot-layer` attributes to separate artwork for a layered export. Try these HTML and SVG compositions.

| Source | Design idea |
| --- | --- |
| [Documentary](showcases/doc_editorial.html) | Bathymetric map and editorial type |
| [Chess showdown](showcases/ai_chess_showdown.html) | Two opponents separated by warm and cool light |
| [Lighting study](showcases/cinema_zero_text.html) | A transformation with no headline |

```sh
open-thumbnail render --html examples/showcases/doc_editorial.html -o outputs/documentary.png
```

## Optional tools

| Task | Setup |
| --- | --- |
| Extract video frames | Install FFmpeg on your PATH and use `extract-frames` |
| Remove a background | Install `python -m pip install ".[cutout]"` and use `cutout`. The first run downloads model weights. |
| Generate with a provider | Install `".[gemini]"` or `".[openai]"` with pip and set `GEMINI_API_KEY` or `OPENAI_API_KEY`. Provider charges may apply. |
| Search stock photos | Use `fetch-image` with `--search-only` first. Keep `credits.json` and check each source’s terms before publishing. |
| Reuse channel preferences | Use `channel init`, `channel show`, and `channel analyze-refs` with your own material. |

See the [CLI reference](../skills/open-thumbnail/cli.md) for flags and examples.
