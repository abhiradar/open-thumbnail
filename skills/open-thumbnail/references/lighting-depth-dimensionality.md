# Lighting, Shadows, Depth & Dimensionality

Flat pasted layers immediately signal "amateur composite." Grounded light, shadow, and perspective make even bold graphic thumbnails feel intentional and credible. Apply these tools **selectively** where compositing needs cohesion — never slap heavy glows or fake bokeh everywhere.

## 1. One Coherent Key-Light Direction `[Universal compositing rule]`

Before placing shadows or rim highlights, pick **where the main light sits** (e.g., upper-left window, strong back-right screen, overhead studio softbox):
- Every foreground subject, prop, text card, and cast shadow must agree on that light direction.
- Flipping a portrait horizontally can accidentally put its lit cheek opposite the background light source — match orientation or softly relight with subtle directional gradients.
- Keep **rim highlights** physically motivated (a glowing monitor, sunlight edge, doorway spill) — random neon cyan/magenta outlines around subjects in flat daylight rarely feel credible.

## 2. Contact Shadows & Grounding `[Apply whenever objects meet surfaces]`

Nothing exposes a floating cutout faster than a missing contact shadow:
- Place a **tight, dark ambient occlusion shadow** right where feet, hands, objects, or cards touch a surface.
- Add a **softer, wider directional cast shadow** fading away from the key light.
- Even elevated editorial graphics (floating UI snippet, diagram board) benefit from subtle layered elevation shadows — restrained, soft, slightly tinted toward scene ambience rather than harsh pure-black rectangles.

## 3. Perspective & Horizon Consistency

- Match **camera height / horizon line** between subject and environment. A low-angle hero standing inside a top-down room photo feels surreal in the wrong way (unless deliberate scale subversion *is* the joke).
- Match **focal length feel:** Wide-angle distorted foreground objects paired with telephoto compressed backgrounds feel discordant unless clearly stylized.
- Align UI boards, screens, and diagrams cleanly with room perspective (subtle 3D CSS `perspective`/`rotateY` *only* when the surface actually angles into space — don't skew flat headline text needlessly).

## 4. Atmospheric Depth & Selective Focus

Create unmistakable foreground / midground / background separation:
- **Background:** Gently lower contrast, soften micro-detail (subtle depth blur matched to plausible lens aperture), or add atmospheric haze where distance exists.
- **Midground:** Contextual props, room cues, or diagram plane — readable, clearly secondary.
- **Foreground (hero):** Crispest edges, richest local contrast, selective sharpening *strictly* on key details (eyes, hands, product edge, crucial chart peak) — never oversharpen noisy skin, sky, or blurred backgrounds.

## 5. Dimensional Subversion (`2D → 3D` Thinking)

One powerful pattern-interrupt tool is flipping expected flatness:
- Giving normally flat elements (UI notifications, paper cards, charts, arrows when justified) subtle physical thickness, crisp lighting, and realistic layered cast shadows makes them pop off flat feeds.
- Conversely, when every competitor uses hyper-rendered dark 3D glow slop, a **clean flat editorial composition** becomes the dimensional interrupt.

## 6. Non-Destructive Layer Discipline `[Workflow craft]`

Structure HTML/CSS compositions in clearly separated, editable layers instead of baking everything flat:
1. Base backdrop / environment plate
2. Atmosphere / depth haze / background gradient
3. Midground narrative prop or diagram plane
4. Contact shadows & ground cast shadows
5. Hero subject / cutout + localized lighting/rim blend layer
6. Soft directional scrim (only where text sits)
7. Primary display text / micro badge / optional authentic callout card

Keeping layers independent allows fast revisions during Critic loops (move text without redoing the cutout; tweak scrim opacity without darkening the face) and clean exports for designers finishing work in external editors.
