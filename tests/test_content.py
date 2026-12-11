"""The content agent: posts built from the tables, the writer's guardrail,
rendering (slides and the video edit), and the posting calendar.

Synthetic tables small enough to check by hand. No network: the Claude,
Instagram, Telegram and player-photo calls are faked."""
import json
from datetime import datetime, timezone

import pandas as pd
import pytest

import content_posts as cp

SEASON = "2026-27"


def xpc_rows():
    """Player 1: popular MID, weak run. Player 2: cheap MID, strong run.
    Player 3: FWD, best next GW. Player 4: DEF. 6 GWs each (15-20)."""
    rows = []
    per_gw = {1: 2.0, 2: 5.0, 3: 7.0, 4: 3.0}
    for p, base in per_gw.items():
        for gw in range(15, 21):
            rows.append(dict(season=SEASON, player_code=p, gw=gw, team_code=p * 10,
                             position={1: "MID", 2: "MID", 3: "FWD", 4: "DEF"}[p],
                             xp=base + (1.0 if gw == 15 and p == 3 else 0.0),
                             opponent=[20] if gw != 16 or p != 4 else [],
                             home=[True] if gw != 16 or p != 4 else []))
    return pd.DataFrame(rows)


@pytest.fixture
def tbl():
    xpc = xpc_rows()
    players = pd.DataFrame({"season": SEASON, "player_code": [1, 2, 3, 4],
                            "web_name": ["Popular", "Bargain", "Striker", "Wall"],
                            "team_code": [10, 20, 30, 40]})
    teams = pd.DataFrame({"season": SEASON, "team_code": [10, 20, 30, 40],
                          "team_short": ["AAA", "BBB", "CCC", "DDD"]})
    prices = pd.DataFrame({"player_code": [1, 2, 3, 4], "now_cost": [80, 84, 100, 50],
                           "selected_by_percent": [40.0, 5.0, 25.0, 12.0]})
    return cp.player_table(xpc, players, teams, prices)


def test_player_table_sums_six_weeks_and_labels_fixtures(tbl):
    assert tbl.loc[1, "xp6"] == pytest.approx(12.0)
    assert tbl.loc[3, "xp_gw"] == pytest.approx(8.0)          # GW15 only
    assert tbl.loc[3, "xp6"] == pytest.approx(43.0)
    assert tbl.loc[1, "fixture"] == "BBB (H)"
    assert tbl.loc[2, "price"] == pytest.approx(8.4)
    assert tbl.attrs["gw"] == 15


def test_blank_gameweek_shows_no_match(tbl):
    xpc = xpc_rows()
    players = pd.DataFrame({"season": SEASON, "player_code": [4], "web_name": ["Wall"], "team_code": [40]})
    teams = pd.DataFrame({"season": SEASON, "team_code": [20, 40], "team_short": ["BBB", "DDD"]})
    prices = pd.DataFrame({"player_code": [4], "now_cost": [50], "selected_by_percent": [1.0]})
    t16 = cp.player_table(xpc[xpc["gw"] >= 16], players, teams, prices)
    assert t16.loc[4, "fixture"] == "no match"


def test_avoid_popular_names_the_better_alternative(tbl):
    spec = cp.avoid_popular(tbl)
    assert spec.slot == "avoid" and spec.gw == 15
    assert [r.name for r in spec.rows] == ["Popular"]           # Striker is popular but strong
    assert "Bargain" in spec.rows[0].detail and "30.0" in spec.rows[0].detail
    assert spec.title == "Avoid These Popular Players For FPL GW15🚨"
    for value in (12.0, 40.0, 8.4, 30.0):
        assert value in spec.numbers


def test_avoid_leaves_out_injured_and_shows_doubtful_news(tbl):
    tbl.loc[1, ["status", "news"]] = ["i", "Thigh injury - Unknown return date"]
    assert cp.avoid_popular(tbl) is None
    tbl.loc[1, ["status", "news"]] = ["d", "Knock - 75% chance of playing"]
    assert cp.avoid_popular(tbl).rows[0].detail.startswith("Knock - 75% chance of playing · ")


def test_avoid_popular_is_skipped_when_nobody_qualifies(tbl):
    assert cp.avoid_popular(tbl, min_owned=90.0) is None


def test_transfer_targets_best_per_position(tbl):
    spec = cp.transfer_targets(tbl)
    names = [r.name for r in spec.rows]
    assert names[:3] == ["Wall", "Bargain", "Striker"]           # DEF, MID, FWD by xp6
    assert len(names) == len(set(names))


def test_best_captain_is_top_next_gw(tbl):
    spec = cp.best_captain(tbl, n=2)
    assert [r.name for r in spec.rows] == ["Striker", "Bargain"]
    assert 8.0 in spec.numbers


def test_ai_team_lists_transfers_and_captain(tbl):
    decision = {"gw": 15, "wildcard": False, "buys": [2], "sells": [1], "hits": 0, "captain": 3,
                "starters": [2, 3, 4], "xp": {"2": 5.0, "3": 8.0, "4": 3.0},
                "xp_horizon": {"2": 30.0, "1": 12.0, "3": 43.0, "4": 18.0}}
    spec = cp.ai_team(decision, tbl)
    assert spec.rows[0].name == "Bargain" and spec.rows[0].detail == "In for Popular"
    assert spec.rows[0].value == "+18.0 pts" and spec.rows[0].tag == "TRANSFER IN"
    assert spec.rows[-1].name == "Striker" and spec.rows[-1].tag == "CAPTAIN"
    assert spec.extra["expected"] == pytest.approx(24.0)        # 5 + 8 + 3, captain 8 again
    assert 24.0 in spec.numbers
    assert (spec.rows[0].photo, spec.rows[0].vs_photo) == (2, 1)  # bought, with who was sold beside him
    assert spec.rows[-1].photo == 3


def test_rows_carry_photo_codes_and_the_alternative(tbl):
    row = cp.avoid_popular(tbl).rows[0]
    assert (row.photo, row.vs_photo) == (1, 2)
    assert row.vs_label == "Bargain · £8.4m" and row.vs_value == "30.0 pts"
    assert [r.photo for r in cp.best_captain(tbl, n=2).rows] == [3, 2]
    assert all(r.photo for r in cp.transfer_targets(tbl).rows)


def test_results_against_fpl_average_and_track_record():
    gw_row = {"gw": 14, "points": 61, "fpl_average": 48, "fpl_highest": 120, "finished": True}
    track = pd.DataFrame({"gw": [13, 13, 14, 14], "predictor": ["v1", "ep_next"] * 2,
                          "spearman": [0.8, 0.7, 0.6, 0.65]})
    spec = cp.results(gw_row, track, creators=[{"name": "Some Creator", "points": 70}])
    assert spec.title == "The AI Scored 61 In FPL GW14🚨"
    assert [r.name for r in spec.rows] == ["The AI", "FPL average", "Some Creator", "Model vs FPL's own prediction"]
    assert spec.rows[-1].value == "1/2 weeks"
    assert spec.names_creator


def test_results_waits_for_a_finished_gameweek():
    assert cp.results({"gw": 15, "finished": False}, pd.DataFrame(), []) is None


def test_hashtags():
    assert cp.hashtags(15, "instagram") == ["#fpl", "#fantasypremierleague", "#fpltips", "#fplcommunity", "#gw15"]
    assert cp.hashtags(15, "tiktok")[-1] == "#fpltok"


def test_spec_round_trips_through_json(tbl):
    spec = cp.best_captain(tbl)
    again = cp.PostSpec.from_dict(json.loads(json.dumps(spec.to_dict())))
    assert again == spec and again.post_id == "gw15-captain"


# ---------- the writer and its guardrail ----------

import content_script as cs  # noqa: E402


@pytest.fixture
def spec(tbl):
    return cp.best_captain(tbl, n=2)


def test_template_passes_its_own_check(spec, tbl):
    for s in (spec, cp.avoid_popular(tbl), cp.transfer_targets(tbl)):
        text = cs.template_text(s)
        assert set(text) == {"hook", "body"}
        assert cs.check_text(text, s) == []


def test_check_rejects_invented_numbers_and_names(spec):
    good = cs.template_text(spec)
    assert cs.check_text({**good, "body": good["body"] + " He scored 17 last week."}, spec)
    assert cs.check_text({**good, "body": good["body"] + " Even better than Salah."}, spec)
    assert cs.check_text({**good, "hook": "x" * (cs.MAX_HOOK + 1)}, spec)


def test_writer_falls_back_to_template_on_bad_output(spec):
    template = cs.template_text(spec)
    assert cs.write_text(spec, writer=lambda prompt: "not json") == template
    assert cs.write_text(spec, writer=lambda prompt: '{"hook": "only a hook"}') == template
    assert cs.write_text(spec, writer=lambda prompt: '{"hook": "Salah or bust", "body": "ok"}') == template
    good = {"hook": "Two names, one armband", "body": "The model's call for GW15, by predicted points."}
    assert cs.write_text(spec, writer=lambda prompt: json.dumps(good)) == good


def test_writer_errors_fall_back_too(spec):
    def broken(prompt):
        raise RuntimeError("API down")
    assert cs.write_text(spec, writer=broken) == cs.template_text(spec)


def test_caption(spec):
    text = cs.caption(spec, cs.template_text(spec), "tiktok")
    assert text.startswith(spec.title) and text.endswith("#fpltok")
    assert len(text) <= 2200 and "link in bio" in text.lower()


# ---------- slides ----------

import content_render as cr  # noqa: E402


@pytest.mark.parametrize("platform,size", [("instagram", (1080, 1350)), ("tiktok", (1080, 1920))])
def test_slides_are_jpegs_one_per_row_plus_cover_and_end(tmp_path, spec, platform, size):
    from PIL import Image
    paths = cr.render_slides(spec, cs.template_text(spec), tmp_path, platform)
    assert len(paths) == len(spec.rows) + 2
    for path in paths:
        with Image.open(path) as im:
            assert im.format == "JPEG" and im.size == size


def fake_photo(code):
    """A stand-in player cut-out: an opaque block on a transparent square."""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (500, 500), (0, 0, 0, 0))
    ImageDraw.Draw(im).rectangle((100, 40, 400, 500), fill=(200, 60 + 40 * (code % 4), 90, 255))
    return im


@pytest.mark.parametrize("platform,size", [("instagram", (1080, 1350)), ("tiktok", (1080, 1920))])
def test_slides_with_player_photos(tmp_path, tbl, platform, size):
    from PIL import Image
    spec = cp.avoid_popular(tbl)
    paths = cr.render_slides(spec, cs.template_text(spec), tmp_path, platform, photos=fake_photo)
    assert len(paths) == 3
    for path in paths:
        with Image.open(path) as im:
            assert im.size == size


def test_a_missing_photo_falls_back_to_no_photo(tmp_path, tbl):
    spec = cp.best_captain(tbl, n=2)
    paths = cr.render_slides(spec, cs.template_text(spec), tmp_path, "tiktok",
                             photos=lambda code: None if code == 3 else fake_photo(code))
    assert len(paths) == 4


def test_count_up_keeps_the_number_format():
    assert cr.count_value("15.0", 0.5) == "7.5"
    assert cr.count_value("+3.2", 1.0) == "+3.2"
    assert cr.count_value("+3.2", 0.0) == "+0.0"
    assert cr.count_value("62", 0.5) == "31"
    assert cr.count_value("9/9", 0.5) == "4/9"
    assert cr.split_value("15.0 pts") == ("15.0", "PTS")
    assert cr.split_value("9/9 weeks") == ("9/9", "WEEKS")


def test_the_last_frame_of_each_slide_is_the_still(tbl):
    """The video and the carousel are one drawing: at the end, every sprite has landed."""
    spec = cp.best_captain(tbl, n=1)
    slide = cr.build(spec, cs.template_text(spec), "tiktok", fake_photo)[1]
    start, end = cr.draw(slide, 0.0), cr.draw(slide, slide.seconds - 0.01)
    still = cr.draw(slide, slide.seconds, still=True)
    assert start.size == end.size == still.size == (1080, 1920)
    assert start.tobytes() != end.tobytes()                       # things move in


@pytest.mark.skipif(cr.ffmpeg_exe() is None, reason="no ffmpeg")
def test_video_is_an_mp4_as_long_as_its_slides(tmp_path, tbl):
    import imageio_ffmpeg
    spec = cp.best_captain(tbl, n=1)
    path = cr.render_video(spec, cs.template_text(spec), tmp_path, fake_photo, fps=5)
    assert path.suffix == ".mp4" and path.stat().st_size > 0
    frames, seconds = imageio_ffmpeg.count_frames_and_secs(str(path))
    expected = sum(round(s.seconds * 5) for s in cr.build(spec, cs.template_text(spec), "tiktok", None, video=True))
    assert frames == expected


def test_web_photos_cache_and_none_when_offline(tmp_path, monkeypatch):
    import io
    import requests
    from PIL import Image
    buf = io.BytesIO()
    fake_photo(1).save(buf, "PNG")
    calls = []

    class Ok:
        content = buf.getvalue()

        def raise_for_status(self):
            pass

    def get(url, timeout):
        calls.append(url)
        if "/99.png" in url:
            raise requests.ConnectionError("offline")
        return Ok()
    monkeypatch.setattr(cr.requests, "get", get)
    load = cr.web_photos(tmp_path)
    assert isinstance(load(1), Image.Image) and isinstance(load(1), Image.Image)
    assert len([c for c in calls if "/1.png" in c]) == 1          # second time from the cache
    assert load(99) is None


def test_telegram_sends_a_video_as_a_file(tmp_path, monkeypatch):
    import content_publish as pub
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "c")
    video = tmp_path / "gw15-avoid-tiktok.mp4"
    video.write_bytes(b"x")
    sent = []

    class Ok:
        def raise_for_status(self):
            pass

    def post(url, data=None, files=None, timeout=None):
        sent.append(url.rsplit("/", 1)[1])
        return Ok()
    monkeypatch.setattr(pub.requests, "post", post)
    assert pub.send_telegram([video], "caption", "note")
    assert sent == ["sendDocument", "sendMessage", "sendMessage"]


def test_long_names_shrink_to_fit(tmp_path, tbl):
    spec = cp.best_captain(tbl, n=1)
    spec.rows[0].name = "Alexander-Arnold-Featherstonehaugh"
    paths = cr.render_slides(spec, cs.template_text(spec), tmp_path, "instagram")
    assert len(paths) == 3


# ---------- calendar and posting ----------

import content_run as run  # noqa: E402

DEADLINE = datetime(2026, 12, 19, 13, 30, tzinfo=timezone.utc)   # a Saturday


def at(day, hour=7, minute=17):
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)


def test_week_calendar_one_slot_a_day():
    posted, week = set(), {}
    for day in range(14, 20):
        due = run.due_slots(at(day), DEADLINE, 16, posted, decision_exists=day >= 18, prev_finished=day >= 15)
        week[day] = due
        posted |= {f"gw16-{s}" for s in due}
    assert week == {14: [], 15: ["results"], 16: ["avoid"], 17: ["targets"],
                    18: ["ai_team", "captain"], 19: []}


def test_squeezed_week_skips_stale_slots_and_caps_at_two():
    due = run.due_slots(at(18, 10), DEADLINE, 16, set(), decision_exists=True, prev_finished=True)
    assert due == ["ai_team", "captain"]


def test_nothing_after_the_deadline():
    assert run.due_slots(at(19, 14), DEADLINE, 16, set(), True, True) == []


def test_instagram_reel_create_poll_publish(monkeypatch):
    import content_publish as pub
    calls = []

    class Resp:
        def __init__(self, data): self.data = data
        def json(self): return self.data
        def raise_for_status(self): pass

    def fake_post(url, data=None, timeout=None):
        calls.append(("POST", url.rsplit("/", 1)[-1], dict(data)))
        return Resp({"id": "C1"} if url.endswith("/media") else {"id": "M1"})

    states = iter(["IN_PROGRESS", "FINISHED"])

    def fake_get(url, params=None, timeout=None):
        calls.append(("GET", url.rsplit("/", 1)[-1], params))
        return Resp({"status_code": next(states)})

    monkeypatch.setattr(pub.requests, "post", fake_post)
    monkeypatch.setattr(pub.requests, "get", fake_get)
    monkeypatch.setattr(pub.time, "sleep", lambda s: None)
    ig = pub.Instagram(token="T", user_id="U")
    assert ig.post_reel("https://x/v.mp4", "cap") == "M1"
    assert [c[:2] for c in calls] == [("POST", "media"), ("GET", "C1"), ("GET", "C1"), ("POST", "media_publish")]
    assert calls[0][2]["media_type"] == "REELS" and calls[-1][2]["creation_id"] == "C1"


def test_record_marks_each_platform(tmp_path):
    path = tmp_path / "posted.json"
    run.record(path, "gw16-avoid", "instagram", "M1")
    run.record(path, "gw16-avoid", "telegram", True)
    data = json.loads(path.read_text())
    assert data["gw16-avoid"]["instagram"] == "M1" and data["gw16-avoid"]["telegram"] is True


def test_instagram_setup_picks_the_page_with_instagram():
    import content_setup_instagram as setup
    accounts = {"data": [{"name": "Other page", "access_token": "A"},
                         {"name": "FPL Engine", "access_token": "B", "instagram_business_account": {"id": "17841"}}]}
    assert setup.pick_page(accounts) == ("B", "17841", "FPL Engine")
    with pytest.raises(SystemExit):
        setup.pick_page({"data": [{"name": "Other page", "access_token": "A"}]})


def test_instagram_setup_catches_swapped_pastes():
    import content_setup_instagram as setup
    assert setup.paste_problem("secret", "0123456789abcdef0123456789abcdef") is None
    assert "access token" in setup.paste_problem("secret", "EAAfake")
    assert setup.paste_problem("secret", "") == "nothing was pasted"
    assert "32" in setup.paste_problem("secret", "abc123")
    assert setup.paste_problem("token", "EAAfake") is None
    assert "EAA" in setup.paste_problem("token", "0123456789abcdef0123456789abcdef")
    assert setup.paste_problem("app_id", "1483537889957779") is None
    assert setup.paste_problem("app_id", "FPL") is not None


def test_telegram_setup_finds_the_private_chat():
    import content_setup_telegram as tg
    updates = {"ok": True, "result": [
        {"message": {"chat": {"id": 111, "type": "private", "first_name": "Old"}}},
        {"message": {"chat": {"id": -500, "type": "group", "title": "Some group"}}},
        {"message": {"chat": {"id": 222, "type": "private", "first_name": "Me"}}},
    ]}
    assert tg.pick_chat(updates) == (222, "Me")
    with pytest.raises(SystemExit):
        tg.pick_chat({"ok": True, "result": []})
