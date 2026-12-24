"""The slides of a social post: which ones, with which numbers (content_decks),
drawn without cut-off text (content_slides), and never lost to a failure
(content_run.make). Synthetic tables, no network. The drawing tests need a
browser and are skipped without one; the rest always run."""
import json

import pandas as pd
import pytest
from PIL import Image

import content_decks as cd
import content_posts as cp
import content_run as run
import content_slides as sl

POS = ["GK"] * 2 + ["DEF"] * 5 + ["MID"] * 5 + ["FWD"] * 3
CODES = list(range(101, 116))
STARTERS = [101, 103, 104, 105, 106, 107, 108, 109, 110, 113, 114]      # 5-3-2, the widest row
BENCH = [102, 111, 112, 115]


@pytest.fixture
def tbl():
    t = pd.DataFrame({"name": [f"P{c}" for c in CODES], "club": "ARS", "position": POS, "fixture": "MUN (H)",
                      "price": 5.0, "owned": 5.0, "xp_gw": [c - 100.0 for c in CODES],
                      "xp6": [6 * (c - 100.0) for c in CODES], "p_play": 1.0, "status": "a", "news": ""}, index=CODES)
    t.attrs["gw"] = 16
    return t


def decision(**kw):
    xp = {str(c): float(c - 100) for c in CODES}
    return {"gw": 16, "wildcard": False, "buys": [110], "sells": [999], "hits": 0, "captain": 114, "starters": STARTERS,
            "bench": BENCH, "xp": xp, "xp_horizon": {**{k: 6 * v for k, v in xp.items()}, "999": 40.0}, **kw}


def team(tbl, **kw):
    d = decision(**kw)
    spec = cp.ai_team(d, tbl)
    return spec, cd.deck_for(spec, tbl, decision=d, names={999: "Sold"})


def test_team_cover_shows_the_whole_squad(tbl):
    spec, deck = team(tbl)
    cover = deck["slides"][0]
    assert cover["type"] == "squad"
    assert [p["code"] for p in cover["players"]] == STARTERS and [p["code"] for p in cover["bench"]] == BENCH
    assert [p["code"] for p in cover["players"] if p["captain"]] == [114]
    assert [p["code"] for p in cover["players"] if p["new"]] == [110]
    assert float(cover["score"]) == spec.extra["expected"] == sum(c - 100 for c in STARTERS) + 14
    assert cover["players"][0]["note"] == "MUN (H)"


def test_team_transfer_names_a_player_who_left_the_league(tbl):
    _, deck = team(tbl)
    swap = deck["slides"][1]
    assert (swap["out"]["name"], swap["out"]["value"]) == ("Sold", "40.0")
    assert (swap["in"]["name"], swap["in"]["value"]) == ("P110", "60.0")
    assert "+20.0" in swap["sub"]


def test_team_on_a_wildcard_has_no_transfer_slides(tbl):
    _, deck = team(tbl, wildcard=True, buys=CODES, sells=[])
    assert [s["type"] for s in deck["slides"]] == ["squad", "rank", "end"]
    assert not any(p["new"] for p in deck["slides"][0]["players"])


def test_fixtures_of_another_gameweek_are_not_shown(tbl):
    tbl.attrs["gw"] = 17
    _, deck = team(tbl)
    assert "note" not in deck["slides"][0]["players"][0]


def results(points=60, avg=50, captain_played=114, creators=()):
    row = {"gw": 15, "finished": True, "points": points, "fpl_average": avg, "fpl_highest": 120.0,
           "captain_played": captain_played}
    picks = pd.DataFrame({"gw": 15, "player_code": STARTERS + BENCH, "role": ["XI"] * 11 + ["bench"] * 4,
                          "slot": range(15), "points": [5.0] * 15})
    spec = cp.results(row, pd.DataFrame(), list(creators))
    return row, picks, spec, list(creators)


def result_slides(tbl, **kw):
    row, picks, spec, creators = results(**kw)
    return cd.deck_for(spec, tbl, gw_row=row, picks=picks, creators=creators)["slides"]


def test_results_double_the_captain_and_add_up(tbl):
    cover = result_slides(tbl)[0]
    values = {p["code"]: int(p["value"]) for p in cover["players"]}
    assert values[114] == 10 and sum(values.values()) == 60
    assert "auto-subs" not in cover["sub"]


def test_results_double_the_vice_when_the_captain_did_not_play(tbl):
    assert [p["code"] for p in result_slides(tbl, captain_played=113)[0]["players"] if p["captain"]] == [113]


def test_results_say_when_the_players_do_not_add_up(tbl):
    assert "auto-subs and hits" in result_slides(tbl, points=56)[0]["sub"]


@pytest.mark.parametrize("avg,title", [(50, ["10 points", "above average"]), (61, ["1 point", "below average"]),
                                       (60, ["Level with", "the average"])])
def test_results_post_bad_weeks_too(tbl, avg, title):
    assert result_slides(tbl, avg=avg)[1]["title"] == title


def test_results_show_creators(tbl):
    rows = result_slides(tbl, creators=[{"name": "FPL Mate", "points": 71}])[1]["rows"]
    assert [(r["label"], r["value"]) for r in rows] == [("The AI", 60), ("Average manager", 50), ("FPL Mate", 71)]


def popular(tbl, code, **kw):
    for col, value in {"owned": 40.0, "xp6": 5.0, **kw}.items():
        tbl.loc[code, col] = value


def test_avoid_compares_with_the_models_pick(tbl):
    popular(tbl, 108)
    spec = cp.avoid_popular(tbl)
    slides = cd.deck_for(spec, tbl)["slides"]
    assert [p["name"] for p in slides[0]["players"]] == ["P108"] and slides[0]["players"][0]["value"] == "40% own"
    assert (slides[1]["out"]["value"], slides[1]["in"]["name"], slides[1]["in"]["value"]) == ("5.0", "P112", "72.0")


def test_avoid_leaves_out_a_player_just_back_from_injury(tbl, capsys):
    popular(tbl, 108, p_play=0.2)
    popular(tbl, 109, p_play=0.6)
    assert [r.name for r in cp.avoid_popular(tbl).rows] == ["P109"]
    assert "left out P108" in capsys.readouterr().out
    popular(tbl, 109, p_play=0.2)
    assert cp.avoid_popular(tbl) is None


def test_captain_title_names_the_popular_player_only_when_he_is_not_first(tbl):
    spec = cp.best_captain(tbl)
    popular(tbl, 101)
    assert cd.deck_for(spec, tbl)["slides"][0]["title"][-1] == "Not P101"
    popular(tbl, 115, owned=90.0)
    assert cd.deck_for(spec, tbl)["slides"][0]["title"][-1] == "Who gets it?"


def test_numbers_get_a_second_decimal_only_to_break_a_false_tie():
    assert cd.shown([5.61, 5.38, 5.36]) == ["5.61", "5.38", "5.36"]
    assert cd.shown([5.6, 5.3]) == ["5.6", "5.3"]


def test_writers_hook_goes_on_a_headline_cover_only(tbl):
    popular(tbl, 108)
    deck = cd.deck_for(cp.avoid_popular(tbl), tbl)
    assert cd.with_hook(deck, "Sell him now", "default")["slides"][0]["title"] == ["Sell him now"]
    assert cd.with_hook(deck, "default", "default") is deck
    assert cd.with_hook(deck, "x" * (cd.MAX_HOOK_TITLE + 1), "default") is deck
    squad = team(tbl)[1]
    assert cd.with_hook(squad, "Short", "default") is squad


def test_styles_rotate_without_neighbours():
    """In posting order: no post shares its style with the ones 1-3 before it (3 before is
    the post below it in Instagram's grid), and each slot waits five gameweeks to repeat."""
    seq = [cd.style_number(s, gw) for gw in range(1, 39) for s in cd.ORDER]
    for back in (1, 2, 3, 5):
        assert all(a != b for a, b in zip(seq, seq[back:]))
    assert set(seq) == set(range(5)) and list(sl.STYLES) == cd.STYLE_NAMES
    for titles in (cd.TEAM_TITLES, cd.RESULT_TITLES, cd.AVOID_TITLES, cd.CAPTAIN_TITLES, cd.ARMBAND_TITLES,
                   cd.TARGET_TITLES, cd.END_TITLES):
        assert len(titles) == 5


def test_tiktok_text_stays_inside_the_profile_grid_crop():
    """TikTok's grid shows the middle 3:4 of a slide; the headline was cropped at the top once."""
    w, h, (top, _, bottom, _) = sl.FORMATS["tiktok"]
    hidden = (h - w * 4 / 3) / 2
    assert top >= hidden + 30 and bottom >= hidden + 30


@pytest.fixture
def resend(tmp_path, monkeypatch, tbl):
    sent = []
    monkeypatch.setattr(run, "POSTED", tmp_path / "posted.json")
    monkeypatch.setattr(run, "CONFIG", tmp_path / "config.json")
    run.POSTED.write_text(json.dumps({"gw16-avoid": {"instagram": "OLD", "tiktok": "sent to phone"}}))
    monkeypatch.setattr(run, "load_table", lambda name: pd.DataFrame({"player_code": [1], "web_name": ["x"]}))
    monkeypatch.setattr(run, "load_decisions", dict)
    monkeypatch.setattr(run.cp, "player_table", lambda *a: tbl)
    monkeypatch.setattr(run, "claude_writer", lambda: None)
    monkeypatch.setattr(run, "make", lambda *a: {"tiktok": [], "instagram": []})
    for name in ("instagram", "tiktok"):
        monkeypatch.setattr(run, f"to_{name}", lambda spec, text, slides, name=name: (
            sent.append((spec.post_id, name)), run.record(run.POSTED, spec.post_id, name, "NEW")))
    popular(tbl, 108)
    return sent


def test_again_sends_a_post_that_already_went_out(resend):
    run.again(["gw16-avoid"], ["instagram"])
    assert resend == [("gw16-avoid", "instagram")]
    assert run.load_json(run.POSTED, {})["gw16-avoid"]["instagram"] == "NEW"


def test_again_does_not_cancel_a_scheduled_post(resend):
    run.again(["gw16-captain"], ["tiktok"])
    assert resend == [("gw16-captain", "tiktok")]
    assert "gw16-captain" not in run.load_json(run.POSTED, {})


def test_again_refuses_old_predictions_before_sending_anything(resend):
    with pytest.raises(SystemExit, match="can't be remade"):
        run.again(["gw16-avoid", "gw15-captain"], ["tiktok"])
    assert resend == []


def test_deck_survives_the_approval_queue(tbl):
    spec, deck = team(tbl)
    spec.deck = deck
    assert cp.PostSpec.from_dict(json.loads(json.dumps(spec.to_dict()))).deck == deck
    old = {k: v for k, v in spec.to_dict().items() if k != "deck"}       # queued before decks existed
    assert cp.PostSpec.from_dict(old).deck is None


@pytest.fixture
def making(tmp_path, monkeypatch, tbl):
    """run.make with the renderers faked: `fail` says which decks don't draw."""
    drawn = []
    monkeypatch.setattr(run, "OUT", tmp_path)
    monkeypatch.setattr(run, "web_photos", lambda cache: None)
    monkeypatch.setattr(run, "render_slides", lambda *a: ["old"])
    popular(tbl, 108)
    monkeypatch.setattr(cd, "style_number", lambda slot, gw: 0)
    spec = cp.avoid_popular(tbl)
    spec.deck = cd.deck_for(spec, tbl)

    def go(hook, fail=lambda title: False):
        def render(deck, folder, platform, photos):
            title = deck["slides"][0]["title"][0]
            drawn.append(title)
            if fail(title):
                raise sl.LayoutError("cut off")
            return ["new"]
        monkeypatch.setattr(run, "render_deck", render)
        return run.make(spec, {"hook": hook, "body": ""}), drawn
    return go, spec


def test_make_drops_a_hook_that_does_not_fit(making):
    go, _ = making
    slides, drawn = go("Too wide", fail=lambda t: t == "Too wide")
    assert slides == {"tiktok": ["new"], "instagram": ["new"]}
    assert drawn == ["Too wide", "Don't buy him", "Don't buy him"]


def test_make_falls_back_to_the_old_slides(making):
    go, spec = making
    assert go(spec.hook, fail=lambda t: True)[0]["instagram"] == ["old"]
    spec.deck = None
    assert go(spec.hook)[0]["tiktok"] == ["old"]


# ---------------------------------------------------------------- drawing (needs a browser)

def browser_here() -> bool:
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            sl.launch(pw).close()
        return True
    except Exception:            # noqa: BLE001
        return False


needs_browser = pytest.mark.skipif(not browser_here(), reason="no Playwright browser")
LONG = ["Alexander-Arnold", "Dewsbury-Hall", "Calvert-Lewin", "Wan-Bissaka", "Muharemović"]


def cutout(code):
    """A stand-in for a photo: a tall shape on a transparent square. None for odd codes."""
    if code % 2:
        return None
    im = Image.new("RGBA", (500, 500), (0, 0, 0, 0))
    im.paste((200, 60, 60, 255), (90, 20, 410, 500))
    return im


@needs_browser
@pytest.mark.parametrize("platform,size", [("instagram", (1080, 1350)), ("tiktok", (1080, 1920))])
@pytest.mark.parametrize("k", range(5), ids=cd.STYLE_NAMES)
def test_every_deck_fits_in_every_style(tmp_path, tbl, monkeypatch, platform, size, k):
    """Long names, five defenders, a double gameweek, a two-digit gameweek, four bars;
    half the players have a photo."""
    monkeypatch.setattr(cd, "style_number", lambda slot, gw: k)
    tbl["name"] = [LONG[k % 5] for k in range(15)]
    tbl.loc[104, "fixture"] = "MUN (H) + NFO (A)"
    for code in (108, 109, 110):
        popular(tbl, code)
    row, picks, spec, creators = results(points=56, creators=[{"name": "FPL Mate", "points": 71}, {"name": "FPL Focal", "points": 9}])
    decks = [team(tbl)[1], cd.deck_for(spec, tbl, gw_row=row, picks=picks, creators=creators)]
    decks += [cd.deck_for(s, tbl) for s in (cp.avoid_popular(tbl), cp.best_captain(tbl), cp.transfer_targets(tbl))]
    for deck in decks:
        assert deck["style"] == cd.STYLE_NAMES[k]
        paths = sl.render_deck(deck, tmp_path, platform, cutout)       # raises LayoutError if anything doesn't fit
        assert len(paths) == len(deck["slides"]) <= 10
        assert all(Image.open(p).size == size for p in paths)


@needs_browser
def test_a_slide_that_does_not_fit_is_refused(tmp_path, tbl):
    deck = cd.deck_for(cp.best_captain(tbl), tbl)
    deck["slides"][0]["title"] = ["far too many words for one cover " * 5]
    with pytest.raises(sl.LayoutError):
        sl.render_deck(deck, tmp_path, "instagram")


def test_names_are_escaped():
    html = sl.Drawer().tile({"name": "<b>x</b>", "club": "ARS", "pos": "MID", "value": "1"})
    assert "<b>x</b>" not in html and "&lt;b&gt;" in html
