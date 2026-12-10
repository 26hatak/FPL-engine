"""Usage numbers for a CV: website visits and events (GoatCounter) and GitHub
repo traffic. Run from the project root, on your laptop:

    python src/usage_report.py

Needs, in the environment or .streamlit/secrets.toml (gitignored):
    GOATCOUNTER_SITE        e.g. "fplengine"
    GOATCOUNTER_READ_TOKEN  a GoatCounter API token with "Read statistics"
                            (a separate token from the website's, which can only
                            record: if one leaks it can't do the other's job)
and the `gh` command signed in (GitHub only shows repo traffic to its owner).

GitHub keeps traffic for 14 days only, so each run merges the days it sees into
data/usage/github_traffic.csv: run it at least every two weeks to keep them all.
"""
import json
import os
import subprocess
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

LAUNCH = datetime(2026, 12, 9, tzinfo=timezone.utc)      # the site went public
REPO = "26hatak/FPL-engine"
TRAFFIC_CSV = Path("data/usage/github_traffic.csv")
SECRETS = Path(".streamlit/secrets.toml")


def setting(key: str) -> str:
    if os.environ.get(key):
        return os.environ[key]
    if SECRETS.exists():
        return str(tomllib.loads(SECRETS.read_text()).get(key, ""))
    return ""


def hour(t: datetime) -> str:
    """GoatCounter wants times rounded to the hour."""
    return t.replace(minute=0, second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def summarize(total: dict, hits: list[dict]) -> dict:
    """GoatCounter's /stats/total and /stats/hits answers -> the numbers worth quoting."""
    pages = {h["path"]: int(h.get("count", 0)) for h in hits if not h.get("event")}
    events = {h["path"]: int(h.get("count", 0)) for h in hits if h.get("event")}
    return {"visits": int(total.get("total", 0)) - int(total.get("total_events", 0)),
            "team_imports": events.get("team-import", 0),
            "transfer_plans": events.get("transfer-plan", 0),
            "pages": dict(sorted(pages.items(), key=lambda kv: -kv[1]))}


def merge_traffic(old: pd.DataFrame, views: dict, clones: dict) -> pd.DataFrame:
    """Add GitHub's last-14-days numbers to what was saved before; a day seen twice keeps the newer count."""
    def frame(d, kind):
        rows = [{"day": x["timestamp"][:10], f"{kind}": x["count"], f"{kind}_unique": x["uniques"]}
                for x in d.get(kind, [])]
        return pd.DataFrame(rows, columns=["day", kind, f"{kind}_unique"])
    new = frame(views, "views").merge(frame(clones, "clones"), on="day", how="outer")
    both = pd.concat([old, new], ignore_index=True)
    return (both.drop_duplicates("day", keep="last").sort_values("day").fillna(0)
            .astype({c: int for c in both.columns if c != "day"}).reset_index(drop=True))


def goatcounter(site: str, token: str, start: datetime, end: datetime) -> dict:
    base = f"https://{site}.goatcounter.com/api/v0"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    params = {"start": hour(start), "end": hour(end + timedelta(hours=1))}
    total = requests.get(f"{base}/stats/total", params=params, headers=headers, timeout=20)
    total.raise_for_status()
    hits, exclude = [], []
    while True:                                   # /stats/hits pages through paths 100 at a time
        r = requests.get(f"{base}/stats/hits", params={**params, "limit": 100, "exclude_paths": exclude},
                         headers=headers, timeout=20)
        r.raise_for_status()
        body = r.json()
        hits += body.get("hits", [])
        exclude += [h["path_id"] for h in body.get("hits", [])]
        if not body.get("more"):
            break
    return summarize(total.json(), hits)


def github(endpoint: str) -> dict:
    out = subprocess.run(["gh", "api", f"repos/{REPO}/traffic/{endpoint}"], capture_output=True, text=True)
    if out.returncode:
        raise RuntimeError(out.stderr.strip())
    return json.loads(out.stdout)


def main() -> None:
    now = datetime.now(timezone.utc)
    site, token = setting("GOATCOUNTER_SITE"), setting("GOATCOUNTER_READ_TOKEN")
    print(f"Usage since launch ({LAUNCH:%d %b %Y}) to {now:%d %b %Y}\n")
    if site and token:
        s = goatcounter(site, token, LAUNCH, now)
        print(f"Website: {s['visits']} visits, {s['team_imports']} teams imported, "
              f"{s['transfer_plans']} transfer plans computed")
        for path, n in s["pages"].items():
            print(f"  {path:<16}{n:>6}")
    else:
        print("Website: set GOATCOUNTER_SITE and GOATCOUNTER_READ_TOKEN to read visit counts.")
    try:
        old = pd.read_csv(TRAFFIC_CSV) if TRAFFIC_CSV.exists() else pd.DataFrame(columns=["day"])
        traffic = merge_traffic(old, github("views"), github("clones"))
        TRAFFIC_CSV.parent.mkdir(parents=True, exist_ok=True)
        traffic.to_csv(TRAFFIC_CSV, index=False)
        print(f"\nGitHub repo ({traffic['day'].min()} to {traffic['day'].max()}): "
              f"{traffic['views'].sum()} views, {traffic['clones'].sum()} clones "
              f"(saved to {TRAFFIC_CSV})")
    except (RuntimeError, OSError) as exc:
        print(f"\nGitHub traffic not read: {exc}")


if __name__ == "__main__":
    main()
