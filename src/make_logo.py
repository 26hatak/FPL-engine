"""Draws the FPL Engine logo and writes the brand files to assets/brand/.

    python src/make_logo.py

The mark is a turbocharger: FPL in the wheel, ENGINE along the outlet pipe, gold on navy
(chosen 2026-12-10). Everything is drawn from shapes and the Barlow font, so it's
original artwork and can be recoloured by changing the constants below.

Files:
  profile.png      1080x1080, full mark on navy: Instagram and TikTok profile picture
  icon.png         256x256, just the wheel on a navy disc: browser tab (page_icon)
  logo_header.png  wide, transparent: wheel + "FPL ENGINE" for the top of the website

Drawing happens at 2048px and is shrunk at the end, which gives smooth edges.
"""
import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "brand"
HEAVY = str(ROOT / "assets" / "fonts" / "BarlowCondensed-ExtraBold.ttf")

NAVY = "#0B1220"            # background
SITE_NAVY = "#14213D"       # the website's text colour (.streamlit/config.toml)
GOLD = ("#FFE9A3", "#FFC629", "#B97A0C")   # gradient top, middle, bottom
GLOW = "#FFC629"

S = 2048
C = S // 2


def blank(w=S, h=S):
    return Image.new("L", (w, h), 0)


def smooth(m, r):
    """Round off the joins between shapes: blur, then cut at half."""
    return m.filter(ImageFilter.GaussianBlur(r)).point(lambda v: 255 if v > 127 else 0)


def fit_text(word, max_w, max_h, shear=0.1):
    """Mask of `word` in the largest size that fits max_w x max_h, slanted by `shear`."""
    size = 40
    while True:
        l, t, r, b = ImageFont.truetype(HEAVY, size + 10).getbbox(word)
        if r - l + shear * (b - t) > max_w or b - t > max_h:
            break
        size += 10
    f = ImageFont.truetype(HEAVY, size)
    l, t, r, b = f.getbbox(word)
    lean = int(shear * (b - t))
    im = Image.new("L", (r - l + lean + 4, b - t + 4), 0)
    ImageDraw.Draw(im).text((2 - l + lean, 2 - t), word, font=f, fill=255)
    return im.transform(im.size, Image.AFFINE, (1, shear, 0, 0, 1, 0), Image.BICUBIC)


def knock_out(m, glyph, cx, cy):
    hole = blank(*m.size)
    hole.paste(glyph, (int(cx - glyph.width / 2), int(cy - glyph.height / 2)))
    return ImageChops.subtract(m, hole)


def wheel(m, cx, cy, R, ring_w=44, gap=70):
    """Cut the ring and FPL into a filled circle of radius R at (cx, cy)."""
    ri = R - gap
    ring = blank(*m.size)
    ImageDraw.Draw(ring).ellipse([cx - ri, cy - ri, cx + ri, cy + ri], outline=255, width=ring_w)
    m = ImageChops.subtract(m, ring)
    inner = ri - ring_w - 40
    return knock_out(m, fit_text("FPL", inner * 1.62, inner * 0.95), cx + 6, cy + 4)


def turbo(R=560, pipe_len=700, pipe_h=330, solid=False):
    """The full mark: housing + outlet pipe + flange; FPL in the wheel, ENGINE on the pipe."""
    m = blank()
    d = ImageDraw.Draw(m)
    cx, cy = R + 30, C
    x_end = cx + R + pipe_len
    d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=255)
    d.rounded_rectangle([cx - 60, cy - R, x_end, cy - R + pipe_h], radius=70, fill=255)
    d.rounded_rectangle([x_end - 70, cy - R - 70, x_end + 90, cy - R + pipe_h + 70], radius=44, fill=255)
    m = smooth(m, 16)
    if solid:                       # outline only, used to keep the glow outside the shape
        return m
    m = wheel(m, cx, cy, R)
    x0, x1 = cx + R + 30, x_end - 110
    return knock_out(m, fit_text("ENGINE", x1 - x0, pipe_h * 0.6), (x0 + x1) / 2, cy - R + pipe_h / 2)


def centre_and_fit(m, reach=0.86):
    """Centre the mark and scale it so its farthest point is `reach` of the circle's radius
    (so Instagram's and TikTok's circle crop never clips it)."""
    box = m.getbbox()
    m = ImageChops.offset(m, int(C - (box[0] + box[2]) / 2), int(C - (box[1] + box[3]) / 2))
    small = m.resize((256, 256))
    far = max(math.hypot(x - 128, y - 128) for y in range(256) for x in range(256) if small.getpixel((x, y)) > 128)
    k = reach * 128 / far
    big = m.resize((int(S * k), int(S * k)), Image.LANCZOS)
    out = blank()
    out.paste(big, (int(C - big.width / 2), int(C - big.height / 2)))
    return out


def gradient(w, h):
    """Vertical gold gradient through GOLD's three stops."""
    stops = [Image.new("RGB", (1, 1), c).getpixel((0, 0)) for c in GOLD]
    col = Image.new("RGBA", (1, h))
    for y in range(h):
        u = y / (h - 1)
        a, b, f = (stops[0], stops[1], u * 2) if u < 0.5 else (stops[1], stops[2], u * 2 - 1)
        col.putpixel((0, y), tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3)) + (255,))
    return col.resize((w, h))


def gold_on(base, mask, hull=None, glow=60):
    """Paint `mask` in gold onto `base`, with a soft glow outside `hull` (the mark's outline)."""
    if hull is not None:
        halo = Image.new("RGBA", base.size, GLOW)
        a = mask.filter(ImageFilter.GaussianBlur(glow)).point(lambda v: int(v * 0.7))
        halo.putalpha(ImageChops.subtract(a, hull))
        base.alpha_composite(halo)
    base.paste(gradient(*base.size), (0, 0), mask.filter(ImageFilter.GaussianBlur(1.5)))
    return base


def profile():
    mask, hull = centre_and_fit(turbo()), centre_and_fit(turbo(solid=True))
    im = gold_on(Image.new("RGBA", (S, S), NAVY), mask, hull)
    return im.resize((1080, 1080), Image.LANCZOS)


def disc_icon():
    """Navy disc with the gold wheel filling it; transparent corners."""
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    disc = blank()
    ImageDraw.Draw(disc).ellipse([0, 0, S - 1, S - 1], fill=255)
    im.paste(Image.new("RGBA", (S, S), NAVY), (0, 0), disc)
    R = int(S * 0.40)
    m = blank()
    ImageDraw.Draw(m).ellipse([C - R, C - R, C + R, C + R], fill=255)
    return gold_on(im, wheel(m, C, C, R, ring_w=70, gap=110))


def header():
    """Disc icon + 'FPL ENGINE' in the site's navy, transparent, 128px tall."""
    h = 128
    icon = disc_icon().resize((h, h), Image.LANCZOS)
    word = fit_text("FPL ENGINE", 10_000, int(h * 0.62) * 4, shear=0.1)   # drawn 4x, shrunk below
    word = word.resize((word.width // 4, word.height // 4), Image.LANCZOS)
    out = Image.new("RGBA", (h + 24 + word.width + 4, h), (0, 0, 0, 0))
    out.paste(icon, (0, 0), icon)
    ink = Image.new("RGBA", word.size, SITE_NAVY)
    out.paste(ink, (h + 24, (h - word.height) // 2), word)
    return out


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    profile().save(OUT / "profile.png")
    disc_icon().resize((256, 256), Image.LANCZOS).save(OUT / "icon.png")
    header().save(OUT / "logo_header.png")
    for f in sorted(OUT.glob("*.png")):
        print(f.relative_to(ROOT), Image.open(f).size)
