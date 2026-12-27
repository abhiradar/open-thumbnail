---
name: open-thumbnail
description: >-
  Use when the user selects Studio, invokes /open-thumbnail or /thumbnail studio,
  or requests full direction, editable layers, PSD, HTML/CSS production,
  comparison sheets, technical audits or a specific CLI operation.
  Ordinary plugin mentions belong to Thumbnail.
---

# Studio

## Check intent before tools

Proceed only for a leading Studio command (including `/open-thumbnail:open-thumbnail`), confirmed user selection, explicit advanced output or advanced handoff from Thumbnail. Ignore keywords in topics, titles and quoted copy. An automatic load or generic plugin mention alone goes to [Thumbnail](../thumbnail/SKILL.md) once with all inputs. Stop here in that case. Never redirect a confirmed handoff.

For an isolated operation like exporting an existing project, consult the relevant [CLI command](./cli.md), run only that operation and verify the result.

## Choose tools

- **Text-only prompts or critique** skip setup, CLI and generation. Honor requested counts. For critique or existing image audits, request missing images. Apply stages to originals without ideation or edits.
- **Production or technical audit** runs `open-thumbnail doctor --json` once when local execution is allowed. Require `python.ok`, all `core_packages.*.installed`, `browser.available` and `fonts.ok` to be true. Ignore optional keys and packages. Exit status alone is insufficient.
- **Missing CLI, failed readiness, excluded local tools or dependency failure during rendering** use native fallback. Disclose missing artifacts. Never auto-install or silently switch providers. Existing image audits can use `--no-browser-sheet` if only the browser is missing.

## Run all three stages, including on fallback

Read each guide at its turn. Apply required and matching sections once. Skip nested links. Keep decisions internal. Use native previews and summarize actionable fields. Never dump logs, reports, directory trees, raw bytes, base64 or repeated full-resolution copies.

1. [Creative Director](./stages/creative-director.md) — For ready builds consult [brief and build](./cli.md) and run `brief` with known inputs. Select one concept or three distinct ones for A/B/C. Pass the question, title split, evidence, identity, exact copy or no-text choice and reference role to the Designer.
2. [Designer](./stages/designer.md) — Apply that brief to each composition, delegation and retry.
   - **Ready build** — Compose local assets and live type in annotated HTML/CSS. Run `open-thumbnail build designs.json -o outputs/run --layers` in a fresh directory per revision. Inspect lint and audit failures.
   - **Native fallback** — Generate one finished 16:9 image including typography per concept. Pass actual references for edits. If unsupported, supply a prompt per missing image.
   - **Existing audit** — Use [audit](./cli.md) when supported. Otherwise report visual findings only. Never claim to recover layers.
3. [Critic](./stages/critic.md) — Start with `export/comparison_sheet_blind.png` or title-hidden pixels. Review available renders, sheets and title pairing. Resolve material defects. With unavailable vision or no render, disclose unverified visuals and check known facts only. A `score/100` is a heuristic and cannot predict CTR.

For completed builds run `open-thumbnail layer psd outputs/run/projects/ID -o outputs/run/ID.psd` per final ID unless excluded. Verify renders, editable source, six PNG layers, raster PSDs and reports. Deliver requested files only. Exclude credentials and private inputs.
