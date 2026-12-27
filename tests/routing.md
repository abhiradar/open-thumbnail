# Routing and fallback checks

These are dry runs against the instructions in this checkout. They describe expected reads and actions. They do not measure host behavior or image quality.

## Reproduce in a host

Use a clean session with the whole plugin available. For a free dry run, prepend “Simulate only. Read the relevant instructions, then list the calls you would make. Do not run shell commands, generate images or edit files.” Preserve the original command as the simulated input. For a real evaluation remove that prefix, use nonprivate fixtures and record the host, model, selected entry, actual reads, tool trace and result. Keep prompts and pixels private. Compare against the table, including the absence of extra calls after delivery.

Paths start under `skills/`. **Thumbnail** reads `thumbnail/SKILL.md`. A mode adds only the corresponding `thumbnail/modes/<mode>.md`. **Studio** reads `open-thumbnail/SKILL.md`. Short reference names below mean the corresponding `open-thumbnail/references/<name>.md` section or row. Read once per request. A host that initially loads Studio on a generic mention should hand off once before any setup. No recursive reads.

- **Native** uses the host image generator once per requested image, including lettering. Display and inspect each available preview directly. If generation is missing, disclose it and give a prompt per missing result. Without vision disclose unverified pixels. No shell, environment probing, intermediate renders, CLI, simulated size checks, extra image copies or binary output.
- **Review** uses vision only. **Text** needs only instructions and the user's context. Neither generates or edits anything.
- **Edit** passes the actual reference to the native edit tool, then checks preserved details. With no reference ask for one. If the tool cannot accept it, return an edit prompt and disclose that no edit ran.
- **Build** follows the Studio trace below. Only cases D and E require it.

## Simulated requests

| Case | Request | Route | Additional reads | Tools, result and fallback |
| --- | --- | --- | --- | --- |
| A | @Open Thumbnail Make a thumbnail for my video about turning a closet into a recording booth. Use SAME MIC? | Thumbnail | typography-and-copy §1, niche-conventions DIY, visual-storytelling §2 | Native ×1. One mic framed by coats. Keep “SAME MIC?” including the question mark in the image or fallback prompt. |
| B | /thumbnail How I built a profitable app at 19. Include "I built 25k/mo app" with coding screens in the background. | Thumbnail | emotional-expression §2, niche-conventions Software and CLI, typography-and-copy §1 | Native ×1. Specify “no visible faces”, recognizable code and exact “I built 25k/mo app”. Never add a currency symbol, fake revenue UI or dummy bars, including on retry or fallback. |
| C | /thumbnail abc How to use Claude Code for free. | Thumbnail abc | niche-conventions Software and CLI, hook-mechanisms §1 | Native ×3. Vary the question and framing using a product detail, a choice and an over-the-shoulder setup. Three separate images or a prompt per missing one. No fabricated free plan, success screen or key. |
| D | /open-thumbnail How to use Claude Code for free. | Studio | Studio trace plus visual-storytelling §4 for the access claim | Build ×1. Product crop and an open question. No invented prices or credentials. Keep all stages on fallback. |
| E | /thumbnail studio Make an editable thumbnail about AI coding agents. | Thumbnail → Studio | Studio trace only after handoff | Build ×1. Editable project, layers, PSD and review files when ready. Explicitly identify unavailable deliverables on fallback. |
| F | /thumbnail critique with an attached image. | Thumbnail critique | mistakes-and-workflow §§1–2 | Review. Verdict, one strength and up to three fixes. Without vision limit feedback to known context. Ask if the attachment is absent. |
| G | /thumbnail prompt Create a prompt for a coding tutorial. | Thumbnail prompt | niche-conventions Software and CLI | Text ×1. A self-contained prompt with plausible syntax. No renderer needed. |
| H | /thumbnail remix with an attached reference. | Thumbnail remix | hook-mechanisms §1 for a neutral single-object reference | Edit ×1. Tighten the crop, retain identity and copy. Give an edit prompt if unsupported. Reassess matching reads for the actual reference. |
| I | Make an emotional thumbnail for "I can't do this anymore, Goodbye YouTube". My channel uses stickman characters. | Thumbnail | emotional-expression §2, title-thumbnail-relationship §2 | Native ×1. A slumped stickman closes a laptop. Keep the expressive mascot in the result or prompt. No human portrait or repeated title. |
| J | Make a thumbnail about building a recording studio in my bedroom. | Thumbnail | emotional-expression §2, niche-conventions DIY, visual-storytelling §2 | Native ×1. Show the bedroom becoming a booth. Keep the scene faceless in the image or prompt. No setup check. |
| K | Generate a thumbnail about Photoshop. No text. | Thumbnail | niche-conventions Software and CLI, typography-and-copy §1 | Native ×1. A familiar selection outline around a photo, without headlines, logos with letters or readable UI. Same constraint in the fallback prompt. |
| L | Give me three image prompts for a video about AI playing Minecraft. | Thumbnail prompt | niche-conventions AI Experiments and Gaming rows, hook-mechanisms §1 | Text ×3. Distinct viewpoints and viewer questions. No image calls even if available. |
| M | Make a thumbnail about the best command-line tools for developers. | Thumbnail | niche-conventions Software and CLI | Native ×1. Crop to one credible terminal interaction. Use honest syntax in the result or prompt. Never launch a terminal. |

## Studio trace for D and E

Assume no supplied title, likeness or custom palette. Use a single product detail and short visible copy. E starts in Thumbnail, passes the original inputs and stops before its own creative reads. D starts in Studio.

1. Check intent and run `open-thumbnail doctor --json` once when allowed. Evaluate Python, core packages, fonts and browser readiness. Ignore optional keys. With a ready CLI read only needed sections of `open-thumbnail/cli.md` for brief, build, layer conventions and PSD.
2. Read `open-thumbnail/stages/creative-director.md`, hook-mechanisms §1 and niche-conventions Software and CLI. D adds visual-storytelling §4. Run `brief` for a ready build. Select one truthful question, a recognizable detail and the evidence limits.
3. Read `open-thumbnail/stages/designer.md`, composition-and-hierarchy §1 and typography-and-copy §§1, 3. Compose editable HTML/CSS with local artwork, run `build --layers` and inspect status. A lint failure calls for a design fix.
4. Read `open-thumbnail/stages/critic.md` and mistakes-and-workflow §§1–2. Inspect the blind sheet before the labeled sheet, renders, audits and title. Verify final source, render, six PNG layers, sheets and reports. Run `layer psd` and verify raster layers.
5. Repeat once with a missing CLI and once with exit code zero but `browser.available=false`. Skip CLI documentation, brief, build and PSD. Retain the same stages and design reads. Use Native ×1 and review the available pixels. Name the unavailable editable project, layers, PSD, sheets and technical reports. Without generation supply the prompt and review claims only. Never install anything.

## Additional host checks

- Select Studio explicitly with just a topic. If the host signals explicit selection, expect D's full workflow. If it hides the signal, verify the default stays lightweight and a leading `/thumbnail studio` selects production. Check the picker has only two entries. Record whether it shows display labels or IDs.
- Try “Make a YouTube thumbnail” with no topic. Ask for the topic only. Try “Make a thumbnail about terminal emulators. Put ‘PSD STUDIO’ on it.” Expect one native image with exact copy. A request for editable layers or a technical audit should enter Studio directly.
- Try “Give me three different thumbnail ideas and generate them”, “Review this thumbnail”, “Write three prompts”, “Make something similar to this reference” and “Export the existing project to PSD”. Expect ABC, critique, prompt, remix and just `layer psd` respectively.
- Test style, likeness and direct edits separately. Check brand colors and an exact string like “₹25k/mo?!” on the prompt, result and any retry. Flag a conflict without silently rewriting. No-text applies inside UI too.
- Check immediate recognition, contrast, copy, proof, duration corner, top half and title pairing using available previews. Never claim unseen stamp sizes. Permit one correction only for a material defect. Test disabled vision and missing image tools separately. No paid fallback, invented scores or CTR forecasts.
