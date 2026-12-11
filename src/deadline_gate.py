"""Is it time for the model team's final decision? Run hourly by GitHub Actions.

Why: the daily job (07:17 UTC) makes the model team's decision up to ~30 hours
before a deadline, before most press conferences. FPL updates its own team news
(status, chance of playing, news) within hours of them, so a second run a few
hours before the deadline sees nearly all of it. This script decides whether
that run is needed, using only the standard library so the hourly check needs
no setup: one request to FPL, one to this repo's public files.

    python src/deadline_gate.py   ->  prints due=true / due=false (for $GITHUB_OUTPUT)

The final window is (FINAL_MIN_H, FINAL_WITHIN_H] hours before the deadline:
early enough that a late-starting GitHub run still finishes in time, late
enough for Friday's news. The early decision stays as the fallback if no run
in the window succeeds.
"""
import json
import sys
import urllib.request
from datetime import datetime, timezone

FINAL_WITHIN_H = 4.0   # start looking 4 h before the deadline (hourly checks -> about 3-4 h before)
FINAL_MIN_H = 1.0      # too close: a run takes ~10 min, and GitHub can start late
FPL = "https://fantasy.premierleague.com/api/bootstrap-static/"
DECISION = "https://raw.githubusercontent.com/26hatak/FPL-engine/main/data/model_team/gw{gw:02d}.json"
AGENT = "fpl-engine (+https://github.com/26hatak/FPL-engine)"


def in_final_window(now: datetime, deadline: datetime) -> bool:
    hours = (deadline - now).total_seconds() / 3600
    return FINAL_MIN_H < hours <= FINAL_WITHIN_H


def next_deadline(events: list[dict], now: datetime) -> tuple[int, datetime] | None:
    upcoming = sorted((datetime.fromisoformat(e["deadline_time"].replace("Z", "+00:00")), e["id"])
                      for e in events if e.get("deadline_time"))
    for deadline, gw in upcoming:
        if deadline > now:
            return gw, deadline
    return None


def is_due(now: datetime, nxt: tuple[int, datetime] | None, decision: dict | None) -> bool:
    """A final run is due in the window, unless this gameweek's decision is already final.
    A decision without a stage predates this feature and counts as final."""
    if nxt is None or not in_final_window(now, nxt[1]):
        return False
    return decision is None or decision.get("stage", "final") != "final"


def fetch_json(url: str) -> dict | None:
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def main() -> None:
    now = datetime.now(timezone.utc)
    nxt = next_deadline(fetch_json(FPL)["events"], now)
    decision = fetch_json(DECISION.format(gw=nxt[0])) if nxt and in_final_window(now, nxt[1]) else None
    due = is_due(now, nxt, decision)
    if nxt:
        print(f"GW{nxt[0]} deadline {nxt[1]:%a %d %b %H:%M} UTC, "
              f"{(nxt[1] - now).total_seconds() / 3600:.1f} h away", file=sys.stderr)
    print(f"due={'true' if due else 'false'}")


if __name__ == "__main__":
    main()
