"""Slides for a post: a cover, one slide per row, and an end slide with the link.

    render_slides(spec, text, out_dir, "tiktok")      1080×1920 JPEGs (photo mode)
    render_slides(spec, text, out_dir, "instagram")   1080×1350 JPEGs (4:5 carousel)

Look: the site's colours on a dark navy card (it stands out in a feed of
photos), Barlow Condensed in capitals like kit numbers and stadium boards,
a pitch-stripe band. No logos, photos or FPL purple: names and numbers only.

TikTok covers the bottom ~20% and the right edge with its own buttons, so the
tall layout keeps everything inside a safe area.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from content_posts import HORIZON, PostSpec

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
HEAVY, BOLD, TEXT = (FONTS / f for f in ("BarlowCondensed-ExtraBold.ttf", "BarlowCondensed-Bold.ttf", "Barlow-SemiBold.ttf"))

INK, GREEN, PALE, MUTED, AMBER, RED, WHITE = "#14213D", "#1F7A4D", "#E8EEEB", "#9AA8BF", "#F2B705", "#D64545", "#FFFFFF"
STRIPES = ("#2C8A4F", "#33975A")
SIZES = {"instagram": (1080, 1350), "tiktok": (1080, 1920)}
SITE = "fplengine.streamlit.app"

SLOT_LABEL = {"avoid": "AVOID", "targets": "TRANSFER TARGETS", "captain": "CAPTAIN",
              "ai_team": "THE AI'S TEAM", "results": "RESULTS"}
SLOT_ACCENT = {"avoid": RED, "targets": GREEN, "captain": AMBER, "ai_team": GREEN, "results": GREEN}


def value_label(spec: PostSpec, i: int) -> str:
    """What the big number on row i means, said on the slide itself."""
    if spec.slot in ("avoid", "targets"):
        return f"PREDICTED POINTS · NEXT {HORIZON} GWS"
    if spec.slot == "captain":
        return f"PREDICTED POINTS · GW{spec.gw}"
    if spec.slot == "ai_team":
        last = i == len(spec.rows) - 1
        return f"PREDICTED POINTS · GW{spec.gw}" if last or spec.extra.get("wildcard") else f"PREDICTED GAIN · NEXT {HORIZON} GWS"
    return f"GW{spec.gw}"


class Canvas:
    def __init__(self, platform: str):
        self.w, self.h = SIZES[platform]
        self.tall = platform == "tiktok"
        self.left = 80
        self.right = self.w - (150 if self.tall else 80)     # TikTok's buttons sit on the right
        self.top = int(self.h * (0.15 if self.tall else 0.07))   # clear of TikTok's top tabs
        self.bottom = int(self.h * (0.76 if self.tall else 0.93))
        self.im = Image.new("RGB", (self.w, self.h), INK)
        self.d = ImageDraw.Draw(self.im)

    @property
    def width(self) -> int:
        return self.right - self.left

    def font(self, path: Path, size: int) -> ImageFont.FreeTypeFont:
        return ImageFont.truetype(str(path), size)

    def fit(self, text: str, path: Path, max_size: int, max_width: int | None = None, min_size: int = 40):
        """The biggest font size (down to min_size) at which text fits on one line."""
        max_width = max_width or self.width
        size = max_size
        while size > min_size and self.d.textlength(text, font=self.font(path, size)) > max_width:
            size -= 4
        return self.font(path, size)

    def wrap(self, text: str, font, max_width: int | None = None) -> list[str]:
        max_width = max_width or self.width
        lines, line = [], ""
        for word in text.split():
            trial = f"{line} {word}".strip()
            if self.d.textlength(trial, font=font) <= max_width or not line:
                line = trial
            else:
                lines.append(line)
                line = word
        return lines + ([line] if line else [])

    def text_block(self, y: int, text: str, path: Path, size: int, fill: str, gap: float = 1.05,
                   max_lines: int = 99) -> int:
        """Wrapped text from y; shrinks the font until it fits in max_lines. Returns the y below it."""
        font = self.font(path, size)
        lines = self.wrap(text, font)
        while len(lines) > max_lines and size > 36:
            size -= 6
            font = self.font(path, size)
            lines = self.wrap(text, font)
        for line in lines:
            self.d.text((self.left, y), line, font=font, fill=fill)
            y += int(size * gap)
        return y

    def pill(self, y: int, text: str, fill: str, color: str = WHITE, size: int = 40) -> int:
        font = self.font(BOLD, size)
        w = self.d.textlength(text, font=font)
        self.d.rounded_rectangle((self.left, y, self.left + w + 44, y + size + 26), radius=12, fill=fill)
        self.d.text((self.left + 22, y + 10), text, font=font, fill=color)
        return y + size + 26

    def stripes(self, y: int, height: int) -> None:
        n = 8
        for k in range(n):
            x0 = self.w * k // n
            self.d.rectangle((x0, y, self.w * (k + 1) // n, y + height), fill=STRIPES[k % 2])

    def footer(self, page: int, pages: int) -> None:
        font = self.font(BOLD, 34)
        y = self.bottom - 40
        self.d.text((self.left, y), "FPL ENGINE · AI PREDICTIONS", font=font, fill=MUTED)
        label = f"{page}/{pages}"
        self.d.text((self.right - self.d.textlength(label, font=font), y), label, font=font, fill=MUTED)

    def save(self, path: Path) -> Path:
        self.im.save(path, "JPEG", quality=92)
        return path


def cover(spec: PostSpec, text: dict, platform: str, pages: int) -> Canvas:
    c = Canvas(platform)
    y = c.pill(c.top, f"GW{spec.gw} · {SLOT_LABEL[spec.slot]}", SLOT_ACCENT[spec.slot],
               INK if SLOT_ACCENT[spec.slot] == AMBER else WHITE)
    y = c.text_block(y + 60, text["hook"].upper(), HEAVY, 150 if c.tall else 132, WHITE, gap=0.98, max_lines=4)
    c.stripes(y + 40, 26)
    y = c.text_block(y + 110, text["body"], TEXT, 40, PALE, gap=1.3, max_lines=5)
    swipe, color = c.font(HEAVY, 64), SLOT_ACCENT[spec.slot] if SLOT_ACCENT[spec.slot] != GREEN else "#3FBF7F"
    y = c.bottom - 150
    c.d.text((c.left, y), "SWIPE", font=swipe, fill=color)
    x = c.left + c.d.textlength("SWIPE", font=swipe) + 24          # Barlow has no arrow glyph: draw one
    c.d.rectangle((x, y + 34, x + 46, y + 46), fill=color)
    c.d.polygon([(x + 40, y + 18), (x + 72, y + 40), (x + 40, y + 62)], fill=color)
    c.footer(1, pages)
    return c


def row_slide(spec: PostSpec, i: int, platform: str, pages: int) -> Canvas:
    c = Canvas(platform)
    row = spec.rows[i]
    accent = SLOT_ACCENT[spec.slot]
    y = c.pill(c.top, row.tag or (f"#{i + 1}" if spec.slot != "results" else SLOT_LABEL[spec.slot]), accent,
               INK if accent == AMBER else WHITE)
    name_font = c.fit(row.name.upper(), HEAVY, 190 if c.tall else 170, min_size=64)
    if c.d.textlength(row.name.upper(), font=name_font) > c.width:      # still too long: wrap it
        y = c.text_block(y + 50, row.name.upper(), HEAVY, 96, WHITE, gap=1.0, max_lines=3)
    else:
        c.d.text((c.left, y + 40), row.name.upper(), font=name_font, fill=WHITE)
        y += 40 + int(name_font.size * 1.02)
    if row.club:
        c.d.text((c.left, y + 6), row.club, font=c.font(BOLD, 56), fill=MUTED)
        y += 80
    # The number, on a scoreboard block.
    y += 40 if c.tall else 24
    box_h = 230 if c.tall else 200
    c.d.rounded_rectangle((c.left, y, c.right, y + box_h), radius=22, fill=GREEN if accent != RED else "#2A3554")
    vfont = c.fit(row.value.upper(), HEAVY, 150 if c.tall else 132, max_width=c.width - 60)
    c.d.text((c.left + 30, y + (box_h - vfont.size) // 2 - 10), row.value.upper(), font=vfont,
             fill=WHITE if accent != RED else "#FF8A8A")
    y += box_h + 16
    c.d.text((c.left, y), value_label(spec, i), font=c.font(BOLD, 34), fill=MUTED)
    y += 80
    if row.detail:
        c.text_block(y, row.detail, TEXT, 44, PALE, gap=1.3, max_lines=4)
    c.footer(i + 2, pages)
    return c


def end_slide(spec: PostSpec, platform: str, pages: int) -> Canvas:
    c = Canvas(platform)
    y = c.text_block(c.top + 20, "WHAT SHOULD YOU DO WITH YOUR TEAM?", HEAVY, 132 if c.tall else 116, WHITE,
                     gap=0.98, max_lines=4)
    c.stripes(y + 40, 26)
    y = c.text_block(y + 110, "Enter your FPL team ID and the model plans your transfers for the next "
                     f"{HORIZON} gameweeks. Free, no login.", TEXT, 46, PALE, gap=1.3, max_lines=5)
    y = c.pill(y + 50, "LINK IN BIO", GREEN, size=56)
    c.d.text((c.left, y + 30), SITE, font=c.fit(SITE, BOLD, 64), fill=WHITE)
    c.d.text((c.left, c.bottom - 110), "Predictions, not guarantees. Not affiliated with the Premier League.",
             font=c.fit("Predictions, not guarantees. Not affiliated with the Premier League.", TEXT, 30), fill=MUTED)
    c.footer(pages, pages)
    return c


def render_slides(spec: PostSpec, text: dict, out_dir: Path, platform: str) -> list[Path]:
    """Cover + one per row + end, as numbered JPEGs in out_dir."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pages = len(spec.rows) + 2
    canvases = [cover(spec, text, platform, pages)]
    canvases += [row_slide(spec, i, platform, pages) for i in range(len(spec.rows))]
    canvases.append(end_slide(spec, platform, pages))
    return [cv.save(out_dir / f"{spec.post_id}-{platform}-{k + 1:02d}.jpg") for k, cv in enumerate(canvases)]
