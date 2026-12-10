# Content agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ~5 slideshow posts per gameweek (TikTok + Instagram) made from the engine's tables, rendered and posted with no work from the owner beyond one tap per TikTok video.

**Architecture:** Four flat modules in `src/` (the repo's style): `content_posts` (tables → `PostSpec`, numbers only), `content_script` (spec → voiceover lines + caption; Claude writes, a checker rejects any number or name not in the spec, template fallback), `content_render` (Pillow cards + ffmpeg video, ElevenLabs voice in `content_voice`), `content_publish` (Instagram Graph API, Telegram hand-off for TikTok, GitHub-issue approvals). `content_run` decides which slot is due and keeps `data/content/posted.json`. A separate workflow runs after the daily data job.

**Tech Stack:** pandas, Pillow, ffmpeg (subprocess), requests, ElevenLabs TTS (with timestamps), Anthropic SDK (optional writer), Instagram Graph API (Facebook Login, never-expiring Page token), Telegram Bot API, `gh` CLI.

**Spec:** `docs/superpowers/specs/2026-12-09-social-content-design.md`

> **Revised during the build (owner's call):** weekly posts are slideshows, not voiced videos. Task 3 became slides only (`content_render.render_slides`); `content_voice` was dropped; TikTok goes to the phone via Telegram.

## Global Constraints

- Every number in a post comes from a tested table; the writer may not add numbers or names (`check_script` enforces).
- No other people's footage, no PL/FPL logos or photos, no FPL purple. Names, clubs, numbers, our own cards.
- Titles: `<what> For FPL GW<n>🚨`. Tags: `#fpl #fantasypremierleague #fpltips #fplcommunity #gw<n>`, + `#fpltok` on TikTok.
- Video 1080×1920, 30 fps, H.264 + AAC; carousel 1080×1350 JPEG.
- Posts that name a creator wait for approval until `approval_until` (2026-12-24) in `data/content/config.json`.
- Content failures never break the data job (separate workflow).

## Review Focus

1. A gameweek with a blank/double for a listed player: fixture label shows "no match" / both opponents; xP sums both.
2. Fewer than n popular players qualify (early season, low ownership): the post shows what qualifies, or is skipped when none.
3. A run that crashes half way: re-running doesn't double-post (posted.json written per platform as soon as each succeeds).
4. No API keys (local, tests, forks): `--dry-run` renders everything; missing keys skip that platform with a log line, never crash.
5. Writer output with an invented number, a wrong name, or the wrong number of lines: falls back to the template.

---

### Task 1: Post specs from data (`src/content_posts.py`, `tests/test_content.py`)

**Produces:** `Row(name, club, value, detail)`, `PostSpec(slot, gw, title, hook, rows, numbers, names, names_creator, extra)` with `.post_id` = `f"gw{gw}-{slot}"`, `to_dict`/`from_dict`; `player_table(xpc, players, teams, prices, gw) -> DataFrame` (index player_code: name, club, position, price, owned, xp_gw, xp6, fixture); `avoid_popular(tbl, gw)`, `transfer_targets(tbl, gw)`, `best_captain(tbl, gw)`, `ai_team(decision, tbl)`, `results(gw_row, track, creators)`; `hashtags(gw, platform) -> list[str]`.

- [ ] Tests (synthetic tables): xp6 sums 6 GWs; avoid picks owned ≥ 15% with the biggest same-position, within-£0.5m xp6 gap and names the alternative; captain is top xp_gw; ai_team lists sells→buys and captain; results compares points with FPL average; every value shown appears in `spec.numbers`.
- [ ] Implement, run, commit.

### Task 2: Script + caption with guardrail (`src/content_script.py`)

**Produces:** `template_lines(spec) -> list[str]` (len = len(rows) + 2: hook, one per row, outro), `numbers_in(text) -> list[float]`, `check_lines(lines, spec) -> list[str]` (problems), `write_lines(spec, client=None) -> list[str]`, `caption(spec, platform) -> str`.

- [ ] Tests: template passes its own check; an invented number, an unknown capitalised name, or wrong line count fails; `write_lines` with a fake client returning bad output falls back to the template; caption ≤ 2,200 chars and ends with tags.

### Task 3: Voice + render (`src/content_voice.py`, `src/content_render.py`)

**Produces:** `Word(text, start, end, line)`; `words_from_alignment(alignment, lines)`; `estimate_words(lines, wps=2.7)`; `speak(lines, out_mp3, api_key, voice_id) -> list[Word]`; `caption_chunks(words, max_words=3)`; `render_cards(spec, lines, out_dir) -> list[Path]`; `render_carousel(spec, out_dir) -> list[Path]`; `render_video(spec, lines, words, audio, out_mp4)`.

- [ ] Tests: alignment → words with right times and line index; chunks never span two lines; `render_video` (silent, estimated timing) writes an mp4 whose ffprobe duration ≈ last word end + 1 s (skipped if no ffmpeg).

### Task 4: Publish + run (`src/content_publish.py`, `src/content_run.py`, workflows)

**Produces:** `due_slots(now, deadline, gw, posted, decision_exists, prev_finished) -> list[str]` (windows in days before deadline: results ≤5, avoid ≤3.6, targets ≤2.6, captain ≤1.6, ai_team when a decision exists; ≤2 per run, soonest-closing first); `Instagram.post_reel / post_carousel`; `send_telegram`; approval issues via `gh`; `main(--dry-run, --slot, --approve N)`.

- [ ] Tests: due_slots on a Saturday-deadline week gives results Tue, avoid Wed, targets Thu, captain+ai_team Fri, nothing twice; Instagram client calls (mocked) create → poll → publish in order; posted.json records each platform.
- [ ] `.github/workflows/content.yml` (after fpl-snapshot succeeds), `.github/workflows/content-approve.yml` (issue comment "post" by the owner).
- [ ] Dry run on real data, look at the cards and the video.

### Task 5: Records

- [ ] DECISIONS.md, INTERVIEW.md, CLAUDE.md status + layout, plan doc (Progress log, Open items, Skills), `docs/social/SETUP.md` (accounts + secrets, exact steps).
