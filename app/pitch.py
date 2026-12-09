"""The pitch view: an XI laid out in its formation, with photos, plus the bench.

    pitch(starters, bench, captain, info, sub={code: "6.2 xP|IPS (A)"})

Rows come from the players' positions (GK top, then DEF, MID, FWD, as in the
FPL app), so any legal formation (3-4-3, 5-3-2, ...) lays itself out.

Photos, shirts and badges are loaded from the Premier League's own servers by
the visitor's browser (hotlinked, never copied into this repo); the player
photo's id is FPL's stable `code`, our player_code. A player with no photo
yet (a new signing) falls back to his club shirt.
"""
from html import escape

import pandas as pd
import streamlit as st

PHOTO = "https://resources.premierleague.com/premierleague25/photos/players/110x140/{code}.png"
SHIRT = "https://fantasy.premierleague.com/dist/img/shirts/standard/shirt_{team}{gk}-110.webp"
BADGE = "https://resources.premierleague.com/premierleague/badges/70/t{team}.png"
ROWS = ["GK", "DEF", "MID", "FWD"]

CSS = """
<style>
.fpl-wrap{font-family:"Source Sans Pro",system-ui,sans-serif;max-width:760px;margin:0 auto}
.fpl-head{display:flex;flex-direction:column;gap:2px;margin:0 4px 10px;
  color:var(--fpl-text,#1d2433)}
.fpl-head b{font-size:1.15rem}.fpl-head span{font-size:.9rem;opacity:.75}
.fpl-pitch{position:relative;border-radius:18px;padding:22px 6px 18px;overflow:hidden;
  background:repeating-linear-gradient(180deg,#2f8f4e 0 56px,#37a05a 56px 112px);
  box-shadow:inset 0 0 0 2px rgba(255,255,255,.12),0 10px 30px rgba(10,40,20,.25)}
.fpl-line{position:absolute;border:2px solid rgba(255,255,255,.45);pointer-events:none}
.fpl-row{position:relative;z-index:1;display:flex;justify-content:space-evenly;align-items:flex-end;
  margin:6px 0 14px}
.fpl-card{position:relative;width:min(19%,104px);text-align:center;transition:transform .15s}
.fpl-card:hover{transform:translateY(-4px) scale(1.04)}
.fpl-card img.ph{height:clamp(58px,11vw,92px);display:block;margin:0 auto -2px;
  filter:drop-shadow(0 6px 6px rgba(0,0,0,.35))}
.fpl-name{background:#141a2a;color:#fff;font-weight:700;font-size:clamp(10px,1.6vw,13px);
  padding:3px 4px;border-radius:6px 6px 0 0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fpl-card .fpl-sub:last-child{border-radius:0 0 6px 6px}
.fpl-sub{background:#fff;color:#141a2a;font-size:clamp(9px,1.4vw,12px);padding:1px 3px;line-height:1.25;
  border-radius:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fpl-badge{position:absolute;top:2px;width:22px;height:22px;border-radius:50%;font:700 12px/22px system-ui;
  color:#fff;box-shadow:0 2px 6px rgba(0,0,0,.35)}
.fpl-c{right:6%;background:#141a2a;border:2px solid #f2c94c}
.fpl-flag{left:6%;background:#f2994a}.fpl-flag.out{background:#eb5757}
.fpl-new .fpl-name{background:#1f7a46}
.fpl-new::after{content:"IN";position:absolute;top:2px;left:6%;background:#27ae60;color:#fff;
  font:700 10px/18px system-ui;padding:0 5px;border-radius:9px;box-shadow:0 2px 6px rgba(0,0,0,.3)}
.fpl-club{position:absolute;top:calc(clamp(58px,11vw,92px) - 22px);right:6%;width:20px;height:20px;filter:drop-shadow(0 1px 2px rgba(0,0,0,.4))}
.fpl-bench{margin-top:10px;border-radius:14px;padding:10px 6px 6px;
  background:linear-gradient(180deg,#e9eef5,#dde4ee)}
.fpl-bench .fpl-row{margin:4px 0}
.fpl-bench-label{font:700 11px system-ui;letter-spacing:.08em;color:#55607a;text-align:center}
@media (prefers-color-scheme:dark){.fpl-bench{background:linear-gradient(180deg,#273043,#1e2535)}
  .fpl-bench-label{color:#aab4c8}.fpl-head{color:#e8ecf3}}
</style>
"""

LINES = (
    '<div class="fpl-line" style="inset:10px;border-radius:6px"></div>'
    '<div class="fpl-line" style="left:10px;right:10px;top:50%;border-width:2px 0 0"></div>'
    '<div class="fpl-line" style="left:50%;top:50%;width:110px;height:110px;margin:-55px 0 0 -55px;border-radius:50%"></div>'
    '<div class="fpl-line" style="left:28%;right:28%;top:10px;height:13%;border-top:0"></div>'
    '<div class="fpl-line" style="left:40%;right:40%;top:10px;height:5%;border-top:0"></div>'
    '<div class="fpl-line" style="left:28%;right:28%;bottom:10px;height:13%;border-bottom:0"></div>'
    '<div class="fpl-line" style="left:40%;right:40%;bottom:10px;height:5%;border-bottom:0"></div>'
)


def sub_lines(sub: str) -> list[str]:
    """ "5.3 xP|IPS (A)" -> a bold first line and a plain second line."""
    parts = [escape(x) for x in sub.split("|")] if sub else [""]
    return [f"<b>{parts[0]}</b>"] + parts[1:]


def card(code: int, info: pd.DataFrame, sub: str = "", captain: bool = False, new: bool = False) -> str:
    r = info.loc[code]
    team = int(r["team_code"])
    shirt = SHIRT.format(team=team, gk="_1" if r["position"] == "GK" else "")
    chance = r.get("chance_of_playing_next_round")
    flag = ""
    if pd.notna(chance) and chance < 100:
        cls = "fpl-flag out" if chance <= 25 else "fpl-flag"
        flag = f'<div class="fpl-badge {cls}" title="{escape(str(r.get("news") or ""))}">!</div>'
    return (
        f'<div class="fpl-card{" fpl-new" if new else ""}" title="{escape(r["web_name"])} · '
        f'{escape(str(r["club"]))} · £{r["price"]:.1f}m">'
        f'<img class="ph" src="{PHOTO.format(code=code)}" onerror="this.onerror=null;this.src=\'{shirt}\'" '
        f'alt="{escape(r["web_name"])}">'
        f'<img class="fpl-club" src="{BADGE.format(team=team)}" alt="">'
        + ('<div class="fpl-badge fpl-c">C</div>' if captain else "") + flag +
        f'<div class="fpl-name">{escape(r["web_name"])}</div>'
        + "".join(f'<div class="fpl-sub">{line}</div>' for line in sub_lines(sub)) + "</div>")


def pitch(starters, bench, captain, info: pd.DataFrame, sub: dict | None = None,
          new: set | None = None, title: str = "", subtitle: str = "") -> None:
    """Render the XI by position rows, then the bench in the order given."""
    sub, new = sub or {}, new or set()
    pos = info["position"]
    rows = "".join(
        '<div class="fpl-row">' + "".join(card(p, info, sub.get(p, ""), p == captain, p in new)
                                          for p in starters if pos[p] == row) + "</div>"
        for row in ROWS)
    bench_html = "".join(card(p, info, sub.get(p, ""), False, p in new) for p in bench)
    head = (f'<div class="fpl-head"><b>{escape(title)}</b><span>{escape(subtitle)}</span></div>'
            if title or subtitle else "")
    st.html(CSS + f'<div class="fpl-wrap">{head}<div class="fpl-pitch">{LINES}{rows}</div>'
            + (f'<div class="fpl-bench"><div class="fpl-bench-label">BENCH</div>'
               f'<div class="fpl-row">{bench_html}</div></div>' if bench else "")
            + "</div>", unsafe_allow_javascript=True)


def strip(codes, info: pd.DataFrame, sub: dict, captain=None) -> None:
    """One row of cards on a pitch-coloured strip (e.g. captain picks)."""
    cards = "".join(card(p, info, sub.get(p, ""), p == captain) for p in codes)
    st.html(CSS + f'<div class="fpl-wrap"><div class="fpl-pitch" style="padding:14px 6px 8px">'
            f'<div class="fpl-row">{cards}</div></div></div>', unsafe_allow_javascript=True)


def profile(code: int, info: pd.DataFrame, stats: list[tuple[str, str]]) -> None:
    """A header card for one player: photo, club badge, name, and a row of stats."""
    r = info.loc[code]
    team = int(r["team_code"])
    shirt = SHIRT.format(team=team, gk="_1" if r["position"] == "GK" else "")
    news = f'<div class="fpl-news">⚠ {escape(str(r["news"]))}</div>' if r.get("news") else ""
    tiles = "".join(f'<div class="fpl-stat"><span>{escape(k)}</span><b>{escape(v)}</b></div>' for k, v in stats)
    st.html(CSS + f"""
<style>
.fpl-prof{{display:flex;gap:18px;align-items:flex-end;border-radius:18px;padding:16px 18px 0;overflow:hidden;
  background:linear-gradient(120deg,#1b2a4a,#2f8f4e);color:#fff;font-family:"Source Sans Pro",system-ui,sans-serif}}
.fpl-prof img.ph{{height:150px;filter:drop-shadow(0 8px 10px rgba(0,0,0,.4))}}
.fpl-prof .who{{flex:1;padding-bottom:14px}}
.fpl-prof h3{{margin:0;font-size:1.8rem;line-height:1.1;color:#fff}}
.fpl-prof .meta{{display:flex;align-items:center;gap:8px;opacity:.9;margin:4px 0 10px}}
.fpl-prof .meta img{{width:24px;height:24px}}
.fpl-stats{{display:flex;flex-wrap:wrap;gap:8px}}
.fpl-stat{{background:rgba(255,255,255,.14);border-radius:10px;padding:6px 10px;min-width:72px}}
.fpl-stat span{{display:block;font-size:.72rem;opacity:.8}}.fpl-stat b{{font-size:1.15rem}}
.fpl-news{{margin-top:8px;font-size:.85rem;background:rgba(242,153,74,.9);display:inline-block;
  padding:2px 8px;border-radius:6px}}
</style>
<div class="fpl-prof">
  <img class="ph" src="{PHOTO.format(code=code)}" onerror="this.onerror=null;this.src='{shirt}'" alt="">
  <div class="who"><h3>{escape(r["web_name"])}</h3>
    <div class="meta"><img src="{BADGE.format(team=team)}" alt="">{escape(str(r["club"]))} · {escape(r["position"])}</div>
    <div class="fpl-stats">{tiles}</div>{news}</div>
</div>""", unsafe_allow_javascript=True)


def photo_url(code: int) -> str:
    return PHOTO.format(code=code)


def badge_url(team_code: int) -> str:
    return BADGE.format(team=team_code)
