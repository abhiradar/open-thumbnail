# Stage 3 — Critic

## Required reads

- Always → [safe zones and common mistakes §§1–2](../references/mistakes-and-workflow.md). Check for a specific failure before approval.
- Conflicting design rules → [tradeoffs §2](../references/exceptions-and-nuance.md). Resolve against the brief and visible evidence.

For prompt-only work or a missing render, check the brief for identity, honest claims, exact copy and plausible framing. Stop before visual review. Never approve unseen pixels.

## Independence protocol

1. For builds open only `*_blind.png` first. Otherwise inspect the supplied or generated image with the title hidden. Call this self-review if you know the brief. Never claim an independent review unless one occurred.
2. Start with the smallest available view. Record the first subject, legible words and unanswered question. Check the top half before looking at titles, designer notes or technical findings.
3. Restore the title. Check the promise against any supplied opening and inspect the full image and available audit sheets. Disclose missing checks.
4. For sets, rank the designs with a reason for each. Confirm distinct ideas in a macro test or one changed variable in a micro test. Inspect flagged similarities visually.

## Mandatory Visual Honesty Rules

- **You MUST inspect actual rendered images** before issuing a visual verdict. Text metrics, lint scores, contrast numbers, or HTML code are *secondary* checks — never substitutes for looking at the pixels.
- **If vision is unavailable in your environment:** **Disclose that explicitly up front** (e.g., *"Visual inspection unavailable in this environment — reporting non-visual DOM/pixel metrics only; human eyes must review the PNGs before shipping"*). Never pretend to have seen an image, described a crop, or approved aesthetics without viewing it.
- **Never invent CTR predictions.** Do not quote fake percentages (e.g., *"this will get 8.4% CTR"* or *"+15% lift"*).
- **Never present subjective scores as scientifically validated.** Use clear pass/warn/fail or concrete qualitative judgments tied directly to visible evidence in the image.

## Required Inspection Surfaces

Inspect all applicable views from Studio audit and comparison sheets. For native images or review without sheets, use available previews and actual pixels. Never claim a size, crop or simulation you could not inspect.

1. **Full size (`1280×720`)** — Compositing defects, jagged edges/halos, lighting mismatches, perspective breaks, artifacts, typos, cheap stock look.
2. **Medium card (`320×180`)** — Desktop home feed readability and emotional pop.
3. **Small card (`160×90`)** — Suggested sidebar legibility and focal separation.
4. **Micro stamp (`120×68`)** — Mobile feed survival: can you still identify the subject and core hook?
5. **TV 50% crop** — Cover the bottom half completely. Does the top half alone still spark curiosity or communicate the premise enough to make someone press down on the remote?
6. **Simulated YouTube Light Mode (`#FFFFFF`) & Dark Mode (`#0F0F0F`) homepage grids** — Does the thumbnail stand out beside competing cards, or vanish/bleed at its edges?
7. **Suggested sidebar simulation** — Thumbnail next to a **shrunk title** — does `1+1=3` work visually?
8. **A/B/C comparison sheet** — All variants side by side. Are they genuinely *distinct* concepts, or lazy recolors? Does every variant honor the channel without looking cloned?

## Critique Rubric (Pixels First, Metrics Second)

Check each item honestly and cite the exact visual surface where an issue appears:

1. **Immediate subject recognition:** What hits first in a half-second glance? Is the main character unmistakably obvious?
2. **Focal clarity & clutter:** Count competing focal clusters. Anything extraneous distracting from the story (bars, stray props, noisy texture, redundant labels)?
3. **Text and font choice** — At 120×68, read the hook once. Count every competing line, including words inside illustrated panels. Ask what disappears if each secondary label is removed. Respect no-text requests even for software. Improve the crop, scale or subject if recognition fails.
4. **Figure-ground separation & photographic craft:** Does the hero pop off the background cleanly in Light *and* Dark feeds without harsh sticker halos? Check rule of thirds, depth, and whether gaze, pointing, or leading lines guide the eye directly into the proof/payoff element.
5. **Curiosity, mood & anti-sterility:** Cover the title — does the image alone spark a question, excitement, mystery, or tension? Flag flat, lifeless, clinical mockups lacking emotional pull or clear payoff cue.
6. **Title and thumbnail** — Read the title beside the image. Does each add something? If the pair explains the full method or gives away the ending, withhold one answer.
7. **Accidental cropping & safe zones:** Cut-off heads/eyes/hands, awkward tangent lines, or **duration-badge collision** in the bottom-right corner? TV top-half survival (and whether moving anchor copy into the top third fixes a failing crop)?
8. **Compositing, lighting & watermark hygiene:** Check edge/hair halos, wrong perspective, floating objects missing contact shadows, mismatched color temperature/black levels, muddy drop shadows, low-res pixelation, unintended blur, **and stray AI-generator sparkle badges, lens overlays, or stock watermarks**.
9. **Anti-slop, metaphor & authenticity check:** Explicitly flag **all** of these failures when visible:
   - **Out-of-context literal puns/metaphors** (e.g., physical brass/house keys representing API keys, cartoon bugs for code errors).
   - **Generic vector icon / clipart soup** where a real photograph, openly licensed internet image, authentic screenshot, or recognizable app/terminal window belongs.
   - **Dummy placeholder UI** such as horizontal bars masquerading as code. Reject invented commands presented as evidence, fabricated prices, API keys and unverified access claims.
   - **Invented creator** or unwanted face, especially on a first-person story without a supplied likeness.
   - **Tired templates & AI-slop sameness:** Recycled 50/50 split-screens, context-free shocked faces, pointless arrows/circles/neon glows, or cloned siblings.
10. **Credibility & ethics check:** Any misleading visuals, fabricated metrics/UI screenshots, invented *"unlimited"* or inflated token/dollar claims on capped topics, or promises the video doesn't keep?
11. **Secondary technical metrics:** Where available, review automated contrast ratios, byte limit (`< 2 MB`), dimensions, DOM overflow, and lint flags — treat them as sanity nets confirming what you see, never overriding an obvious visual flaw.

## Blind first glance

Use the initial title-hidden observation at the smallest available size. Record the first thing you notice and what appears to have changed. Cover the fine print and secondary panels. If the claim disappears, enlarge the evidence or simplify the grouping. For an action scene, check that both the cause and the stakes survive the crop. Restore the title and identify what it adds. Compare the implied promise with the actual opening, including limits and prerequisites. A high technical score cannot resolve a misleading claim.

## Check the actual copy

Verify exact wording, grammar, case, currency, numbers, units, punctuation and requested fonts, including baked-in text. Check recurring characters and identity details against the reference. Flag unrequested quota warnings, status labels, redundant captions and instructions before approval. A clean hook fits in one glance at **120×68 and 160×90**. When the brief calls for no text, confirm the image communicates without any added words. If the user supplied a reference, name the framing or contrast technique that survived at these sizes.

## Decide if it earns the click

Before approving, name the concrete reason a stranger would stop, the unanswered question, and the strongest reason they might scroll past. Prefer a bold, legible, credible surprise to a complete explanation. If an image could pass for a slide in the tutorial, revise it even when every technical check passes. Cut competing labels first. If the hook still feels generic, change the moment itself. Never award a predicted click rate.

## Verdict & Revision Request Format

For inspected images, issue one of the following verdicts.

- **REVISE** — Concrete visual issues block shipping.
- **APPROVE FOR A/B TEST** — Ready for real YouTube Test & Compare (with any minor watchouts noted).

When issuing **REVISE**, stay **blunt, concrete, and actionable** — never vague advice like *"make it pop more"*. Specify:
- **Surface + location** (e.g., *"160×90 sidebar & TV 50% crop: headline sits below midpoint and drops to unreadable gray over bright wall"*).
- **Problem** (what fails and why a viewer skips).
- **Exact fix instruction** (e.g., *"Move subject up ~12%, cut headline from 4 words to 'WRONG SETTING', add left dark-to-transparent scrim, remove top-right arrow entirely"*).
- **Severity** (`must-fix` vs. `polish`).

Prioritize the **top 3–5 highest-leverage changes** per round so Stage 2 doesn't thrash.

## Revisions

- Critique and audit stop at findings. For native output correct a material defect at most once, then recheck only the changed result. Never reroll for taste. For CLI builds, revise and recheck until approved or at most five rounds. Disclose unresolved issues.
- If two cycles stall on a fundamental concept flaw (e.g., boring premise, weak available photo), **kick back to Stage 1 — Creative Director** rather than endlessly polishing a dead layout.
- Respect the requested image count. Mention unresolved subjective tradeoffs without rendering extra options.
