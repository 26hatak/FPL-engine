"""The AI's team on a pitch, for its weekly post: the website's own pitch, snipped.

Run nothing here directly; src/content_run.py calls `ai_team_pitch(decision)`.

Why snip and not redraw: the website already draws the team in its formation
(app/pitch.py: photos, captain armband, "IN" for new signings, xP bars, bench).
A second drawing in Pillow would drift from it. So this builds the same HTML
with the same CSS and has a headless Chromium (Playwright) screenshot it. It
renders the HTML on its own page, without the Streamlit server, so it doesn't
depend on the hosted site being awake.

Needs `pip install playwright` and `python -m playwright install chromium`
(the content workflow does both). Without them, or if anything fails, the post
goes out without its pitch slide: a missing picture never stops a post.
"""
from __future__ import annotations

import base64
import io
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "assets" / "fonts"
WIDTH = 760                      # the website's pitch is at most 760px wide (.fpl-wrap)

# Missing photos fall back to the club shirt, as on the website (its JavaScript does the same).
FALLBACK_JS = """
document.querySelectorAll('img[data-fallback]').forEach((img) => {
  const swap = () => { if (img.src !== img.dataset.fallback) img.src = img.dataset.fallback; };
  if (img.complete && !img.naturalWidth) swap(); else img.addEventListener('error', swap, { once: true });
});
"""


def _font_face(family: str, weight: int, file: str) -> str:
    data = base64.b64encode((FONTS / file).read_bytes()).decode()
    return f"@font-face{{font-family:'{family}';font-weight:{weight};src:url(data:font/ttf;base64,{data})}}"


def page_html(body: str, css: str) -> str:
    """A standalone page: the site's fonts (embedded, so no file access), its CSS, the pitch."""
    fonts = "".join([_font_face("Barlow Condensed", 700, "BarlowCondensed-Bold.ttf"),
                     _font_face("Barlow Condensed", 800, "BarlowCondensed-ExtraBold.ttf"),
                     _font_face("Barlow", 400, "Barlow-SemiBold.ttf")])
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{fonts}"
            f"html,body{{margin:0;background:transparent;font-family:'Barlow',system-ui,sans-serif}}"
            f"#shot{{width:{WIDTH}px;padding:18px}}{css}</style></head>"
            f"<body><div id='shot'>{body}</div><script>{FALLBACK_JS}</script></body></html>")


def snip(html: str, scale: int = 2) -> Image.Image:
    """Screenshot of the page's #shot box, transparent around it, at `scale`x."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": WIDTH + 60, "height": 1600}, device_scale_factor=scale)
            page.set_content(html, wait_until="networkidle", timeout=60_000)
            page.wait_for_load_state("networkidle")             # shirts loaded for any missing photo
            png = page.locator("#shot").screenshot(omit_background=True)
        finally:
            browser.close()
    return Image.open(io.BytesIO(png)).convert("RGBA")


def team_html(decision: dict) -> str:
    """The decision's squad on the website's pitch: xP and fixture under each
    player, the captain's armband, "IN" on this week's signings (not on a
    wildcard, where everyone is new), the predicted total over the team."""
    sys.path.insert(0, str(ROOT / "app"))
    from common import fixture_labels, player_info
    from pitch import CSS, pitch_html

    info = player_info()
    gw = int(decision["gw"])
    fixtures = fixture_labels(gw)
    xp = {int(k): v for k, v in decision["xp"].items()}
    starters = [int(c) for c in decision["starters"] if int(c) in info.index]
    bench = [int(c) for c in decision["bench"] if int(c) in info.index]
    captain = int(decision["captain"])
    sub = {c: f"{xp.get(c, 0.0):.1f} xP|{fixtures.get(c, '')}" for c in starters + bench}
    new = set() if decision.get("wildcard") else {int(c) for c in decision["buys"]}
    expected = sum(xp.get(c, 0.0) for c in starters) + xp.get(captain, 0.0)
    body = pitch_html(starters, bench, captain, info, sub=sub, new=new, title=f"The AI's team · GW{gw}",
                      subtitle="Predicted points; the captain's count twice.", predicted=expected, notes=False)
    return page_html(body, CSS)


def ai_team_pitch(decision: dict) -> Image.Image | None:
    """The pitch picture for the AI's-team post, or None if it can't be made here."""
    try:
        return snip(team_html(decision))
    except Exception as e:           # noqa: BLE001  the post goes out without its pitch slide
        print(f"  pitch: not made ({type(e).__name__}: {e})")
        return None
