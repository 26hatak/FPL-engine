"""Is it time for the model team's final decision? Run hourly by GitHub Actions
(.github/workflows/deadline.yml).

Why: the daily job (07:17 UTC) makes the model team's decision up to ~30 hours
before a deadline, before most press conferences. FPL updates its own team news
(status, chance of playing, news) within hours of them, so a second run a few
hours before the deadline sees nearly all of it. This script decides whether
that run is needed, using only the standard library so the hourly check needs
no setup: one request to FPL, one to this repo's public files.

    python src/deadline_gate.py          ->  prints due=true / due=false (for $GITHUB_OUTPUT)
    python src/deadline_gate.py --wait   ->  same, but if the window opens within a few hours, sleep until then

The final window is (FINAL_MIN_H, FINAL_WITHIN_H] hours before the deadline:
early enough that a late-starting GitHub run still finishes in time, late
enough for Friday's news. The early decision stays as the fallback if no run
in the window succeeds.

Why --wait: GitHub starts scheduled jobs late, for this repo often by hours
(the 07:17 job has started after 22:00), and may skip some. Checking only inside
a 3-hour window could miss it. So a check that lands up to WAIT_WITHIN_H before
the deadline stays alive and goes ahead at START_H.
"""
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

FINAL_WITHIN_H = 4.0   # start looking 4 h before the deadline (hourly checks -> about 3-4 h before)
FINAL_MIN_H = 1.0      # too close: a run takes ~10 min, and GitHub can start late
START_H = 3.5          # a waiting check goes ahead this long before the deadline
WAIT_WITHIN_H = 8.5    # wait at most 5 h: GitHub kills a job after 6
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
    return nxt is not None and in_final_window(now, nxt[1]) and not is_final(decision)


def is_final(decision: dict | None) -> bool:
    return decision is not None and decision.get("stage", "final") == "final"


def wait_seconds(now: datetime, nxt: tuple[int, datetime] | None, decision: dict | None) -> float:
    """How long to sleep so the final run starts START_H before the deadline; 0 = don't wait."""
    if nxt is None or is_final(decision):
        return 0.0
    hours = (nxt[1] - now).total_seconds() / 3600
    return (hours - START_H) * 3600 if FINAL_WITHIN_H < hours <= WAIT_WITHIN_H else 0.0


def fetch_json(url: str) -> dict | None:
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def look() -> tuple[datetime, tuple[int, datetime] | None, dict | None]:
    """Now, the next deadline, and that gameweek's decision (only fetched when it's close)."""
    now = datetime.now(timezone.utc)
    nxt = next_deadline(fetch_json(FPL)["events"], now)
    if nxt is None:
        return now, None, None
    hours = (nxt[1] - now).total_seconds() / 3600
    print(f"GW{nxt[0]} deadline {nxt[1]:%a %d %b %H:%M} UTC, {hours:.1f} h away", file=sys.stderr)
    return now, nxt, fetch_json(DECISION.format(gw=nxt[0])) if hours <= WAIT_WITHIN_H else None


def main(argv: list[str]) -> None:
    now, nxt, decision = look()
    if "--wait" in argv and (seconds := wait_seconds(now, nxt, decision)):
        print(f"waiting {seconds / 3600:.1f} h", file=sys.stderr, flush=True)
        time.sleep(seconds)
        now, nxt, decision = look()     # look again: another run may have decided meanwhile
    print(f"due={'true' if is_due(now, nxt, decision) else 'false'}")


if __name__ == "__main__":
    main(sys.argv[1:])
