"""Anonymous usage counting: nothing is sent without a token, nothing identifying
is ever sent, a visit counts once, and analytics failures never reach the page."""
import pandas as pd

import usage
from usage_report import merge_traffic, summarize


class Reply:
    def __init__(self, status):
        self.status_code = status


def test_no_token_means_nothing_is_sent(monkeypatch):
    monkeypatch.delenv("GOATCOUNTER_SITE", raising=False)
    monkeypatch.delenv("GOATCOUNTER_TOKEN", raising=False)
    assert usage.config() is None
    calls = []
    assert usage.send(None, [usage.hit("watch", "v1")], post=lambda *a, **k: calls.append(1)) is False
    assert calls == []


def test_config_from_secrets_and_rejects_odd_site_names():
    cfg = usage.config({"GOATCOUNTER_SITE": "fplengine", "GOATCOUNTER_TOKEN": "t"})
    assert cfg.url == "https://fplengine.goatcounter.com/api/v0/count"
    assert usage.config({"GOATCOUNTER_SITE": "evil.com/x", "GOATCOUNTER_TOKEN": "t"}) is None


def test_a_hit_carries_no_ip_and_no_team_id():
    h = usage.hit("team-import", "abc", "Mozilla/5.0", event=True)
    assert h == {"path": "team-import", "event": True, "session": "abc", "user_agent": "Mozilla/5.0"}
    assert usage.hit("watch", "abc")["path"] == "/watch"


def test_a_visit_counts_once_per_thing():
    seen = set()
    assert usage.first_time(seen, "/watch|")
    assert not usage.first_time(seen, "/watch|")          # a rerun of the same page
    assert usage.first_time(seen, "team-import|123")
    assert usage.first_time(seen, "team-import|456")      # a different team


def test_send_never_raises():
    cfg = usage.Config("fplengine", "t")
    def boom(*a, **k):
        raise ConnectionError("down")
    assert usage.send(cfg, [usage.hit("watch", "v")], post=boom) is False
    sent = {}
    def ok(url, json, timeout, headers):
        sent.update(url=url, json=json, auth=headers["Authorization"])
        return Reply(202)
    assert usage.send(cfg, [usage.hit("watch", "v")], post=ok)
    assert sent["auth"] == "Bearer t" and sent["json"]["hits"][0]["path"] == "/watch"


def test_summarize_splits_pages_from_events():
    total = {"total": 30, "total_events": 8}
    hits = [{"path": "/", "count": 12, "event": False}, {"path": "/watch", "count": 10, "event": False},
            {"path": "team-import", "count": 5, "event": True}, {"path": "transfer-plan", "count": 3, "event": True}]
    s = summarize(total, hits)
    assert (s["visits"], s["team_imports"], s["transfer_plans"]) == (22, 5, 3)
    assert list(s["pages"]) == ["/", "/watch"]


def test_github_traffic_keeps_old_days_and_updates_repeated_ones():
    old = pd.DataFrame({"day": ["2026-12-01", "2026-12-02"], "views": [5, 1], "views_unique": [2, 1],
                        "clones": [0, 0], "clones_unique": [0, 0]})
    views = {"views": [{"timestamp": "2026-12-02T00:00:00Z", "count": 4, "uniques": 3},
                       {"timestamp": "2026-12-03T00:00:00Z", "count": 7, "uniques": 5}]}
    clones = {"clones": [{"timestamp": "2026-12-03T00:00:00Z", "count": 2, "uniques": 1}]}
    out = merge_traffic(old, views, clones)
    assert list(out["day"]) == ["2026-12-01", "2026-12-02", "2026-12-03"]
    assert list(out["views"]) == [5, 4, 7] and list(out["clones"]) == [0, 0, 2]
