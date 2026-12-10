# FPL Engine

A Fantasy Premier League engine built in three stages, each feeding the next:

1. **Points prediction**: expected points (xP) for every player for the next 6 gameweeks.
2. **Wildcard optimizer**: the best 15-man squad from those predictions (mixed-integer programming).
3. **Transfer planner**: suggested transfers for my actual team over a 4–6 gameweek horizon.

Full project plan (phases, formulas, timeline, resources):
https://claude.ai/code/artifact/552b9df2-e6af-4f4f-b688-02f3eacee9cf

## How to help me

I'm a student building this to learn skills I can talk about in internship interviews (quant, ML engineering, data science). So:

- **Explain the why** behind each decision, not just the code. I need to be able to defend every line in an interview.
- **Let me try first** when a step is a good learning exercise. Give hints or a skeleton before a full solution, unless I ask for the full thing.
- **Keep it simple.** Build the crude end-to-end version of all three stages first, then improve the weakest piece.
- **Flag leakage risks** whenever we touch features, joins or evaluation.
- I'm new to some tooling (git, terminals, virtual environments, GitHub Actions). Give exact commands and say what each one does.
- **Record everything in the plan doc** (https://claude.ai/code/artifact/552b9df2-e6af-4f4f-b688-02f3eacee9cf): add a row to its Progress log (newest first) for each change, keep Open items current, update the relevant phase section and diagrams when the design changes, and add or update rows in its Skills table (skill, status, where in the repo, a checked learning link) when a new skill comes into use.

## Current status (update this as we go)

Phase 0 (data), target finish Oct 25, 2026:

- [x] `src/snapshot.py` saves the FPL API daily; GitHub Actions job `.github/workflows/snapshot.yml` runs it every day at 07:17 UTC and commits the data (confirmed working).
- [x] Backfilled the 2026/27 season so far (`python src/snapshot.py --backfill`).
- [x] Explore the data in `notebooks/01_explore.ipynb` and write `DATA.md` (answers to the open questions are there).
- [x] Download past seasons (2024-25, 2025-26) from vaastav: `python src/download_past_seasons.py` (pinned commit).
- [x] Build `player_gw` (`src/build_player_match.py` → `src/build_player_gw.py`); synthetic tests incl. leakage pass.
- [x] Fully automatic data: the daily job saves snapshots + finished GWs, re-downloads `element_summary` when a GW finishes, then runs `build_all.py` + pytest (a red run = GitHub email).
- [x] Snapshot features: `players_daily` (every daily snapshot) joined onto `player_gw` as of each deadline (`snap_*` columns, from GW6 on).
- [x] `fixtures` (all seasons, incl. future matches), `teams`, `players` lookups; `fpl_xp` baseline (NaN where vaastav didn't record it).

End-to-end v0, gate Nov 8, 2026 (all stages run):

- [x] v0 xP: `src/predict_baseline.py` → `processed/xp.parquet` (last-5 points per match × fixtures × availability, next 6 GWs, rebuilt daily by `build_all.py`). Walk-forward reproduces the last-5 bar (DECISIONS.md 2026-11-05).
- [x] Wildcard MILP: `solve_wildcard` in `src/wildcard.py` (PuLP 3.3.2 + HiGHS, < 1 s), reads `xp_components` (v1, default since 2026-11-27; `--xp xp` for v0) + latest prices. Beats greedy 277.2 vs 260.2; the budget doesn't bind above £93.1m (v1 underrates premiums). Independent checker `check_plan`; tests incl. real data (DECISIONS.md 2026-11-27).

Product (decided 2026-11-22): a public Streamlit app. Users enter an FPL team ID, the squad is imported read-only (never a password), the app suggests transfers and shows a per-component xP breakdown. Logic stays in `src/` as plain tested functions; `app/` only does layout. Full plan and revised timeline: `/Users/keitahata/.claude/plans/i-want-to-make-playful-nygaard.md` (copy into the plan doc).

- [x] Read-only team sync: `src/fpl_sync.py` (squad, selling prices, bank, free transfers, chips from a team ID; pure `reconstruct_*` functions tested offline).
- [x] Published data: the daily job runs `src/publish.py` and uploads the app's tables to the `data-latest` GitHub release; `src/app_data.load_table` reads local files on a laptop, the release when hosted. Loaders in `src/` go through it.
- [x] Transfer planner: `src/planner.py` (`python src/planner.py <team ID> [--no-hits] [--lock NAME..] [--ban NAME..]`): squad/money/free-transfer flow, −4 hits, top 3 options by no-good cuts, ~120-player candidate pool; independent replay checker `check_transfer_plan`, tests in `tests/test_planner.py`.
- [x] Website: Streamlit `app/` (`streamlit run app/streamlit_app.py`), 7 pages in `app/views/` (watch it play (the model team, week by week), how it works + Wildcard of the Week, the math (formulas + worked example), track record vs FPL, player xP breakdown, wildcard, plan my transfers), pitch view with player photos, hover cards and click-for-details in `app/pitch.py` + `app/player_view.py`, charts in `app/charts.py`; `tests/test_app.py` renders each page headless. `src/track_record.py` (last step of `build_all`) scores v1 vs point-in-time `ep_next` vs last-5 per finished GW: GW6–14 Spearman 0.790 vs 0.764, 9/9 (DECISIONS 2026-12-09).
- [x] Model team: `src/model_team.py` decides each GW in the daily job (first run within 48 h of the deadline; GW15 was a wildcard), commits `data/model_team/gwNN.json`, scores it like FPL (auto-subs, captain/vice, hits) into `model_team_gw` / `model_team_picks`; "Watch it play" page (`/watch`) replays each week from the reasons saved in the decision. Mirrored by hand on a real FPL team (`data/model_team/config.json`).
- [x] Hosted: https://fplengine.streamlit.app (Streamlit Community Cloud, repo main, `app/streamlit_app.py`, Python 3.12; redeploys on every push). Linked from README.md.

Phase 1 (after the gate):

- [x] `player_fixture` (one row per player per fixture, played + future, GW-frozen `f_*`/`snap_*`, opponent, home, rest days): `src/build_player_fixture.py`.
- [x] v1 decomposed xP, no ML: `scoring.yaml` + `src/predict_components.py` → `xp_components` (9 components that sum to xp, plus drivers, for the app's breakdown). Walk-forward Spearman 0.720 vs last-5 0.705 and FPL 0.759 (DECISIONS.md 2026-11-22). Both optimizers now read v1 (only 5 of 15 wildcard players shared with v0).
- [x] Diagnostics (`src/diagnose_spearman.py`, DECISIONS 2026-11-24): v1 beats FPL's point-in-time `ep_next` on 2026-27 (0.783 vs 0.754, 6/6 GWs); knowing who plays would lift Spearman 0.720 → 0.903. Past-season `fpl_xp` is probably not point-in-time (open: test it).
- [ ] Minutes model, **next** (two logistic regressions: P(start), P(60+ | start); then LightGBM). Don't use `n_appear` / `n_60` from `player_gw` as features: they're same-GW outcomes.
- [ ] Scale xA to FPL assists (assists under-predicted 25%); refit bonus on 2026/27 only once it has enough matches (BPS reworked).

## Repo layout

```
fpl-engine/
├── .github/workflows/snapshot.yml   daily job: snapshot, history refresh after each GW, rebuild + tests
├── src/snapshot.py                  API snapshot + backfill script
├── src/download_past_seasons.py     past seasons from vaastav (run once)
├── src/build_player_match.py        raw -> processed/player_match + gameweeks
├── src/build_fixtures.py            fixtures (played + future), teams, players lookups
├── src/build_snapshots.py           daily snapshots -> processed/players_daily
├── src/build_player_gw.py           all of the above -> processed/player_gw (targets, f_*, snap_*)
├── src/build_all.py                 rebuilds every processed table in order
├── src/predict_baseline.py          v0 xP for the next 6 GWs -> processed/xp
├── src/build_player_fixture.py      player_gw + fixtures -> processed/player_fixture (played + future)
├── src/predict_components.py        v1 decomposed xP -> processed/xp_components (last step of build_all)
├── src/evaluate_components.py       walk-forward evaluation of v1 vs last-5 and fpl_xp
├── src/diagnose_spearman.py         spread by component, minutes oracle, v1 vs point-in-time ep_next
├── src/wildcard.py                  wildcard MILP: best 15 + XI + captain per GW from xp and prices
├── src/planner.py                   transfer MILP for a real squad: transfers, hits, top 3 options
├── src/fpl_sync.py                  read-only team import by FPL team ID (squad, selling prices, FTs)
├── src/publish.py                   app tables -> publish/ -> data-latest release (daily job)
├── src/app_data.py                  load_table: local data/processed/ or the release when hosted
├── src/model_team.py               the model's own FPL team: decide before each deadline, score after
├── src/track_record.py              per finished GW: v1 vs FPL ep_next vs last-5 (the website's track record)
├── app/streamlit_app.py             the website (Streamlit); pages in app/views/, shared loaders in app/common.py, pitch in app/pitch.py
├── scoring.yaml                     FPL 2026/27 points per event (checked against the rules page)
├── tests/                           pytest: synthetic tests (incl. leakage) + real-data checks
├── notebooks/                       exploration only
├── data/raw/                        raw data, gzipped (never edit)
│   ├── daily/<UTC timestamp>/       bootstrap-static + fixtures, one folder per day
│   ├── gameweeks/gwNN_live.json.gz  every player's stats per finished gameweek
│   ├── element_summary/<date>/      per-player season history (incl. price, ownership per GW)
│   └── vaastav/<season>/            past seasons: merged_gw, players_raw, teams, fixtures
├── data/model_team/                 the model team's decisions, one JSON per GW (committed, never edited)
├── data/processed/                  Parquet tables rebuilt from raw (git-ignored)
├── DATA.md                          field notes: keys, units, grain, leakage, gaps
├── DECISIONS.md                     what was tried, why, and the real numbers (newest first)
├── INTERVIEW.md                     interview notes: pitch, numbers to memorize, likely questions (⭐ = know cold)
├── requirements.txt                 packages for .venv
└── .gitignore                       .venv/, __pycache__/, .DS_Store, data/processed/
```

## Conventions

- **Raw data is immutable.** Everything downstream is rebuilt from `data/raw/`.
- **Python environment:** `.venv` (`source .venv/bin/activate`). Install packages there, never globally.
- **Paths in notebooks:** notebooks run from `notebooks/`, so build paths from the project root:
  `ROOT = Path.cwd().parent; RAW = ROOT / "data" / "raw"`.
- **Always `git pull` before working**: the snapshot bot commits every day.
- **Storage:** Parquet + DuckDB for processed tables.
- **Keys:** join seasons on `player_code` / `team_code` (FPL's stable `code`), never on `element` or team `id` (renumbered every season).
- **Scripts and tests run from the project root:** `python src/build_all.py`, then `pytest -q`. A local git hook (`.git/hooks/post-merge`, not versioned) runs `build_all.py` automatically after any `git pull` that brings new `data/raw/` or `src/` changes; on a fresh clone, recreate it.
- **Tools planned:** pandas, DuckDB, scikit-learn / LightGBM, statsmodels, PuLP (HiGHS/CBC solver), Streamlit (pinned 1.68.0: older versions downgrade pandas to 2.x).

## FPL API endpoints (base: https://fantasy.premierleague.com/api/)

| Endpoint | Contents |
| --- | --- |
| `bootstrap-static/` | all players (price, position, team, status, chance of playing, ownership, `ep_next`), teams, gameweeks |
| `element-summary/{id}/` | one player's GW history this season + upcoming fixtures |
| `event/{gw}/live/` | every player's stats for one gameweek |
| `fixtures/` | all fixtures, kickoffs, difficulty |
| `entry/{team_id}/`, `entry/{team_id}/event/{gw}/picks/` | my squad, bank, transfers |

The API only shows the current state, which is why daily snapshots matter: past prices, ownership and injury flags are otherwise lost. Be polite: one request at a time, ~1 s apart.

## The plan, phase by phase

**Phase 0: Data.** One core table `player_gw`: one row per player per gameweek, features as known *before that deadline*, plus actual outcomes (minutes, goals, assists, clean sheet, points). Rule: a feature for GW t may only use data from before the GW t deadline. Rolling form features must be shifted by one match per player so a match never sees itself.

**Phase 1: Points prediction.** Don't predict points directly; predict the pieces and apply the scoring rules from a `scoring.yaml` config:

E[pts] = 2·p60 + (p_play − p60) + E[mins/90]·(G_pos·λ_g + 3·λ_a) + p60·C_pos·P(CS) + 2·P(DefCon) + E[bonus] − E[penalties]

Sub-models, in build order:
1. Minutes model: P(start), P(60+ | start). Logistic regression, then LightGBM. Most important piece.
2. Team strength: Poisson regression on xG for/against (Dixon–Coles idea). P(CS) = exp(−λ_against).
3. Player shares of team xG/xA, shrunk toward position averages (empirical Bayes).
4. Defensive contributions: per-90 counts (Poisson / negative binomial) → P(crossing threshold).
5. Bonus: crude average given goals/assists/CS; improve last.

Output: `xp` table, mean + standard deviation per player per GW for the next 6 GWs.
Baselines to beat: last-5-match average, then FPL's own `ep_next`.

**Phase 2: Wildcard optimizer (MILP).** Variables: x_i (in squad), s_i,t (starts GW t), c_i,t (captain GW t).
Maximize Σ_t δ^(t−1) Σ_i xp_i,t · (s_i,t + c_i,t + ε·(x_i − s_i,t)), with δ ≈ 0.85–0.9 and ε ≈ 0.1.
Constraints: budget ≤ bank + selling value; 2 GK / 5 DEF / 5 MID / 3 FWD; ≤ 3 per club; each GW 11 starters (1 GK, 3–5 DEF, 2–5 MID, 1–3 FWD); one captain who starts.
Exercises: compare to greedy; re-solve with ±£0.5m (shadow price); watch the optimizer's curse (picked squads underperform their xP; fix with shrinkage or a std penalty).
xP is the optimizer's *input*. Picks are *evaluated* on actual points in Phase 4, never on their own xP (circular and biased upward).

**Phase 3: Transfer planner.** Phase 2 plus time: x_i,t, in_i,t, out_i,t, hits h_t. Squad flow x_i,t = x_i,t−1 + in − out. Free transfers bank up to 5; each extra transfer costs 4 points. Selling price = purchase price + half of any rise, rounded down to £0.1m. Rolling horizon: plan 4–6 GWs, execute only this week, re-plan next week. Show top 3 options by re-solving with constraints excluding previous answers. Chips last (2026/27 has two chip sets; first set expires at the GW19 deadline; confirm in official rules).

**Phase 4: Evaluation.** Walk-forward (train GWs 1..t−1, predict t). Metrics: MAE per position, within-position Spearman, calibration plots for P(start) and P(CS). Backtest past seasons with point-in-time data only; compare against an `ep_next`-driven planner and a most-owned "template" team. Ablations: remove one component at a time. Watch for: season-total stats as features, end-of-season prices, dropped players, rule changes across seasons (DefCon points from 2025/26; bonus system reworked for 2026/27), tuning on the reported season.

**Phase 5: Shipping.** Weekly scheduled pipeline (fetch → features → predict → optimize); Streamlit app (enter team ID → transfers, xP table, wildcard squad); tests that every returned squad is legal; weekly public decision log; final write-up with calibration, backtest, ablations, and what failed.

## Timeline

| Dates (2026–27) | Work |
| --- | --- |
| Oct 12 – Oct 25 | Phase 0: data + snapshots |
| Oct 26 – Nov 8 | End-to-end v0 (baseline xP + wildcard MILP) — **gate Nov 8: all stages run** |
| Nov 9 – Nov 29 | Points model v1 (minutes, team strength, shares) |
| Nov 30 – Dec 13 | Transfer planner |
| Dec 14 – Dec 22 | Exams (light) |
| Dec 23 – Jan 10 | Backtest + ablations |
| Jan 4 – Jan 24 | App + write-up — **public launch Jan 24** |

If behind, cut in this order: bonus model, chips, alternative suggestions, the app. Never cut the backtest.

## FPL 2026/27 rule notes

- Defensive contribution (DefCon) points carried over unchanged from 2025/26.
- Bonus Points System reworked (no penalty for being tackled; CBI bonus now per 3 instead of per 2; goalkeeper save bonuses changed).
- Chips in two sets; Assistant Manager chip removed.
- Up to 5 free transfers can be banked.
- Always check https://fantasy.premierleague.com/help/rules before hard-coding a value.

## Interview angles to keep in mind

- Leakage prevention (point-in-time features, walk-forward evaluation).
- Decomposed points model and why (predictability, rule changes become config edits).
- Optimizer's curse = why quants shrink forecasts before portfolio optimization.
- Transfer planner = rebalancing with transaction costs.
- Record real numbers from ablations and backtests in `DECISIONS.md` as we go (what was tried, why, what happened).
- Keep `INTERVIEW.md` current: when something is built, flip it from 🔜 to ✅ with its real numbers, and add new ⭐ talking points and likely questions.
