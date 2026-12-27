"""Generate deterministic, 100% original procedural fixtures for the 10-case open-thumbnail benchmark."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
W, H = 1280, 720
SS = 2  # 2x supersampling for crisp anti-aliased geometry


def _radial_glow(canvas: np.ndarray, cx: float, cy: float, radius: float, color: tuple[int, int, int], strength: float) -> np.ndarray:
    hh, ww, _ = canvas.shape
    yy, xx = np.ogrid[:hh, :ww]
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    mask = np.clip(1.0 - dist / max(1.0, radius), 0.0, 1.0) ** 2.2
    glow = np.asarray(color, dtype=np.float32)[None, None, :] * (mask[..., None] * strength)
    return np.clip(canvas + glow, 0.0, 255.0)


def _linear_bg(top: tuple[int, int, int], bottom: tuple[int, int, int], w: int = W, h: int = H) -> np.ndarray:
    t = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    a = np.asarray(top, dtype=np.float32)[None, None, :]
    b = np.asarray(bottom, dtype=np.float32)[None, None, :]
    return np.broadcast_to(a * (1.0 - t) + b * t, (h, w, 3)).copy()


def _vignette(arr: np.ndarray, strength: float = 0.55) -> np.ndarray:
    hh, ww, _ = arr.shape
    yy, xx = np.mgrid[:hh, :ww]
    nx = (xx - ww * 0.5) / (ww * 0.55)
    ny = (yy - hh * 0.5) / (hh * 0.55)
    r2 = np.clip(nx * nx + ny * ny, 0.0, 2.0)
    factor = np.clip(1.0 - strength * (r2 ** 1.35) * 0.6, 0.25, 1.0)
    return np.clip(arr * factor[..., None], 0.0, 255.0)


def _add_grain(arr: np.ndarray, rng: np.random.Generator, sigma: float = 4.0) -> np.ndarray:
    noise = rng.normal(0.0, sigma, size=arr.shape).astype(np.float32)
    return np.clip(arr + noise, 0.0, 255.0)


def _draw_chess_piece(draw: ImageDraw.ImageDraw, cx: float, cy: float, scale: float, kind: str, fill: tuple[int, int, int, int], rim: tuple[int, int, int, int]) -> None:
    s = scale
    # Base pedestal
    draw.rounded_rectangle((cx - 32 * s, cy + 52 * s, cx + 32 * s, cy + 68 * s), radius=6 * s, fill=fill, outline=rim, width=max(1, int(2 * s)))
    draw.polygon(
        [(cx - 26 * s, cy + 52 * s), (cx - 14 * s, cy + 8 * s), (cx + 14 * s, cy + 8 * s), (cx + 26 * s, cy + 52 * s)],
        fill=fill,
        outline=rim,
    )
    if kind == "king":
        draw.ellipse((cx - 22 * s, cy - 22 * s, cx + 22 * s, cy + 16 * s), fill=fill, outline=rim, width=max(1, int(2 * s)))
        draw.rectangle((cx - 18 * s, cy - 4 * s, cx + 18 * s, cy + 6 * s), fill=rim)
        # Crown cross
        draw.rectangle((cx - 4 * s, cy - 58 * s, cx + 4 * s, cy - 18 * s), fill=rim)
        draw.rectangle((cx - 15 * s, cy - 46 * s, cx + 15 * s, cy - 38 * s), fill=rim)
    elif kind == "queen":
        pts = [
            (cx - 22 * s, cy + 8 * s),
            (cx - 30 * s, cy - 30 * s),
            (cx - 12 * s, cy - 10 * s),
            (cx, cy - 42 * s),
            (cx + 12 * s, cy - 10 * s),
            (cx + 30 * s, cy - 30 * s),
            (cx + 22 * s, cy + 8 * s),
        ]
        draw.polygon(pts, fill=fill, outline=rim)
        for px, py in [(cx - 30 * s, cy - 30 * s), (cx, cy - 42 * s), (cx + 30 * s, cy - 30 * s)]:
            draw.ellipse((px - 5 * s, py - 5 * s, px + 5 * s, py + 5 * s), fill=rim)
    else:  # pawn
        draw.ellipse((cx - 16 * s, cy - 20 * s, cx + 16 * s, cy + 12 * s), fill=fill, outline=rim, width=max(1, int(2 * s)))


def build_case02_ai_chess(rng: np.random.Generator) -> Path:
    """Dramatic AI vs AI chessboard: cyan vs amber glowing kings, perspective board, blunder arc."""
    arr = _linear_bg((8, 12, 24), (16, 18, 30))
    arr = _radial_glow(arr, W * 0.34, H * 0.56, 460, (0, 210, 255), 0.42)
    arr = _radial_glow(arr, W * 0.78, H * 0.48, 460, (255, 118, 42), 0.46)
    base = Image.fromarray(arr.astype(np.uint8), mode="RGB").convert("RGBA")

    hi = base.resize((W * SS, H * SS), Image.Resampling.BILINEAR)
    draw = ImageDraw.Draw(hi, "RGBA")

    # Perspective chessboard centered right-of-middle
    vanish_x = int(W * 0.62 * SS)
    top_y, bot_y = int(H * 0.42 * SS), int(H * 1.02 * SS)
    rows, cols = 8, 8
    for r in range(rows):
        t0 = (r / rows) ** 1.35
        t1 = ((r + 1) / rows) ** 1.35
        y0 = top_y + (bot_y - top_y) * t0
        y1 = top_y + (bot_y - top_y) * t1
        hw0 = (260 + 540 * t0) * SS
        hw1 = (260 + 540 * t1) * SS
        for c in range(cols):
            u0 = -1.0 + 2.0 * (c / cols)
            u1 = -1.0 + 2.0 * ((c + 1) / cols)
            p0 = (vanish_x + u0 * hw0, y0)
            p1 = (vanish_x + u1 * hw0, y0)
            p2 = (vanish_x + u1 * hw1, y1)
            p3 = (vanish_x + u0 * hw1, y1)
            light = (r + c) % 2 == 0
            if light:
                fill = (224, 232, 245, 220) if c < 4 else (240, 226, 210, 220)
            else:
                fill = (18, 28, 48, 238) if c < 4 else (42, 22, 20, 238)
            draw.polygon([p0, p1, p2, p3], fill=fill, outline=(100, 116, 139, 55))

    # Glowing tactical move arc between kings
    for w_off, alpha in [(18 * SS, 40), (9 * SS, 110), (4 * SS, 235)]:
        pts = []
        for i in range(40):
            t = i / 39.0
            x = (W * 0.44 + (W * 0.78 - W * 0.44) * t) * SS
            y = (H * 0.62 - math.sin(t * math.pi) * 210) * SS
            pts.append((x, y))
        draw.line(pts, fill=(255, 86, 48, alpha), width=int(w_off), joint="curve")

    # Cyan AI King (left) and Orange AI King (right) + pawns
    _draw_chess_piece(draw, W * 0.44 * SS, H * 0.63 * SS, 2.05 * SS, "king", (12, 34, 52, 255), (56, 220, 255, 255))
    _draw_chess_piece(draw, W * 0.78 * SS, H * 0.56 * SS, 2.35 * SS, "king", (48, 20, 14, 255), (255, 132, 54, 255))
    _draw_chess_piece(draw, W * 0.62 * SS, H * 0.76 * SS, 1.45 * SS, "queen", (16, 24, 38, 255), (250, 204, 21, 255))
    _draw_chess_piece(draw, W * 0.31 * SS, H * 0.74 * SS, 1.15 * SS, "pawn", (16, 36, 56, 255), (56, 220, 255, 200))
    _draw_chess_piece(draw, W * 0.90 * SS, H * 0.72 * SS, 1.15 * SS, "pawn", (48, 24, 18, 255), (255, 140, 66, 200))

    # Subtle bokeh sparks
    for _ in range(42):
        sx = float(rng.uniform(0.25, 0.98) * W * SS)
        sy = float(rng.uniform(0.15, 0.85) * H * SS)
        sr = float(rng.uniform(2, 6) * SS)
        col = (56, 220, 255, 90) if sx < W * 0.6 * SS else (255, 138, 56, 95)
        draw.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=col)

    out = hi.resize((W, H), Image.Resampling.LANCZOS).convert("RGB")
    out_arr = _add_grain(_vignette(np.asarray(out, dtype=np.float32), 0.45), rng, 3.0)
    path = FIXTURES_DIR / "case02_ai_chess.png"
    Image.fromarray(out_arr.astype(np.uint8), mode="RGB").save(path, format="PNG")
    return path


def build_case03_gaming_boss(rng: np.random.Generator) -> Path:
    """Original sci-fi neon boss arena: colossal mecha guardian, glowing boss HP bar, spark impact."""
    arr = _linear_bg((18, 8, 34), (48, 12, 32))
    arr = _radial_glow(arr, W * 0.68, H * 0.46, 480, (255, 58, 118), 0.55)
    arr = _radial_glow(arr, W * 0.30, H * 0.74, 340, (48, 232, 255), 0.45)
    base = Image.fromarray(arr.astype(np.uint8), mode="RGB").convert("RGBA")
    hi = base.resize((W * SS, H * SS), Image.Resampling.BILINEAR)
    draw = ImageDraw.Draw(hi, "RGBA")

    # Arena perspective floor grid
    hor_y = int(H * 0.66 * SS)
    draw.rectangle((0, hor_y, W * SS, H * SS), fill=(12, 10, 24, 245))
    for i in range(-12, 13):
        bx = W * 0.5 * SS + i * 210 * SS
        tx = W * 0.62 * SS + i * 50 * SS
        draw.line([(tx, hor_y), (bx, H * SS)], fill=(255, 68, 136, 95), width=2 * SS)
    for r in range(1, 9):
        t = (r / 8.0) ** 1.5
        y = hor_y + (H * SS - hor_y) * t
        draw.line([(0, y), (W * SS, y)], fill=(56, 224, 255, 70), width=2 * SS)

    # Colossal guardian silhouette on right
    bx, by = W * 0.70 * SS, H * 0.42 * SS
    draw.polygon(
        [
            (bx - 165 * SS, by + 20 * SS),
            (bx - 105 * SS, by - 120 * SS),
            (bx + 105 * SS, by - 120 * SS),
            (bx + 175 * SS, by + 35 * SS),
            (bx + 125 * SS, by + 210 * SS),
            (bx - 120 * SS, by + 210 * SS),
        ],
        fill=(14, 12, 26, 255),
        outline=(255, 84, 138, 220),
        width=4 * SS,
    )
    # Shoulder armor fins
    draw.polygon([(bx - 120 * SS, by - 80 * SS), (bx - 220 * SS, by - 165 * SS), (bx - 180 * SS, by - 25 * SS)], fill=(20, 14, 34, 255), outline=(255, 110, 145, 220))
    draw.polygon([(bx + 120 * SS, by - 80 * SS), (bx + 235 * SS, by - 170 * SS), (bx + 185 * SS, by - 20 * SS)], fill=(20, 14, 34, 255), outline=(255, 110, 145, 220))
    # Glowing core + visor
    draw.ellipse((bx - 42 * SS, by + 18 * SS, bx + 42 * SS, by + 102 * SS), fill=(255, 210, 90, 255), outline=(255, 58, 108, 255), width=8 * SS)
    draw.polygon([(bx - 64 * SS, by - 78 * SS), (bx + 64 * SS, by - 78 * SS), (bx + 42 * SS, by - 54 * SS), (bx - 42 * SS, by - 54 * SS)], fill=(255, 48, 92, 255))

    # Tiny hero silhouette facing boss (scale contrast!)
    hx, hy = W * 0.34 * SS, H * 0.72 * SS
    draw.ellipse((hx - 14 * SS, hy - 58 * SS, hx + 14 * SS, hy - 30 * SS), fill=(8, 12, 22, 255), outline=(56, 232, 255, 255), width=3 * SS)
    draw.polygon([(hx - 20 * SS, hy - 28 * SS), (hx + 20 * SS, hy - 28 * SS), (hx + 34 * SS, hy + 46 * SS), (hx - 28 * SS, hy + 46 * SS)], fill=(8, 12, 22, 255), outline=(56, 232, 255, 220))
    # Energy blade arc
    draw.line([(hx + 16 * SS, hy - 10 * SS), (hx + 140 * SS, hy - 95 * SS)], fill=(56, 232, 255, 245), width=9 * SS)
    draw.line([(hx + 16 * SS, hy - 10 * SS), (hx + 140 * SS, hy - 95 * SS)], fill=(255, 255, 255, 255), width=3 * SS)

    # Sliver-of-HP boss bar at bottom left (purely geometric, zero IP)
    bar_x0, bar_y0, bar_x1, bar_y1 = 86 * SS, 622 * SS, 760 * SS, 652 * SS
    draw.rounded_rectangle((bar_x0, bar_y0, bar_x1, bar_y1), radius=8 * SS, fill=(10, 10, 18, 225), outline=(255, 255, 255, 190), width=3 * SS)
    draw.rounded_rectangle((bar_x0 + 6 * SS, bar_y0 + 6 * SS, bar_x0 + 52 * SS, bar_y1 - 6 * SS), radius=4 * SS, fill=(255, 48, 86, 255))

    # Impact sparks
    for _ in range(70):
        sx = float(rng.uniform(0.32, 0.90) * W * SS)
        sy = float(rng.uniform(0.18, 0.85) * H * SS)
        dx = float(rng.uniform(-22, 22) * SS)
        dy = float(rng.uniform(-16, 16) * SS)
        col = (255, 222, 122, 210) if rng.random() > 0.4 else (56, 232, 255, 210)
        draw.line([(sx, sy), (sx + dx, sy + dy)], fill=col, width=max(1, int(rng.uniform(2, 5) * SS)))

    out = hi.resize((W, H), Image.Resampling.LANCZOS).convert("RGB")
    out_arr = _add_grain(_vignette(np.asarray(out, dtype=np.float32), 0.35), rng, 3.5)
    path = FIXTURES_DIR / "case03_gaming_boss.png"
    Image.fromarray(out_arr.astype(np.uint8), mode="RGB").save(path, format="PNG")
    return path


def build_case04_doc_archive(rng: np.random.Generator) -> Path:
    """Moody investigative documentary evidence board: sepia/charcoal map grid, pinned dossiers, red strings."""
    arr = _linear_bg((26, 23, 20), (16, 14, 12))
    arr = _radial_glow(arr, W * 0.50, H * 0.52, 520, (218, 178, 118), 0.28)
    base = Image.fromarray(arr.astype(np.uint8), mode="RGB").convert("RGBA")
    hi = base.resize((W * SS, H * SS), Image.Resampling.BILINEAR)
    draw = ImageDraw.Draw(hi, "RGBA")

    # Subtle topographic / map grid lines
    for gx in range(0, W * SS, 88 * SS):
        draw.line([(gx, 0), (gx, H * SS)], fill=(204, 178, 140, 26), width=2)
    for gy in range(0, H * SS, 88 * SS):
        draw.line([(0, gy), (W * SS, gy)], fill=(204, 178, 140, 26), width=2)
    # Stylized coastline rings
    for rad in (160, 240, 320, 410):
        r = rad * SS
        draw.ellipse((W * 0.5 * SS - r * 1.4, H * 0.58 * SS - r * 0.72, W * 0.5 * SS + r * 1.4, H * 0.58 * SS + r * 0.72), outline=(212, 182, 132, 36), width=3)

    # Pinned dossier cards
    cards = [
        (0.26, 0.58, 190, 210, -7),
        (0.50, 0.62, 220, 240, 2),
        (0.74, 0.56, 195, 215, 6),
        (0.39, 0.42, 150, 120, -4),
        (0.63, 0.40, 150, 120, 5),
    ]
    pins = []
    for cx_f, cy_f, cw, ch, angle in cards:
        card = Image.new("RGBA", (cw * SS, ch * SS), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rectangle((0, 0, cw * SS - 1, ch * SS - 1), fill=(216, 204, 182, 232), outline=(120, 102, 82, 200), width=4)
        # Mock redacted text lines + faded photo box
        cd.rectangle((18 * SS, 18 * SS, (cw - 18) * SS, int(ch * 0.50) * SS), fill=(52, 48, 44, 220))
        for ly in range(int(ch * 0.58), ch - 18, 16):
            lw = int(rng.uniform(0.55, 0.85) * (cw - 36))
            cd.rectangle((18 * SS, ly * SS, (18 + lw) * SS, (ly + 7) * SS), fill=(42, 36, 32, 190))
        # Redacted bar
        cd.rectangle((22 * SS, int(ch * 0.66) * SS, (cw - 32) * SS, int(ch * 0.72) * SS), fill=(22, 18, 18, 240))
        rot = card.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
        px = int(cx_f * W * SS - rot.width / 2)
        py = int(cy_f * H * SS - rot.height / 2)
        hi.alpha_composite(rot, (px, py))
        pins.append((int(cx_f * W * SS), int(cy_f * H * SS - ch * 0.38 * SS)))

    # Red investigation strings connecting pins
    pairs = [(0, 3), (3, 1), (1, 4), (4, 2), (0, 1), (1, 2)]
    for a, b in pairs:
        draw.line([pins[a], pins[b]], fill=(186, 36, 34, 225), width=5 * SS)
    for px, py in pins:
        draw.ellipse((px - 10 * SS, py - 10 * SS, px + 10 * SS, py + 10 * SS), fill=(214, 42, 38, 255), outline=(40, 10, 10, 255), width=3)

    # Central dramatic stamped ring silhouette
    draw.ellipse((W * 0.5 * SS - 125 * SS, H * 0.62 * SS - 125 * SS, W * 0.5 * SS + 125 * SS, H * 0.62 * SS + 125 * SS), outline=(196, 44, 38, 210), width=10 * SS)

    out = hi.resize((W, H), Image.Resampling.LANCZOS).convert("RGB")
    out_arr = _add_grain(_vignette(np.asarray(out, dtype=np.float32), 0.72), rng, 8.5)
    path = FIXTURES_DIR / "case04_doc_archive.png"
    Image.fromarray(out_arr.astype(np.uint8), mode="RGB").save(path, format="PNG")
    return path


def build_case05_edu_space(rng: np.random.Generator) -> Path:
    """Clean educational physics background: orbital gravity-well mesh + subtle planet core."""
    arr = _linear_bg((236, 244, 252), (210, 224, 242))
    arr = _radial_glow(arr, W * 0.76, H * 0.52, 420, (56, 152, 248), 0.25)
    base = Image.fromarray(arr.astype(np.uint8), mode="RGB").convert("RGBA")
    hi = base.resize((W * SS, H * SS), Image.Resampling.BILINEAR)
    draw = ImageDraw.Draw(hi, "RGBA")

    cx, cy = W * 0.76 * SS, H * 0.54 * SS
    for i in range(1, 8):
        rx = (90 + i * 62) * SS
        ry = (44 + i * 32) * SS
        draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=(15, 76, 129, 75), width=3)
    draw.ellipse((cx - 88 * SS, cy - 88 * SS, cx + 88 * SS, cy + 88 * SS), fill=(15, 23, 42, 240), outline=(56, 189, 248, 230), width=6 * SS)
    draw.ellipse((cx - 320 * SS, cy - 110 * SS, cx - 270 * SS, cy - 60 * SS), fill=(255, 92, 52, 255))

    out = hi.resize((W, H), Image.Resampling.LANCZOS).convert("RGB")
    out_arr = _add_grain(np.asarray(out, dtype=np.float32), rng, 1.2)
    path = FIXTURES_DIR / "case05_edu_space.png"
    Image.fromarray(out_arr.astype(np.uint8), mode="RGB").save(path, format="PNG")
    return path


def build_case07_talking_head(rng: np.random.Generator) -> Path:
    """Crisp transparent-background stylized presenter cutout with expressive pose and key/rim light."""
    del rng
    sw, sh = 760, 760
    hi = Image.new("RGBA", (sw * SS, sh * SS), (0, 0, 0, 0))
    draw = ImageDraw.Draw(hi, "RGBA")

    cx = sw * 0.52 * SS
    # Shoulders / jacket silhouette with cyan rim edge on left and warm orange key edge on right
    draw.polygon(
        [
            (cx - 265 * SS, sh * SS),
            (cx - 220 * SS, 510 * SS),
            (cx - 95 * SS, 452 * SS),
            (cx + 95 * SS, 452 * SS),
            (cx + 225 * SS, 512 * SS),
            (cx + 265 * SS, sh * SS),
        ],
        fill=(24, 32, 48, 255),
        outline=(0, 214, 255, 235),
        width=8 * SS,
    )
    # Inner shirt collar V
    draw.polygon(
        [(cx - 72 * SS, 456 * SS), (cx + 72 * SS, 456 * SS), (cx, 625 * SS)],
        fill=(235, 240, 248, 255),
    )
    # Neck
    draw.rounded_rectangle((cx - 56 * SS, 378 * SS, cx + 56 * SS, 488 * SS), radius=22 * SS, fill=(212, 162, 128, 255))
    draw.ellipse((cx - 56 * SS, 386 * SS, cx + 56 * SS, 438 * SS), fill=(172, 122, 92, 165))  # chin shadow
    # Ears
    draw.ellipse((cx - 142 * SS, 236 * SS, cx - 102 * SS, 314 * SS), fill=(216, 166, 132, 255))
    draw.ellipse((cx + 102 * SS, 236 * SS, cx + 142 * SS, 314 * SS), fill=(232, 180, 146, 255))
    # Head
    draw.ellipse((cx - 122 * SS, 118 * SS, cx + 122 * SS, 412 * SS), fill=(232, 180, 146, 255))
    # Warm right-side key-light sheen + cool left rim highlight
    draw.pieslice((cx - 122 * SS, 118 * SS, cx + 122 * SS, 412 * SS), start=95, end=265, fill=(198, 146, 118, 95))
    draw.arc((cx - 122 * SS, 118 * SS, cx + 122 * SS, 412 * SS), start=125, end=235, fill=(0, 214, 255, 210), width=6 * SS)
    # Hair
    draw.pieslice((cx - 134 * SS, 92 * SS, cx + 134 * SS, 300 * SS), start=172, end=368, fill=(28, 24, 26, 255))
    draw.polygon([(cx - 128 * SS, 198 * SS), (cx - 60 * SS, 116 * SS), (cx + 80 * SS, 108 * SS), (cx + 132 * SS, 186 * SS), (cx + 88 * SS, 178 * SS), (cx - 22 * SS, 164 * SS), (cx - 95 * SS, 206 * SS)], fill=(28, 24, 26, 255))
    # Expressive raised eyebrows (genuine surprise/skepticism)
    draw.line([(cx - 84 * SS, 218 * SS), (cx - 24 * SS, 204 * SS)], fill=(28, 24, 26, 255), width=11 * SS)
    draw.line([(cx + 24 * SS, 202 * SS), (cx + 84 * SS, 224 * SS)], fill=(28, 24, 26, 255), width=11 * SS)
    # Wide eyes
    for ex in (-52, 52):
        draw.ellipse((cx + (ex - 26) * SS, 232 * SS, cx + (ex + 26) * SS, 276 * SS), fill=(255, 255, 255, 255), outline=(36, 28, 24, 255), width=4 * SS)
        draw.ellipse((cx + (ex - 12) * SS, 239 * SS, cx + (ex + 12) * SS, 269 * SS), fill=(36, 48, 72, 255))
        draw.ellipse((cx + (ex - 5) * SS, 246 * SS, cx + (ex + 6) * SS, 258 * SS), fill=(10, 12, 18, 255))
        draw.ellipse((cx + (ex + 3) * SS, 240 * SS, cx + (ex + 10) * SS, 247 * SS), fill=(255, 255, 255, 255))
    # Nose bridge
    draw.arc((cx - 16 * SS, 272 * SS, cx + 18 * SS, 314 * SS), start=15, end=155, fill=(176, 122, 92, 220), width=5 * SS)
    # Open "wait what?" expression mouth
    draw.rounded_rectangle((cx - 34 * SS, 326 * SS, cx + 34 * SS, 366 * SS), radius=18 * SS, fill=(92, 26, 32, 255), outline=(168, 92, 82, 255), width=4 * SS)
    draw.rounded_rectangle((cx - 24 * SS, 330 * SS, cx + 24 * SS, 342 * SS), radius=6 * SS, fill=(246, 242, 238, 255))
    # Pointing hand raised near side
    hx, hy = cx - 220 * SS, 430 * SS
    draw.rounded_rectangle((hx - 24 * SS, hy, hx + 28 * SS, hy + 110 * SS), radius=18 * SS, fill=(224, 172, 138, 255), outline=(176, 124, 96, 220), width=4 * SS)
    draw.rounded_rectangle((hx - 14 * SS, hy - 84 * SS, hx + 14 * SS, hy + 16 * SS), radius=12 * SS, fill=(232, 180, 146, 255), outline=(176, 124, 96, 220), width=4 * SS)

    out = hi.resize((sw, sh), Image.Resampling.LANCZOS)
    path = FIXTURES_DIR / "case07_talking_head.png"
    out.save(path, format="PNG")
    return path


def build_case08_faceless_vault(rng: np.random.Generator) -> Path:
    """Stark faceless channel visual: dramatic illuminated golden monolith vault in dark void."""
    arr = _linear_bg((8, 10, 16), (4, 6, 10))
    arr = _radial_glow(arr, W * 0.50, H * 0.62, 460, (245, 182, 42), 0.55)
    base = Image.fromarray(arr.astype(np.uint8), mode="RGB").convert("RGBA")
    hi = base.resize((W * SS, H * SS), Image.Resampling.BILINEAR)
    draw = ImageDraw.Draw(hi, "RGBA")

    cx, cy = W * 0.50 * SS, H * 0.64 * SS
    # Receding architectural pillars (zero faces)
    for i in range(4):
        ox = (190 + i * 115) * SS
        top = (140 - i * 28) * SS
        draw.rectangle((cx - ox - 36 * SS, top, cx - ox, H * SS), fill=(14 + i * 3, 18 + i * 3, 28 + i * 3, 240))
        draw.rectangle((cx + ox, top, cx + ox + 36 * SS, H * SS), fill=(14 + i * 3, 18 + i * 3, 28 + i * 3, 240))
    # Giant circular vault door
    draw.ellipse((cx - 195 * SS, cy - 195 * SS, cx + 195 * SS, cy + 195 * SS), fill=(26, 22, 18, 255), outline=(245, 188, 66, 255), width=16 * SS)
    draw.ellipse((cx - 152 * SS, cy - 152 * SS, cx + 152 * SS, cy + 152 * SS), fill=(16, 14, 12, 255), outline=(180, 130, 36, 220), width=6 * SS)
    # Vault spokes
    for k in range(8):
        ang = k * (math.pi / 4.0)
        ex = cx + math.cos(ang) * 145 * SS
        ey = cy + math.sin(ang) * 145 * SS
        draw.line([(cx, cy), (ex, ey)], fill=(238, 182, 58, 225), width=10 * SS)
    draw.ellipse((cx - 48 * SS, cy - 48 * SS, cx + 48 * SS, cy + 48 * SS), fill=(245, 188, 66, 255), outline=(64, 42, 8, 255), width=8 * SS)
    # Dramatic vertical shaft of gold light spilling forward
    draw.polygon([(cx - 150 * SS, cy + 188 * SS), (cx + 150 * SS, cy + 188 * SS), (cx + 380 * SS, H * SS), (cx - 380 * SS, H * SS)], fill=(252, 211, 77, 55))

    out = hi.resize((W, H), Image.Resampling.LANCZOS).convert("RGB")
    out_arr = _add_grain(_vignette(np.asarray(out, dtype=np.float32), 0.65), rng, 3.8)
    path = FIXTURES_DIR / "case08_faceless_vault.png"
    Image.fromarray(out_arr.astype(np.uint8), mode="RGB").save(path, format="PNG")
    return path


def build_case10_poor_photo(rng: np.random.Generator) -> Path:
    """Intentionally poor-quality photograph: dim flat overcast lighting, low-res 320x180 upscaled blurry + noisy JPEG."""
    # Start at tiny 320x180 low-res muddy webcam grab
    sw, sh = 320, 180
    arr = _linear_bg((96, 100, 94), (72, 74, 70), w=sw, h=sh)
    im = Image.fromarray(arr.astype(np.uint8), mode="RGB")
    draw = ImageDraw.Draw(im)
    # Cluttered flat desk & dim unlit phone + mug + cables
    draw.rectangle((0, 108, sw, sh), fill=(86, 78, 66))
    draw.rectangle((26, 22, 128, 114), fill=(62, 64, 68))  # dim monitor
    draw.rectangle((146, 36, 208, 118), fill=(112, 106, 98))  # cardboard box
    draw.rectangle((224, 52, 294, 124), fill=(76, 80, 86))  # shelf
    draw.rectangle((92, 122, 152, 156), fill=(48, 48, 52))  # phone
    draw.ellipse((196, 116, 228, 146), fill=(122, 118, 112))  # mug
    for c in range(5):
        draw.line([(40 + c * 28, 130), (140 + c * 24, 178)], fill=(42, 42, 44), width=2)
    # Blur + heavy ISO color noise + terrible JPEG compression
    im = im.filter(ImageFilter.GaussianBlur(radius=1.8))
    noisy = _add_grain(np.asarray(im, dtype=np.float32), rng, 11.5)
    # Slight washed-out green cast
    noisy[..., 1] = np.clip(noisy[..., 1] * 1.04, 0, 255)
    upscaled = Image.fromarray(noisy.astype(np.uint8), mode="RGB").resize((W, H), Image.Resampling.BILINEAR)
    path = FIXTURES_DIR / "case10_poor_photo.jpg"
    upscaled.save(path, format="JPEG", quality=28, subsampling=2)
    return path


def generate_all() -> list[Path]:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)
    return [
        build_case02_ai_chess(rng),
        build_case03_gaming_boss(rng),
        build_case04_doc_archive(rng),
        build_case05_edu_space(rng),
        build_case07_talking_head(rng),
        build_case08_faceless_vault(rng),
        build_case10_poor_photo(rng),
    ]


if __name__ == "__main__":
    paths = generate_all()
    for p in paths:
        print(f"Generated {p.name} ({p.stat().st_size:,} bytes)")
