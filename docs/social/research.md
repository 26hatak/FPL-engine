# Social media research: what FPL content gets views (2026-12-09)

> Sounds are researched again every week by the content job (`src/content_sounds.py`); each week's picks, with the page that showed them trending, are logged in `data/content/sounds.json`.

Goal: TikTok + Instagram accounts that bring people to https://fplengine.streamlit.app.
Method: TikTok's public tag and profile pages, read in a browser on Dec 9, 2026 (GW15 week), plus web sources (listed at the end).
Instagram pages need a login to browse, so the Instagram notes come from web sources, not counts.

## 1. What actually gets views (real counts, Dec 9)

**CantWinFPL** (68.6K followers, 1.4M likes) is the clearest template: about 5 videos per gameweek, the same lineup every week, the same title format, 33K–157K views each.

| Weekly slot | Example title | Views |
|---|---|---|
| Avoid these popular players | "Avoid These Popular Players FPL GW15🚨" | **157K** (GW15), 124K (GW14), 126K (GW13) |
| Early transfer targets | "Early Transfer Targets For FPL GW15🚨" | 128K, 138K, 110K |
| Transfer targets | "Transfer Targets For FPL GW14🚨" | 132K, 125K, 69K |
| Best captain | "The Best Captain For FPL GW13🚨" | 137K, 92K |
| Team selection | "Team Selection For FPL GW13🚨" | 132K, 99K |
| Free hit team | "The Best Free Hit Team For FPL GW15🚨" | 72K |

Every title: `<what> For FPL GW<n>🚨`, then the same 5 tags: `#football #fpl #fpltips #fplcommunity #gw15`.

**FPL Mate** (54.9K followers, 973K likes):

| Video | Views |
|---|---|
| A one-off rules explainer (sponsored) | **949K** |
| "I am 12th in the WORLD in FPL 🤯" | **168K** |
| "GW5 Preview & Tips" | 168K |
| "GW9 Free Hit Team!💥" | 108K |
| Routine weekly "Transfer Tips: Buy, Sell, Keep, Avoid" | 2.5K–63K |

FPL Mate's bio link sells a rival "AI team rating" tool (Fantasy Football Hub affiliate): an AI tool that rates your team is already the thing FPL creators push to their audience.

**Others:** FPL Focal 15K followers (175K likes, 148 videos); fplgroomio 3.2K; Akar Talks FPL, Gubzy, FML FPL under 1K each.

### What this says

1. **The weekly calendar is the format.** The top account repeats the same 5 slots every gameweek. People search "GW15 captain", and the gameweek tag (`#gw15`) puts the video where those people look. That suits an engine: every slot is a query on tables we already have.
2. **Contrarian beats consensus.** "Avoid these popular players" is CantWinFPL's best slot. A model that disagrees with the crowd has an edge here: highly owned players whose xP is low.
3. **Receipts and rank flexes are the spikes.** FPL Mate's "12th in the world" got 3× his normal views. Our version: "an AI picked a team, here's how it did this week" and "the model vs FPL's own prediction: 9 weeks out of 9".
4. **Novel one-offs go furthest** (949K for an explainer). Ours: "I built an AI to play FPL", "how the model scores a player, in 30 seconds".
5. **Hook in the first second.** The sources agree the strongest signals are watch time and completion. Guides suggest 20–35 s for completion and up to 60 s for total watch time, with the answer previewed at the start.

## 2. Forfeit videos: a big trend, and the people in them are kids

`#fplforfeit` is full of accounts like "yr11 fpl forfeits", "Stp Freshman Fpl Forfeits" and "Malton FPL forfeits": **school mini-leagues** posting their loser's forfeit, tagging the person. Many are clearly under 18 (Year 11 is 15–16).

**Clipping those to say "this is not the way" means reposting and mocking private people, many of them minors.** That is the fastest way to get the account reported and banned, and it attaches your name to it (this account will show up when interviewers search you). Reposting other people's videos is also a copyright takedown on both platforms. **I won't make those.**

The trend itself is the opportunity, used opt-in:
- **"Who's getting the forfeit this week?"**: enter your mini-league ID, and the model predicts each manager's points and the chance each one finishes bottom. Friend groups share it with each other, which is exactly how forfeit videos spread. It's a new app page (the API's `leagues-classic/{id}/standings/` + our xP for each team).
- **Forfeit-proof videos:** "the 3 moves that keep you off forfeit duty this week" (the model's transfers, framed for mini-league survival), tagged `#fplforfeit`.

## 3. Comparing against FPL Mate, FPL Focal and others: do it with their teams, not their footage

Their FPL teams are public (a team ID shows any team's picks, captain and points every week through the same API the app already uses). So the honest, safe comparison is a **weekly scoreboard**: the model team vs FPL Mate's, FPL Focal's and other creators' real teams, points and rank. No clips, no logos, just names and numbers anyone can check.

Rules for it:
- Only claim what the numbers show. The model team started in GW15, so there is no "we beat them" yet. Until there is, the claim we can make is the track record: **v1 beat FPL's own point-in-time prediction in 9 of 9 gameweeks** (GW6–14, Spearman 0.790 vs 0.764).
- Losing weeks get posted too ("the creators beat the AI this week"). An account that only posts wins reads as an ad; "the AI got cooked" is also good content.
- Never use their faces, thumbnails or voices.

## 4. Hashtags

- **`#fpl` alone is polluted**: on TikTok it is shared with a Vietnamese esports team (FPT Polytechnic, "FPL"), about half of the `#fpl` page on Dec 9. Always pair it with FPL-specific tags.
- **Use 4–5:** `#fpl #fantasypremierleague #fpltips #fplcommunity #gw15` (the gameweek tag changes weekly; it's what the top accounts all use). On TikTok add `#fpltok`. Forfeit-angle posts add `#fplforfeit`.
- Instagram: same set at the end of the caption; carousels (swipeable slides) are Instagram's strongest format for list content like "5 players to avoid".

## 5. Posting automatically: what the platforms allow

- **Instagram:** the official Content Publishing API posts Reels, images and carousels to a **professional (creator or business) account** with a 60-day token you refresh. The media has to be at a public URL (the repo's GitHub release already works for this). Fully automatable.
- **TikTok:** the official Content Posting API **makes posts from an app that hasn't passed TikTok's audit private-only** (`SELF_ONLY`), and the account must itself be private. Public auto-posting needs the audit (TikTok reviews the app; takes weeks, not guaranteed for a one-person app). Until then: the video is generated automatically and sent to your phone; posting it is one tap.
- **Not doing:** logging in with a browser and clicking "post" on your behalf. Both platforms detect it and ban accounts for it.

## 6. What the covers look like (2026-12-23, GW17 week)

Method: TikTok's public [#fplteam](https://www.tiktok.com/tag/fplteam) page, first three rows. TikTok didn't load the videos on CantWinFPL's profile, so there are no view counts from this day.

- **The pitch is the cover.** Most covers show a green pitch, often with players in formation, even behind a talking face.
- **UnclearFPL is the closest match to this account:** no face, a full squad graphic with a title on top and the bench underneath.
- **Purple, mint and green everywhere.** Navy, amber and flat colours are how a post is recognised as ours.
- CantWinFPL is at 74.1K followers (68.6K on Dec 9).

What we borrow is the structure, never a creator's artwork, face or wording.

## 7. Repeating a format without wearing it out (2026-12-23)

- **Liking rises with exposure, then falls.** A 2017 meta-analysis of 268 curves found an inverted U ([summary](https://www.simplypsychology.org/mere-exposure-effect.htm)).
- **Semi-familiar beats both extremes.** People rated semi-familiar pictures higher than very familiar or very new ones ([study](https://pmc.ncbi.nlm.nih.gov/articles/PMC9233633/)).
- **Changing only the look works best on people who aren't thinking hard about the ad**; changing the substance works best on those who are ([Schumann, Petty and Clemons 1990](https://ideas.repec.org/a/oup/jconrs/v17y1990i2p192-202.html)). Someone scrolling past is the first kind, a follower who plays FPL the second. The styles vary the look, the numbers vary the substance.

None of this was measured on social media posts like ours.

## Sources

- TikTok pages read Dec 9, 2026: [#fpl](https://www.tiktok.com/tag/fpl), [#fplforfeit](https://www.tiktok.com/tag/fplforfeit), [@cantwinfpl](https://www.tiktok.com/@cantwinfpl), [@fplmate](https://www.tiktok.com/@fplmate), [@fplfocal](https://www.tiktok.com/@fplfocal)
- [TikTok Content Posting API: Direct Post](https://developers.tiktok.com/doc/content-posting-api-reference-direct-post), [Get started](https://developers.tiktok.com/doc/content-posting-api-get-started)
- [Instagram Platform: Content Publishing](https://developers.facebook.com/docs/instagram-platform/content-publishing/)
- [Hootsuite: TikTok algorithm](https://blog.hootsuite.com/tiktok-algorithm/), [Buffer: TikTok algorithm guide 2026](https://buffer.com/library/tiktok-algorithm/), [Opus: TikTok length and retention](https://www.opus.pro/blog/tiktok-length-format-retention-data)
- Hashtag lists (dated 2023–24): [best-hashtags.com #fpl](https://best-hashtags.com/hashtag/fpl/), [top-hashtags.com #fplcommunity](https://top-hashtags.com/hashtag/fplcommunity/)
