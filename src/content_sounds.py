"""This week's TikTok sounds for the content agent: 3 picks, researched once a week.

Run nothing here directly; src/content_run.py adds the picks to the Telegram note
that comes with each TikTok post, so the sound you pick on the phone is one that
is trending now, not one from memory.

Why Claude with web search, not a scraper: TikTok has no public API for trending
sounds, and its Creative Center and chart sites like Tokchart change their pages
without warning (and may forbid scraping). A search reads the same pages the way
a person would, and can judge which sounds suit football slideshows, which a raw
chart can't. One search a week costs a few cents.

Every pick must carry the link of the page that shows it trending (`source`), so
a made-up sound is dropped. data/content/sounds.json keeps every week's picks:
the job commits it, so the research builds up a log we can later compare with
each post's views.
"""
from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

MODEL = "claude-opus-5-5"
TRENDING_URL = "https://ads.tiktok.com/business/creativecenter/inspiration/popular/music/pc/en"
N_PICKS = 3

PROMPT = """You pick TikTok sounds for an FPL (Fantasy Premier League) account. It posts
photo slideshows each gameweek: popular players to avoid, transfer targets, the best
captain, the AI's team, and last week's results.

Today is {today}. Search the web for sounds trending on TikTok this week, and look
especially for sounds used in football, Premier League and FPL videos. Pick the {n} that
would suit these slideshows best (energy, mood, the time of year).

Only list sounds you found on a page published in the last two weeks, and give that
page's URL as the source. Never list a sound from memory.

Reply with only a JSON object:
{{"sounds": [{{"title": "...", "artist": "... (or 'original sound - <creator>')",
  "why": "one short sentence on why it suits these posts",
  "slots": ["which of: avoid, targets, captain, ai_team, results"],
  "source": "https://..."}}]}}"""


def parse_sounds(text: str) -> list[dict]:
    """The picks in Claude's reply: the JSON object anywhere in the text, picks
    without a title or an https source dropped, at most N_PICKS. ValueError if
    nothing usable is left."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    picks = json.loads(text[start:end + 1]).get("sounds", [])
    good = [{"title": str(p["title"]).strip(), "artist": str(p.get("artist", "")).strip(),
             "why": str(p.get("why", "")).strip(), "slots": [str(s) for s in p.get("slots", [])],
             "source": p["source"]}
            for p in picks
            if isinstance(p, dict) and str(p.get("title", "")).strip()
            and re.match(r"https://\S+$", str(p.get("source", "")))]
    if not good:
        raise ValueError("no pick with a title and a source link")
    return good[:N_PICKS]


def claude_researcher() -> Callable[[date], list[dict]] | None:
    """today -> picks, using Claude with web search; None without an API key."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    import anthropic
    client = anthropic.Anthropic()

    def research(today: date) -> list[dict]:
        messages = [{"role": "user", "content": PROMPT.format(today=today.isoformat(), n=N_PICKS)}]
        for _ in range(4):           # a long search can pause; send it back so the server carries on
            response = client.messages.create(
                model=MODEL, max_tokens=8000, thinking={"type": "adaptive"},
                tools=[{"type": "web_search_20260209", "name": "web_search", "max_uses": 6}],
                messages=messages)
            if response.stop_reason != "pause_turn":
                break
            messages = messages[:1] + [{"role": "assistant", "content": response.content}]
        if response.stop_reason == "refusal":
            raise RuntimeError("declined")
        return parse_sounds("".join(b.text for b in response.content if b.type == "text"))
    return research


def week_key(day: date) -> str:
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02d}"


def weekly_sounds(path: Path, today: date, researcher: Callable[[date], list[dict]] | None) -> list[dict] | None:
    """This week's picks: from the log if already researched, else researched now
    and added to it. None without a researcher, or if the research fails (not saved,
    so the next run tries again); a missing sound list never stops a post."""
    path = Path(path)
    log = json.loads(path.read_text()) if path.exists() else {}
    key = week_key(today)
    if key in log:
        return log[key]["sounds"]
    if researcher is None:
        return None
    try:
        sounds = researcher(today)
    except Exception as e:           # noqa: BLE001  the post goes out without picks
        print(f"  sounds: research failed ({e}); the note links the trending list instead")
        return None
    log[key] = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sounds": sounds}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(log, indent=1, ensure_ascii=False) + "\n")
    return sounds


def sound_note(sounds: list[dict] | None, slot: str) -> str:
    """The lines for the Telegram note: picks that suit this post first, then the
    live trending list (all a phone needs when there are no picks)."""
    lines = []
    if sounds:
        lines.append("Sound ideas this week:")
        ranked = sorted(sounds, key=lambda s: slot not in s.get("slots", []))
        for k, s in enumerate(ranked, 1):
            who = f" — {s['artist']}" if s.get("artist") else ""
            why = f": {s['why']}" if s.get("why") else ""
            lines.append(f"{k}. {s['title']}{who}{why}")
    lines.append(f"Trending sounds now: {TRENDING_URL}")
    return "\n".join(lines)
