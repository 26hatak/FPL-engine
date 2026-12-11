"""The weekly sound picks for TikTok (src/content_sounds.py): parsed and checked,
researched once per week, and written into the Telegram note.

No network: the researcher is a fake function."""
import json
from datetime import date

import pytest

import content_sounds as snd

GOOD = {"sounds": [
    {"title": "Christmas", "artist": "Axby", "why": "Festive fixtures.", "slots": ["captain"],
     "source": "https://tokchart.com/tiktok-trending-sounds"},
    {"title": "Gonna Make You Sweat", "artist": "C+C Music Factory", "why": "High energy.",
     "slots": ["results"], "source": "https://www.revid.ai/viral-tiktok-songs"},
]}


def test_parse_reads_the_json_inside_text():
    text = "Here is what I found.\n```json\n" + json.dumps(GOOD) + "\n```"
    sounds = snd.parse_sounds(text)
    assert [s["title"] for s in sounds] == ["Christmas", "Gonna Make You Sweat"]


def test_parse_drops_picks_without_a_source_link_and_keeps_three():
    picks = [dict(GOOD["sounds"][0], title=f"S{k}") for k in range(5)]
    picks[0]["source"] = "from memory"            # no page that shows it trending: dropped
    picks[1].pop("title")
    sounds = snd.parse_sounds(json.dumps({"sounds": picks}))
    assert [s["title"] for s in sounds] == ["S2", "S3", "S4"]


@pytest.mark.parametrize("text", ["no json here", '{"sounds": []}', '{"sounds": [{"title": "x"}]}'])
def test_parse_fails_loudly_on_nothing_usable(text):
    with pytest.raises(ValueError):
        snd.parse_sounds(text)


def test_weekly_sounds_researches_once_per_week(tmp_path):
    path = tmp_path / "sounds.json"
    calls = []

    def researcher(today):
        calls.append(today)
        return GOOD["sounds"]
    first = snd.weekly_sounds(path, date(2026, 12, 10), researcher)       # Thursday, week 50
    again = snd.weekly_sounds(path, date(2026, 12, 13), researcher)       # Sunday, same week
    later = snd.weekly_sounds(path, date(2026, 12, 14), researcher)       # Monday, week 51
    assert first == again == later == GOOD["sounds"]
    assert len(calls) == 2
    saved = json.loads(path.read_text())
    assert set(saved) == {"2026-W50", "2026-W51"}                         # the log grows week by week


def test_weekly_sounds_without_a_researcher_or_on_failure(tmp_path):
    path = tmp_path / "sounds.json"
    assert snd.weekly_sounds(path, date(2026, 12, 10), None) is None

    def broken(today):
        raise RuntimeError("search down")
    assert snd.weekly_sounds(path, date(2026, 12, 10), broken) is None
    assert not path.exists()                      # a failure isn't saved, so tomorrow tries again


def test_note_lists_picks_for_this_post_first():
    note = snd.sound_note(GOOD["sounds"], "results")
    lines = note.splitlines()
    assert "Gonna Make You Sweat" in lines[1]      # suits "results", so it comes first
    assert "Christmas — Axby" in note
    assert snd.TRENDING_URL in note


def test_note_without_picks_still_links_the_trending_list():
    assert snd.TRENDING_URL in snd.sound_note(None, "avoid")
