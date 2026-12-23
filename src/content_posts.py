"""What each social post says, as numbers: the engine's tables -> a PostSpec.

Run nothing here directly; src/content_run.py calls these.

Why this file holds only numbers: the words around them are written later
(content_script.py, possibly by Claude), and a writer can get a number wrong.
So every number a post may show is decided here, from tested tables, and
recorded in `spec.numbers`. The script checker rejects any script that says a
number or a name this file didn't put in the spec.

The weekly slots copy the calendar that works for the biggest FPL TikTok
accounts (docs/social/research.md): avoid these popular players, transfer
targets, best captain, the AI's team, and last week's results.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import pandas as pd

HORIZON = 6                      # gameweeks summed for "over the next 6"
TAGS = ["#fpl", "#fantasypremierleague", "#fpltips", "#fplcommunity"]
POSITIONS = ["DEF", "MID", "FWD", "GK"]   # order shown in transfer targets


@dataclass
class Row:
    """One player (or one line) on a card: big name, small club, big value, small detail."""
    name: str
    club: str
    value: str
    detail: str = ""
    tag: str = ""                # the small label above the name ("CAPTAIN"); "#1", "#2"... when empty
    photo: int | None = None     # player_code of the player shown (his photo on the slide)
    vs_photo: int | None = None  # a second player in a small circle: the better pick, or who was sold
    vs_label: str = ""           # under that circle ("HILL · £5.8m")
    vs_value: str = ""           # and his number ("27.5 pts")
    rank: float = 0.0            # higher stays when a platform takes fewer slides (see content_render.rows_for)


@dataclass
class PostSpec:
    slot: str                    # avoid | targets | captain | ai_team | results
    gw: int
    title: str                   # the video's title, in the format that works: "... For FPL GW15🚨"
    hook: str                    # the first card's big line
    rows: list[Row]
    numbers: list[float]         # every number the post may say (as displayed)
    names: list[str]             # every name / club the post may say
    names_creator: bool = False  # names a real FPL creator -> needs approval at first
    extra: dict = field(default_factory=dict)
    deck: dict | None = None     # the slides, as data (content_decks.py); None draws the old Pillow slides

    @property
    def post_id(self) -> str:
        return f"gw{self.gw}-{self.slot}"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "PostSpec":
        return cls(**{**d, "rows": [Row(**r) for r in d["rows"]]})


def hashtags(gw: int, platform: str) -> list[str]:
    """#fpl alone is shared with a Vietnamese esports team on TikTok, so it always
    travels with FPL-only tags, plus the gameweek tag people search."""
    tags = TAGS + [f"#gw{gw}"]
    return tags + ["#fpltok"] if platform == "tiktok" else tags


def player_table(xpc: pd.DataFrame, players: pd.DataFrame, teams: pd.DataFrame,
                 prices: pd.DataFrame) -> pd.DataFrame:
    """One row per player: name, club, position, price (£m), owned (%), xp_gw (next
    gameweek), xp6 (next 6 summed), p_play (his chance of playing the next one, 1 if
    the table doesn't say), fixture ("BBB (H)", "no match" in a blank), status
    (FPL's a/d/i/s/u) and news.

    The next gameweek is the first one in xpc (xp_components holds the coming 6)."""
    gw = int(xpc["gw"].min())
    season = xpc["season"].iloc[0]
    clubs = teams[teams["season"] == season].set_index("team_code")["team_short"]
    names = players[players["season"] == season].drop_duplicates("player_code").set_index("player_code")["web_name"]
    window = xpc[xpc["gw"].between(gw, gw + HORIZON - 1)]
    first = xpc[xpc["gw"] == gw].set_index("player_code")

    def label(opp, home):
        opp, home = list(opp), list(home)
        return " + ".join(f"{clubs.get(o, o)} ({'H' if h else 'A'})" for o, h in zip(opp, home)) or "no match"

    out = pd.DataFrame({
        "position": first["position"],
        "club": first["team_code"].map(clubs),
        "xp_gw": first["xp"],
        "p_play": first["p_play"].astype(float) if "p_play" in first else 1.0,
        "xp6": window.groupby("player_code")["xp"].sum(),
        "fixture": [label(o, h) for o, h in zip(first["opponent"], first["home"])],
    })
    pr = prices.set_index("player_code")
    for col, default in (("status", "a"), ("news", "")):
        if col not in pr:
            pr[col] = default
    out = out.join(names.rename("name"), how="inner").join(
        pr[["now_cost", "selected_by_percent", "status", "news"]], how="inner")
    out["news"] = out["news"].fillna("")
    out["price"] = out.pop("now_cost") / 10
    out["owned"] = pd.to_numeric(out.pop("selected_by_percent"), errors="coerce").fillna(0.0)
    out.attrs["gw"] = gw
    return out


def _r1(x: float) -> float:
    return round(float(x), 1)


def better_alternatives(tbl: pd.DataFrame, min_owned: float = 15.0, min_gap: float = 2.0,
                        price_slack: float = 0.5) -> pd.DataFrame:
    """Popular players the model rates well below a similar-priced alternative.

    For each player owned by >= min_owned % (available or doubtful), find the
    best-predicted *available* player at the same position who costs at most
    price_slack (£m) more. Keep the pair when that alternative is predicted
    >= min_gap more over the next 6 gameweeks. One row per popular player,
    indexed by his player_code: alt_code (the alternative) and gap, biggest
    gap first. Shared by the "avoid" post and the website's Picks page.

    The gap is over 6 gameweeks, so one bad fixture doesn't make a player
    "avoid". Injured, suspended and unavailable players are left out on both
    sides: everyone already knows to avoid them, and nobody should buy one."""
    rows = []
    fit = tbl[(tbl["owned"] >= min_owned) & tbl["status"].isin(["a", "d"])]
    available = tbl[tbl["status"] == "a"]
    for code, p in fit.iterrows():
        alts = available[(available["position"] == p["position"]) & (available.index != code)
                         & (available["price"] <= p["price"] + price_slack)]
        if alts.empty:
            continue
        best = alts["xp6"].idxmax()
        gap = alts.at[best, "xp6"] - p["xp6"]
        if gap >= min_gap:
            rows.append({"player_code": code, "alt_code": best, "gap": gap})
    out = pd.DataFrame(rows, columns=["player_code", "alt_code", "gap"]).set_index("player_code")
    return out.sort_values("gap", ascending=False, kind="stable")


def likely_returning(tbl: pd.DataFrame, max_play: float = 0.4) -> pd.Series:
    """Players FPL calls fit (status a) whom the model gives under max_play to play.
    For a popular player that usually means he's just back from an injury and the
    model still sees the weeks he missed, so "avoid him" would be wrong (João Pedro,
    GW17: 24% owned, 20% to play, 2.0 points over 6 gameweeks)."""
    return (tbl["status"] == "a") & (tbl["p_play"] < max_play)


def avoid_popular(tbl: pd.DataFrame, min_owned: float = 15.0, n: int = 3,
                  min_gap: float = 2.0, price_slack: float = 0.5) -> PostSpec | None:
    """The n biggest better_alternatives gaps, as a post: popular players the
    model rates well below someone at the same position who costs no more than
    £0.5m extra. Doubtful ones show FPL's news. Players who look like they're just
    back from injury are left out (likely_returning). None when nobody qualifies (the
    slot is skipped)."""
    gw = tbl.attrs["gw"]
    better = better_alternatives(tbl, min_owned, min_gap, price_slack)
    back = likely_returning(tbl).reindex(better.index)
    for code in better.index[back]:
        print(f"  avoid: left out {tbl.loc[code, 'name']} (fit, but only {tbl.loc[code, 'p_play']:.0%} to play: just back?)")
    better = better[~back].head(n)
    if better.empty:
        return None
    picks = [(r.gap, tbl.loc[r.Index], tbl.loc[r.alt_code]) for r in better.itertuples()]
    rows, numbers, names = [], [], []
    for _, p, b in picks:
        news = f"{p['news']} · " if p["status"] == "d" and p["news"] else ""
        rows.append(Row(p["name"], p["club"], f"{p['xp6']:.1f} pts",
                        f"{news}{p['owned']:.0f}% own him · {b['name']} (£{b['price']:.1f}m): {b['xp6']:.1f}",
                        photo=int(p.name), vs_photo=int(b.name), vs_label=f"{b['name']} · £{b['price']:.1f}m",
                        vs_value=f"{b['xp6']:.1f} pts"))
        numbers += [_r1(p["xp6"]), float(round(p["owned"])), _r1(b["price"]), _r1(b["xp6"])]
        names += [p["name"], p["club"], b["name"], b["club"]]
    return PostSpec("avoid", gw, f"Avoid These Popular Players For FPL GW{gw}🚨",
                    f"Don't buy these {len(rows)} for GW{gw}", rows, numbers + [gw, len(rows), HORIZON], names,
                    extra={"basis": f"predicted points over GW{gw}-{gw + HORIZON - 1}"})


def transfer_targets(tbl: pd.DataFrame) -> PostSpec:
    """The highest predicted total over the next 6 gameweeks at each position."""
    gw = tbl.attrs["gw"]
    rows, numbers, names = [], [], []
    for pos in POSITIONS:
        group = tbl[tbl["position"] == pos]
        if group.empty:
            continue
        p = group.loc[group["xp6"].idxmax()]
        rows.append(Row(p["name"], p["club"], f"{p['xp6']:.1f} pts", f"{pos} · £{p['price']:.1f}m · next: {p['fixture']}",
                        photo=int(p.name)))
        numbers += [_r1(p["xp6"]), _r1(p["price"])]
        names += [p["name"], p["club"], *_clubs_in(p["fixture"])]
    return PostSpec("targets", gw, f"Transfer Targets For FPL GW{gw}🚨",
                    f"The model's top buy at every position", rows, numbers + [gw, HORIZON], names,
                    extra={"basis": f"predicted points over GW{gw}-{gw + HORIZON - 1}"})


def best_captain(tbl: pd.DataFrame, n: int = 3) -> PostSpec:
    """The n highest predicted points for the next gameweek alone."""
    gw = tbl.attrs["gw"]
    top = tbl.sort_values("xp_gw", ascending=False).head(n)
    rows = [Row(p["name"], p["club"], f"{p['xp_gw']:.1f} pts", f"vs {p['fixture']} · {p['owned']:.0f}% own him",
                photo=int(code)) for code, p in top.iterrows()]
    numbers = [_r1(x) for x in top["xp_gw"]] + [float(round(x)) for x in top["owned"]]
    names = list(top["name"]) + list(top["club"]) + [c for f in top["fixture"] for c in _clubs_in(f)]
    return PostSpec("captain", gw, f"The Best Captain For FPL GW{gw}🚨",
                    f"Who gets the armband in GW{gw}?", rows, numbers + [gw, n], names)


def ai_team(decision: dict, tbl: pd.DataFrame) -> PostSpec:
    """The model team this week (from data/model_team/gwNN.json): every starter,
    in team-sheet order (GK, DEF, MID, FWD), each with this gameweek's predicted
    points. A player bought this week says who he replaced and the gain over the
    planning horizon; a buy who starts on the bench comes after the XI.

    `rank` on each row is what stays when a platform takes fewer slides
    (an Instagram carousel holds 10): the captain, then the transfers, then the
    highest predictions."""
    gw = int(decision["gw"])
    xp = {int(k): v for k, v in decision["xp"].items()}
    horizon = {int(k): v for k, v in decision.get("xp_horizon", {}).items()}
    expected = sum(xp[s] for s in decision["starters"]) + xp[decision["captain"]]
    cell = lambda c, col: tbl.loc[c, col] if c in tbl.index else ""     # noqa: E731
    name = lambda c: cell(c, "name") or str(c)                           # noqa: E731
    wildcard = bool(decision.get("wildcard"))
    replaced = {} if wildcard else {int(b): int(s) for s, b in zip(decision["sells"], decision["buys"])}
    order = {p: k for k, p in enumerate(["GK", "DEF", "MID", "FWD"])}
    starters = sorted(map(int, decision["starters"]), key=lambda c: order.get(cell(c, "position"), 4))
    bench_buys = [b for b in replaced if b not in starters]
    captain = int(decision["captain"])
    rows, numbers, names = [], [_r1(expected)], []
    for c in starters + bench_buys:
        fixture = cell(c, "fixture")
        detail, tag, rank, vs = (f"vs {fixture}" if fixture else ""), "IN THE XI", xp.get(c, 0.0), None
        if c in replaced:
            vs = replaced[c]
            gain = horizon.get(c, 0) - horizon.get(vs, 0)
            detail = f"In for {name(vs)} · {gain:+.1f} pts over {HORIZON} GWs"
            tag = "TRANSFER IN" if c in starters else "TRANSFER IN · BENCH"
            rank = 100 + gain
            numbers.append(_r1(gain))
            names += [name(vs), cell(vs, "club")]
        if c == captain:
            tag, rank = "CAPTAIN", 1000.0
        rows.append(Row(name(c), cell(c, "club"), f"{xp.get(c, 0.0):.1f} pts", detail, tag=tag, photo=c,
                        vs_photo=vs, vs_label=f"OUT: {name(vs)}" if vs else "", rank=rank))
        numbers.append(_r1(xp.get(c, 0.0)))
        names += [name(c), cell(c, "club"), *_clubs_in(fixture)]
    hook = (f"An AI picked its FPL team for GW{gw}" if wildcard
            else f"The AI made {len(decision['sells'])} transfer{'s' if len(decision['sells']) != 1 else ''} for GW{gw}")
    hits = int(decision.get("hits", 0))
    return PostSpec("ai_team", gw, f"The AI's Team For FPL GW{gw}🚨", hook, rows,
                    numbers + [gw, HORIZON, len(decision["sells"]), hits, 4 * hits], [n for n in names if n],
                    extra={"expected": round(expected, 1), "hits": hits, "wildcard": wildcard,
                           "captain": captain})


def results(gw_row: dict, track: pd.DataFrame, creators: list[dict]) -> PostSpec | None:
    """Last gameweek's receipts: the model team's points against FPL's average and
    any creators' real teams, plus the running record of v1 vs FPL's own prediction.
    None until the gameweek is finished (the slot waits)."""
    if not gw_row.get("finished"):
        return None
    gw, pts, avg = int(gw_row["gw"]), int(gw_row["points"]), int(gw_row["fpl_average"])
    rows = [Row("The AI", "FPL Engine", f"{pts} pts", f"GW{gw}"),
            Row("FPL average", "", f"{avg} pts", f"{pts - avg:+d} for the AI")]
    numbers, names = [pts, avg, pts - avg, gw], ["The AI", "FPL Engine", "FPL"]
    for c in creators:
        rows.append(Row(c["name"], "", f"{int(c['points'])} pts", f"{pts - int(c['points']):+d} for the AI"))
        numbers += [int(c["points"]), pts - int(c["points"])]
        names.append(c["name"])
    if len(track):
        wide = track[track["gw"] <= gw].pivot(index="gw", columns="predictor", values="spearman").dropna(subset=["v1", "ep_next"])
        wins, n = int((wide["v1"] > wide["ep_next"]).sum()), len(wide)
        rows.append(Row("Model vs FPL's own prediction", "", f"{wins}/{n} weeks", "ranked players better"))
        numbers += [wins, n]
    return PostSpec("results", gw, f"The AI Scored {pts} In FPL GW{gw}🚨",
                    f"GW{gw}: the AI scored {pts}", rows, numbers, names, names_creator=bool(creators))


def _clubs_in(fixture: str) -> list[str]:
    """'BBB (H) + CCC (A)' -> ['BBB', 'CCC']."""
    return [part.split(" (")[0] for part in fixture.split(" + ") if "(" in part]
