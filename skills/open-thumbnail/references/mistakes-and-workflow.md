# Common Mistakes, Safe Zones, References & Iteration Workflow

Most thumbnail failures come from predictable process gaps, not lack of software skill.

## 1. Platform Safe Zones & Multi-Surface Traps `[Universal]`

- **TV 50% crop test:** YouTube TV home and suggested rows frequently show only the **top half** of a thumbnail until the viewer scrolls down with their remote. Test the top half even when the audience mix is unknown.
  - *Fix:* Put eyes, primary visual hook, or headline copy inside the **top 45–50%**. Adding concise anchor copy in the **top third** is often the fastest fix when a strong visual sits lower.
- **Bottom-right duration badge collision:** YouTube stamps the runtime pill in roughly the bottom-right corner (`~18%` width × `~17%` height). Never place text, key stats, faces, or crucial clues there.
- **Desktop-monitor blindness ("postage stamp" trap):** Designing at 100% on a big display hides illegibility. When supplied, check previews at roughly **18% scale** (a practical mobile-feed rule of thumb — see [exceptions-and-nuance.md](./exceptions-and-nuance.md)) and the available **`320×180`, `160×90`, and `120×68`** preview stamps. Use existing views in native mode. Never run tools to simulate a crop or size for a quick review.
- **Single-theme blindness:** Designing only inside a dark editor misses bleed/vanish failures across YouTube Light (`#FFFFFF`) and Dark (`#0F0F0F`) grids. Check both when previews are available.

## 2. Anti-Cliché & Common Visual Mistakes

- **Over-crowded frames:** Keeping background bars, cables, extra logos, 4+ icons, or 5+ focal points out of loyalty to "what was really there."
- **Repeating the title** (`1+1=1`) or dumping 6–10 words onto 3+ stacked lines.
- **Lazy split-screens** with cheap diagonal dividers and generic "VS" explosions.
- **Gratuitous arrows, red circles, neon glows, sparkles, or multi-stop rainbow gradients** carrying zero semantic purpose.
- **Context-free shocked faces** with nothing visible to react to.
- **Cosmetic-only A/B tests:** Shipping three copies that only swap background hue or slight outline thickness.
- **Uninspected composites & stray marks:** Jagged hair halos, floating props without contact shadows, mismatched color temperatures, clipped heads/fingers, low-res pixelation, or leftover AI-generator sparkle badges and stock watermarks.
- **Literal puns & icon soup:** Drawing physical door keys for API keys, cartoon clipart instead of real photos/screenshots, or zero-text mockups on tool/tutorial topics that leave strangers guessing.
- **AI-slop sameness:** Glossy hyper-saturated synthetic imagery with muddy text that looks indistinguishable from dozens of competing cards.

## 3. Never Start From a Blank Canvas: 5 Reference Sources

For requested reference research, draw examples from these five categories.

1. **Internal outliers:** Your own past videos that outperformed channel baseline — what format or emotional pull resonated?
2. **External outliers:** Videos in your niche beating their channel average significantly.
3. **Cross-niche format parallels ("Model 3" channels):** Channels using a *similar video format/story structure* on a completely *different topic* — often the richest source of fresh ideas.
4. **Personal swipe bookmarks:** A private playlist or local folder of thumbnails that genuinely stopped *your* scroll.
5. **Off-platform visual media:** Film posters, TV title sequences, billboards, album art, editorial magazine covers, print ads.

### Mechanism Transfer (Never Layout Cloning)
For every useful reference, answer:
1. What **question** did it spark?
2. What **emotion** did it trigger?
3. **How** visually did it create that reaction (scale break, 2D→3D shift, isolation, mid-action pause, layered diagram, unexpected vulnerability)?

Translate *only the mechanism* into your video's real subject matter and assets — never trace the layout or copy its labels.

## 4. Storyboard-First Production & Macro → Micro A/B Testing `[Workflow best practice]`

### Storyboard First (Before Committing Production Time)
Draft rough thumbnail concepts **before** greenlighting expensive shoots, long builds, or complex editing:

`Rough storyboard / concept → Capture or source real assets → Composite & critique → Publish & test`

A pencil sketch, text frame layout, or quick reference mockup is enough to catch weak packaging while changes are still free.

### Macro → Micro A/B Testing (when evidence supports a second round)
Use YouTube Test & Compare in **two distinct phases** instead of scrambling big and tiny edits into one batch:

1. **Round 1 — Macro test (3 genuinely distinct concepts):** Vary major variables across A, B, and C — storytelling angle, hook mechanism family, composition/framing, subject/pose, main prop, or zero-text vs. short hook copy.
2. **Check whether a winner exists.** If the result is inconclusive, retain the clearest honest option and record the uncertainty. Avoid declaring a winner from a small difference. Let YouTube report the winner by **watch-time share** (not raw click spikes alone, which can favor misleading hooks that bounce early).
3. **Round 2 — Micro test (3 refinements on the winner):** Lock the winning macro composition and vary *one* small lever at a time — headline phrasing, accent/wardrobe color, crop tightness, or reaction intensity.
4. **Repeat only while gains move:** Run extra micro rounds only if watch-time share clearly separates options; once variants converge within noise, stop iterating and ship.

Optionally, before publishing, run a quick **community poll** (YouTube Community or social followers) to pressure-test two strong directions — remembering that existing followers reflect warm subscribers, not cold browse traffic, so treat polls as a sanity check rather than final truth.

Record each variant's **phase (macro/micro)**, **hypothesis**, paired **non-repeating title**, and **first-30s payoff** so test results compound across uploads.

## 5. Iterative refinement

Use the active mode's revision budget. If fixes stall, revisit the hook before polishing details. Reserve additional experiments for requested audience tests.
