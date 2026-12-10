# FPL Engine

Expected points, a squad optimizer and a transfer planner for Fantasy Premier League, built on daily snapshots of the FPL API.

**Live site: [fplengine.streamlit.app](https://fplengine.streamlit.app)**. Watch the model play its own FPL team week by week ([its official FPL page](https://fantasy.premierleague.com/entry/11399814/history)), plan transfers for your team, and see every formula.

**Track record (2026-27, GW6–14):** ranks players better than FPL's own pre-deadline prediction (`ep_next`) in **9 of 9** gameweeks. Within-position Spearman **0.790 vs 0.764**, MAE **1.06 vs 1.17**. The track record updates daily on the website.

## What it does

1. **Predicts points in pieces.** Expected points (xP) for every player for the next 6 gameweeks, as the sum of 9 scoring components (appearance, goals, assists, clean sheet, saves, goals conceded, defensive contributions, bonus, cards). Each component is a driver times the points from `scoring.yaml`, so a rule change is a config edit.
2. **Picks the best squad.** A mixed-integer program (PuLP + HiGHS) chooses 15 players, plus the XI and captain for each week, under every FPL rule. It solves in under a second.
3. **Plans transfers for a real team.** Enter an FPL team ID. The squad, selling prices, bank and free transfers are rebuilt from public data (read-only, no password). A second MILP plans 4–6 weeks of transfers, with banked free transfers and −4 hits.

## How it's built

- **Data:** a GitHub Actions job snapshots the FPL API every day, because the API only shows the present. Past prices, ownership and injury news would otherwise be lost. Raw data is immutable, and every table is rebuilt from it.
- **No leakage:** every feature for a gameweek uses only data from before its deadline. Tests perturb future outcomes to prove nothing earlier changes.
- **A fair benchmark:** FPL's prediction is taken from a snapshot before each deadline too.
- **Independent checkers:** the solver never marks its own homework. Every squad and transfer plan is re-checked against the rules in plain Python.
- **Website:** Streamlit (`app/`). All logic lives in `src/` as tested functions; the app only does layout. The hosted app reads the tables that the daily job publishes to the `data-latest` release.

## Run it locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python src/build_all.py              # rebuild every table from data/raw
pytest -q                            # 135 tests, incl. leakage and legality
streamlit run app/streamlit_app.py   # the website, at http://localhost:8501
python src/planner.py <team ID>      # or plan transfers from the terminal
```

Notes on decisions and real numbers: [DECISIONS.md](DECISIONS.md). Data field notes: [DATA.md](DATA.md).

Unofficial: not affiliated with the Premier League or Fantasy Premier League.
