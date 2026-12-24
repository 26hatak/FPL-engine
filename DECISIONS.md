# DECISIONS.md

What was tried, why, and what happened, with real numbers. Newest first.

## 2026-12-24 (content): TikTok slides start lower

**Rule: on TikTok, keep all text at least 270px from the top** (was 150). The owner saw the top of the slides cropped. Most likely cause: the profile grid shows only the middle 3:4 of a 9:16 slide, which hides the first 240px, and the app's tabs sit up there too. Set in `content_slides.FORMATS`; every slide is checked against it before it's sent, and a test keeps the margin outside the crop. Instagram's slides are 4:5 and didn't change.

## 2026-12-23 (content): five rotating styles, and sending a post again

**Why:** the owner liked the new slides but didn't want every week to look the same: familiar enough to recognise, varied enough not to feel like the same post.

**What the research supports** (`docs/social/research.md`, section 7): keep the cues people recognise, change the surface.
- **Never changes:** typeface, shirts and name plates, amber for the captain and for us, one colour family per kind of post, the last slide's offer.
- **Rotates together, as five styles** (`content_slides.STYLES`): stripes, checks, sash, halves, night. Each has its own background pattern and shade, and its own layout for the squad, rankings, comparisons and covers. Titles rotate too.
- **Order** (`content_decks.style_number`): (slot + gameweek) mod 5. The week's five posts all differ, a kind of post repeats its look after five gameweeks, and in Instagram's three-wide grid no post touches its own style beside or above.

**Not known yet:** whether it helps here. The studies are about ads, music and pictures in a lab, not FPL carousels. To check later: views per style from the platforms' own stats, after at least one full five-week round.

**Send again:** `content_run.py --again gw17-avoid --to tiktok` (also in the workflow form) remakes a post with today's slides. It was needed because the old TikToks were never posted. Avoid, targets and captain can only be remade for the coming gameweek. A post sent before its slot still goes out on schedule. Our Instagram token has no delete permission (`instagram_manage_contents`), so an old post is deleted by hand in the app.

**Trying a branch:** starting the content workflow by hand from a branch now runs that branch's code and doesn't touch `posted.json`.

**Checks:** 345 numbers and names on the GW15-17 decks recomputed straight from the published tables, 0 differences. Every deck is drawn in every style and size with long names in the tests.

## 2026-12-23 (content): the squad is the cover, and slides drawn as web pages

**Why:** the owner wanted posts that look better, with the squad shown when the team is announced. The old team post opened with a headline (text and up to three faces), and then gave each starter his own slide. On TikTok's #fplteam page most covers show a full pitch (`docs/social/research.md`, section 6).

**What:**
- `src/content_decks.py`: PostSpec + tables → a deck (plain data: which slides, which numbers). Players come from the spec's rows or the model team's decision, never picked again.
- `src/content_slides.py`: a deck → JPEGs, drawn as HTML in headless Chromium. Player photos as before; without one, a drawn shirt in the club's colours.
- **Shorter posts:** team = squad on the pitch, transfer(s), why this captain, end (was up to 14 slides). Results = the same pitch with real points, AI against average and best (or creators), top three, end. Avoid = cover, one comparison per player, end. Captain = 2 slides, targets = 3.
- One flat colour per kind of post: grass, red, amber, navy.

**A slide that doesn't fit is never posted:** the page checks itself for cut-off, overlapping or unsafe-area text and raises `LayoutError`. `content_run.make` then tries the deck without the writer's hook, and last the old Pillow slides (`content_render.py`, kept for this). A missing browser takes the same path.

**The writer's hook** only appears on headline covers (avoid, targets), and only up to 32 characters. The other covers carry a number or the squad.

**Avoid post, wrong pick:** GW17's post went out on Dec 23 leading with João Pedro (24% owned, 2.0 points over 6 gameweeks). FPL lists him as fit, but the model gave him a 20% chance to play, probably because it still sees the weeks he missed. `content_posts.likely_returning` now leaves out anyone fit with under 40% to play. It's a guard on the post, not a fix: the model's minutes for returning players are still too low, and the website's Picks page ("overrated") still shows him.

**Decimals:** a ranking shows two decimals when one would give a false tie (GW16 captain: 5.38 and 5.35).

**Approval posts:** the deck is saved with the queued post, so the approved slides are the ones the issue showed. `content-approve.yml` now installs Chromium too.

**Tests:** new `tests/test_content_decks.py` (25). The five that draw need a browser and are skipped in the data job, which has none.

## 2026-12-15 (content): run every 3 hours, and survive one platform failing

- **What happened:** GW16's "avoid" post was due on Dec 16 (03:10 UTC). Instagram refused it with a 400, and the crash also stopped the TikTok hand-off. The reason wasn't in the log: `raise_for_status()` reports only "400 Bad Request", and Instagram explains itself in the reply's body.
- **Schedule:** the content job now also runs every 3 hours. It used to run only after the data job, which GitHub starts 12-20 h late and skipped on Dec 10, while each post has a one-day window. This helps but isn't a guarantee: GitHub started the hourly deadline check only 6 times from Dec 12 to 16, so expect fewer than 8 starts a day. Check the real start times after GW16.
- **Errors say why:** the log shows Instagram's message, code and subcode.
- **Independent platforms:** one failing doesn't stop the other. The failed one is recorded under `failed` in `posted.json`, so the post stays due and the next run sends only what's missing. The run still goes red, so GitHub emails.
- **No double posts:** retries make duplicates possible, so (1) `posted.json` is committed even when the run fails, and (2) if the publish call errors, the container's status is checked first: `PUBLISHED` means it went live.
- **Results numbering (Dec 16):** GW15's results go out before GW16's deadline and are saved as `gw15-results`, but the calendar looked for `gw16-results`, so the slides were remade on every run (no double posts; it would have opened an approval issue per run once creators are added). One function, `content_run.post_id`, now names posts for both; the old calendar test had the wrong name in it too. "No data" also no longer cancels the results post: the snapshot says a gameweek is finished a few minutes before its score is published, and a 3-hourly run can land in between.
- **Why not retry inside one run:** a refused token or a blocked account doesn't fix itself in seconds. The 3-hourly schedule already is the retry.

## 2026-12-11 (content): the AI's whole team, its pitch, and weekly sound picks

**Why:** the owner saw that the AI's-team post had only 6 slides. On a wildcard (GW15) it showed the 3 highest-predicted starters + the captain, so a "team" post didn't show the team. They asked for all 11 players plus a picture of the team in formation "like the website's wildcard pitch", and for trending TikTok sounds to become part of the weekly cycle.

**What changed:**
- `content_posts.ai_team`: every starter, in team-sheet order (GK, DEF, MID, FWD), each with this GW's xP. A transfer in says who he replaced and the gain over 6 GWs; a buy who starts on the bench comes after the XI. Each row has a `rank` (captain, then transfers, then xP).
- **Pitch slide (slide 2):** `src/content_pitch.py` builds the website's own pitch HTML (`app/pitch.py`, split into `pitch_html` + mount) on a standalone page with the site's fonts embedded, and a headless Chromium (Playwright) screenshots it. Snipping the code instead of the hosted site: no dependence on Streamlit Cloud being awake, and no second drawing that drifts from the site. If the browser is missing or anything fails, the post goes out without that slide.
- **Platform limits:** TikTok gets cover + pitch + 11 + end = 14. An Instagram carousel posted through the Graph API holds at most 10, so `content_render.rows_for` keeps the highest-`rank` rows (captain, transfers, best xP), still in team-sheet order: cover + pitch + 7 + end. Telegram albums hold 2–10 photos; `send_telegram` used to cut at 10 silently, now it sends albums of 10 in order (a single leftover as one photo).
- **Weekly sound picks:** `src/content_sounds.py`. Once per ISO week, Claude (Opus 5.5 with the `web_search_20260209` tool) searches for sounds trending on TikTok, weighted toward football/FPL videos, and returns 3 picks as JSON, each with the URL of the page that shows it trending. Picks without an https source are dropped, so a sound from memory never gets through. The picks go into the Telegram note under each TikTok post, the ones that suit that slot first, plus a link to TikTok's trending-music page. `data/content/sounds.json` keeps every week's picks (committed by the job), so later we can compare views by sound.

**Why search, not scrape:** TikTok has no public API for trending sounds, and chart sites (Creative Center, Tokchart) change their pages and may forbid scraping. A web search reads them like a person and can judge what suits football slideshows; it costs a few cents a week. Without `ANTHROPIC_API_KEY` the note just links the trending list.

**Research on the day (2026-12-10, by hand):** chart tops were Christmas songs ("Christmas" by Axby, Mariah Carey, Brenda Lee), "Gonna Make You Sweat" led one creator-usage sample, and "Skepta edits" were the newest football-TikTok trend. A Business TikTok account can only use the Commercial Music Library, so some chart songs won't appear there.

**Tests:** `tests/test_content.py` 43 → 53 (whole XI on a wildcard, bench buy after the XI, 13/10 slides per platform, 14/10 with the pitch, the pitch page is the website's HTML, albums of 10, the sound note), new `tests/test_content_sounds.py` (9: parsing, dropping unsourced picks, once per week, no key or a failed search). Suite 206 → 223.

## 2026-12-10 (slide style): football-edit slides with player photos

**Why:** the owner's verdict on the first slides: "so AI-coded". It was the same flat navy card every time, with a pill label and a grey box: nothing on the screen said football.

**What changed (`src/content_render.py`):**
- Every player slide has his photo cut-out (the Premier League's own 500×500 transparent PNG, the same source the website hotlinks), over his club's shirt colour fading to near-black, with film grain, speed streaks and his surname huge and outlined behind him.
- The name is slanted like a kit font. The number sits on a tilted sticker with a hard shadow.
- Avoid slides put the cheaper, better pick in a circle with "GET INSTEAD", and transfer slides do the same with who was sold (`Row.photo`, `vs_photo`, `vs_label`, `vs_value`).
- The cover fans out the post's players under the headline. The page count moved to the top right, so nothing important sits under TikTok's caption.
- Slides are built as a background plus sprites, each with an entrance. A still is the last frame, so the same code can play the entrances as a video (`render_video`: photo rises, name slams in with a shake, number counts up, flash on each cut; checked frame by frame).

**Video, then not:** the video edit works (11 s, 9 MB for a 3-player post, 27 s to render), but the owner said slides on TikTok are fine. Photo-mode slideshows are also what the big FPL accounts post. So the weekly run sends slides only, and `render_video` stays (tested) for a post that needs motion. Its ffmpeg binary (`imageio-ffmpeg`) isn't in `requirements.txt`, so the daily job doesn't download it.

**Risk accepted:** the photos belong to the Premier League. FPL fan accounts use them all the time, and the realistic downside is a takedown of one post. If that happens, `make()` can pass `photos=None` and every slide still renders without them (tested).

**Tests:** `tests/test_content.py` 26 → 35: photo codes on rows, slides with fake photos at both sizes, a missing photo falls back, the count-up keeps the number format, frames move in and the last frame is the still, the video's frame count matches its slides, the photo cache and an offline photo, and an .mp4 going to Telegram as a file.

## 2026-12-10 (picks page): popular, underrated, overrated, take the risk

**Why:** visitors asked for a dashboard of who to look at, in the groups FPL managers already talk in. Each group is a rule on numbers the site already has (xP, price, ownership, FPL news, fixtures), so it can be tested and stated in words.

**What:** `src/picks.py` (`picks_table` → `popular`, `underrated`, `overrated`, `take_the_risk`, `all_groups`); page `app/views/picks.py` (`/picks`): the top player of each group as cards, then one table per group, a position filter, click a row for the player's breakdown. Every cut-off is a named constant the page prints in words.

**Rules (GW15–20):**
- **Popular:** the 10 most-owned, whatever their status (an injured popular player is news). Flagged when also overrated.
- **Underrated:** owned < 5%, available, xP over 6 GWs in the top 25% of his position; most xP per £m first. The top-quarter bar is there because xP per £m alone is topped by £4m benchwarmers.
- **Overrated:** the "avoid" post's rule, shared code (`content_posts.better_alternatives`): owned ≥ 15%, a/d, and a same-position player costing at most £0.5m more predicted ≥ 2 points more over 6 GWs. **Changed for both:** the alternative must now be available (status a); before, an injured player with a good 6-week xP could be suggested (xP only discounts the next GW for an injury flag). GW15's avoid post is unchanged (Cherki→Barnes, Gvardiol→Hill, Calafiori→Hill).
- **Take the risk:** owned < 10%, available or doubtful, ≥ 25% chance of playing next GW, ranked by **xP if he plays** = Σ xp / p_play. Exact, not a heuristic: a player who doesn't play scores 0, so E[pts] = P(plays)·E[pts | plays]. Each row says why it's a risk: doubtful (FPL's news), may not play (< 80%), easy fixtures (club among the 5 lowest average FPL difficulty over 6 GWs, ties included), else differential. Underrated players shown aren't repeated.

**Real counts (679 players, data as of 9 Dec 22:26 UTC):** 113 qualify as underrated (top 10: 7 DEF, 3 MID; #1 Ahoka £4.4m, 0.3% owned, 25.3 xP), 16 overrated (#1 Cherki, 21% owned, 8.0 vs Barnes 30.1), 290 take-the-risk candidates (141 differential, 73 easy fixtures, 66 may-not-play, 10 doubtful), 7 clubs / 233 players on an easy run. 7 of the 10 most-owned are overrated, Haaland, Raya and Evanilson not. That many reflects the model (it underrates premiums and well-owned regulars) as much as the crowd.

**Leakage:** none on the page (it recommends from today's data). If these groups are ever backtested, ownership, status and news must come from the pre-deadline snapshot (`players_daily`), never the latest `prices`.

**Bug found in the browser:** a table's selection is a row number, so after changing the position filter, the selected row pointed at a different player and reopened his dialog. Fixed by keying each table on the filter.

**Tests:** `tests/test_picks.py` (10) on eight hand-checkable midfielders: xP-if-plays division (and no division by zero), fixture runs with ties, each group's members and order, an injured alternative never suggested, the position filter applied after the rules. The page renders headless in `tests/test_app.py`. Full suite: 186 passed.

## 2026-12-10 (content agent): social posts that can't state a wrong number

**Why:** the website needs visitors. FPL players live on TikTok and Instagram, and the engine already makes the numbers those accounts post by hand.

**Research (TikTok pages read Dec 9, GW15 week; `docs/social/research.md`):**
- CantWinFPL (68.6K followers) posts the same 5 slots every gameweek, 33K–157K views each; "Avoid These Popular Players" is the best (157K, 124K, 126K for GW15/14/13).
- FPL Mate: routine tips 2.5K–63K, "I am 12th in the WORLD" 168K: results and receipts spike.
- `#fpl` is shared with a Vietnamese esports team (about half the tag page), so it always goes with `#fantasypremierleague #fpltips #fplcommunity #gwNN`.
- `#fplforfeit` is mostly school mini-league accounts ("yr11 fpl forfeits"). **Not clipping those:** private people, often minors, and reposting is a copyright takedown.

**What:** `src/content_posts.py` (tables → `PostSpec`: rows and every number the post may show), `src/content_script.py` (hook + body: Claude Opus 5.5 at low effort when `ANTHROPIC_API_KEY` is set, else a template; `check_text` rejects any number or capitalised name not in the spec, and any failure falls back to the template), `src/content_render.py` (Pillow slides, 1080×1920 TikTok and 1080×1350 Instagram), `src/content_publish.py` (Instagram Graph API carousel; Telegram album to the owner's phone for TikTok; GitHub issues for approval), `src/content_run.py` (calendar + `data/content/posted.json`), `.github/workflows/content.yml` (after each successful data run) and `content-approve.yml` (comment "post" on an approval issue).

**Calendar** (days before the deadline; a slot posts only inside its own window, so a squeezed midweek gameweek skips stale posts; ≤ 2 posts a run): results ≤ 5 (once last GW is finished), avoid ≤ 3.6, targets ≤ 2.6, captain ≤ 1.6, the AI's team as soon as the model team decides. Daily job at 07:17 UTC + Saturday deadline → Tue results, Wed avoid, Thu targets, Fri captain + AI team.

**Avoid rule:** owned ≥ 15%, not injured/suspended/unavailable (everyone knows to avoid those; doubtful players stay with FPL's news), and a same-position player within +£0.5m is predicted ≥ 2 points more over 6 GWs. GW15 example: Calafiori (42% owned) 15.0 vs Hill (£5.8m) 27.5.

**Changed during the build:** voiced videos → slideshows for every weekly post (the owner's call; the top account is a face-cam creator, so an AI voice over cards is a weaker copy, while list content suits swiping and a trending sound can be added by hand on TikTok). ElevenLabs dropped; voice only for one-off story ideas.

**Platform limits:** TikTok's Content Posting API makes unaudited apps post private-only, so TikTok goes to the phone (a few taps, including picking a sound). Instagram's API needs a professional account linked to a Facebook Page; a Page token made from a long-lived user token doesn't expire (`src/content_setup_instagram.py` makes it and stores it as a GitHub secret).

**Tests:** `tests/test_content.py` (26): six-week sums, blank-GW labels, avoid/targets/captain/AI-team/results picks on hand-checkable data, every shown value in `spec.numbers`, the checker rejecting invented numbers and names, writer fallbacks (bad JSON, API error), slide sizes, the weekly calendar, Instagram create → poll → publish order (mocked), per-platform records. Not yet run against the real Instagram, Telegram or Claude APIs (no accounts yet).

## 2026-12-14: the AI's-team post waits for the final decision

**Why:** the post went out as soon as a decision existed, i.e. from the early pick up to 48 h before the deadline. With the final decision (1–4 h before, after team news) it could show a different team from the one that plays.

**What:** `content_run.ai_team_ready` lets the post through only for a final decision (decisions without a stage, like GW15, count as final). `deadline.yml` now calls `content.yml` right after its final run. If the final run failed, it passes `early_ai_team`, and the early pick is posted instead so the week still gets its post. The daily content run no longer posts early picks.

**Trade-offs:** the post now goes out about 3 h before the deadline instead of one or two days before, so fewer people see it before they set their teams. If GitHub skips every check in the window, there is no AI's-team post that week; the decision itself still stands. The other daily posts are unchanged.

## 2026-12-10: the model team decides with the latest team news

**Why:** knowing who plays is the biggest lever we have measured (2026-11-24: a minutes oracle lifts Spearman 0.720 → 0.903). The daily job ran at 07:17 UTC and the model team decided in the first run within 48 h of the deadline, so for a Saturday 13:30 deadline it decided on Friday morning, before most press conferences. FPL already turns press-conference news into structured fields (status, chance_of_playing_next_round, news) within hours; the problem was timing, not the source.

**What:** two stages. The first run within 48 h writes an early decision (`"stage": "early"`, the fallback). An hourly GitHub Actions check (`.github/workflows/deadline.yml` + `src/deadline_gate.py`, standard library only, one request to FPL and, near a deadline, one to the repo's public files) starts a full run when a deadline is 1–4 h away and the decision isn't final: fresh snapshot, rebuilt predictions, and the final decision (`"stage": "final"`, with a `revised` note saying why). If that run fails, the early pick stands. Decisions without a stage (GW15) count as final, so two-stage starts at GW16. `concurrency` stops two runs pushing at once.

**Two problems caught before merging:** (1) GitHub starts this repo's scheduled jobs hours late (from Nov 28 to Dec 11 the 07:17 UTC job started about 2 to 21 hours late), so a check that only acts inside a 3-hour window could miss it. A check landing up to 8.5 h before the deadline now waits and goes ahead at 3.5 h. Still not guaranteed: if every check that morning is skipped, the early pick stands. (2) The check started as a job inside `fpl-snapshot`, but the content agent runs after every successful `fpl-snapshot` run and a run with a skipped job counts as successful, so it would have started hourly. It is its own workflow now, calling the data job (`workflow_call`).

**Why not scrape news sites (considered):** no point-in-time archive of past press conferences, so it couldn't be backtested; text → P(start) is its own model needing calibration; most sites forbid scraping or are paywalled. If wanted later: log a permitted source with timestamps from day one, evaluate after a few weeks.

**Leakage note:** the extra snapshot is taken before the deadline, so it is point-in-time. Past gameweeks' `snap_*` features came from the 07:17 snapshot, the current one's from a fresher one: a small, deliberate shift in favour of better information.

## 2026-12-10: the model team plans its future transfers from week one

**Why:** the model team's first week used the wildcard optimizer, which holds one squad for all six weeks: it values a player by his six-week total and never plans a transfer. But the team *will* make a free transfer every week, so the first squad should be chosen knowing that. A player whose good run starts next week can be bought next week; this week's slot can go to someone with a good fixture now. (From the second week on, the planner already did this: it plans six weeks of transfers on each week's own xP and makes only this week's moves.)

**What:** `plan_transfers(..., wildcard_first=True)`: the first week allows unlimited free transfers (picking 15 from £100m with nothing owned), then the normal rules apply (1 free a week, bank up to 5, −4 per extra). The independent checker and the free-transfer replay know the rule too. `model_team` uses it for the first week and now saves the planned moves for later weeks (`plan_ahead`), which the Watch it play page shows as "The plan ahead".

**Numbers (GW15–20 predictions as of Dec 9, 22:26):**
- Planner objective (discounted 0.9/week, −4 per hit): plan-ahead **273.1** vs fixed squad **270.9**.
- XI xP over six weeks, captain doubled, undiscounted: **340.3 vs 337.4** (+2.9, under 1%).
- First-week squad: 14 of 15 the same. The one change is the timing case: Thiaw (£4.9m, 4.28 xP in GW15) instead of Muharemović (£5.3m, 3.82 in GW15 at Liverpool, 4.77 in GW16), with Thiaw → Muharemović planned for GW16 (+4.0 xP from then on). Later planned moves: De Cuyper → Branthwaite (GW17), Branthwaite → Elvedi (GW18), Haaland → Isak (GW19), Gomez → B.Fernandes (GW20).
- Same answer with a 175-player pool as with 118; solves in ~6 s.

**Why the gain is small, and why it still matters:** most of a six-week squad is the same either way; the difference is a handful of timed moves, each worth a point or two in expectation. Each planned move also chases a small predicted edge, so it is exposed to the optimizer's curse; the later moves will change as predictions update (rolling horizon). The structure is right: the model's real rules (one free transfer a week) are now in the first decision too.

**GW15 re-decided (Dec 10, 01:26 UTC, before the Sat 13:30 deadline):** `python src/model_team.py --redecide "<reason>"`, a new option that re-runs the same algorithm for the *next* gameweek only and writes a `revised` field (first version's time + reason). The rule became "never edited after the deadline"; both versions are in git, and the Watch it play page says it was re-made and why. Only change: Thiaw in for Muharemović (planned back in GW16), Silva to the bench; captain Barnes, vice Haaland unchanged; bank £1.2m. The real FPL team was updated to match.

**Guard:** `test_planning_ahead_never_loses_to_a_fixed_squad`: on real data, holding the fixed squad is one of the plans plan-ahead considers, so its objective must be at least as high, and the week after must start with exactly 1 free transfer.

## 2026-12-09 (model team): the model plays FPL in public

**Why:** a walk-forward Spearman is a statistic; a team with a season score is a result anyone can check, and it tests the whole chain (xP → optimizer → transfers → points) instead of only the ranking.

**What:** `src/model_team.py` + the "Model team" page.
- **GW15 (first week): a wildcard from £100m.** Expected 54.8 points with Barnes captain, £0.8m left. Decided Dec 9, 23:04 UTC, 62 h before the deadline (forced, as the first squad).
- **Every week after:** the daily job decides in its first run within 48 h of the deadline, using the transfer planner on the team's real state (selling prices, bank, banked free transfers) and making only this week's moves. Hits are allowed when the planner thinks they pay. Commits `data/model_team/gwNN.json`; never edited after its deadline (see 2026-12-10 for the one before-deadline re-decision).
- **Scored like FPL:** auto-subs (first bench player who played, if 1 GK / 3+ DEF / 1+ FWD still holds; GK only for GK), captain doubles or the vice-captain if he didn't play, −4 per hit. Compared with FPL's average and highest score each week, and with its own expected points (the gap = the optimizer's curse, measured).
- **Mirror:** the same moves on a real FPL team for an official rank: "FPL Engine Model", team ID 11399814 (`data/model_team/config.json`). GW15 entered on Dec 10: same 15 players, £0.8m in the bank, same XI, bench order, captain and vice, checked against the decision file before saving. Entered by hand, so the paper team is the record.

**"Watch it play" page (replaces the plain Model team page):** a gameweek picker replays each week in four steps: what it knew (data time, hours before the deadline, bank, free transfers), the transfers (each out → in with both players' xP over the planning horizon), the captain against the next two options, and what happened (points, captain points, auto-subs, against expected and the FPL average). To make that possible each decision now saves its reasons: `xp_horizon` (squad and sold players), `horizon_gws`, `captain_options`, `xp_as_of`. GW15 was re-decided to include them before it was ever committed; same squad, as the solver is deterministic. Checked on a throwaway two-week history (GW14 scored with real points: 55, one auto-sub; GW15 with one forced transfer), never committed.

**Why 48 h:** late enough for most team news (press conferences are 1–2 days before), early enough to copy the moves to the real team. **No chips yet.**

**Tests:** `tests/test_model_team.py`: auto-subs (formation, GK-for-GK, no one played), captain/vice, hits, free-transfer banking up to 5, the decision window, and real-data decisions for the first two weeks that pass both independent rule checkers.

## 2026-12-09 (math page): "Where the numbers come from"

**Why:** in an interview, "how is xP calculated?" is the first question. A page that answers it with the real formulas, and a worked example a person can check by hand, beats explaining it from memory.

**What:** `app/views/the_math.py` ("The math" in the top nav, `/math`), four tabs:
- **Expected points:** the nine-part sum in LaTeX, then a worked example. Pick any player and five of the nine parts are recomputed from his published drivers, with his numbers substituted, and checked against the stored prediction (✓). The other four need inputs the site doesn't publish, so they're shown as values.
- **The drivers:** minutes, empirical-Bayes shrinkage (the formula, the measured m table, and an interactive curve: how fast a hot streak earns trust), fixture strength with home advantage, Poisson clean sheets with an interactive λ chart, E[⌊X/k⌋] for saves and goals conceded, DefCon, bonus, cards.
- **The optimizers:** the wildcard MILP (objective and every constraint), the transfer planner's squad, money and free-transfer flows, selling price, no-good cuts.
- **Measuring it:** within-position Spearman, MAE, the bootstrap over gameweeks, and the walk-forward / leakage tests.

**Guard:** `tests/test_app.py::test_math_page_formulas_match_the_model` recomputes those five parts for every single-fixture player from the published drivers and requires them to match the model to 1e-6. If the model changes and the page's formulas don't, the daily job fails. Named `the_math.py`, not `math.py`, so it can never shadow Python's `math` module.

## 2026-12-09 (latest): hover and click on players, a site theme, charts that show the gap

**Hover and click.** Hovering over a player on any pitch opens a card with his price, ownership, chance of playing, six weeks of xP with opponents, and this week's three biggest sources of points. That part is pure CSS, so it costs the server nothing. Clicking (or Enter, or a tap on a phone) opens his full breakdown in a dialog. Plain HTML can't talk to Python, so the pitch is now a Streamlit `components.v2` component: a few lines of JavaScript send the clicked player's code back, the page reruns, and `st.dialog` opens `player_view.render_player`. The Players page uses the same function, and its rows are now clickable.

**Charts (the dataviz skill's method: the form first, colour last, then validate).**
- "Did we beat FPL?" is a gap from a baseline, so it is a diverging bar per gameweek: FPL is the zero line, and the 95% interval sits as a shaded band around the average gap. It's on the home page and leads the Track record page.
- The three predictors over time use emphasis: v1 in pitch green, FPL in dark grey, last-5 in light grey and dashed, with direct labels. Lines are straight because smoothing overshoots between gameweeks and shows values that never happened.
- The xP breakdown uses the skill's colour-blind-tested 8-colour order. The validator passed it: worst adjacent CVD ΔE 11.8, normal vision 20.5. Cards and goals conceded fold into one "Deductions" part to stay within 8 colours.

**Theme.** Barlow Condensed for headings (kit numbers, stadium signage) and Barlow for text. Floodlight white, navy ink and pitch green; FPL's own purple and neon are avoided so the site doesn't look like their brand. Navigation moved to a top bar.

**UI review (ui-design-review skill) found and fixed:**
- The home page was blank for about 10 s on a cold start, so the title now renders before the solve.
- My transfers was a dead end, so it now has a button and steps for finding your team ID.
- The pitch hint said "hover", which phones can't do.
- Intros ran to about 150 characters per line, so text is now capped at 78 characters.

Also fixed: an invalid `£.1f` axis format blanked the budget chart without any error (Vega-Lite fails silently, so look at every chart after a change).

## 2026-12-09 (later): the website gets a pitch, photos and a Wildcard of the Week

**Why:** tables don't sell the project in a 2-minute demo. A pitch with the players in formation is what every FPL user recognises at a glance.

**What:** `app/pitch.py` draws an XI by position rows (GK, DEF, MID, FWD), so any legal formation lays itself out, plus the bench, a captain badge, injury flags (`chance_of_playing_next_round`), club badges and each player's xP and fixture. Used for:
- **Wildcard of the Week** on the home page: the optimizer's best 15 from £100m for the next 6 GWs, this week's XI and captain, plus the top 3 captain picks.
- **Wildcard page:** a gameweek switch, so you can watch the XI and captain change week by week; a captain-per-week table.
- **Player page:** a profile card (photo, club, price, xP, P(plays), ownership, injury news).
- **Plan my transfers:** your current team on the pitch, and each option's team after its transfers, new signings tagged IN. `planner.TeamPlans` now also returns the no-transfers plan (`current`).

**Choices:**
- **Images are hotlinked, not copied.** The visitor's browser loads photos, shirts and badges from the Premier League's own servers; nothing goes in the repo, and the footer credits the Premier League. The photo id is FPL's `code`, our `player_code`, so no extra lookup table. A player with no photo yet falls back to his club shirt.
- **Everything from the API is HTML-escaped** before it goes into the page (`html.escape`): names and injury news are third-party text. Tested in `tests/test_app.py`.
- **One cached wildcard solve** (`common.wildcard_plan`) feeds both the home page and the wildcard page, and is re-checked by `check_plan` every time.
- **Streamlit gotcha:** a button is only "pressed" on the single rerun right after the click, so switching options would have wiped the plan. The page now remembers the request in `st.session_state` and keeps showing results until an input changes. Also: Streamlit reruns the page script on change but doesn't reload helper modules like `pitch.py`; restart the server after editing them.

## 2026-12-09: track record updated to GW14, and a website

**Track record:** `src/track_record.py` (the last step of `build_all.py`) scores every finished 2026-27 gameweek from GW6. It compares three predictions, each known before the deadline: v1, FPL's `ep_next` from our last pre-deadline snapshot, and last-5. It writes `track_record` (published for the website). `diagnose_spearman.py` section 3 now uses the same functions.

| GW6–14, 6,039 player-GWs | Spearman | Spearman (played) | MAE |
| --- | --- | --- | --- |
| v1 | **0.790** | 0.279 | **1.060** |
| FPL `ep_next` | 0.764 | 0.263 | 1.169 |
| Last-5 | 0.735 | 0.300 | 1.192 |

v1 − ep_next: **+0.026** Spearman, **9/9** GWs, bootstrap over GWs 95% CI **[+0.015, +0.038]**. With 3 more gameweeks the result held (it was +0.029, 6/6 on GW6–11), and the interval stays clear of zero.

**Budget shadow price moved:** on the GW15–20 data the wildcard spends £99.2m and £100m → £105m adds 1.1 xP (about 0.2 xP per £1m). That's no longer zero, but still small for the price of a premium, so the "v1 underrates premiums" reading stands. The website computes the curve live rather than quoting a number.

**Website:** Streamlit (`app/`), five pages: How it works, Track record vs FPL, Player xP (component breakdown + drivers), Wildcard optimizer (with greedy comparison and budget curve), Plan my transfers (team ID → `planner.plan_for_team`). Tests: `tests/test_app.py` renders every page headless (AppTest) on the real tables.

**Environment:** `pip install streamlit==1.45.1` silently downgraded pandas 3.x → 2.3.3, and existing tests began emitting numpy deprecation warnings. Pinned `streamlit==1.68.0` instead, which works with pandas 3.1.2 (no warnings). Lesson: check `pip list` after installing anything with many dependencies.

## 2026-11-27: wildcard MILP and transfer planner built; optimizers switched to v1 xP

**What:** `solve_wildcard` in `src/wildcard.py` and the new `src/planner.py`, both PuLP 3.3.2 + HiGHS, with the formulations in their docstrings. The XI and captain part (`add_lineups`) is shared: the wildcard owns one squad x[p] for every GW, the planner a squad x[p,t] per GW with transfers between them. Each has an independent plain-Python checker (`check_plan`, `check_transfer_plan`), and every test runs its plans through it. 129 tests pass, none skipped.

**Wildcard, next 6 GWs (GW12–17, prices of 2026-11-26), δ = 0.9, bench weight 0.1:**

| Input | MILP objective | Greedy (xP per £m) | In common | Spent | Solve |
| --- | --- | --- | --- | --- | --- |
| v0 `xp` (last-5) | 438.2 | 423.5 | 12 of 15 | £87.0m | < 1 s |
| v1 `xp_components` | 277.2 | 260.2 | 7 of 15 | £93.1m | < 1 s |

Only 5 of 15 players are in both squads: the input matters more than the optimizer. v1 buys Haaland, v0 doesn't. The objectives aren't comparable across inputs (v0's last-5 points are inflated by hot streaks). They're also not predictions of what the squad will score: the optimizer's curse biases them up.

**Shadow price of the budget (re-solve at £90m, £95m, £100m, £105m):** v1 gives 275.1, 277.2, 277.2, 277.2. Above £93.1m an extra £1m is worth **0 xP**, and v0 doesn't spend £87m even with £105m. In real FPL, money is what limits a squad, because premiums are worth what they cost. A budget that doesn't bind means both models squash the top end: they don't predict premiums to outscore mid-priced players by enough. This is the same weakness the planner shows by selling Palmer, and a cheap check to re-run after every model change.

**Planner, real team 2370517 (bank £0.5m, 2 FTs), v1, 6 GWs:**
- No transfers: 243.1. Best options: +23.0, +22.9, +22.6 (Palmer → Tavernier in all three). With `--lock Palmer Haaland`: +22.3, +22.3, +22.0. The top options are tied within a fraction of a point, far inside model noise, so the choice between them is judgement, not optimization.
- **Candidate pool:** your 15, the top 25 per position by 6-GW xP and the 5 cheapest per position (about 120 players instead of 674). Same optimum (266.1) with top 15, 25 and 40 as with the full pool, about 2 s per solve instead of about 6 s. Not provably exact, so it's checked rather than assumed.
- **A bug the checker caught on the first run:** free transfers carried over are modelled as `ft[t+1] <= ft[t] - free[t] + 1` ("≤" because more free transfers never hurt). In the last GW a banked transfer is worth nothing, so the solver may leave `ft` below what the rules give. Decisions were right, the reported count wasn't. Fix: free transfers are now replayed from the chosen transfers after solving (`replay_free_transfers`). Lesson: a slack variable's value is only meaningful where the objective pushes on it.

**Assumptions (in `planner.py`):** prices fixed over the horizon; no chips; banked free transfers worth 0 at the end of the horizon; gains are in xP, not points.

**Next:** the minutes model. Backtest both optimizers on actual points (Phase 4), never on their own xP.

## 2026-11-24: where the ranking skill lives, and a fair FPL bar

**Question:** to raise Spearman, which component should get the effort? And is the past-season FPL bar (`fpl_xp`, 0.759) a fair target?

**How:** `python src/diagnose_spearman.py`, three measurements.

**1. Spread by component.** Within each (season, GW, position), the share of the variance of actual points that comes from each component, cov(component, total) / var(total). Bar rows (32,068), in %:

| Component | All | Played | GK | DEF | MID | FWD |
| --- | --- | --- | --- | --- | --- | --- |
| Appearance | 25.0 | 6.9 | 32.7 | 25.6 | 24.6 | 21.0 |
| Goals | 29.7 | 36.8 | 0 | 14.7 | 38.8 | 48.2 |
| Assists | 11.4 | 12.7 | 1.5 | 7.2 | 16.3 | 9.9 |
| Clean sheet | 17.3 | 18.5 | 40.4 | 38.2 | 4.8 | 0 |
| Saves | 1.0 | 0.7 | 13.4 | – | – | – |
| DefCon | 1.7 | 1.6 | – | 3.2 | 1.6 | – |
| Bonus | 14.2 | 17.7 | 10.9 | 10.9 | 14.7 | 21.5 |
| Conceded, cards | ≈0 | | | | | |

A big share isn't the same as predictable: goals have the biggest share but are mostly luck. Effort should go where share × predictability is largest.

**2. Minutes oracle.** v1 re-run with its minutes features replaced by what actually happened in each match. This leaks on purpose: it's the ceiling a perfect minutes model could reach, not a model.

| v1 variant | Spearman all | Spearman played | MAE |
| --- | --- | --- | --- |
| As built | 0.720 | 0.307 | 1.014 |
| + knows **whether** he plays | **0.903** | 0.304 | 0.825 |
| + knows his **exact** minutes | 0.924 | 0.484 | 0.738 |
| FPL `fpl_xp` (capture time unknown) | 0.759 | 0.558 | 0.854 |

**3. Point-in-time FPL.** 2026-27 GW6–11 (4,013 rows). FPL's `ep_next` comes from the snapshot strictly before each deadline, the same information v1 has:

| Model | Spearman all | Spearman played | MAE |
| --- | --- | --- | --- |
| last-5 | 0.727 | 0.322 | 1.203 |
| **v1** | **0.783** | **0.330** | **1.068** |
| `ep_next` (point-in-time) | 0.754 | 0.272 | 1.185 |

v1 − `ep_next` per GW: +0.015, +0.059, +0.035, +0.013, +0.023, +0.028. That's 6/6 positive, mean +0.029, bootstrap over GWs 95% CI [+0.018, +0.042].

**What this tells us:**
- **Correction to 2026-11-22.** There I wrote "the gap to FPL is minutes". That's only half right:
  - Over all rows, minutes is nearly everything. Knowing who plays takes v1 from 0.720 to 0.903, far past FPL.
  - Among players who played, even exact minutes reach only 0.484, still below `fpl_xp`'s 0.558. The rest is event rates (goals, assists, bonus), or FPL's number knowing more than it should.
- **On the fair test, v1 already beats FPL.** It wins on Spearman, MAE and played-row Spearman, in every gameweek. So the past-season `fpl_xp` bar is probably not point-in-time.
  - Hypothesis, not proven: vaastav may have saved some gameweeks' xP after team news or lineups.
  - Test it (open item): compare `fpl_xp` with our own `snap_ep_next` on any gameweek both cover, or check how `fpl_xp` treats players who didn't play.
- **Order of work:**
  1. **Minutes model.** Biggest share × most predictable; it's the gate for every other component.
  2. **Clean sheets.** Team ratings decide GK/DEF.
  3. **Goals.** Team × share, plus a penalty-taker flag.
  4. **Bonus.** Refit once 2026-27 has enough matches.

  DefCon, saves, conceded and cards are too small to matter for ranking.

**Caveats:**
- The fair test is one season and 6 GWs. The bootstrap resamples only 6 gameweeks, so its interval is optimistic.
- The oracle keeps each player's usual 60+ and minutes rate when he plays (variant "whether"), so it slightly understates what perfect team news gives.
- `ep_next` is FPL's simple form-based number, not a strong model. Beating it is necessary, not impressive on its own.

## 2026-11-23: dropped vaastav's duplicate rows

**What:** vaastav's 2025-26 `merged_gw` repeats 10 rows exactly (2 players), so `player_gw` counted those matches twice. `build_player_match` now drops exact copies, and a real-data test checks one row per player per match.

**Effect** (`python src/evaluate_components.py`, same bar rows):

| Model | MAE before → after | Within-position Spearman |
| --- | --- | --- |
| last-5 | 1.079 → 1.078 | 0.705 (same) |
| `fpl_xp` | 0.855 → 0.854 | 0.759 (same) |
| v1 | 1.015 → 1.014 | 0.720 (same) |

Too small to change any decision. The bars quoted elsewhere stay valid to 3 decimals except MAE (−0.001).

## 2026-11-22: v1 decomposed xP, no ML (`xp_components`)

**Question:** can xP be a sum of scoring pieces, each driven by a visible number, without losing accuracy? The app needs the breakdown, and later ML should only change how a driver is estimated.

**What:**
- `scoring.yaml`: 2026/27 points per event, checked against the official rules page on 2026-11-22. GK goal = 10, CS: GK/DEF 4, MID 1, FWD 0. DefCon: DEF 10+ CBIT, MID/FWD 12+ CBIRT, 2 points, GK not eligible.
- `src/build_player_fixture.py` → `player_fixture`: one row per player per fixture, played and future (82,464 rows, 18,872 future). `f_*`/`snap_*` come from `build_player_gw`'s own functions: future gameweeks are added as empty rows, so they carry the state at the last deadline. Both fixtures of a double share them. Opponent, home and rest days are per fixture.
- `src/predict_components.py` → `xp_components` (same players × GW12–17 as `xp`). xp = appear + goals + assists + CS + saves + conceded + DefCon + bonus + cards.

| Driver | v1 estimate | Why |
| --- | --- | --- |
| `p_play`, `p60`, `exp_mins` | Share of the last 5 matches with minutes / with 60+, minutes per match; × availability (next GW only, `u` = 0 throughout) | Same signal and window as the v0 baseline, but split, because 1 vs 2 appearance points and the CS gate need P(60+), not mean minutes |
| `xg90`, `xa90` | Last 10 GWs per 90, shrunk to the position mean: (events + m·prior) / (90s + m) | Empirical Bayes: one big match says little. m is set from split-half reliability (below), not tuned |
| `lambda_g`, `lambda_a` | `xg90` × opponent's xG conceded / league average × home factor | The player's own rate already contains his own team, so only the opponent adjusts it |
| `p_cs` | exp(−λ_against), λ_against = opponent attack × own defence / league average ÷ home factor; team xG over the last 10 matches, shrunk by 5 matches | Poisson goals, Dixon–Coles-style multiplicative ratings |
| saves, conceded | E[floor(Poisson/3)] and E[floor(Poisson/2)] | "1 point per 3 saves" is not λ/3: 2 saves score nothing |
| `p_defcon` | P(Poisson(shrunk DefCon/90) ≥ threshold \| 60+) | The threshold is a step, so a rate × points would be wrong |
| bonus | Least squares of bonus on [60+, 1–59 min, goals, assists, CS] per position, no intercept | "Average bonus given the events", linear, so it applies to expectations |
| cards | Position average card points per 90 × `exp_mins` | Small and noisy; a player-level rate isn't worth it yet |

**Leakage:** every estimated constant (team ratings, league average, home factor, position priors, bonus coefficients, shrinkage priors) is summed per GW, accumulated, then shifted one GW, the same rule as `f_*`. `tests/test_components.py::test_no_leakage_perturbation` poisons one GW's outcomes and checks that nothing at or before it moves. I checked that it can fail: removing either shift turns it red.

**Shrinkage strength m** (2024-25, players with 450+ minutes in both halves; m = 90s per half × (1 − ρ) / ρ):

| Stat | DEF | MID | FWD | GK |
| --- | --- | --- | --- | --- |
| xG | 28 (ρ 0.30) | 4 (0.73) | 13 (0.47) | – |
| xA | 3 (0.78) | 5 (0.70) | 8 (0.60) | – |
| Saves | – | – | – | 18 (0.42) |
| DefCon (2025-26) | 3 (0.81) | 3 (0.80) | 6 (0.62) | – |

A defender's xG is mostly noise (set pieces), while DefCon is a stable trait. The prior's strength should differ by stat, and the data says by how much. Plain method of moments failed (negative variances): xG is a sum of small shot values, far less noisy than a Poisson count.

**Results.** Walk-forward, 1 GW ahead, on the same 32,068 rows as the 2026-10-14 bar (`python src/evaluate_components.py`):

| Rows | Model | MAE | Within-position Spearman | Pearson |
| --- | --- | --- | --- | --- |
| All 32,068 | last-5 | 1.079 | 0.705 | 0.493 |
| | **v1** | **1.015** | **0.720** | **0.545** |
| | `fpl_xp` | 0.855 | 0.759 | 0.731 |
| Minutes > 0 (13,523) | last-5 | 2.109 | 0.265 | 0.254 |
| | **v1** | **1.931** | **0.306** | **0.301** |
| | `fpl_xp` | 1.653 | 0.558 | 0.607 |

Calibration (mean points per player-GW, predicted vs actual): appear 0.720/0.712, goals 0.195/0.186, assists 0.079/0.105, CS 0.171/0.171, saves 0.019/0.018, conceded −0.066/−0.066, DefCon 0.021/0.023, bonus 0.087/0.088, cards −0.068/−0.061; total 1.158/1.175.

Shrinkage sensitivity: no shrinkage 1.014 / 0.718, one m = 6 1.015 / 0.720, per-stat m 1.015 / 0.720.

**Decision:** keep `xp_components` as the Phase 1 base and the app's breakdown. `xp` (v0) stays the optimizer's input until the MILP session chooses to switch.

**What this tells us:**
- Decomposing beats last-5 on every metric, with no ML, and the pieces add up to the right total. The structure works.
- **The gap to FPL is minutes.** Among players who played, FPL ranks at 0.558 and we rank at 0.306. Each event component is calibrated, so the error is who plays. That's the minutes model, next on the plan as the most important piece. Past seasons have no availability flags, so part of FPL's edge is team news we can't replay. *(Partly corrected 2026-11-24: exact minutes only reach 0.484 among players who played, and v1 beats FPL's point-in-time `ep_next`.)*
- Assists are 25% under-predicted: FPL awards assists more generously than Opta xA counts them (rebounds, deflections, penalties won). Fix: scale xA to FPL assists per position.
- Shrinkage barely moves averaged metrics, because most rows are decided by minutes. Its job is the top of the table: unshrunk, the best xG/90 this week is Mundle (1 minute played, 15.3); shrunk, it's Barry/Haaland (0.57/0.54), and Hinshelwood (157 min, 1.44) falls to 0.55. The optimizer reads the top of the table, so shrinkage is the guard against the optimizer's curse.

**Caveats:**
- Same as the bar: the past schedule is end-of-season, so doubles are known early. The m values were estimated on 2024-25, which is also in the evaluation rows: 10 numbers, a small leak, flagged.
- Bonus coefficients are dominated by the old BPS. 2026/27 reworked it, so refit on this season only once it has enough matches.
- Penalties and own goals are in `scoring.yaml` but not modelled (≈0.01 points per match).
- No standard deviation yet.
- vaastav 2025-26 repeats 10 rows exactly (2 players), so `player_gw` double-counts those matches. `player_fixture` drops the duplicates, but `build_player_match` should too (follow-up).

## 2026-11-05: v0 xP = last-5 points per match (stage 1 of the end-to-end gate)

**Question:** what is the simplest xP table the wildcard optimizer can run on, so all stages run by the Nov 8 gate?

**What:** `src/predict_baseline.py` → `data/processed/xp.parquet`, one row per current player per gameweek for the next 6 (first run: 670 players × GW10–15, as of the 2026-11-05 snapshot).

xp = pts_per_match × n_fixtures × availability

| Piece | Definition | Why this and not something else |
| --- | --- | --- |
| `pts_per_match` | Σ points / Σ matches over the player's last 5 gameweeks **with a match**, across seasons | Per match, so a double doesn't inflate the rate. 0-minute matches count, so benched or injured players drop: the only minutes signal v0 has. Blanks are skipped, not counted as zeros. |
| `n_fixtures` | His team's matches in that gameweek, from `fixtures` | A double = 2× and a blank = 0. That's the one thing a 6-GW plan must get right that a single-GW model doesn't care about. |
| `availability` | `chance_of_playing_next_round` / 100 for the **next** gameweek only; 0 for all 6 if status is `u` (left the club or loaned out) | The flag is only about next week. Applying 0% to all 6 would write off a player out for one match. Ignoring it would let the optimizer buy injured players. Players with status `u` are never coming back, so they're 0 throughout. |
| No history | xp = 0 (`n_matches = 0`) | Can't rate him. Phase 1 shrinks to a position average instead. First run: 0 such players, because everyone in the game has a row once his team plays. |

"Now" is the latest snapshot, not the wall clock, so the same raw data always rebuilds the same table. The first predicted gameweek is the first deadline after that snapshot. Runs daily as the last step of `build_all.py`.

**Check: does the function do what we think?** Walk-forward over 2024-25 and 2025-26: for every gameweek, predict using only earlier gameweeks. Club = the player's last row before that gameweek. No availability, because past seasons have no snapshots.

| Rows | MAE | Within-position Spearman |
| --- | --- | --- |
| Same 32,068 rows as the 2026-10-14 bar, 1 GW ahead | 1.071 (bar: 1.079) | 0.705 (bar: 0.705) |

It reproduces the last-5 bar. The small MAE gain comes from per match vs per gameweek in doubles. FPL's own `fpl_xp` is still far better (0.855).

**How fast does it decay with horizon?** 2025-26 GW7–38, the same target rows for every horizon:

| Horizon (GWs ahead) | 1 | 2 | 3 | 4 | 5 | 6 |
| --- | --- | --- | --- | --- | --- | --- |
| MAE, all played rows (~24.9k) | 1.040 | 1.086 | 1.121 | 1.142 | 1.161 | 1.179 |
| MAE, rows with minutes > 0 (~9.5k) | 2.229 | 2.266 | 2.288 | 2.295 | 2.308 | 2.323 |
| Within-position Spearman | 0.746 | 0.712 | 0.684 | 0.667 | 0.652 | 0.639 |

**Decision:** use it as the optimizer's input for the gate. Replace it in Phase 1, not before.

**What this tells us:**
- Ranking skill falls about 15% from 1 to 6 GWs ahead. That's a real number for the optimizer's discount δ: later gameweeks really are less certain, so 0.85–0.9 is not arbitrary.
- MAE more than doubles on players who actually played (2.23 vs 1.04). Most rows are "predicted ~0, scored 0", which flatters every metric. Phase 1 should report both.
- The top of the table is hot streaks: N. Jackson 7.8 points per match → 46.8 over 6 GWs. The optimizer will chase these. That's the optimizer's curse in practice, and the reason Phase 2 shrinks xP.

**Caveats:**
- The backtest uses today's `fixtures` (the end-of-season schedule for past seasons), so doubles are "known" before they were announced. Fine for checking the function, not for reporting a backtest. See DATA.md.
- No standard deviation yet. The plan's `xp` table wants mean + std; that comes with Phase 1.
- Availability can't be tested walk-forward: there are no flags before 2026-10-07.

## 2026-10-14: Baseline bars for Phase 1

**Question:** what does a points model have to beat?

**Setup:** every played player-gameweek (`n_fixtures > 0`) where FPL's own prediction was recorded: 32,068 rows (2024-25: 24,011; 2025-26: 8,057, the 11 gameweeks vaastav captured). Last-5 baseline = mean points over the player's previous 5 played gameweeks (shifted, so it never sees the gameweek it predicts) × `n_fixtures`.

| Baseline | MAE | Within-position Spearman | Pearson |
| --- | --- | --- | --- |
| FPL's prediction (`fpl_xp`) | 0.855 | 0.759 | 0.731 |
| Last-5 average × fixtures | 1.079 | 0.705 | 0.493 |

Within-position Spearman = rank correlation inside each (season, gameweek, position) group, averaged.

**Decision:** the model must beat MAE 0.855 and Spearman 0.759 on the same rows and metrics.

**Caveats:**
- The rows include many rarely-used players (0 predicted, 0 scored), which flatters every metric. Also report on players with minutes or meaningful ownership.
- `fpl_xp` capture time is undocumented, so it's a baseline only, never a feature.
- With vaastav's fake zeros left in, `fpl_xp` Pearson was 0.51. Treating unrecorded gameweeks as NaN (not 0) was worth +0.22.
