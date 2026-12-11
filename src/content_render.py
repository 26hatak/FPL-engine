"""Slides and a short video edit for a post.

    render_slides(spec, text, out_dir, "tiktok", photos)     1080×1920 JPEGs (photo mode)
    render_slides(spec, text, out_dir, "instagram", photos)  1080×1350 JPEGs (4:5 carousel)
    render_video(spec, text, out_dir, photos)                1080×1920 MP4, ~10 s, silent. Not used
                                                             by the weekly run (slides do the job);
                                                             here for a post that needs motion.

Look (revised 2026-12-10, after "these look AI-made"): each player slide is built
like a football edit. His photo cut-out sits over his club's colours with film
grain and speed lines, and his surname is huge and outlined behind him. His name
is slanted like a kit font and the number sits on a tilted sticker. In the video
the same pieces animate in: the photo rises, the name slams in with a small
shake, the number counts up, and there's a flash on each cut.

One code path draws both. A slide is a background plus sprites, each with an
entrance time and a move. A still is the slide with everything landed, and the
video plays the entrances. So the carousel and the video can never disagree.

Photos are the Premier League's own player cut-outs (the website hotlinks the
same ones). `photos` maps a player_code to an image, or None; without it every
slide still works (no photo, bigger type). No club crests or FPL logos.

TikTok covers the bottom ~20% and the right edge with its own buttons, so text
stays inside a safe area. Only decoration (photos, streaks) goes under them.
"""
from __future__ import annotations

import math
import random
import re
import shutil
import subprocess
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Callable

import requests
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from content_posts import HORIZON, PostSpec, Row

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
HEAVY, BOLD, TEXT = (FONTS / f for f in ("BarlowCondensed-ExtraBold.ttf", "BarlowCondensed-Bold.ttf", "Barlow-SemiBold.ttf"))

INK, WHITE, MUTED = "#0B1220", "#FFFFFF", "#C9D2E3"
AMBER, RED, GREEN = "#FFC629", "#FF4D4D", "#2BD67B"
SIZES = {"instagram": (1080, 1350), "tiktok": (1080, 1920)}
SITE = "fplengine.streamlit.app"
FPS = 30

SLOT_LABEL = {"avoid": "AVOID", "targets": "TRANSFER TARGET", "captain": "CAPTAIN",
              "ai_team": "THE AI'S TEAM", "results": "RESULTS"}
SLOT_ACCENT = {"avoid": RED, "targets": GREEN, "captain": AMBER, "ai_team": GREEN, "results": AMBER}

# Home-shirt colours, used as the slide's background tint. Not crests: a colour isn't a logo.
CLUB_COLOURS = {
    "ARS": "#EF0107", "AVL": "#7A1E48", "BHA": "#0057B8", "BOU": "#DA291C", "BRE": "#E30613",
    "CHE": "#034694", "COV": "#3FA9D6", "CRY": "#1B458F", "EVE": "#003399", "FUL": "#3A3A3A",
    "HUL": "#F5A12D", "IPS": "#3A64A3", "LEE": "#1D428A", "LIV": "#C8102E", "MCI": "#6CABDD",
    "MUN": "#DA291C", "NEW": "#3A3A3A", "NFO": "#DD0000", "SUN": "#EB172B", "TOT": "#132257",
}
DEFAULT_COLOUR = "#1F7A4D"
PHOTO_URL = "https://resources.premierleague.com/premierleague25/photos/players/500x500/{code}.png"

PhotoLoader = Callable[[int], "Image.Image | None"]


def web_photos(cache: Path) -> PhotoLoader:
    """Player cut-outs from the Premier League's image server, cached on disk.
    A missing photo (new signing, network error) is None, and the slide does without."""
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)

    def load(code: int) -> Image.Image | None:
        path = cache / f"{int(code)}.png"
        if not path.exists():
            try:
                r = requests.get(PHOTO_URL.format(code=int(code)), timeout=20)
                r.raise_for_status()
            except requests.RequestException:
                return None
            path.write_bytes(r.content)
        try:
            return Image.open(path).convert("RGBA")
        except OSError:
            return None
    return load


def value_label(spec: PostSpec, i: int) -> str:
    """What the big number on row i means, said on the slide itself."""
    if spec.slot in ("avoid", "targets"):
        return f"NEXT {HORIZON} GWS"
    if spec.slot == "captain":
        return f"GW{spec.gw}"
    return f"GW{spec.gw}"


# ---------------------------------------------------------------- drawing helpers

@lru_cache(maxsize=64)
def font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), max(int(size), 8))


def rgb(hex_colour: str) -> tuple[int, int, int]:
    h = hex_colour.lstrip("#")
    return tuple(int(h[k:k + 2], 16) for k in (0, 2, 4))


def shade(hex_colour: str, f: float) -> tuple[int, int, int]:
    """Darker (f < 1) or lighter (f > 1) version of a colour."""
    return tuple(max(0, min(255, int(c * f if f <= 1 else c + (255 - c) * (f - 1)))) for c in rgb(hex_colour))


def fit(text: str, path: Path, max_size: int, max_width: int, min_size: int = 40) -> ImageFont.FreeTypeFont:
    """The biggest size (down to min_size) at which text fits max_width on one line."""
    size = max_size
    while size > min_size and font(path, size).getlength(text) > max_width:
        size -= 4
    return font(path, size)


def wrap(text: str, f: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if f.getlength(trial) <= max_width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + ([line] if line else [])


def shadowed(img: Image.Image, offset: tuple[int, int] = (10, 12), alpha: int = 170, blur: int = 0) -> Image.Image:
    """img over a dark copy of its own shape: a hard sticker shadow (blur 0) or a soft one."""
    dx, dy = offset
    out = Image.new("RGBA", (img.width + abs(dx) + 2 * blur, img.height + abs(dy) + 2 * blur), (0, 0, 0, 0))
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    shadow.putalpha(img.getchannel("A").point(lambda a: a * alpha // 255))
    if blur:
        shadow = shadow.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(shadow, (blur + max(dx, 0), blur + max(dy, 0)))
    out.alpha_composite(img, (blur + max(-dx, 0), blur + max(-dy, 0)))
    return out


def slant(img: Image.Image, k: float = 0.16) -> Image.Image:
    """Lean forward like a kit-number font: the top moves right by k × height."""
    w, h = img.size
    extra = int(k * h)
    return img.transform((w + extra, h), Image.Transform.AFFINE, (1, k, -k * h, 0, 1, 0),
                         resample=Image.Resampling.BICUBIC)


def text_img(text: str, f: ImageFont.FreeTypeFont, fill, stroke: int = 0, stroke_fill=None) -> Image.Image:
    """Text on a tight transparent canvas."""
    left, top, right, bottom = f.getbbox(text, stroke_width=stroke)
    pad = 6 + stroke
    im = Image.new("RGBA", (right - left + 2 * pad, bottom - top + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((pad - left, pad - top), text, font=f, fill=fill, stroke_width=stroke,
                            stroke_fill=stroke_fill)
    return im


def block_img(lines: list[str], f: ImageFont.FreeTypeFont, fill, gap: float = 1.3) -> Image.Image:
    """Several lines of body text, left-aligned, with a soft shadow for photo backgrounds."""
    step = int(f.size * gap)
    w = max(int(f.getlength(line)) for line in lines) + 12
    im = Image.new("RGBA", (w, step * len(lines) + int(f.size * 0.4)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for k, line in enumerate(lines):
        d.text((0, k * step), line, font=f, fill=fill)
    return shadowed(im, (0, 3), 200, blur=6)


def tape(text: str, colour: str, size: int) -> Image.Image:
    """A strip of coloured tape with the label on it, slightly crooked."""
    f = font(BOLD, size)
    ink = INK if colour in (AMBER, GREEN, WHITE) else WHITE
    t = text_img(text, f, ink)
    im = Image.new("RGBA", (t.width + 2 * size // 2, t.height + size // 2), colour)
    im.alpha_composite(t, (size // 2, size // 4))
    return shadowed(im, (8, 8), 140).rotate(2.5, expand=True, resample=Image.Resampling.BICUBIC)


def sticker(main: str, small: str, colour: str, scale: float = 1.0) -> Image.Image:
    """The number on a tilted sticker: "15.0" huge, "PTS / NEXT 6 GWS" small beside it."""
    ink = INK if colour in (AMBER, GREEN, WHITE) else WHITE
    big = text_img(main, font(HEAVY, int(170 * scale)), ink)
    parts = [p for p in small.split("\n") if p]
    smalls = [text_img(p, font(BOLD, int((52 if k == 0 else 34) * scale)), ink) for k, p in enumerate(parts)]
    small_w = max((s.width for s in smalls), default=0)
    small_h = sum(s.height for s in smalls)
    pad = int(28 * scale)
    w = big.width + small_w + 3 * pad
    h = max(big.height, small_h) + 2 * pad
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w - 1, h - 1), radius=int(18 * scale), fill=colour)
    im.alpha_composite(big, (pad, (h - big.height) // 2))
    y = (h - small_h) // 2
    for s in smalls:
        im.alpha_composite(s, (big.width + 2 * pad, y))
        y += s.height
    return shadowed(im, (14, 16), 230).rotate(-3.5, expand=True, resample=Image.Resampling.BICUBIC)


def split_value(value: str) -> tuple[str, str]:
    """ "15.0 pts" -> ("15.0", "PTS"); "9/9 weeks" -> ("9/9", "WEEKS")."""
    main, _, rest = value.partition(" ")
    return main, rest.upper()


def count_value(main: str, p: float) -> str:
    """The number part of a value at fraction p of its count-up, in the same format:
    count_value("15.0", 0.5) == "7.5", count_value("+3.2", 1) == "+3.2", "9/9" -> "4/9"."""
    m = re.search(r"\d+(?:\.\d+)?", main)
    if not m:
        return main
    num = m.group(0)
    decimals = len(num.split(".")[1]) if "." in num else 0
    x = float(num) * max(0.0, min(1.0, p))
    shown = f"{x:.{decimals}f}" if decimals else str(int(x))
    return main[:m.start()] + shown + main[m.end():]


def cutout(img: Image.Image, width: int, glow: str) -> Image.Image:
    """The player photo scaled to width, faded out at the bottom, with a coloured rim glow."""
    img = img.crop(img.getbbox() or (0, 0, img.width, img.height))
    h = int(img.height * width / img.width)
    img = img.resize((width, h), Image.Resampling.LANCZOS).filter(ImageFilter.UnsharpMask(2, 60, 2))
    fade = Image.linear_gradient("L").resize((width, h)).point(lambda v: 255 if v < 165 else max(0, 255 - (v - 165) * 255 // 90))
    img.putalpha(ImageChops.multiply(img.getchannel("A"), fade))
    pad = 40
    out = Image.new("RGBA", (width + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    halo = Image.new("RGBA", img.size, rgb(glow) + (0,))
    halo.putalpha(img.getchannel("A").point(lambda a: a * 3 // 4))
    out.alpha_composite(halo.filter(ImageFilter.GaussianBlur(22)), (pad, pad))
    out.alpha_composite(img, (pad, pad))
    return out


def roundel(img: Image.Image | None, d: int, ring: str) -> Image.Image:
    """A second player in a circle with a coloured ring (the better pick / who was sold)."""
    out = Image.new("RGBA", (d, d), (0, 0, 0, 0))
    dr = ImageDraw.Draw(out)
    dr.ellipse((0, 0, d - 1, d - 1), fill=ring)
    dr.ellipse((8, 8, d - 9, d - 9), fill=shade(INK, 1.15))
    if img is not None:
        img = img.crop(img.getbbox() or (0, 0, img.width, img.height))
        side = img.width
        face = img.crop((0, 0, side, side)).resize((d - 16, d - 16), Image.Resampling.LANCZOS)
        mask = Image.new("L", face.size, 0)
        ImageDraw.Draw(mask).ellipse((0, 0, face.width - 1, face.height - 1), fill=255)
        mask = ImageChops.multiply(mask, face.getchannel("A"))
        out.paste(face, (8, 8), mask)
    return shadowed(out, (8, 10), 150)


@lru_cache(maxsize=4)
def grain(size: tuple[int, int]) -> Image.Image:
    return Image.effect_noise(size, 48).convert("RGB")


def background(size: tuple[int, int], colour: str, seed: str, ghost: str = "") -> Image.Image:
    """Club colour fading to near-black, speed streaks, the surname huge and outlined, film grain."""
    w, h = size
    top, bottom = Image.new("RGB", size, shade(colour, 0.78)), Image.new("RGB", size, rgb(INK))
    ramp = Image.linear_gradient("L").resize(size).point(lambda v: int(255 * (v / 255) ** 0.8))
    im = Image.composite(bottom, top, ramp)
    vignette = Image.radial_gradient("L").resize((int(w * 1.6), int(h * 1.3))).crop(
        (int(w * 0.3), int(h * 0.15), int(w * 1.3), int(h * 1.15))).point(lambda v: min(255, int(v * 0.9)))
    im = Image.composite(Image.new("RGB", size, (0, 0, 0)), im, vignette)

    rng = random.Random(seed)
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(22):                                  # streaks at -20°, like motion blur
        x, y = rng.uniform(-w * 0.3, w), rng.uniform(0, h)
        length, thick = rng.uniform(w * 0.3, w * 0.9), rng.uniform(2, 9)
        dx, dy = length * math.cos(math.radians(-20)), length * math.sin(math.radians(-20))
        d.line((x, y, x + dx, y + dy), fill=(255, 255, 255, rng.randint(14, 40)), width=int(thick))
    im = Image.alpha_composite(im.convert("RGBA"), layer.filter(ImageFilter.GaussianBlur(1.5)))

    if ghost:
        f = fit(ghost, HEAVY, 420, int(w * 1.5), min_size=200)
        g = text_img(ghost, f, (0, 0, 0, 0), stroke=4, stroke_fill=(255, 255, 255, 70))
        g = slant(g).rotate(8, expand=True, resample=Image.Resampling.BICUBIC)
        for k, gy in enumerate((0.16, 0.36)):
            im.alpha_composite(g, (int(-w * 0.12 - k * w * 0.25), int(h * gy)))
    im = im.convert("RGB")
    return Image.blend(im, ImageChops.overlay(im, grain(size)), 0.45)


# ---------------------------------------------------------------- slides as sprites

@dataclass
class Sprite:
    img: Image.Image
    x: int
    y: int
    at: float = 0.0                 # entrance starts (seconds into the slide)
    move: str = "fade"              # fade | rise | slam | pop | slide
    count: Callable[[float], Image.Image] | None = None   # redraws img while the number counts up


@dataclass
class Slide:
    bg: Image.Image
    sprites: list[Sprite]
    seconds: float
    shakes: list[float] = field(default_factory=list)   # when something lands hard


ENTER = {"fade": 0.3, "rise": 0.45, "slam": 0.18, "pop": 0.3, "slide": 0.3}
COUNT = 0.6


def ease_out(p: float) -> float:
    return 1 - (1 - p) ** 3


def ease_back(p: float) -> float:
    c = 1.70158
    return 1 + (c + 1) * (p - 1) ** 3 + c * (p - 1) ** 2


def faded(img: Image.Image, a: float) -> Image.Image:
    if a >= 1:
        return img
    out = img.copy()
    out.putalpha(img.getchannel("A").point(lambda v: int(v * a)))
    return out


def scaled(img: Image.Image, s: float) -> Image.Image:
    if abs(s - 1) < 1e-3:
        return img
    return img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.Resampling.BILINEAR)


def draw(slide: Slide, t: float, still: bool = False) -> Image.Image:
    """The slide at t seconds. still=True: everything landed, no zoom or flash (the carousel)."""
    w, h = slide.bg.size
    if still:
        im = slide.bg.copy()
    else:                                       # slow push-in across the slide
        z = 1 + 0.045 * min(t / slide.seconds, 1)
        cw, ch = int(w / z), int(h / z)
        im = slide.bg.crop(((w - cw) // 2, (h - ch) // 2, (w - cw) // 2 + cw, (h - ch) // 2 + ch)).resize(
            (w, h), Image.Resampling.BILINEAR)
    im = im.convert("RGBA")
    sx = sy = 0
    if not still:
        for s in slide.shakes:
            q = t - s
            if 0 <= q < 0.16:
                amp = 16 * (1 - q / 0.16)
                sx, sy = int(amp * math.sin(q * 90)), int(amp * math.cos(q * 70))
    for sp in slide.sprites:
        p = 1.0 if still else (t - sp.at) / ENTER[sp.move]
        if p <= 0:
            continue
        p = min(p, 1.0)
        img = sp.img
        if sp.count is not None:
            img = sp.count(1.0 if still else ease_out(min(max((t - sp.at) / COUNT, 0), 1)))
        x, y, e = sp.x, sp.y, ease_out(p)
        if sp.move == "fade":
            img = faded(img, e)
        elif sp.move == "rise":
            y += int((1 - e) * 180)
            img = faded(img, min(1.0, p * 2))
        elif sp.move == "slide":
            x -= int((1 - e) * 260)
            img = faded(img, e)
        elif sp.move in ("slam", "pop"):
            s = 1 + 0.7 * (1 - e) if sp.move == "slam" else max(0.01, ease_back(p))
            new = scaled(img, s)
            x, y = x + (img.width - new.width) // 2, y + (img.height - new.height) // 2
            img = faded(new, min(1.0, p * 3))
        paste(im, img, x + sx, y + sy)
    if not still and t < 2 / FPS:                # a white flash on the cut
        im = Image.blend(im, Image.new("RGBA", im.size, (255, 255, 255, 255)), 0.55 if t < 1 / FPS else 0.25)
    return im.convert("RGB")


def paste(im: Image.Image, img: Image.Image, x: int, y: int) -> None:
    """alpha_composite that allows a sprite to hang off the top or left edge."""
    left, top = max(0, -x), max(0, -y)
    if left >= img.width or top >= img.height:
        return
    im.alpha_composite(img.crop((left, top, img.width, img.height)), (max(x, 0), max(y, 0)))


class Layout:
    """Where things go on each format: the safe area for text."""

    def __init__(self, platform: str):
        self.w, self.h = SIZES[platform]
        self.tall = platform == "tiktok"
        self.left = 70
        self.right = self.w - (150 if self.tall else 70)
        self.top = int(self.h * (0.12 if self.tall else 0.05))
        self.bottom = int(self.h * (0.76 if self.tall else 0.95))

    @property
    def width(self) -> int:
        return self.right - self.left


def footer(L: Layout, page: int, pages: int) -> Sprite:
    """Handle and page count, top right beside the label (the bottom is TikTok's caption)."""
    f = font(BOLD, 32)
    img = shadowed(text_img(f"FPL ENGINE · {page}/{pages}", f, MUTED), (0, 2), 160, blur=4)
    return Sprite(img, L.right - img.width, L.top + 14, 0.0, "fade")


def name_sprite(name: str, L: Layout, max_size: int, at: float, y: int) -> tuple[Sprite, int]:
    f = fit(name, HEAVY, max_size, int(L.width * 0.92), min_size=70)
    img = shadowed(slant(text_img(name, f, WHITE)), (8, 10), 200)
    return Sprite(img, L.left - 6, y, at, "slam"), img.height


def row_slide(spec: PostSpec, i: int, L: Layout, pages: int, photos: PhotoLoader | None,
              first_page: int = 2) -> Slide:
    row: Row = spec.rows[i]
    accent = SLOT_ACCENT[spec.slot]
    colour = CLUB_COLOURS.get(row.club, DEFAULT_COLOUR)
    surname = row.name.split()[-1].upper() if row.photo else ""
    bg = background((L.w, L.h), colour, f"{spec.post_id}-{i}", surname)
    photo = photos(row.photo) if (photos and row.photo) else None
    sprites: list[Sprite] = []

    label = row.tag or (f"#{i + 1} · {SLOT_LABEL[spec.slot]}" if spec.slot != "results" else SLOT_LABEL["results"])
    if row.club:
        label += f" · {row.club}"
    sprites.append(Sprite(tape(label, accent, 44 if L.tall else 38), L.left - 10, L.top, 0.05, "slide"))

    name = row.name.upper()
    if photo is not None:
        pw = int(L.w * (0.72 if L.tall else 0.66))
        cut = cutout(photo, pw, accent)
        py = L.top + (40 if L.tall else 10)
        sprites.insert(0, Sprite(cut, L.w - cut.width + 50, py, 0.0, "rise"))
        name_y = py + int(cut.height * 0.62)
    else:
        name_y = L.top + (260 if L.tall else 170)
    ns, nh = name_sprite(name, L, 200 if L.tall else 170, 0.15, name_y)
    sprites.append(ns)
    y = name_y + nh + 4

    main, unit = split_value(row.value)
    small = f"{unit}\n{value_label(spec, i)}"
    scale = (1.0 if L.tall else 0.85) * (1.15 if photo is None else 1.0)
    sticker_colour = accent if accent != RED else WHITE
    cache: dict[str, Image.Image] = {}

    def counted(p: float, main=main) -> Image.Image:
        shown = count_value(main, p)
        if shown not in cache:
            cache[shown] = sticker(shown, small, sticker_colour, scale)
        return cache[shown]
    final = counted(1.0)
    sprites.append(Sprite(final, L.left - 8, y, 0.4, "pop", count=counted))
    detail_top, detail_width = y + final.height + 16, L.width

    if row.vs_photo or row.vs_label:
        d = 210 if L.tall else 180
        other = photos(row.vs_photo) if (photos and row.vs_photo) else None
        ring = GREEN if spec.slot == "avoid" else MUTED
        rx = min(L.right - d, L.left + final.width + 30)
        sprites.append(Sprite(roundel(other, d, ring), rx, y - 10, 0.7, "pop"))
        lines = [row.vs_label.upper()] + ([row.vs_value.upper()] if row.vs_value else [])
        if spec.slot == "avoid":
            lines = ["GET INSTEAD:"] + lines
        f = font(BOLD, 34 if L.tall else 30)
        lab = block_img([ln for ln in lines if ln], f, WHITE, gap=1.15)
        sprites.append(Sprite(lab, rx, y - 10 + d + 14, 0.8, "fade"))
        detail_width = rx - L.left - 24          # beside the circle's label, not under it

    detail = row.detail
    if spec.slot == "avoid" and row.vs_label:      # the alternative is in the circle: drop it from the text
        detail = detail.rsplit(" · ", 1)[0]
    if detail:
        f = font(TEXT, 42 if L.tall else 36)
        lines = wrap(detail, f, detail_width)[:3]
        while len(lines) > 1 and len(lines) * int(f.size * 1.3) > L.bottom - detail_top:
            lines = lines[:-1]
        sprites.append(Sprite(block_img(lines, f, WHITE), L.left, detail_top, 0.85, "fade"))
    sprites.append(footer(L, i + first_page, pages))
    return Slide(bg, sprites, 2.0, shakes=[0.15 + ENTER["slam"]])


def cover_slide(spec: PostSpec, text: dict, L: Layout, pages: int, photos: PhotoLoader | None,
                video: bool) -> Slide:
    accent = SLOT_ACCENT[spec.slot]
    bg = background((L.w, L.h), accent if accent != AMBER else "#B88A00", spec.post_id, "")
    sprites = [Sprite(tape(f"GW{spec.gw} · {SLOT_LABEL[spec.slot]}", accent if accent != RED else WHITE,
                           46 if L.tall else 40), L.left - 10, L.top, 0.0, "slide")]
    hook = text["hook"].upper()
    f = font(HEAVY, 150 if L.tall else 128)
    lines = wrap(hook, f, int(L.width * 0.95))
    while len(lines) > 4 and f.size > 80:
        f = font(HEAVY, f.size - 8)
        lines = wrap(hook, f, int(L.width * 0.95))
    y = L.top + (110 if L.tall else 90)
    for k, line in enumerate(lines):
        img = shadowed(slant(text_img(line, f, WHITE)), (8, 10), 210)
        sprites.append(Sprite(img, L.left - 6, y, 0.08 + 0.1 * k, "slam"))
        y += int(f.size * 0.98)
    # The players, fanned out right under the headline.
    faces = [photos(r.photo) for r in spec.rows if r.photo] if photos else []
    faces = [img for img in faces if img is not None][:3]
    centres = {1: [0.5], 2: [0.32, 0.68], 3: [0.2, 0.5, 0.8]}.get(len(faces), [])
    pw = int(L.w * (0.56 if L.tall else 0.46))
    base_y = y + (10 if L.tall else 0)
    middle = len(faces) // 2 if len(faces) == 3 else -1
    for k in sorted(range(len(faces)), key=lambda k: k == middle):     # the middle player last, in front
        tilt = (k - (len(faces) - 1) / 2) * -7
        cut = cutout(faces[k], pw, accent).rotate(tilt, expand=True, resample=Image.Resampling.BICUBIC)
        py = base_y + (0 if k == middle else 70)
        sprites.append(Sprite(cut, int(L.w * centres[k]) - cut.width // 2, py, 0.35 + 0.12 * k, "rise"))

    if text.get("body") and not faces:
        bf = font(TEXT, 42 if L.tall else 36)
        sprites.append(Sprite(block_img(wrap(text["body"], bf, L.width)[:4], bf, MUTED), L.left, y + 30, 0.6, "fade"))
    if not video:
        sw = sticker("SWIPE", "", accent if accent != RED else WHITE, 0.55)
        sprites.append(Sprite(sw, L.left, L.bottom - sw.height - 70, 0.9, "pop"))
    sprites.append(footer(L, 1, pages))
    return Slide(bg, sprites, 2.4, shakes=[0.08 + 0.1 * (len(lines) - 1) + ENTER["slam"]])


def end_slide(L: Layout, pages: int) -> Slide:
    bg = background((L.w, L.h), DEFAULT_COLOUR, "end", "FPL ENGINE")
    sprites = []
    f = font(HEAVY, 132 if L.tall else 116)
    y = L.top + 40
    for k, line in enumerate(wrap("WHAT SHOULD YOU DO WITH YOUR TEAM?", f, int(L.width * 0.95))):
        sprites.append(Sprite(shadowed(slant(text_img(line, f, WHITE)), (8, 10), 210), L.left - 6, y, 0.05 + 0.1 * k, "slam"))
        y += int(f.size * 0.98)
    bf = font(TEXT, 44 if L.tall else 38)
    body = block_img(wrap(f"Enter your FPL team ID and the model plans your transfers for the next {HORIZON} "
                          "gameweeks. Free, no login.", bf, L.width), bf, WHITE)
    sprites.append(Sprite(body, L.left, y + 40, 0.5, "fade"))
    y += 40 + body.height + 40
    link = sticker("LINK IN BIO", "", AMBER, 0.6)
    sprites.append(Sprite(link, L.left - 8, y, 0.75, "pop"))
    y += link.height + 10
    site = shadowed(text_img(SITE, fit(SITE, BOLD, 64, L.width), WHITE), (0, 3), 200, blur=4)
    sprites.append(Sprite(site, L.left, y, 0.95, "fade"))
    note = "Predictions, not guarantees. Not affiliated with the Premier League."
    sprites.append(Sprite(text_img(note, fit(note, TEXT, 30, L.width, 18), MUTED), L.left, L.bottom - 110, 0.95, "fade"))
    return Slide(bg, sprites, 2.2, shakes=[0.33])


MAX_SLIDES = {"instagram": 10}  # a carousel posted through the Graph API holds at most 10; TikTok takes 35


def rows_for(spec: PostSpec, platform: str, other_slides: int = 2) -> list[Row]:
    """The rows that fit the platform beside `other_slides` (cover, end...): all of
    them, or the highest-`rank` ones, still in the post's own order."""
    room = MAX_SLIDES.get(platform, 35) - other_slides
    if len(spec.rows) <= room:
        return list(spec.rows)
    keep = sorted(range(len(spec.rows)), key=lambda k: -spec.rows[k].rank)[:room]
    return [spec.rows[k] for k in sorted(keep)]


def pitch_slide(spec: PostSpec, pitch: Image.Image, L: Layout, pages: int) -> Slide:
    """The whole team in its formation: the website's pitch (src/content_pitch.py)
    on a light card, as big as the safe area allows."""
    bg = background((L.w, L.h), DEFAULT_COLOUR, f"{spec.post_id}-pitch", "")
    label = tape(f"THE AI'S TEAM · GW{spec.gw}", SLOT_ACCENT[spec.slot], 44 if L.tall else 38)
    top = L.top + label.height + 30
    pad, max_w, max_h = 18, L.w - 2 * 40, L.bottom - top
    s = min((max_w - 2 * pad) / pitch.width, (max_h - 2 * pad) / pitch.height)
    shot = pitch.resize((int(pitch.width * s), int(pitch.height * s)), Image.LANCZOS)
    card = Image.new("RGBA", (shot.width + 2 * pad, shot.height + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(card).rounded_rectangle([0, 0, card.width - 1, card.height - 1], 28, fill=rgb("#F5F7F6"))
    card.alpha_composite(shot, (pad, pad))
    card = shadowed(card, (0, 14), 150, blur=18)
    return Slide(bg, [Sprite(label, L.left - 10, L.top, 0.05, "slide"),
                      Sprite(card, (L.w - card.width) // 2, top, 0.2, "rise"),
                      footer(L, 2, pages)], 2.6)


def build(spec: PostSpec, text: dict, platform: str, photos: PhotoLoader | None, video: bool = False,
          pitch: Image.Image | None = None) -> list[Slide]:
    """Cover, the pitch (if given), one slide per row that fits the platform, end."""
    L = Layout(platform)
    extra = 1 if pitch is not None else 0
    spec = replace(spec, rows=rows_for(spec, platform, 2 + extra))
    pages = len(spec.rows) + 2 + extra
    return ([cover_slide(spec, text, L, pages, photos, video)]
            + ([pitch_slide(spec, pitch, L, pages)] if pitch is not None else [])
            + [row_slide(spec, i, L, pages, photos, 2 + extra) for i in range(len(spec.rows))]
            + [end_slide(L, pages)])


def render_slides(spec: PostSpec, text: dict, out_dir: Path, platform: str,
                  photos: PhotoLoader | None = None, pitch: Image.Image | None = None) -> list[Path]:
    """Cover (+ pitch) + one per row + end, as numbered JPEGs in out_dir."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for k, slide in enumerate(build(spec, text, platform, photos, pitch=pitch)):
        path = out_dir / f"{spec.post_id}-{platform}-{k + 1:02d}.jpg"
        draw(slide, slide.seconds, still=True).save(path, "JPEG", quality=92)
        paths.append(path)
    return paths


def ffmpeg_exe() -> str | None:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:                       # noqa: BLE001  (not installed / no binary for this machine)
        return shutil.which("ffmpeg")


def render_video(spec: PostSpec, text: dict, out_dir: Path, photos: PhotoLoader | None = None,
                 fps: int = FPS) -> Path:
    """The TikTok edit: every slide's entrances played in order, as an H.264 MP4 with no sound."""
    exe = ffmpeg_exe()
    if not exe:
        raise RuntimeError("ffmpeg not found (pip install imageio-ffmpeg)")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{spec.post_id}-tiktok.mp4"
    w, h = SIZES["tiktok"]
    cmd = [exe, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
           "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for slide in build(spec, text, "tiktok", photos, video=True):
            for k in range(int(round(slide.seconds * fps))):
                proc.stdin.write(draw(slide, k / fps).tobytes())
    finally:
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed")
    return path
