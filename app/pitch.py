"""The pitch: an XI laid out in its formation, with photos, plus the bench.

    pitch(starters, bench, captain, info, sub={code: "6.2 xP|IPS (A)"}, key="home")

Rows come from the players' positions (GK at the top, then DEF, MID, FWD), so any
legal formation (3-4-3, 5-3-2, ...) lays itself out.

Two interactions:
- Hover (or keyboard focus) on a player opens a card with his next 6 gameweeks,
  price, ownership, chance of playing and where this week's points come from.
  Pure CSS, so it costs nothing on the server.
- Click (or Enter) opens his full breakdown in a dialog. Plain HTML can't talk to
  Python, so the pitch is a Streamlit v2 component: a few lines of JavaScript
  send the clicked player's code back, the page reruns, and Python opens the
  dialog (app/player_view.py).

Photos, shirts and badges are loaded by the visitor's browser from the Premier
League's own servers (hotlinked, never copied into this repo). The photo id is
FPL's `code`, our player_code. A player with no photo yet shows his club shirt.

Predicted points are shown like the game shows points: a bold bar under each
name and a scoreboard over the team. Predictions are always marked as such
(an "xP" tag, a dashed outline, "forecast, not a result"); real points, once a
week is over, are solid.

Everything that came from the FPL API (names, news) is HTML-escaped here before
it goes into the page: the component renders the HTML as given.
"""
from html import escape

import re

import pandas as pd
import streamlit as st
from common import player_outlook

PHOTO = "https://resources.premierleague.com/premierleague25/photos/players/110x140/{code}.png"
SHIRT = "https://fantasy.premierleague.com/dist/img/shirts/standard/shirt_{team}{gk}-110.webp"
BADGE = "https://resources.premierleague.com/premierleague/badges/70/t{team}.png"
ROWS = ["GK", "DEF", "MID", "FWD"]

INK, GREEN, AMBER, RED, SLATE = "#14213D", "#1F7A4D", "#F2B705", "#D64545", "#4A5873"

CSS = """
.fpl-wrap{font-family:inherit;color:INK;max-width:760px;margin:0 auto;font-variant-numeric:tabular-nums}
.fpl-head{margin:0 2px 12px}
.fpl-head h3{font-family:"Barlow Condensed",sans-serif;font-weight:700;font-size:1.9rem;line-height:1.05;margin:0}
.fpl-head p{margin:4px 0 0;font-size:.95rem;color:SLATE}
.fpl-pitch{position:relative;border-radius:16px;padding:20px 6px 14px;
  background:repeating-linear-gradient(180deg,#2c8a4f 0 56px,#33975a 56px 112px);
  box-shadow:inset 0 0 0 2px rgba(255,255,255,.10)}
.fpl-line{position:absolute;border:2px solid rgba(255,255,255,.42);pointer-events:none}
.fpl-row{position:relative;display:flex;justify-content:space-evenly;align-items:flex-end;margin:4px 0 14px}
.fpl-card{position:relative;width:min(19%,104px);text-align:center;cursor:pointer;outline:none;border-radius:8px}
.fpl-card:hover,.fpl-card:focus-visible{z-index:20}
.fpl-card:focus-visible .fpl-name{box-shadow:0 0 0 3px AMBER}
.fpl-card img.ph{height:clamp(58px,11vw,92px);display:block;margin:0 auto -2px;
  filter:drop-shadow(0 6px 6px rgba(0,0,0,.35));transition:transform .15s ease-out}
.fpl-card:hover img.ph{transform:translateY(-3px)}
.fpl-name{background:INK;color:#fff;font:700 clamp(11px,1.6vw,14px)/1.5 "Barlow Condensed",sans-serif;
  padding:1px 4px;border-radius:6px 6px 0 0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fpl-sub{background:#fff;color:INK;font-size:clamp(9px,1.4vw,12px);padding:1px 3px;line-height:1.3;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fpl-card .fpl-sub:last-of-type,.fpl-card .fpl-pts:last-child{border-radius:0 0 6px 6px}
.fpl-badge{position:absolute;top:2px;width:22px;height:22px;border-radius:50%;font:800 12px/20px system-ui;
  color:#fff;box-shadow:0 2px 6px rgba(0,0,0,.35)}
.fpl-c{right:6%;background:AMBER;color:INK;border:1px solid rgba(0,0,0,.15)}
.fpl-flag{left:6%;background:#E8892B}.fpl-flag.out{background:RED}
.fpl-new .fpl-name{background:GREEN}
.fpl-in{position:absolute;top:2px;left:6%;background:GREEN;color:#fff;font:700 10px/18px system-ui;
  padding:0 6px;border-radius:9px;box-shadow:0 2px 6px rgba(0,0,0,.3)}
.fpl-club{position:absolute;top:calc(clamp(58px,11vw,92px) - 22px);right:6%;width:20px;height:20px;
  filter:drop-shadow(0 1px 2px rgba(0,0,0,.4))}
.fpl-bench{margin-top:10px;border-radius:12px;padding:8px 6px 4px;background:#DCE5E0}
.fpl-bench .fpl-row{margin:4px 0}
.fpl-bench-label{font:600 14px "Barlow Condensed",sans-serif;color:SLATE;text-align:center}
.fpl-hint{margin:8px 2px 0;font-size:.85rem;color:SLATE}

.fpl-head{display:flex;justify-content:space-between;align-items:flex-end;gap:12px}
.fpl-score{flex:none;display:flex;align-items:center;gap:10px;border-radius:14px;padding:8px 14px 8px 12px;
  background:INK;color:#fff;box-shadow:0 6px 16px rgba(20,33,61,.25)}
.fpl-score .num{font:800 clamp(2.2rem,5vw,3rem)/1 "Barlow Condensed",sans-serif;letter-spacing:-.01em}
.fpl-score .lbl{font:600 .95rem/1.15 "Barlow Condensed",sans-serif;text-align:left}
.fpl-score .lbl small{display:block;font:400 .72rem/1.3 system-ui,sans-serif;opacity:.8}
.fpl-score.pred{background:#fff;color:INK;border:2px dashed #6C4BD8;box-shadow:none}
.fpl-score.pred .num{color:#6C4BD8}
.fpl-score.pred .lbl small{color:SLATE;opacity:1}

.fpl-pts{display:flex;justify-content:center;align-items:baseline;gap:3px;color:#fff;background:INK;
  padding:1px 4px 2px;font-family:"Barlow Condensed",sans-serif}
.fpl-pts b{font-size:clamp(15px,2.4vw,21px);line-height:1;font-weight:800}
.fpl-pts span{font-size:clamp(9px,1.3vw,11px);font-weight:600;opacity:.85}
.fpl-pts.xp{color:INK;background:#fff;outline:2px dashed #6C4BD8;outline-offset:-2px}
.fpl-pts.xp span{color:#6C4BD8}
.fpl-pts.xp.t3{background:#00FF87}.fpl-pts.xp.t2{background:#B8F5D3}.fpl-pts.xp.t1{background:#fff}
.fpl-pts.xp.t0{background:#E9ECEF;color:SLATE}
.fpl-legend{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;margin:10px 2px 0;font-size:.8rem;color:SLATE}
.fpl-legend i{display:inline-block;width:14px;height:10px;border-radius:2px;vertical-align:-1px;margin-right:4px;
  outline:1.5px dashed #6C4BD8;outline-offset:-1.5px}

.fpl-tip{position:absolute;bottom:calc(100% + 8px);left:50%;transform:translate(-50%,6px);width:236px;
  background:#fff;color:INK;border-radius:12px;padding:12px 12px 10px;text-align:left;
  box-shadow:0 14px 34px rgba(20,33,61,.28),0 0 0 1px rgba(20,33,61,.06);
  opacity:0;visibility:hidden;transition:opacity .12s ease-out,transform .12s ease-out;pointer-events:none}
.fpl-card:hover .fpl-tip,.fpl-card:focus-visible .fpl-tip{opacity:1;visibility:visible;transform:translate(-50%,0)}
.fpl-row.top .fpl-tip{bottom:auto;top:calc(100% + 8px)}
.fpl-row .fpl-card:first-child:not(:only-child) .fpl-tip{left:0;transform:translate(0,6px)}
.fpl-row .fpl-card:last-child:not(:only-child) .fpl-tip{left:auto;right:0;transform:translate(0,6px)}
.fpl-row .fpl-card:first-child:not(:only-child):is(:hover,:focus-visible) .fpl-tip,
.fpl-row .fpl-card:last-child:not(:only-child):is(:hover,:focus-visible) .fpl-tip{transform:none}
.fpl-tip h4{margin:0;font:700 1.3rem/1.1 "Barlow Condensed",sans-serif}
.fpl-tip .who{font-size:.8rem;color:SLATE;margin:2px 0 8px}
.fpl-tip .facts{display:grid;grid-template-columns:repeat(3,1fr);gap:4px;margin-bottom:10px}
.fpl-tip .facts div{background:#F0F4F2;border-radius:6px;padding:3px 6px}
.fpl-tip .facts span{display:block;font-size:.68rem;color:SLATE}
.fpl-tip .facts b{font-size:.95rem}
.fpl-tip .weeks{display:grid;grid-template-columns:repeat(6,1fr);gap:3px;align-items:end;height:72px}
.fpl-tip .wk{display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%}
.fpl-tip .wk i{display:block;width:100%;background:#7FB89A;border-radius:3px 3px 0 0;min-height:2px}
.fpl-tip .wk:first-child i{background:GREEN}
.fpl-tip .wk b{font-size:.7rem;margin-bottom:1px}
.fpl-tip .opp{display:grid;grid-template-columns:repeat(6,1fr);gap:3px;font-size:.6rem;color:SLATE;
  text-align:center;margin-top:2px;line-height:1.15}
.fpl-tip .src{font-size:.72rem;color:SLATE;margin:8px 0 2px}
.fpl-tip .parts{margin:0;padding:0;list-style:none;font-size:.8rem}
.fpl-tip .parts li{display:flex;justify-content:space-between;border-top:1px solid #E6ECE9;padding:2px 0}
.fpl-tip .news{margin-top:8px;font-size:.75rem;background:#FCEBD7;border-radius:6px;padding:4px 6px}
.fpl-tip .more{margin-top:8px;font-size:.75rem;color:GREEN;font-weight:600}
@media (max-width:560px){.fpl-head{flex-wrap:wrap;align-items:flex-start}}
@media (prefers-reduced-motion:reduce){.fpl-tip,.fpl-card img.ph{transition:none}}
"""
for _name, _value in {"INK": INK, "GREEN": GREEN, "AMBER": AMBER, "RED": RED, "SLATE": SLATE}.items():
    CSS = CSS.replace(_name, _value)

JS = """
export default function(component) {
  const { data, setTriggerValue, parentElement } = component;
  let root = parentElement.querySelector('.fpl-root');
  if (!root) {
    root = document.createElement('div');
    root.className = 'fpl-root';
    parentElement.appendChild(root);
  }
  root.innerHTML = data;
  root.querySelectorAll('img[data-fallback]').forEach((img) => {
    img.addEventListener('error', () => {
      if (img.src !== img.dataset.fallback) img.src = img.dataset.fallback;
    }, { once: true });
  });
  root.querySelectorAll('[data-code]').forEach((el) => {
    const open = () => setTriggerValue('clicked', el.dataset.code);
    el.addEventListener('click', open);
    el.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); }
    });
  });
}
"""

_PITCH = st.components.v2.component("fpl_pitch", css=CSS, js=JS)

LINES = (
    '<div class="fpl-line" style="inset:10px;border-radius:6px"></div>'
    '<div class="fpl-line" style="left:10px;right:10px;top:50%;border-width:2px 0 0"></div>'
    '<div class="fpl-line" style="left:50%;top:50%;width:110px;height:110px;margin:-55px 0 0 -55px;border-radius:50%"></div>'
    '<div class="fpl-line" style="left:28%;right:28%;top:10px;height:13%;border-top:0"></div>'
    '<div class="fpl-line" style="left:40%;right:40%;top:10px;height:5%;border-top:0"></div>'
    '<div class="fpl-line" style="left:28%;right:28%;bottom:10px;height:13%;border-bottom:0"></div>'
    '<div class="fpl-line" style="left:40%;right:40%;bottom:10px;height:5%;border-bottom:0"></div>'
)


VALUE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*(xP|pts)\s*$")


def value_of(sub: str) -> tuple[float, str] | None:
    """ "5.3 xP|IPS (A)" -> (5.3, "xP"); "6 pts|came on" -> (6.0, "pts"); anything else -> None."""
    m = VALUE.match(sub.split("|")[0]) if sub else None
    return (float(m.group(1)), m.group(2)) if m else None


def tier(x: float) -> int:
    """Colour step for a predicted score, like a heat map: 6+ bright, 4+ light, 2.5+ white, below grey."""
    return 3 if x >= 6 else 2 if x >= 4 else 1 if x >= 2.5 else 0


def sub_lines(sub: str) -> list[str]:
    """ "5.3 xP|IPS (A)" -> a points bar (dashed = prediction) and a plain second line."""
    parts = [escape(x) for x in sub.split("|")] if sub else [""]
    v = value_of(sub)
    if v is None:
        return [f'<div class="fpl-sub"><b>{parts[0]}</b></div>'] + [f'<div class="fpl-sub">{x}</div>' for x in parts[1:]]
    x, kind = v
    bar = (f'<div class="fpl-pts xp t{tier(x)}" title="Predicted points (a forecast)"><b>{x:.1f}</b><span>xP</span></div>'
           if kind == "xP" else f'<div class="fpl-pts" title="Points scored"><b>{x:.0f}</b><span>pts</span></div>')
    return [bar] + [f'<div class="fpl-sub">{x}</div>' for x in parts[1:]]


def hover_card(r: pd.Series, outlook: dict | None) -> str:
    """What appears on hover: who, price, ownership, the 6-week outlook, this week's biggest parts."""
    owned = pd.to_numeric(r.get("selected_by_percent"), errors="coerce")
    facts = [("Price", f"£{r['price']:.1f}m"), ("Owned", f"{owned:.1f}%" if pd.notna(owned) else "–")]
    body = ""
    if outlook:
        facts.append(("Plays", f"{outlook['p_play']:.0%}"))
        weeks = outlook["weeks"][:6]
        scale = max(8.0, max(x for _, x, _ in weeks))
        body += '<div class="weeks">' + "".join(
            f'<div class="wk"><b>{x:.1f}</b><i style="height:{max(2, 50 * x / scale):.0f}px"></i></div>'
            for _, x, _ in weeks) + "</div>"
        body += '<div class="opp">' + "".join(f"<span>GW{g}<br>{escape(o)}</span>" for g, _, o in weeks) + "</div>"
        if outlook["top"]:
            body += (f'<div class="src">Where GW{weeks[0][0]}\'s points come from</div><ul class="parts">'
                     + "".join(f"<li><span>{escape(n)}</span><b>{v:.1f}</b></li>" for n, v in outlook["top"])
                     + "</ul>")
    tiles = "".join(f"<div><span>{k}</span><b>{v}</b></div>" for k, v in facts)
    news = f'<div class="news">{escape(str(r["news"]))}</div>' if r.get("news") else ""
    return (f'<div class="fpl-tip" role="tooltip"><h4>{escape(r["web_name"])}</h4>'
            f'<div class="who">{escape(r["position"])}, {escape(str(r["club"]))}</div>'
            f'<div class="facts">{tiles}</div>{body}{news}'
            '<div class="more">Click for the full breakdown</div></div>')


def card(code: int, info: pd.DataFrame, sub: str = "", captain: bool = False, new: bool = False,
         outlook: dict | None = None) -> str:
    r = info.loc[code]
    team = int(r["team_code"])
    shirt = SHIRT.format(team=team, gk="_1" if r["position"] == "GK" else "")
    chance = r.get("chance_of_playing_next_round")
    flag = ""
    if pd.notna(chance) and chance < 100:
        flag = f'<div class="fpl-badge fpl-flag{" out" if chance <= 25 else ""}" aria-label="injury doubt">!</div>'
    name = escape(r["web_name"])
    return (
        f'<div class="fpl-card{" fpl-new" if new else ""}" data-code="{int(code)}" tabindex="0" role="button" '
        f'aria-label="{name}: show details">'
        f'<img class="ph" src="{PHOTO.format(code=int(code))}" data-fallback="{shirt}" alt="">'
        f'<img class="fpl-club" src="{BADGE.format(team=team)}" alt="">'
        + ('<div class="fpl-badge fpl-c">C</div>' if captain else "")
        + ('<div class="fpl-in">IN</div>' if new else flag)
        + f'<div class="fpl-name">{name}</div>'
        + "".join(sub_lines(sub))
        + hover_card(r, outlook) + "</div>")


def _mount(html: str, key: str) -> int | None:
    """Show the HTML; if a player was just clicked, open his details and return his code."""
    result = _PITCH(data=html, key=key, on_clicked_change=lambda: None)
    clicked = getattr(result, "clicked", None)
    if clicked:
        from player_view import player_dialog
        player_dialog(int(clicked))
        return int(clicked)
    return None


def scoreboard(starters, captain, sub: dict, predicted: float | None, scored: float | None) -> str:
    """The big number over the team: points scored if given, else the predicted total
    (the XI's xP with the captain's counted twice, unless the page passes its own)."""
    if scored is not None:
        return (f'<div class="fpl-score"><div class="num">{scored:.0f}</div>'
                '<div class="lbl">points<br>scored</div></div>')
    if predicted is None:
        values = [value_of(sub.get(p, "")) for p in starters]
        if not values or any(v is None or v[1] != "xP" for v in values):
            return ""
        predicted = sum(v[0] for v in values) + (value_of(sub[captain])[0] if captain in starters else 0)
    return (f'<div class="fpl-score pred" title="A forecast, not a result"><div class="num">{predicted:.1f}</div>'
            '<div class="lbl">predicted points<small>a forecast, not a result</small></div></div>')


LEGEND = ('<div class="fpl-legend"><span><i></i><b>xP</b> = predicted points: the average the model expects '
          'over all the ways the match could go. Real scores are lumpy and often land well above or below.</span>'
          '</div>')


def pitch(starters, bench, captain, info: pd.DataFrame, sub: dict | None = None, new: set | None = None,
          title: str = "", subtitle: str = "", key: str = "pitch", predicted: float | None = None,
          scored: float | None = None) -> int | None:
    """The XI by position rows, then the bench in the order given."""
    return _mount(pitch_html(starters, bench, captain, info, sub, new, title, subtitle, predicted, scored,
                             outlook=player_outlook()), key)


def pitch_html(starters, bench, captain, info: pd.DataFrame, sub: dict | None = None, new: set | None = None,
               title: str = "", subtitle: str = "", predicted: float | None = None, scored: float | None = None,
               outlook: dict | None = None, notes: bool = True) -> str:
    """The pitch as HTML (style: CSS). The website mounts it; the content agent
    screenshots it for the AI's-team post (src/content_pitch.py), without the
    notes under it (the xP legend and the hover hint)."""
    sub, new, outlook = sub or {}, new or set(), outlook or {}
    pos = info["position"]
    rows = "".join(
        f'<div class="fpl-row{" top" if k == 0 else ""}">'
        + "".join(card(p, info, sub.get(p, ""), p == captain, p in new, outlook.get(int(p)))
                  for p in starters if pos[p] == row) + "</div>"
        for k, row in enumerate(ROWS))
    bench_html = "".join(card(p, info, sub.get(p, ""), False, p in new, outlook.get(int(p))) for p in bench)
    head, board = "", scoreboard(starters, captain, sub, predicted, scored)
    if title or subtitle or board:
        head = (f'<div class="fpl-head"><div><h3>{escape(title)}</h3>'
                + (f"<p>{escape(subtitle)}</p>" if subtitle else "") + f"</div>{board}</div>")
    shows_xp = any((v := value_of(x)) and v[1] == "xP" for x in sub.values())
    return (f'<div class="fpl-wrap">{head}<div class="fpl-pitch">{LINES}{rows}</div>'
            + (f'<div class="fpl-bench"><div class="fpl-bench-label">Bench</div>'
               f'<div class="fpl-row">{bench_html}</div></div>' if bench else "")
            + (LEGEND if shows_xp and notes else "")
            + ('<p class="fpl-hint">Hover over a player to see his next six gameweeks. Click or tap him for '
               'the full breakdown.</p>' if notes else "") + "</div>")


def strip(codes, info: pd.DataFrame, sub: dict, captain=None, key: str = "strip") -> int | None:
    """One row of cards on a short stretch of pitch (e.g. captain picks)."""
    outlook = player_outlook()
    cards = "".join(card(p, info, sub.get(p, ""), p == captain, False, outlook.get(int(p))) for p in codes)
    html = (f'<div class="fpl-wrap"><div class="fpl-pitch" style="padding:14px 6px 6px">'
            f'<div class="fpl-row top">{cards}</div></div>'
            + (LEGEND if any((v := value_of(x)) and v[1] == "xP" for x in sub.values()) else "") + "</div>")
    return _mount(html, key)
