# Design: the FPL Engine content agent (TikTok + Instagram)

Date: 2026-12-09. Research behind it: `docs/social/research.md`.

## Why

Get people to use https://fplengine.streamlit.app. The posts have to be accurate and decent as well as popular: they sit next to your name, and interviewers will find them.

## Goals

- About 5 posts per gameweek on TikTok and Instagram, made with no work from you beyond a few taps per TikTok slideshow.
- Formats that already work in the niche (the CantWinFPL weekly calendar), with the one thing nobody else has: a model with a public track record and its own team.
- Every number in a post comes from the same tested tables as the website.

## Non-goals and anti-goals

- **Never** repost or clip other people's videos, forfeit videos especially (private people, often minors).
- **Never** use creators' faces, thumbnails or voices, or the Premier League's or FPL's logos, photos or purple brand. Names, numbers and our own graphics only.
- **Never** claim a result the data doesn't show. Losing weeks get posted too.
- No browser bots clicking "post" (account bans).

## Approaches considered

1. **Fully automatic, data-driven posts in the daily job, plus a weekly AI writer (picked).** Code picks the numbers, Claude writes the hooks and scripts around them, code renders and posts. Each part can be tested on its own.
2. **Scheduling tool (Buffer, Later, Metricool) fed by exported files.** Less code, but those tools hit the same TikTok audit wall, cost money per channel, and still need something to make the posts.
3. **A Claude agent that does everything in one go (finds data, writes, renders, posts).** Simplest to describe, but a wrong number is invisible until it's public. The numbers must come from tested code, not from the writer.

## Design

### Parts

```
daily GitHub job (exists) → build_all → xp_components, model_team, track_record → data-latest release
content workflow (after it)
  └─ src/content_posts.py      pure functions: tables → PostSpec (numbers only)
  └─ src/content_script.py     hook + body: Claude (optional) or template, checked against the spec
  └─ src/content_render.py     PostSpec → slides (JPEG, 1080×1920 TikTok, 1080×1350 Instagram)
  └─ src/content_publish.py    Instagram API (auto) / Telegram to phone (TikTok) / approval issues
  └─ src/content_run.py        which slot is due today; data/content/posted.json
tests/test_content.py          every number shown is in the spec; checker; calendar; slides; posting (mocked)
```

### The weekly calendar (D = the gameweek deadline)

| When | Slot | Source |
|---|---|---|
| D−4 | **Results / receipts**: model team's score vs FPL average, vs creators' real teams; the track record line (9/9 GWs vs FPL's prediction) | `model_team_gw`, `track_record`, creators' public teams via the FPL API |
| D−3 | **Avoid these popular players**: high ownership, low xP for the coming weeks | `xp_components` + ownership from snapshots |
| D−2 | **Transfer targets**: best xP over the next 6 GWs for the price, by position | `xp_components`, prices |
| D−1 | **Best captain**: top 3 with xP and chance of a goal | `xp_components` |
| after the model decides (~D−2) | **The AI's team this week**: transfers and captain, with its reasons | `data/model_team/gwNN.json` |
| one-offs | "I built an AI that plays FPL", "how it scores a player in 30 s" | site content |

Titles copy the format that works: `<what> For FPL GW<n>🚨`. Tags: `#fpl #fantasypremierleague #fpltips #fplcommunity #gw<n>` (+ `#fpltok` on TikTok). Every caption ends with the link-in-bio line.

### Format (revised 2026-12-09, during the build)

**Slideshows, not voiced videos**, for every weekly post: TikTok photo mode (1080×1920) and Instagram carousels (1080×1350). The owner raised it, and the research agrees: the top account (CantWinFPL) is a face-cam creator, so an AI voice over our cards would be a weaker copy of that, while list content ("5 players to avoid") is native to swipeable slides. It also lets the owner add a trending sound when posting on TikTok, which the API can't. Voice comes back only for ideas that need narration (a story, an explainer), proposed one at a time. ElevenLabs is no longer needed.

- Cover (hook + one line + SWIPE), one slide per player (name, club, the number on a scoreboard block, what it means, detail), end slide with the site and "link in bio".
- The site's look: navy, pitch green, Barlow Condensed; no photos or logos.

### Posting (revised)

- **Instagram:** a Creator account; the Content Publishing API posts the carousel automatically with a never-expiring Facebook Page token (`src/content_setup_instagram.py` makes it and stores it as a GitHub secret). Images are served from the `content-media` GitHub release.
- **TikTok:** the slides and caption go to the owner's phone through a Telegram bot; posting is a few taps, including choosing a sound. No TikTok developer app needed for now.
- **Approval (until 2026-12-24):** posts that name a creator wait as a GitHub issue; the owner comments "post" to publish it.

### What you set up (once, ~30 min, I'll give exact steps)

1. Instagram account switched to Creator, a Facebook Page linked to it, a Meta developer app.
2. A TikTok account (no developer app while posts go through the phone).
3. A Telegram bot (for TikTok hand-off) and, optionally, an Anthropic API key for the hooks.
4. Paste each key into GitHub secrets with the commands I give you. I never see or type passwords.

### Follow-up (separate, after this)

**"Who's getting the forfeit?"** app page: enter a mini-league ID, the model predicts each manager's points and chance of finishing bottom. Turns the forfeit trend into opt-in sharing.

## Left to the builder

- Finding creators' team IDs from their public posts; which creators (start with FPL Mate and FPL Focal).
- Exact timing of each slot in the daily job's schedule.
