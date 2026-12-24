"""The slides of a social post, drawn as web pages: a deck (content_decks.py) -> JPEGs.

    render_deck(deck, out_dir, "instagram", photos)   1080x1350
    render_deck(deck, out_dir, "tiktok", photos)      1080x1920

Look (2026-12-23): the whole squad on a pitch is the cover of every team post,
because that is what FPL covers on TikTok have in common (docs/social/research.md,
section 6). One flat colour per kind of post: grass for teams and results, red for
avoid, amber for captain, navy for comparisons and the last slide.

Five styles rotate (STYLES), so the feed is familiar without repeating. What never
changes is how people recognise us: the typeface, the shirts and name plates, amber
for the captain and for us, a colour family per kind of post, the last slide. What
changes together is the background pattern, its shade, and the layout of each slide.
content_decks.style_for picks the style; the reasons are in docs/social/research.md.

A headless Chromium takes the pictures. In the page, names shrink to fit, then
CHECK looks for text that is cut off, overlaps or leaves the safe area (TikTok's
buttons and caption cover the rest). Any problem raises LayoutError, so a broken
slide is never posted: content_run.make falls back to the plain titles, then to
the old Pillow slides (content_render.py).

`photos` maps a player_code to a cut-out image or None, as in content_render. A
player without a photo gets a drawn shirt in his club's colours (no crests).
"""
from __future__ import annotations

import base64
import io
import itertools
from functools import lru_cache
from html import escape as e
from pathlib import Path

from content_render import PhotoLoader

ROOT = Path(__file__).resolve().parent.parent
FONTS, ICON = ROOT / "assets" / "fonts", ROOT / "assets" / "brand" / "icon.png"


class LayoutError(RuntimeError):
    """A slide's text is cut off, overlapping or outside the safe area."""


# size, then the safe area as top/right/bottom/left. Nothing but background goes outside it.
# TikTok: its buttons and caption cover the right and bottom. Keep the top at 270 or more:
# the profile grid shows only the middle 3:4 of a slide (from y=240), and the app's own tabs
# sit on the top. At 150 the headline was cropped (owner, 2026-12-24).
FORMATS = {"instagram": (1080, 1350, (56, 48, 48, 48)), "tiktok": (1080, 1920, (270, 128, 390, 48))}

# body, sleeves, stripe (or None), trim. Plain colours: no crests, sponsors or logos.
KITS = {
    "ARS": ("#E4141E", "#fff", None, "#fff"), "AVL": ("#7A1E48", "#8FC4EA", None, "#8FC4EA"),
    "BHA": ("#1060C4", "#1060C4", "#fff", "#fff"), "BOU": ("#D8232A", "#17171A", "#17171A", "#17171A"),
    "BRE": ("#E22532", "#E22532", "#fff", "#17171A"), "CHE": ("#1648B0", "#1648B0", None, "#fff"),
    "COV": ("#7CC4EC", "#7CC4EC", None, "#14213D"), "CRY": ("#1B458F", "#1B458F", "#D32638", "#F2D24B"),
    "EVE": ("#1A3FA8", "#1A3FA8", None, "#fff"), "FUL": ("#fff", "#fff", None, "#17171A"),
    "HUL": ("#F5A12D", "#F5A12D", "#17171A", "#17171A"), "IPS": ("#2A56B5", "#fff", None, "#fff"),
    "LEE": ("#fff", "#fff", None, "#2A5FC0"), "LIV": ("#C8102E", "#C8102E", None, "#F3D9A4"),
    "MCI": ("#79B8E6", "#79B8E6", None, "#fff"), "MUN": ("#D3202B", "#D3202B", None, "#17171A"),
    "NEW": ("#17171A", "#17171A", "#fff", "#fff"), "NFO": ("#D01018", "#D01018", None, "#fff"),
    "SUN": ("#E3202E", "#E3202E", "#fff", "#17171A"), "TOT": ("#fff", "#14213D", None, "#14213D"),
}
GK_KIT = ("#F4D13B", "#F4D13B", None, "#14213D")
_ids = itertools.count(1)          # each shirt needs its own clip-path id


def shirt(club: str, gk: bool = False) -> str:
    """A plain football shirt in the club's colours, as SVG."""
    n = next(_ids)
    body, sleeve, stripe, trim = GK_KIT if gk else KITS.get(club, ("#8894A8", "#8894A8", None, "#fff"))
    torso = "M36 14 L52 8 Q60 18 68 8 L84 14 L88 40 L87 108 Q60 114 33 108 L32 40 Z"
    bars = "".join(f'<rect x="{x}" y="0" width="8" height="120" fill="{stripe}"/>' for x in (40, 56, 72)) if stripe else ""
    return (f'<svg class="shirt" viewBox="0 0 120 118"><defs><clipPath id="c{n}"><path d="{torso}"/></clipPath></defs>'
            f'<path d="M36 14 L10 34 L20 58 L33 50 Z" fill="{sleeve}"/><path d="M84 14 L110 34 L100 58 L87 50 Z" fill="{sleeve}"/>'
            f'<path d="M11.5 37.500 L20 58 L25 55 L16 33.500 Z" fill="{trim}"/><path d="M108.500 37.500 L100 58 L95 55 L104 33.500 Z" fill="{trim}"/>'
            f'<path d="{torso}" fill="{body}"/><g clip-path="url(#c{n})">{bars}'
            f'<path d="M72 0 H100 V120 H66 Q80 70 72 0Z" fill="#000" opacity=".11"/></g>'
            f'<path d="M51 8.500 Q60 21 69 8.500" fill="none" stroke="{trim}" stroke-width="5"/>'
            f'<path d="M36 14 L33 50 M84 14 L87 50" stroke="#000" stroke-opacity=".22" stroke-width="1.500"/></svg>')


def uri(data: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


FLAT = ('<svg class="lines" viewBox="0 0 1000 1000" preserveAspectRatio="none"><g fill="none" stroke="#fff" stroke-opacity=".34" '
        'stroke-width="5"><path d="M4 4 H996 V996 H4 Z M4 500 H996"/><path d="M270 4 V165 H730 V4 M270 996 V835 H730 V996"/>'
        '<ellipse cx="500" cy="500" rx="140" ry="105"/></g></svg>')
LINES = ('<svg class="lines" viewBox="0 0 1000 1000" preserveAspectRatio="none"><g fill="none" stroke="#fff" stroke-opacity=".32" '
         'stroke-width="5"><path d="M85 4 H915 L1040 1000 H-40 Z M25 500 H975"/><path d="M310 4 L285 175 H715 L690 4"/>'
         '<ellipse cx="500" cy="500" rx="165" ry="88"/></g></svg>')


# Layout per slide type for each style; its pattern and shades are in the CSS (.stripes, .checks...).
STYLES = {
    "stripes": {"squad": "deep", "rank": "rows", "swap": "stacked", "lineup": "trio", "versus": "bars"},
    "checks": {"squad": "flat", "rank": "podium", "swap": "beside", "lineup": "ladder", "versus": "columns"},
    "sash": {"squad": "attack", "rank": "spotlight", "swap": "stacked", "lineup": "ladder", "versus": "bars"},
    "halves": {"squad": "below", "rank": "rows", "swap": "beside", "lineup": "trio", "versus": "columns"},
    "night": {"squad": "attack", "rank": "podium", "swap": "stacked", "lineup": "trio", "versus": "columns"},
}


class Drawer:
    """One method per slide type; each returns the slide's inner HTML."""

    def __init__(self, photos: PhotoLoader | None = None, style: str = "stripes"):
        self.photos, self.style, self.layout = photos, style, STYLES[style]
        self._cuts: dict[int, str | None] = {}

    def cut(self, code) -> str | None:
        """The player's cut-out as an <img>, trimmed to its edges, or None without a photo."""
        if not (self.photos and code):
            return None
        if code not in self._cuts:
            img = self.photos(int(code))
            if img is not None:
                img = img.crop(img.getbbox() or (0, 0, img.width, img.height))
                buf = io.BytesIO()
                img.save(buf, "PNG")
                img = f'<img class="photo" src="{uri(buf.getvalue(), "image/png")}">'
            self._cuts[code] = img
        return self._cuts[code]

    def figure(self, p: dict) -> str:
        return self.cut(p.get("code")) or shirt(p.get("club", ""), p.get("pos") == "GK")

    def tile(self, p, bench=False):
        marks = ('<b class="cap">C</b>' if p.get("captain") else "") + ('<b class="new">New</b>' if p.get("new") else "")
        hot = " hot" if p.get("hot") else ""
        note = f'<div class="note">{e(p["note"])}</div>' if p.get("note") and not bench else ""
        return (f'<div class="tile{" is-cap" if p.get("captain") else ""}{hot}">{marks}<div class="fig">{self.figure(p)}</div>'
                f'<div class="name fit">{e(p["name"])}</div><div class="val">{e(str(p["value"]))}</div>{note}</div>')

    def head(self, s):
        score = (f'<div class="score"><b>{e(str(s["score"]))}</b><span>{e(s.get("score_label", ""))}</span></div>'
                 if s.get("score") else "")
        sub = f'<p class="sub">{e(s["sub"])}</p>' if s.get("sub") else ""
        lines = " class=\"lines-kept\"" if len(s["title"]) > 1 else ""       # given as lines: shrink, don't rewrap
        return f'<header><div><h1{lines}>{"<br>".join(e(t) for t in s["title"])}</h1>{sub}</div>{score}</header>'

    def squad(self, s):
        how = self.layout["squad"]
        order = ("FWD", "MID", "DEF", "GK") if how == "attack" else ("GK", "DEF", "MID", "FWD")
        rows = "".join('<div class="row">' + "".join(self.tile(p) for p in s["players"] if p["pos"] == pos) + "</div>"
                       for pos in order)
        bench = ('<div class="bench"><i>Bench</i>' + "".join(self.tile(p, True) for p in s["bench"]) + "</div>") if s.get("bench") else ""
        team = f'<div class="team">{FLAT if how in ("flat", "below") else LINES}{rows}</div>{bench}'
        return team + self.head(s) if how == "below" else self.head(s) + team

    def big(self, p, cls="", label=""):
        extra = "".join(f"<li>{e(x)}</li>" for x in p.get("facts", []))
        return (f'<section class="big {cls}"><div class="fig">{self.figure(p)}</div><div class="txt">'
                f'{f"<em>{e(label)}</em>" if label else ""}<h2 class="fit">{e(p["name"])}</h2><ul>{extra}</ul></div>'
                f'<div class="num"><b>{e(str(p["value"]))}</b><span>{e(p.get("unit", "pts"))}</span></div></section>')

    def swap(self, s):
        return (self.head(s) + f'<div class="stack {self.layout["swap"]}">' + self.big(s["out"], "out", s.get("out_label", "Out"))
                + self.big(s["in"], "in", s.get("in_label", "In")) + "</div>" + self.foot(s))

    def rank(self, s):
        top = max(float(p["value"]) for p in s["players"]) or 1
        rows = "".join(f'<div class="rk{" first" if k == 0 else ""}"><div class="fig">{self.figure(p)}</div><div class="txt">'
                       f'<h2 class="fit">{e(p["name"])}</h2><p>{e(p.get("note", ""))}</p>'
                       f'<div class="bar"><i style="width:{100 * float(p["value"]) / top:.1f}%"></i></div></div>'
                       f'<b class="v">{e(str(p["value"]))}</b></div>' for k, p in enumerate(s["players"]))
        how = self.layout["rank"] if len(s["players"]) == 3 else "rows"      # the others are made for three
        if how == "podium":
            return self.podium(s, top)
        return self.head(s) + f'<div class="stack {how}">{rows}</div>' + self.foot(s)

    def podium(self, s, top):
        """Second, first, third. The step is as tall as the number, from a floor of 45%."""
        one, two, three = s["players"]
        steps = "".join(
            f'<div class="step{" first" if p is one else ""}"><div class="fig">{self.figure(p)}</div><h2 class="fit">{e(p["name"])}</h2>'
            f'<div class="block" style="height:{190 + 210 * max(0, float(p["value"]) / top - .5) / .5:.0f}px"><b>{e(str(p["value"]))}</b></div>'
            f'<p>{e(p.get("note", ""))}</p></div>' for p in (two, one, three))
        return self.head(s) + f'<div class="podium">{steps}</div>' + self.foot(s)

    def lineup(self, s):
        """A cover that shows one to four players, side by side or as full-width bands."""
        if self.layout["lineup"] == "ladder":
            return self.head(s) + '<div class="ladder">' + "".join(
                f'<div class="rung"><div class="fig">{self.figure(p)}</div><h2 class="fit">{e(p["name"])}</h2>'
                f'<b>{e(str(p["value"]))}</b></div>' for p in s["players"]) + "</div>" + self.foot(s)
        return (self.head(s) + '<div class="faces">' + "".join(
            f'<div class="face"><div class="fig">{self.figure(p)}</div><div class="name fit">{e(p["name"])}</div>'
            f'<div class="val">{e(str(p["value"]))}</div></div>' for p in s["players"]) + "</div>" + self.foot(s))

    def versus(self, s):
        how, hi = self.layout["versus"], max(float(r["value"]) for r in s["rows"]) or 1
        size = "height" if how == "columns" else "width"
        rows = "".join(f'<div class="vs{" us" if r.get("us") else ""}"><span class="fit">{e(r["label"])}</span>'
                       f'<div class="col" style="{size}:{max(24, 100 * float(r["value"]) / hi):.1f}%"><b>{e(str(r["value"]))}</b></div></div>'
                       for r in s["rows"])
        return self.head(s) + f'<div class="{"cols" if how == "columns" else "stack bars"}">{rows}</div>' + self.foot(s)

    def end(self, s):
        return (f'{self.head(s)}<div class="cta"><img src="{uri(ICON.read_bytes(), "image/png")}">'
                f'<p>{e(s["body"])}</p><b>{e(s["action"])}</b></div>' + self.foot(s))

    def foot(self, s):
        return f'<footer>{e(s["foot"])}</footer>' if s.get("foot") else ""

    def html(self, s, fmt):
        w, h, (t, r, b, l) = FORMATS[fmt]
        kind = s["type"]
        theme = s.get("theme", "grass")
        body = getattr(self, kind)(s)
        return (f'<!doctype html><meta charset="utf-8"><style>{fonts()}{CSS}'
                f'body{{width:{w}px;height:{h}px}}.safe{{top:{t}px;right:{r}px;bottom:{b}px;left:{l}px}}</style>'
                f'<body class="{fmt} {kind} {theme} {self.style} l-{self.layout.get(kind, "")}"><main class="safe">{body}</main>')


@lru_cache(maxsize=1)
def fonts() -> str:
    return "".join(f"@font-face{{font-family:{n};src:url({uri((FONTS / f).read_bytes(), 'font/ttf')})}}" for n, f in
                   (("H", "BarlowCondensed-ExtraBold.ttf"), ("B", "BarlowCondensed-Bold.ttf"), ("T", "Barlow-SemiBold.ttf")))


CSS = """
*{box-sizing:border-box;margin:0;padding:0}:root{--ink:#14213D;--chalk:#F7FBF8;--amber:#F9BE1A;--mint:#7DF0AE;--red:#D92B35}
body{position:relative;overflow:hidden;font-family:T;color:var(--chalk);background:var(--ink)}
.grass{--a:#167A41;--b:#1C8B4B}.card{--a:#D92B35;--b:#CB222D}.armband{--a:#F9BE1A;--b:#F2B10C;color:var(--ink)}.ink{--a:#14213D;--b:#1A2A4D}
.stripes{background:repeating-linear-gradient(180deg,var(--a) 0 112px,var(--b) 112px 224px)}
.checks{background:repeating-conic-gradient(var(--a) 0 25%,var(--b) 0 50%) 0 0/270px 270px}
.sash{background:linear-gradient(118deg,var(--a) 0 34%,var(--b) 34% 66%,var(--a) 66%)}
.halves{background:linear-gradient(90deg,var(--a) 50%,var(--b) 50%)}
.night{background:repeating-radial-gradient(circle at 50% 108%,var(--a) 0 100px,var(--b) 100px 200px)}
.checks.grass{--a:#1A8447;--b:#219553}.checks.card{--a:#E0343B;--b:#D32A33}
.sash.grass{--a:#11713C;--b:#1F9450}.sash.card{--a:#C9212C;--b:#E23A42}.sash.armband{--a:#F6B40F;--b:#FFCB38}.sash.ink{--b:#20345E}
.halves.grass{--a:#13743D;--b:#1E9150}.halves.card{--a:#CF2530;--b:#E0363F}.halves.armband{--a:#FBC62F;--b:#F3B00A}.halves.ink{--b:#1E315A}
.night.grass{--a:#0B4A34;--b:#0E563D}.night.card{--a:#8F1522;--b:#9D1B29}.night.armband{--a:#F59E1B;--b:#EE9410}.night.ink{--a:#0D1730;--b:#13203F}
.lines{position:absolute;inset:0;width:100%;height:100%;overflow:visible}.safe{position:absolute;display:flex;flex-direction:column}
.lines-kept{white-space:nowrap}header>div:first-child{min-width:0;flex:1}
header{display:flex;justify-content:space-between;align-items:flex-start;gap:24px}
h1{font:400 142px/.86 H;text-transform:uppercase;letter-spacing:-.012em}.squad h1{font-size:122px}
.sub{font-size:37px;line-height:1.25;margin-top:20px;max-width:900px}.squad .sub{font-size:31px;margin-top:12px}
.score{flex:none;background:var(--ink);color:#fff;padding:12px 24px 16px;border-radius:10px;text-align:center}
.score b{display:block;font:400 118px/.95 H}.score span{font:400 29px/1 B}
.team{position:relative;flex:1;display:flex;flex-direction:column;justify-content:space-evenly;margin:18px 0 10px}
.row{position:relative;display:flex;justify-content:space-evenly}.tile{position:relative;width:192px;text-align:center}
.fig{display:flex;justify-content:center;align-items:flex-end}.tile .fig{height:118px;margin-bottom:-6px}
.shirt{height:100%;filter:drop-shadow(0 7px 5px rgba(5,30,20,.4))}.photo{height:104%;filter:drop-shadow(0 6px 5px rgba(5,30,20,.4))}
.name{position:relative;background:var(--ink);color:#fff;font:400 32px/38px B;padding:0 7px;border-radius:6px 6px 0 0;white-space:nowrap;overflow:hidden}
.val{position:relative;background:#fff;color:var(--ink);font:400 38px/40px H;border-radius:0 0 6px 6px}
.hot .val{background:var(--mint)}.is-cap .val{background:var(--amber)}
.note{font:400 25px/30px B;text-shadow:0 1px 3px rgba(0,40,20,.7)}
.cap,.new{position:absolute;z-index:2;top:-2px;font:400 30px/42px H}.cap{right:18px;width:42px;border-radius:50%;background:var(--amber);color:var(--ink)}
.new{left:6px;padding:0 10px;font-size:25px;line-height:34px;border-radius:5px;background:var(--mint);color:var(--ink)}
.bench{display:flex;align-items:flex-end;justify-content:space-between;background:rgba(8,46,27,.62);border-radius:12px;padding:12px 18px 14px}
.bench i{font:400 32px/1 B;align-self:center;width:100px}.bench .fig{height:66px;margin-bottom:-4px}.bench .name{font-size:28px;line-height:33px}
.bench .val{font-size:29px;line-height:33px}
.stack{flex:1;display:flex;flex-direction:column;justify-content:center;gap:28px;margin:28px 0}
.big{position:relative;display:grid;grid-template-columns:270px 1fr auto;gap:26px;align-items:center;flex:1;max-height:440px;padding:26px 34px 26px 22px;border-radius:14px;background:#fff;color:var(--ink)}
.big .fig{height:270px}.big em{font:400 40px/1 B}.txt{min-width:0}
h2{font:400 88px/1.12 H;white-space:nowrap;overflow:hidden}
.big ul{list-style:none;font-size:32px;line-height:1.35;margin-top:10px}.num{text-align:center}.num b{display:block;font:400 158px/.9 H}.num span{font:400 32px/1 B}
.big.out{background:rgba(0,0,0,.24);color:#fff}.big.out .fig{opacity:.8}.big.in{background:#fff}.big.in .num{color:#0F7A3E}
.rk{display:grid;grid-template-columns:190px 1fr auto;gap:28px;align-items:center;flex:1;max-height:320px;padding:18px 32px 18px 18px;border-radius:14px;background:rgba(255,255,255,.4)}
.rk.first{background:var(--ink);color:#fff}.rk .fig{height:180px}.rk h2{font-size:76px}.rk p{font-size:31px;margin:4px 0 16px}
.bar{height:18px;background:rgba(20,33,61,.16);border-radius:3px}.bar i{display:block;height:100%;background:var(--ink);border-radius:3px}
.first .bar{background:rgba(255,255,255,.18)}.first .bar i{background:var(--amber)}.rk .v{font:400 122px/1 H}
.lineup h1,.end h1{font-size:196px}.lineup .sub{font-size:42px}
.faces{flex:1;display:flex;align-items:flex-end;justify-content:center;gap:16px;margin:20px 0}.face{position:relative;flex:1;min-width:0;max-width:420px;text-align:center}
.face .fig{height:auto;margin:0 -19% -20px}.face .shirt{height:auto;width:100%}.face .photo{height:auto;width:104%;max-height:520px;object-fit:contain;object-position:bottom}.face:nth-child(2):nth-last-child(2){z-index:1}
.face:nth-child(2):nth-last-child(2) .fig{margin:0 -30% -20px}.face .name{font:400 56px/72px B}.face .val{font:400 74px/86px H}
.lineup footer{min-height:39px}
.vs{flex:1;min-height:0;max-height:275px;display:flex;flex-direction:column}.vs span{font:400 46px/1.3 B}.col{flex:1;min-height:0;background:rgba(0,0,0,.3);border-radius:10px;display:flex;align-items:center;justify-content:flex-end;padding-right:32px}
.col b{display:block;font:400 180px/.95 H}.vs:nth-last-child(n+4) .col b,.vs:nth-last-child(n+4)~.vs .col b{font-size:120px}.us .col{background:var(--amber);color:var(--ink)}
.cta{flex:1;display:flex;flex-direction:column;justify-content:flex-end;gap:40px;margin-bottom:44px;align-items:flex-start}.cta img{width:210px;border-radius:26px}
.cta p{font-size:56px;line-height:1.28;max-width:860px}.cta b{font:400 84px/1 H;background:var(--amber);color:var(--ink);padding:20px 30px;border-radius:10px}
.l-below header{margin:14px 0 0}.l-below .team{margin:0 0 14px}.l-below .bench{order:0}
.beside{flex-direction:row;align-items:stretch;gap:22px}.beside .big{flex:1;min-width:0;max-height:none;display:flex;flex-direction:column;justify-content:space-between;align-items:center;text-align:center;padding:30px 20px;gap:10px}
.beside .big .fig{height:260px;order:1}.beside .txt{order:0;width:100%}.beside .num{order:2}.beside h2{font-size:82px}.beside .num b{font-size:178px}
.spotlight{display:grid;grid-template:1.35fr 1fr/1fr 1fr;gap:22px}.spotlight .rk{max-height:none;min-width:0}.spotlight .first{grid-column:1/3;grid-template-columns:320px 1fr auto}
.spotlight .first .fig{height:300px}.spotlight .first h2{font-size:92px}.spotlight .first .v{font-size:170px}
.spotlight .rk:not(.first){grid-template:1fr auto/1fr auto;padding:20px 26px;gap:8px 14px}.spotlight .rk:not(.first) .fig{height:150px;justify-content:flex-start}
.spotlight .rk:not(.first) .v{grid-area:1/2}.spotlight .rk:not(.first) .txt{grid-area:2/1/3/3}.spotlight .rk:not(.first) h2{font-size:64px}.spotlight .rk:not(.first) p{font-size:28px;margin-bottom:10px}
.podium{flex:1;display:flex;align-items:flex-end;gap:18px;margin:20px 0 26px}.step{flex:1;min-width:0;text-align:center}.step .fig{height:190px;margin-bottom:6px}.step.first .fig{height:250px}
.step h2{font-size:64px}.block{background:rgba(255,255,255,.45);color:var(--ink);border-radius:12px 12px 0 0;display:flex;align-items:flex-start;justify-content:center;padding-top:16px}
.block b{font:400 128px/1 H}.step.first .block{background:var(--ink);color:#fff}.step p{background:#fff;color:var(--ink);font:400 29px/1.2 B;padding:12px 8px;min-height:94px;display:flex;align-items:center;justify-content:center;border-radius:0 0 12px 12px}
.ladder{flex:1;display:flex;flex-direction:column;justify-content:center;gap:18px;margin:30px 0 20px}.rung{flex:1;max-height:250px;min-height:0;display:grid;grid-template-columns:230px 1fr auto;gap:22px;align-items:center;background:#fff;color:var(--ink);border-radius:14px;padding:0 34px 0 14px;overflow:hidden}
.rung .fig{height:190px}.ladder:has(.rung:nth-child(4)) .fig{height:138px}.ladder:has(.rung:nth-child(4)) h2{font-size:80px}.rung h2{font-size:92px}.rung b{font:400 80px/1 H}.rung:nth-child(even){background:var(--ink);color:#fff}
.cols{flex:1;min-height:0;display:flex;align-items:stretch;gap:20px;margin:30px 0}.cols .vs{max-height:none;min-width:0;justify-content:flex-end}.cols .vs span{order:2;text-align:center;font-size:42px;padding-top:10px;white-space:nowrap;overflow:hidden}
.cols .col{flex:none;max-height:calc(100% - 70px);justify-content:center;align-items:flex-start;padding:22px 0 0}.cols .col b{font-size:150px}
.ink .col{background:rgba(150,175,230,.2)}.ink .us .col{background:var(--amber)}
.cols .vs:nth-last-child(n+4) .col b,.cols .vs:nth-last-child(n+4)~.vs .col b{font-size:104px}
footer{font-size:29px;line-height:1.35;opacity:.92}
.tile:has(.note) .fig{height:106px}.note{line-height:27px}
.stack:has(.rk:nth-child(4)){gap:16px;margin:22px 0 16px}.stack:has(.rk:nth-child(4)) .rk{padding-top:8px;padding-bottom:8px}.stack:has(.rk:nth-child(4)) .fig{height:150px}
.tiktok .tile{width:176px}.tiktok h1{font-size:128px}.tiktok.squad h1{font-size:106px}.tiktok.lineup h1,.tiktok.end h1{font-size:184px}
.tiktok .bench .fig{height:70px}.tiktok .podium .fig{height:230px}.tiktok .podium .first .fig{height:290px}.tiktok .spotlight .first{grid-template-columns:260px 1fr auto}.tiktok .spotlight .first .fig{height:250px}.tiktok .spotlight .rk:not(.first){grid-template-columns:1fr auto}.tiktok .rung{grid-template-columns:200px 1fr auto}.tiktok .big{grid-template-columns:220px 1fr auto}.tiktok .big .fig{height:230px}.tiktok .rk{grid-template-columns:160px 1fr auto}
"""

# Shrink long names to fit, then report anything still cut off or outside the safe area.
CHECK = """() => {
 for (const el of document.querySelectorAll('.fit')) { let s = parseFloat(getComputedStyle(el).fontSize); const min = s*.58;
   while (el.scrollWidth > el.clientWidth && s > min) el.style.fontSize = (s -= 1) + 'px'; }
 for (const el of document.querySelectorAll('.lines-kept')) { let s = parseFloat(getComputedStyle(el).fontSize); const min = s*.6;
   while (el.scrollWidth > el.clientWidth && s > min) el.style.fontSize = (s -= 2) + 'px'; }
 const bad = [], safe = document.querySelector('.safe').getBoundingClientRect();
 for (const el of document.querySelectorAll('.safe *:not(svg *)')) { const r = el.getBoundingClientRect(), t = el.textContent.trim().slice(0,40);
   if (el.matches('.fit,.lines-kept') && el.scrollWidth > el.clientWidth) bad.push('cut off: ' + t);
   if (t && (r.left < safe.left-2 || r.right > safe.right+2 || r.top < safe.top-14 || r.bottom > safe.bottom+4)) bad.push('outside safe area: ' + el.className + ' ' + t); }
 const flow = [...document.querySelector('.safe').children];
 for (let i=1;i<flow.length;i++) if (flow[i].getBoundingClientRect().top < flow[i-1].getBoundingClientRect().bottom-2) bad.push('overlap before: ' + flow[i].className);
 for (const box of document.querySelectorAll('.team,.stack')) if (box.scrollHeight > box.clientHeight + 4) bad.push('too tall: ' + box.className);
 return bad; }"""


def launch(pw):
    """Playwright's Chromium (the workflow installs it), or the Chrome on this machine."""
    try:
        return pw.chromium.launch()
    except Exception:                       # noqa: BLE001
        return pw.chromium.launch(channel="chrome")


def render_deck(deck: dict, out_dir: Path, platform: str, photos: PhotoLoader | None = None) -> list[Path]:
    """The deck's slides as numbered JPEGs in out_dir. Raises LayoutError if one doesn't fit."""
    from playwright.sync_api import sync_playwright
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    w, h, _ = FORMATS[platform]
    drawer, paths, problems = Drawer(photos, deck.get("style", "stripes")), [], []
    with sync_playwright() as pw:
        browser = launch(pw)
        try:
            page = browser.new_page(viewport={"width": w, "height": h})
            for k, slide in enumerate(deck["slides"], 1):
                page.set_content(drawer.html(slide, platform))
                page.evaluate("document.fonts.ready.then(() => true)")
                path = out_dir / f"{deck['id']}-{platform}-{k:02d}.jpg"
                problems += [f"{path.name}: {x}" for x in page.evaluate(CHECK)]
                page.screenshot(path=str(path), type="jpeg", quality=93)
                paths.append(path)
        finally:
            browser.close()
    if problems:
        raise LayoutError("; ".join(problems))
    return paths
