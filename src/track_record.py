"""Track record: how v1 ranked each finished gameweek of this season against FPL.

Run from the project root: python src/track_record.py   (build_all.py runs it last)

For every finished 2026-27 gameweek from GW6 (the first with a daily snapshot
before its deadline), one row per (gw, predictor) with:
    spearman         within-position Spearman of prediction vs actual points
    spearman_played  the same, only players who played
    mae              mean absolute error
    n                player-gameweeks scored

Predictors, all known BEFORE that gameweek's deadline (no leakage):
    v1        our decomposed xP, rebuilt walk-forward from features frozen at the deadline
    ep_next   FPL's own prediction, from our last snapshot before the deadline
    last5     average points over the previous 5 played gameweeks

This is the website's "Track record" page and the honest answer to "is it better
than what's out there?". vaastav's past-season fpl_xp is left out on purpose:
its capture time is unknown, so it may have seen team news we couldn't
(DECISIONS 2026-11-24).
"""
from pathlib import Path

import numpy as np
import pandas as pd

from build_player_match import CURRENT_SEASON
from evaluate_components import KEYS, last5_baseline, within_position_spearman
from predict_components import load_scoring, predict_fixtures, to_gameweeks

PROCESSED = Path("data/processed")
PREDICTORS = {"v1": "v1", "snap_ep_next": "ep_next", "last5": "last5"}


def scored_rows(pf: pd.DataFrame, pg: pd.DataFrame, gameweeks: pd.DataFrame,
                scoring: dict) -> pd.DataFrame:
    """One row per player per finished current-season gameweek that has all
    three predictions, with the actual points."""
    pg = pg.assign(last5=last5_baseline(pg))
    v1 = to_gameweeks(predict_fixtures(pf, gameweeks, scoring).loc[lambda d: ~d["is_future"]])
    r = pg[(pg["season"] == CURRENT_SEASON) & (pg["n_fixtures"] > 0)
           & pg["snap_ep_next"].notna() & pg["last5"].notna()]
    return r[KEYS + ["position", "minutes", "total_points", "snap_ep_next", "last5"]].merge(
        v1[KEYS + ["xp"]].rename(columns={"xp": "v1"}), on=KEYS)


def per_gameweek(rows: pd.DataFrame) -> pd.DataFrame:
    out = []
    for gw, d in rows.groupby("gw"):
        played = d[d["minutes"] > 0]
        for col, name in PREDICTORS.items():
            out.append({"gw": gw, "predictor": name, "n": len(d),
                        "spearman": within_position_spearman(d, col),
                        "spearman_played": within_position_spearman(played, col),
                        "mae": (d[col] - d["total_points"]).abs().mean()})
    return pd.DataFrame(out)


def gap_interval(table: pd.DataFrame, a: str = "v1", b: str = "ep_next",
                 n_boot: int = 10_000, seed: int = 0) -> dict:
    """Mean per-GW Spearman gap a - b, GWs where a wins, and a 95% bootstrap
    interval resampling gameweeks (a GW is the unit: players within a GW share
    the same team news, so they aren't independent)."""
    wide = table.pivot(index="gw", columns="predictor", values="spearman")
    gap = (wide[a] - wide[b]).to_numpy()
    rng = np.random.default_rng(seed)
    boot = [rng.choice(gap, len(gap)).mean() for _ in range(n_boot)]
    return {"mean": float(gap.mean()), "wins": int((gap > 0).sum()), "gws": len(gap),
            "low": float(np.percentile(boot, 2.5)), "high": float(np.percentile(boot, 97.5))}


def main(processed: Path = PROCESSED) -> pd.DataFrame:
    rows = scored_rows(pd.read_parquet(processed / "player_fixture.parquet"),
                       pd.read_parquet(processed / "player_gw.parquet"),
                       pd.read_parquet(processed / "gameweeks.parquet"), load_scoring())
    table = per_gameweek(rows)
    table.to_parquet(processed / "track_record.parquet", index=False)
    g = gap_interval(table)
    print(f"track_record ({len(table)}, {table.shape[1]})  GW{table['gw'].min()}-{table['gw'].max()}  "
          f"v1 - ep_next Spearman {g['mean']:+.3f}, wins {g['wins']}/{g['gws']}, "
          f"95% CI [{g['low']:+.3f}, {g['high']:+.3f}]")
    return table


if __name__ == "__main__":
    main()
