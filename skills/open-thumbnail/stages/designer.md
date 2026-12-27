# Stage 2 — Designer

## Required reads

- Always → [hierarchy §1](../references/composition-and-hierarchy.md). Identify the dominant subject.
- Visible copy or explicit no-text choice → [type §§1, 3](../references/typography-and-copy.md). Lock verbatim wording, punctuation, case, currency, numbers, units and legibility.
- Palette or contrast request → [value contrast §2](../references/color-and-contrast.md).
- Cutout → [edge hygiene §3](../references/subject-and-separation.md).
- Composite of separate photographic assets → [lighting §§1–3](../references/lighting-depth-dimensionality.md) and [color matching §3](../references/color-and-contrast.md).

## Execution

Carry the Director's evidence and identity constraints into the design and every prompt and retry. Honor supplied likenesses and requested illustrations, stickmen or mascots over stylistic defaults. Require “no visible faces” only on faceless designs. Reject dummy placeholder bars and fabricated output, pricing, metrics or API keys. Use a recognizable crop, authentic syntax or a simple product cue.

For CLI builds use editable layered HTML/CSS. Built-in templates are optional. For native fallback compose the finished image with typography in one pass. For prompt-only work describe that frame. For review inspect the supplied image. Only CLI builds require HTML, layers and exports.

## Core Execution Principles

1. **Serve the concept brief, not a formula.** Every visual element on canvas must earn its place by reinforcing the dominant emotion, focal hierarchy, burning question, or readability. Delete decorative filler.
2. **Make the payoff impossible to miss.** Start with one oversized subject, one unexpected detail and a clean silhouette. Try a tight crop before adding anything. Follow the selected font or visual-only direction. If words help, try a single 1–3 word hook. Keep the method, captions, quota notices and explanatory panels out of the frame unless they are the story.
3. **Real-world constraints & photographic craft:**
   - Canvas: `1280×720` (render `2×` to `2560×1440` when extra crispness helps, still exporting `< 2 MB`).
   - Apply photographic structure when staging people or scenes: **rule of thirds**, natural **leading lines** (gaze, gesture, angled screen edges, corridor depth), and a restrained color-pop cue on the hero subject when separation helps.
   - Top 50% carries the core visual hook whenever TV share is meaningful (or unknown); placing anchor text in the top third is a fast, reliable fix.
   - Bottom-right duration-badge safe zone (`~18%` W × `~17%` H) stays free of headlines, critical metrics, or faces.
   - Hold up cleanly on **both** YouTube Dark Mode (`#0F0F0F`) and Light Mode (`#FFFFFF`).
   - Respect `channel.json` voice, fonts, and palette anchors *without* making every video look identically stamped.
4. **CLI builds only.** Structure HTML into semantic, independently inspectable layers so humans or downstream tools can hide, adjust, reposition, or re-color elements without rebuilding from scratch.

## Anti-Cliché Rules

Avoid defaulting to these tired patterns unless a specific concept brief explicitly justifies them and they feel fresh:

- Generic 50/50 split-screens with lazy vertical divider lines and stock "VS" bursts.
- Red arrows, thick glowing circles, or burst badges pointing at things that are already obvious.
- Unnecessary rainbow/multi-stop gradients, heavy neon outer glows, or fake lens flares.
- Oversized chunky text walls covering the actual visual story.
- Generic exaggerated "shocked mouth open" faces detached from any visible cause.
- Random floating emojis, flat vector clipart, generic icon soup, sparkles, lightning bolts, or HUD chrome with zero semantic meaning.
- Literal out-of-context cartoon props (e.g., brass house keys standing in for API keys, cartoon lightbulbs for ideas) where real photography or recognizable software UI belongs.
- Sterile flat terminal rectangles filled with dummy placeholder bars instead of faithful, readable interface chrome and honest redacted command/output structure.
- Repeating the same cookie-cutter dark-navy + orange-text look across unrelated niches.

## Make the moment readable in a single glance

- Fill the frame with the protagonist or decisive object. Pick one secondary clue that changes how the viewer interprets it. Strip out competing props, captions and status indicators.
- Use relative size to show stakes. A small, familiar detail in the distance can make a foreground subject feel enormous. For matchups, show the rivals close enough that the tension reads in their silhouettes.
- Give the subject a clear edge against a quieter background. Use a single bright color contrast to guide attention. A gaze, gesture or cursor should point directly to the clue. Remove it if the eye already goes there.

## Selective Visual Craft Checklist

Apply each technique **selectively** where it solves a concrete visual problem — never indiscriminately on every render:

- **Subject segmentation & edge/hair refinement:** Clean cutouts with feathered/despilled hair edges and no jagged white/green halos.
- **Perspective & horizon consistency:** Match camera angle, vanishing horizon, and lens feel between composited foreground subjects, props, and backgrounds.
- **Contact shadows & directional lighting:** Anchor placed objects/subjects with grounded ambient + cast contact shadows driven by *one* coherent key-light direction.
- **Asset color & black-level matching:** Align temperature, white balance, black floor, grain, and saturation across mixed assets so cutouts belong inside the same world.
- **Depth of field & selective sharpening:** Slightly soften cluttered secondary backgrounds while keeping the primary focal edge/eyes crisply detailed.
- **Local contrast & negative space:** Quiet the zones behind headlines and focal silhouettes; boost separation locally on the hero rather than slamming global contrast/saturation.
- **Selective outlining / rim separation:** Use subtle rim light or crisp thin contour lines only where figure-ground separation breaks down at 120–160 px — skip clunky sticker borders when value/hue contrast already separates the subject.
- **Typography & scrims:** Prefer soft directional dark-to-transparent gradient scrims or quiet editorial bands over muddy drop shadows.
- **CLI builds only:** Keep background, mid-ground/environment, diagram/props, lighting/atmosphere, subject cutout, shadows, text/scrim, and optional callout overlay as distinct HTML layers (avoid flattening everything into one opaque baked raster).

## Asset Authenticity Hierarchy (Prefer Real Over Vector Icons)

Choose the clearest truthful evidence for the concept. Use the following options according to the role of each asset.

1. **Real user media first:** Actual creator portraits/action poses, real desk/location frames (`extract-frames`), authentic app/terminal screenshots, or genuine output stills from the video (redacting secrets/keys cleanly).
2. **Native image generation:** For illustrative scenes, use the agent's image tool when available. For CLI builds, request text-free art with space for the hook, save assets locally and keep typography in HTML. Never pass generated imagery off as evidence.
3. **Optional contextual photography (`fetch-image`):** For backgrounds, tactile props, historical photos, or real-world contexts you lack, when online sourcing is authorized, verify the license and fetch imagery locally into `assets/` with `open-thumbnail fetch-image` (and preserve `assets/credits.json` attribution metadata). Never hotlink remote URLs at render time and never pull watermarked stock images.
4. **Software or tutorials** — Isolate one recognizable product detail or one striking result. Crop away menus, status strips, step lists, keyboard shortcuts and progress bars. Only genuine captures can verify outcomes. Mask all secrets. When the user requests no text, choose a subject with a clear visual identity and no readable interface copy.
5. **Bespoke vector / schematic editorial art (last, deliberate choice):** Reserve custom SVG diagrams, clean Swiss schematics, or sculptural geometry strictly for concepts that are inherently architectural, mathematical, or editorial — never as a lazy substitute for photography or recognizable UI.

## Handling Weak or Missing Assets

- **Low-res or noisy photo:** Scale it thoughtfully, apply light intentional depth blur only to background plates, use restrained framing/cropping rather than upscaling faces past sharpness, and flag honestly if a better source frame is needed.
- **Faceless or offline:** Let one real output, local capture or explanatory diagram carry the story. Group related panels on a common plane, enlarge the key difference and mute repeated controls. Use matched framing for comparisons. A face, gesture or pointer earns space only when it directs attention to that difference.
- **Bundled fonts:** Reference local OFL webfonts (`Inter`, `Barlow Condensed`, `Anton`) or user-supplied system/channel fonts — verify they render cleanly with zero fallback jumps.
- **No leftover watermarks:** Reject source images containing stock watermarks, search-lens icons, or AI generator sparkle badges.

## Required outputs per CLI build

Export every designed concept as an editable, self-contained bundle (see [layer conventions](../cli.md#layered-project-output)):

- `source.html` — Editable freeform HTML/CSS composition with semantic layer attributes: `data-ot-layer="background|midground|subject|lighting|text|callouts"` (use canonical layer names in HTML), plus `data-ot-text` and `data-ot-focal`.
- `layers/` — Individual exported transparent PNGs (`01_background.png`, `02_midground.png`, `03_subject.png`, `04_lighting_scrims.png`, `05_text.png`, `06_callouts.png`) when layer export is enabled.
- `scene.json` (plus optional `.dom.json` sidecar) — Structured scene description capturing layer stack, bounds, text roles, paired title, fonts/colors, and POSIX relative asset references for clean re-editing and `versions/<label>/` snapshots.
- Rendered full-resolution PNG/JPG (`1280×720` or `2560×1440`, `< 2 MB`).

Note: Remote `http(s)://` URLs and non-image `data:` URIs are blocked by default unless explicitly permitted — bundle local assets inside the project directory for reproducible offline editing.

Inspect the exported transparent layers. If SVG filters bleed into other layers, hide inactive groups during capture with `.ot-canvas:has([data-ot-layer-visible]) > [data-ot-layer]:not([data-ot-layer-visible]) { display: none !important }`.

Verify paths with spaces and relative asset references resolve properly before handing off to **Stage 3 — Critic**. Do not grade your own work as "final" — pass the rendered pixels straight to the Critic.
