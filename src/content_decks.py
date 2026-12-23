"""Which slides a post has: a PostSpec and the tables it came from -> a deck.

Run nothing here directly; src/content_run.py calls `deck_for`, and
content_slides.py draws the result.

A deck is plain data: {"id": "gw17-captain", "slides": [{"type", "title", ...}]}.
It travels on the spec (PostSpec.deck), so a post that waits for approval is
drawn later from exactly the numbers its issue showed. The players always come
from the spec's own rows or the model team's decision, never picked again here,
so the slides, the caption and the number checker talk about the same players.

3-5 slides each. A team post shows the whole squad on slide 1 instead of one
slide per starter.
"""
from __future__ import annotations

import pandas as pd

from content_posts import HORIZON, PostSpec

SITE = "fplengine.streamlit.app"
NOTE = "Predictions, not guarantees. Not affiliated with the Premier League."
UNIT = f"next {HORIZON} GWs"
ORDER = ["avoid", "targets", "captain", "ai_team", "results"]      # the week's posts, as they go out
STYLE_NAMES = ["stripes", "checks", "sash", "halves", "night"]     # content_slides.STYLES
MAX_HOOK_TITLE = 32          # a longer hook doesn't fit a cover in big type


def style_number(slot: str, gw: int) -> int:
    """Which of the five styles a post gets. The week's five posts all differ, and next
    week each kind of post moves on by one, so "captain" looks the same again only after
    five gameweeks. In Instagram's three-wide grid no post touches its own style, beside
    or above."""
    return (ORDER.index(slot) + gw) % len(STYLE_NAMES)


# Cover titles, one per style, so the words rotate with the look. {n} players, {gw}.
TEAM_TITLES = [["The AI's team", "Gameweek {gw}"], ["This is the", "GW{gw} team"], ["Locked in", "for GW{gw}"],
               ["GW{gw}: the AI", "has picked"], ["The AI's", "GW{gw} squad"]]
RESULT_TITLES = ["The AI scored {pts}", "{pts} points in GW{gw}", "GW{gw}: {pts} points", "The AI got {pts}", "GW{gw} score: {pts}"]
AVOID_TITLES = ["Don't buy these {n}", "Leave these {n} alone", "{n} popular traps", "Think twice on these {n}", "Popular. Not for us."]
AVOID_ONE = "Don't buy him"
CAPTAIN_TITLES = ["GW{gw} captain?", "GW{gw} armband", "Captain in GW{gw}", "GW{gw}: who leads?", "The GW{gw} captain"]
ARMBAND_TITLES = [["Why he gets", "the armband"], ["The captain", "vote"], ["Armband:", "the numbers"], ["Captain,", "by the numbers"],
                  ["Who wears", "the armband"]]
TARGET_TITLES = [["The model's", "top buys"], ["GW{gw}", "buy list"], ["One buy per", "position"], ["Bring in one", "of these"],
                 ["Who to buy", "in GW{gw}"]]
END_TITLES = ["Now do yours", "Your team next", "Your move", "Plan your own", "What about you?"]


def fill(title, **kw):
    return [t.format(**kw) for t in title] if isinstance(title, list) else [title.format(**kw)]


def shown(values, at_least: int = 1) -> list[str]:
    """Numbers as text, with a second decimal only when one would show a false tie."""
    values = [float(v) for v in values]
    one = [f"{v:.{at_least}f}" for v in values]
    return one if len(set(one)) == len(one) else [f"{v:.2f}" for v in values]


def player(code: int, value: str, tbl: pd.DataFrame, names: dict | None = None, **extra) -> dict:
    """A player as the slides need him. One who left the league is only in `names`."""
    code = int(code)
    known = code in tbl.index
    cell = lambda col, default: str(tbl.loc[code, col]) if known else default     # noqa: E731
    return {"code": code, "name": cell("name", str((names or {}).get(code, code))), "club": cell("club", ""),
            "pos": cell("position", "MID"), "value": value, **extra}


def end_slide(k: int, body: str = "") -> dict:
    return {"type": "end", "theme": "ink", "title": [END_TITLES[k]], "action": "Link in bio", "foot": f"{SITE}. {NOTE}",
            "body": body or f"Enter your FPL team ID and get a transfer plan for the next {HORIZON} gameweeks. "
                            "Free, no login."}


def team_deck(spec: PostSpec, tbl: pd.DataFrame, decision: dict, names: dict | None = None) -> list[dict]:
    """The squad on its pitch, each transfer (up to 3), why this captain, end."""
    xp = {int(k): float(v) for k, v in decision["xp"].items()}
    horizon = {int(k): float(v) for k, v in decision.get("xp_horizon", {}).items()}
    k = style_number(spec.slot, spec.gw)
    captain, wildcard = int(decision["captain"]), bool(decision.get("wildcard"))
    moves = [] if wildcard else [(int(s), int(b)) for s, b in zip(decision["sells"], decision["buys"])]
    new = {b for _, b in moves}
    this_week = tbl.attrs.get("gw", spec.gw) == spec.gw      # tbl's fixtures are the next gameweek's

    def card(code, fixture=False):
        code = int(code)
        p = player(code, f"{xp.get(code, 0.0):.1f}", tbl, names, captain=code == captain, new=code in new,
                   hot=xp.get(code, 0.0) >= 5)
        if fixture and this_week and code in tbl.index:
            p["note"] = str(tbl.loc[code, "fixture"])
        return p

    slides = [{"type": "squad", "title": fill(TEAM_TITLES[k], gw=spec.gw), "score": f"{spec.extra['expected']:.1f}",
               "score_label": "predicted", "players": [card(c, True) for c in decision["starters"]],
               "bench": [card(c) for c in decision.get("bench", [])]}]
    for i, (s, b) in enumerate(moves[:3], 1):
        if s not in horizon or b not in horizon:
            continue
        slides.append({"type": "swap", "title": ["The one change"] if len(moves) == 1 else [f"Transfer {i} of {len(moves)}"],
                       "sub": f"Predicted points over the next {HORIZON} gameweeks: {horizon[b] - horizon[s]:+.1f}.",
                       "out": player(s, f"{horizon[s]:.1f}", tbl, names, unit=UNIT),
                       "in": player(b, f"{horizon[b]:.1f}", tbl, names, unit=UNIT), "foot": NOTE})
    top = sorted(map(int, decision["starters"]), key=lambda c: (c != captain, -xp.get(c, 0.0)))[:3]
    values = shown(xp.get(c, 0.0) for c in top)
    slides.append({"type": "rank", "theme": "armband", "title": ARMBAND_TITLES[k], "foot": NOTE,
                   "players": [player(c, v, tbl, names, note=f"Predicted points, gameweek {spec.gw}")
                               for c, v in zip(top, values)]})
    return slides + [end_slide(k)]


def results_deck(spec: PostSpec, tbl: pd.DataFrame, gw_row: dict, picks: pd.DataFrame, creators: list[dict],
                 names: dict | None = None) -> list[dict]:
    """The squad with real points, the AI against the average (and creators), who delivered, end."""
    k = style_number(spec.slot, spec.gw)
    pts, avg = int(gw_row["points"]), int(gw_row["fpl_average"])
    picks = picks[(picks["gw"] == spec.gw) & picks["role"].isin(["XI", "bench"])].sort_values("slot")
    doubled = gw_row.get("captain_played")                   # the vice-captain when the captain didn't play
    doubled = int(doubled) if pd.notna(doubled) else None

    def card(r):
        code = int(r["player_code"])
        got = 0 if pd.isna(r["points"]) else int(r["points"])
        got *= 2 if code == doubled else 1
        return player(code, str(got), tbl, names, captain=code == doubled, hot=got >= 10)
    xi = [card(r) for r in picks[picks["role"] == "XI"].to_dict("records")]
    bench = [card(r) for r in picks[picks["role"] == "bench"].to_dict("records")]
    sub = f"Gameweek {spec.gw}, real points. The average manager got {avg}."
    if sum(int(p["value"]) for p in xi) != pts:
        sub += " Score includes auto-subs and hits."
    slides = [{"type": "squad", "title": fill(RESULT_TITLES[k], pts=pts, gw=spec.gw), "sub": sub, "players": xi, "bench": bench}]

    rows = [{"label": "The AI", "value": pts, "us": True}, {"label": "Average manager", "value": avg}]
    if creators:
        rows += [{"label": c["name"], "value": int(c["points"])} for c in creators[:2]]
    elif pd.notna(gw_row.get("fpl_highest")):
        rows.append({"label": "Best score in the world", "value": int(gw_row["fpl_highest"])})
    gap = pts - avg
    title = (["Level with", "the average"] if gap == 0 else
             [f"{abs(gap)} point{'s' if abs(gap) != 1 else ''}", "above average" if gap > 0 else "below average"])
    record = next((r for r in spec.rows if r.value.endswith(" weeks")), None)
    foot = "Every team is posted before the deadline."
    if record:
        foot += f" The model ranked players better than FPL's own prediction in {record.value.replace('/', ' of ')}."
    slides.append({"type": "versus", "theme": "ink", "title": title, "rows": rows, "foot": foot})

    best = sorted(xi, key=lambda p: -int(p["value"]))[:3]
    if len(best) == 3:
        slides.append({"type": "lineup", "title": ["Who delivered"], "players": [best[1], best[0], best[2]],   # the top one in the middle
                       "foot": "Captain's points count twice." if any(p["captain"] for p in best) else ""})
    return slides + [end_slide(k, "The AI posts its full team before every deadline. "
                                                    "Get a plan for your own team too, free.")]


def avoid_deck(spec: PostSpec, tbl: pd.DataFrame) -> list[dict]:
    """The popular players side by side, then each against the model's pick, end."""
    n, k = len(spec.rows), style_number(spec.slot, spec.gw)
    slides = [{"type": "lineup", "theme": "card", "title": fill(AVOID_TITLES[k] if n > 1 else AVOID_ONE, n=n),
               "sub": f"Popular for gameweek {spec.gw}. The model disagrees.",
               "players": [player(r.photo, f"{tbl.loc[r.photo, 'owned']:.0f}% own", tbl) for r in spec.rows]}]
    for r in spec.rows:
        side = lambda c: player(c, f"{tbl.loc[c, 'xp6']:.1f}", tbl, unit=UNIT,                   # noqa: E731
                                facts=[f"£{tbl.loc[c, 'price']:.1f}m", f"{tbl.loc[c, 'owned']:.0f}% own him"])
        out, pick = side(r.photo), side(r.vs_photo)
        facts = [str(tbl.loc[r.photo, "news"])] if tbl.loc[r.photo, "status"] == "d" and tbl.loc[r.photo, "news"] else []
        out["facts"] += facts
        slides.append({"type": "swap", "theme": "card", "title": [f"{out['name']} or", f"{pick['name']}?"],
                       "out": out, "in": pick, "out_label": "Popular", "in_label": "Model's pick", "foot": NOTE})
    return slides + [end_slide(k)]


def captain_deck(spec: PostSpec, tbl: pd.DataFrame) -> list[dict]:
    """The top predictions ranked, end. The title names the most-owned player when he isn't first."""
    codes, k = [r.photo for r in spec.rows], style_number(spec.slot, spec.gw)
    crowd = tbl["owned"].idxmax()
    lead = "Who gets it?" if crowd == codes[0] else f"Not {tbl.loc[crowd, 'name']}"
    return [{"type": "rank", "theme": "armband", "title": fill(CAPTAIN_TITLES[k], gw=spec.gw) + [lead],
             "foot": f"Predicted points, not guarantees. {SITE}",
             "players": [player(c, v, tbl, note=f"{tbl.loc[c, 'fixture']}, {tbl.loc[c, 'owned']:.0f}% own him")
                         for c, v in zip(codes, shown(tbl.loc[codes, "xp_gw"]))]}, end_slide(k)]


def targets_deck(spec: PostSpec, tbl: pd.DataFrame) -> list[dict]:
    """One player per position, then their predicted points ranked, end."""
    codes, k = [r.photo for r in spec.rows], style_number(spec.slot, spec.gw)
    ranked = sorted(codes, key=lambda c: -tbl.loc[c, "xp6"])
    return [{"type": "lineup", "title": fill(TARGET_TITLES[k], gw=spec.gw), "sub": f"One for each position, from gameweek {spec.gw}.",
             "players": [player(c, str(tbl.loc[c, "position"]), tbl) for c in codes]},
            {"type": "rank", "theme": "armband", "title": [f"Next {HORIZON}", "gameweeks"],
             "foot": f"Predicted points, not guarantees. {SITE}",
             "players": [player(c, v, tbl, note=f"£{tbl.loc[c, 'price']:.1f}m, next: {tbl.loc[c, 'fixture']}")
                         for c, v in zip(ranked, shown(tbl.loc[ranked, "xp6"]))]}, end_slide(k)]


def deck_for(spec: PostSpec, tbl: pd.DataFrame, decision: dict | None = None, gw_row: dict | None = None,
             picks: pd.DataFrame | None = None, creators: list[dict] | None = None, names: dict | None = None) -> dict:
    slides = {"ai_team": lambda: team_deck(spec, tbl, decision, names),
              "results": lambda: results_deck(spec, tbl, gw_row, picks, creators or [], names),
              "avoid": lambda: avoid_deck(spec, tbl),
              "captain": lambda: captain_deck(spec, tbl),
              "targets": lambda: targets_deck(spec, tbl)}[spec.slot]()
    return {"id": spec.post_id, "style": STYLE_NAMES[style_number(spec.slot, spec.gw)], "slides": slides}


def with_hook(deck: dict, hook: str, default_hook: str) -> dict:
    """The deck with the writer's hook as its cover title. Only for covers that are a
    headline over players, only a hook the writer wrote (the template's says the same
    as the cover already does), and only if it's short enough for big type."""
    cover = deck["slides"][0]
    if cover["type"] != "lineup" or hook == default_hook or len(hook) > MAX_HOOK_TITLE:
        return deck
    return {**deck, "slides": [{**cover, "title": [hook]}, *deck["slides"][1:]]}
