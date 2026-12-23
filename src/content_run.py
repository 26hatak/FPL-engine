"""The content agent: each day, make and post whatever social post is due.

    python src/content_run.py                 make and post today's due posts
    python src/content_run.py --dry-run       make them into content_out/, post nothing
    python src/content_run.py --slot captain --dry-run     one slot now, whatever the day
    python src/content_run.py --approve gw16-results       post one that waited for approval
    python src/content_run.py --again gw17-avoid --to tiktok   make a post again with today's
                                              slides and send it (tiktok, instagram or both)

Runs in .github/workflows/content.yml after the daily data job. The weekly
calendar (days before the gameweek deadline), copied from what works on FPL
TikTok (docs/social/research.md):

    results   last week's receipts       ~4 days before (once the GW is finished)
    avoid     popular players to avoid   ~3 days before
    targets   transfer targets           ~2 days before
    captain   best captain               ~1 day before
    ai_team   the AI's moves             once the model team's decision is final

The AI's-team post waits for the final decision, 1-4 h before the deadline
(after FPL's team news), so the post shows the team that actually plays. The
early pick (up to 48 h before) is posted only as a fallback, when the final
run failed (--early-ai-team, set by .github/workflows/deadline.yml).

data/content/posted.json remembers what went where, so a re-run never posts
twice, and a run that dies half way resumes where it stopped.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import requests

import content_posts as cp
import content_publish as pub
from app_data import load_table
from content_decks import deck_for, with_hook
from content_pitch import ai_team_pitch
from content_render import render_slides, web_photos
from content_slides import render_deck
from content_script import caption, claude_writer, write_text
from content_sounds import claude_researcher, sound_note, weekly_sounds
from model_team import load_decisions, latest_events

DATA = Path("data/content")
POSTED = DATA / "posted.json"
SOUNDS = DATA / "sounds.json"       # this week's TikTok sound picks, one entry per week (content_sounds.py)
CONFIG = DATA / "config.json"
QUEUE = DATA / "queue"
OUT = Path("content_out")

CHAIN = [("avoid", 3.6), ("targets", 2.6), ("captain", 1.6)]   # each slot's day window opens here
RESULTS_WINDOW = (1.0, 5.0)
PRIORITY = ["ai_team", "captain", "targets", "avoid", "results"]
MAX_PER_RUN = 2
FPL = "https://fantasy.premierleague.com/api"
HEADERS = {"User-Agent": "fpl-engine (+https://github.com/26hatak/FPL-engine)"}


def ai_team_ready(decision: dict | None, early_ok: bool = False) -> bool:
    """The AI's-team post needs a decision that won't change any more. Decisions
    without a stage predate the two-stage process and count as final."""
    if decision is None:
        return False
    return decision.get("stage", "final") == "final" or early_ok


def post_id(slot: str, gw: int) -> str:
    """The name a slot's post is saved under, where gw is the next gameweek. Results
    look back: they go out before gw's deadline but are about gw - 1 (= PostSpec.post_id)."""
    return f"gw{gw - 1 if slot == 'results' else gw}-{slot}"


def due_slots(now: datetime, deadline: datetime, gw: int, posted: set[str],
              decision_exists: bool, prev_finished: bool) -> list[str]:
    """Slots to post in this run, most urgent first, at most MAX_PER_RUN.

    A chain slot is due only inside its own window (from its opening until the
    next slot's), so a squeezed midweek gameweek skips stale posts instead of
    dumping all of them at once."""
    days = (deadline - now).total_seconds() / 86400
    if days <= 0:
        return []
    due = []
    if decision_exists:
        due.append("ai_team")
    for k, (slot, opens) in enumerate(CHAIN):
        closes = CHAIN[k + 1][1] if k + 1 < len(CHAIN) else 0.0
        if closes < days <= opens:
            due.append(slot)
    if prev_finished and RESULTS_WINDOW[0] < days <= RESULTS_WINDOW[1]:
        due.append("results")
    due = [s for s in PRIORITY if s in due and post_id(s, gw) not in posted]
    return due[:MAX_PER_RUN]


def load_json(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def record(path: Path, post_id: str, platform: str, value) -> None:
    """Write as soon as each platform succeeds: a crash can't cause a double post."""
    data = load_json(path, {})
    data.setdefault(post_id, {})[platform] = value
    data[post_id]["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


def finished_posts(data: dict) -> set[str]:
    """Posts that need nothing more. One with a failed platform stays due, so the next
    run retries it (only the missing platform). A post that went through approval is
    the exception: it's retried by commenting "post" again, not by a new issue."""
    return {post_id for post_id, entry in data.items() if not entry.get("failed") or "approval" in entry}


def creator_points(creators: list[dict], gw: int) -> list[dict]:
    """Each creator's points for gw (after hits) from their public FPL team."""
    out = []
    for c in creators:
        hist = requests.get(f"{FPL}/entry/{c['entry']}/history/", headers=HEADERS, timeout=30).json()["current"]
        row = next((h for h in hist if h["event"] == gw), None)
        if row:
            out.append({"name": c["name"], "points": row["points"] - row["event_transactions_cost"]})
    return out


def build(slot: str, gw: int, tbl, decisions: dict, config: dict, names: dict | None = None) -> cp.PostSpec | None:
    """The slot's numbers and its slides (spec.deck), or None when there's nothing to post."""
    more = {}
    if slot == "avoid":
        spec = cp.avoid_popular(tbl)
    elif slot == "targets":
        spec = cp.transfer_targets(tbl)
    elif slot == "captain":
        spec = cp.best_captain(tbl)
    elif slot == "ai_team":
        spec = cp.ai_team(decisions[gw], tbl) if gw in decisions else None
        more = {"decision": decisions.get(gw)}
    elif slot == "results":
        mt = load_table("model_team_gw")
        rows = mt[mt["gw"] == gw - 1]
        if rows.empty:
            return None
        creators = creator_points(config.get("creators", []), gw - 1)
        gw_row = rows.iloc[0].to_dict()
        spec = cp.results(gw_row, load_table("track_record"), creators)
        more = {"gw_row": gw_row, "picks": load_table("model_team_picks"), "creators": creators}
    else:
        raise ValueError(slot)
    if spec is not None:
        try:
            spec.deck = deck_for(spec, tbl, names=names, **more)
        except Exception as e:       # noqa: BLE001  the post still goes out, with the old slides
            print(f"  deck: not made, using the old slides ({type(e).__name__}: {e})")
    return spec


def make(spec: cp.PostSpec, text: dict, decision: dict | None = None) -> dict[str, list[Path]]:
    """Slides for both platforms, with player photos (cached in content_out/photos).

    Tries, in order: the deck with the writer's hook on the cover, the deck with its
    own titles, and the old Pillow slides. So a hook that doesn't fit, or a missing
    browser, never stops a post, and a slide with cut-off text is never sent.
    Slides, not video, on purpose: photo-mode slideshows are what FPL accounts post, and
    content_render.render_video is there for a post that ever needs motion."""
    folder = OUT / spec.post_id
    photos = web_photos(OUT / "photos")
    if spec.deck:
        hooked = with_hook(spec.deck, text["hook"], spec.hook)
        for deck in [spec.deck] if hooked is spec.deck else [hooked, spec.deck]:
            try:
                return {p: render_deck(deck, folder, p, photos) for p in ("tiktok", "instagram")}
            except Exception as e:   # noqa: BLE001
                print(f"  slides: {type(e).__name__}: {e}")
        print("  slides: using the old ones")
        for left in folder.glob("*.jpg"):       # half a deck must not mix with the old slides
            left.unlink()
    pitch = ai_team_pitch(decision) if decision else None
    return {p: render_slides(spec, text, folder, p, photos, pitch) for p in ("tiktok", "instagram")}


def to_instagram(spec: cp.PostSpec, text: dict, slides: dict[str, list[Path]]) -> None:
    ig = pub.Instagram.from_env()
    if ig:
        urls = pub.upload_media(slides["instagram"])
        record(POSTED, spec.post_id, "instagram", ig.post_carousel(urls, caption(spec, text, "instagram")))
        print(f"  instagram: posted {spec.post_id}")
    else:
        print("  instagram: IG_TOKEN / IG_USER_ID not set, skipped")


def to_tiktok(spec: cp.PostSpec, text: dict, slides: dict[str, list[Path]]) -> None:
    sounds = weekly_sounds(SOUNDS, datetime.now(timezone.utc).date(), claude_researcher())
    note = (f"TikTok post: {spec.title}\nSave the {len(slides['tiktok'])} photos, open TikTok → + → "
            f"photos, pick them in order, add a sound, paste the caption below, post.\n\n"
            + sound_note(sounds, spec.slot))
    if pub.send_telegram(slides["tiktok"], caption(spec, text, "tiktok"), note):
        record(POSTED, spec.post_id, "tiktok", "sent to phone")
        print(f"  tiktok: sent {spec.post_id} to Telegram")
    else:
        print("  tiktok: TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set, skipped")


def publish(spec: cp.PostSpec, text: dict, slides: dict[str, list[Path]]) -> list[str]:
    """Instagram carousel + TikTok hand-off; each recorded as it succeeds, and one being
    down doesn't stop the other. Returns the platforms that failed."""
    done = load_json(POSTED, {}).get(spec.post_id, {})
    failed = []
    for platform, send in (("instagram", to_instagram), ("tiktok", to_tiktok)):
        if platform in done:
            continue
        try:
            send(spec, text, slides)
        except Exception as e:
            print(f"  {platform}: FAILED, {e}")
            failed.append(platform)
    if failed or done.get("failed"):
        record(POSTED, spec.post_id, "failed", failed)      # [] once a retry has gone through
    return failed


def needs_approval(spec: cp.PostSpec, config: dict, today: date) -> bool:
    until = config.get("approval_until")
    return spec.names_creator and bool(until) and today <= date.fromisoformat(until)


def run(dry_run: bool = False, slot: str | None = None, now: datetime | None = None,
        early_ai_team: bool = False) -> list[str]:
    now = now or datetime.now(timezone.utc)
    config = load_json(CONFIG, {})
    posted = finished_posts(load_json(POSTED, {}))
    events = latest_events()
    upcoming = events[events["deadline_time"] > now].sort_values("gw")
    if upcoming.empty:
        return []
    gw, deadline = int(upcoming.iloc[0]["gw"]), upcoming.iloc[0]["deadline_time"].to_pydatetime()
    decisions = load_decisions()
    prev = events[events["gw"] == gw - 1]
    prev_finished = bool(len(prev)) and bool(prev.iloc[0]["finished"])
    ready = ai_team_ready(decisions.get(gw), early_ok=early_ai_team)
    slots = [slot] if slot else due_slots(now, deadline, gw, posted, ready, prev_finished)
    if not slots:
        print(f"GW{gw}: nothing due ({(deadline - now).total_seconds() / 86400:.1f} days to the deadline)")
        return []
    players = load_table("players")
    tbl = cp.player_table(load_table("xp_components"), players, load_table("teams"), load_table("prices"))
    # Names by code, for a player who was sold and has since left the league.
    names = {} if players is None else dict(zip(players["player_code"], players["web_name"]))
    writer = claude_writer()
    made, failures = [], []
    for s in slots:
        spec = build(s, gw, tbl, decisions, config, names)
        if spec is None:
            print(f"{s}: nothing to post")
            # Not for results: the snapshot says a gameweek is finished a few minutes before
            # its score is published, so a later run in the window tries again.
            if not dry_run and not slot and s != "results":
                record(POSTED, post_id(s, gw), "skipped", "no data")
            continue
        text = write_text(spec, writer)
        slides = make(spec, text, decisions.get(gw) if spec.slot == "ai_team" else None)
        made.append(spec.post_id)
        print(f"{spec.post_id}: {spec.title} | hook: {text['hook']}")
        if dry_run:
            print("  " + str(slides["instagram"][0].parent))
            continue
        if needs_approval(spec, config, now.date()):
            QUEUE.mkdir(parents=True, exist_ok=True)
            (QUEUE / f"{spec.post_id}.json").write_text(json.dumps({"spec": spec.to_dict(), "text": text},
                                                                   indent=1, ensure_ascii=False))
            urls = pub.upload_media(slides["instagram"])
            record(POSTED, spec.post_id, "approval", pub.open_approval_issue(spec.post_id, urls,
                                                                            caption(spec, text, "instagram")))
            print("  waiting for approval")
            continue
        failures += [f"{spec.post_id} on {platform}" for platform in publish(spec, text, slides)]
    if failures:             # a red run, so GitHub emails; the next run retries what's missing
        raise SystemExit("not posted: " + ", ".join(failures))
    return made


def approve(post_id: str) -> None:
    """Post a queued post exactly as it was shown in its approval issue."""
    path = QUEUE / f"{post_id}.json"
    saved = json.loads(path.read_text())
    spec, text = cp.PostSpec.from_dict(saved["spec"]), saved["text"]
    decision = load_decisions().get(spec.gw) if spec.slot == "ai_team" else None
    failed = publish(spec, text, make(spec, text, decision))
    if failed:               # keep the queued post, so commenting "post" again retries it
        raise SystemExit(f"not posted: {post_id} on {', '.join(failed)}")
    path.unlink()


def again(post_ids: list[str], platforms: list[str], dry_run: bool = False) -> None:
    """Make posts again with the current design and numbers, and send them, whatever
    posted.json says. For replacing a post: Instagram's old one has to be deleted by
    hand first (our token has no delete permission), and its new id replaces the old.

    Avoid, targets and captain can only be remade for the coming gameweek: the
    prediction tables have moved on from earlier ones."""
    players = load_table("players")
    tbl = cp.player_table(load_table("xp_components"), players, load_table("teams"), load_table("prices"))
    names, decisions, config = dict(zip(players["player_code"], players["web_name"])), load_decisions(), load_json(CONFIG, {})
    specs = []
    for pid in post_ids:                      # check all of them before sending any
        label, _, slot = pid.partition("-")
        gw = int(label.removeprefix("gw"))
        if slot in ("avoid", "targets", "captain") and gw != tbl.attrs["gw"]:
            raise SystemExit(f"{pid}: can't be remade, the predictions are now for GW{tbl.attrs['gw']}")
        spec = build(slot, gw + 1 if slot == "results" else gw, tbl, decisions, config, names)
        if spec is None or spec.post_id != pid:
            raise SystemExit(f"{pid}: nothing to post")
        specs.append(spec)
    before = load_json(POSTED, {})
    for spec in specs:
        text = write_text(spec, claude_writer())
        slides = make(spec, text, decisions.get(spec.gw) if spec.slot == "ai_team" else None)
        print(f"{spec.post_id}: made again")
        if dry_run:
            continue
        for platform in platforms:
            {"instagram": to_instagram, "tiktok": to_tiktok}[platform](spec, text, slides)
        if spec.post_id not in before:        # sent early: its scheduled post still goes out as planned
            data = load_json(POSTED, {})
            data.pop(spec.post_id, None)
            POSTED.write_text(json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="make the slides, post nothing")
    ap.add_argument("--slot", choices=PRIORITY, help="make this slot now, whatever the day")
    ap.add_argument("--approve", metavar="POST_ID", help="publish a post that waited for approval")
    ap.add_argument("--early-ai-team", action="store_true",
                    help="post the AI's team from the early pick (fallback when the final run failed)")
    ap.add_argument("--again", nargs="+", metavar="POST_ID", help="make these posts again and send them")
    ap.add_argument("--to", nargs="+", choices=["instagram", "tiktok"], default=["tiktok"], help="with --again")
    args = ap.parse_args(argv)
    if args.approve:
        approve(args.approve)
    elif args.again:
        again(args.again, args.to, args.dry_run)
    else:
        run(dry_run=args.dry_run, slot=args.slot, early_ai_team=args.early_ai_team)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    main()
