"""The hourly check that starts the model team's final, pre-deadline run."""
from datetime import datetime, timedelta, timezone

from deadline_gate import in_final_window, is_due, next_deadline, wait_seconds

DEADLINE = datetime(2026, 12, 19, 13, 30, tzinfo=timezone.utc)
NXT = (16, DEADLINE)


def test_window_is_one_to_four_hours_before():
    assert not in_final_window(DEADLINE - timedelta(hours=5), DEADLINE)
    assert in_final_window(DEADLINE - timedelta(hours=4), DEADLINE)
    assert in_final_window(DEADLINE - timedelta(hours=1, minutes=5), DEADLINE)
    assert not in_final_window(DEADLINE - timedelta(minutes=50), DEADLINE)


def test_due_only_when_the_decision_is_not_final_yet():
    now = DEADLINE - timedelta(hours=3)
    assert is_due(now, NXT, {"stage": "early"})
    assert is_due(now, NXT, None)                       # no decision at all yet: make one
    assert not is_due(now, NXT, {"stage": "final"})
    assert not is_due(now, NXT, {"gw": 15})             # older files (no stage) count as final
    assert not is_due(DEADLINE - timedelta(hours=10), NXT, {"stage": "early"})


def test_an_early_check_waits_until_three_and_a_half_hours_before():
    early = {"stage": "early"}
    assert wait_seconds(DEADLINE - timedelta(hours=8), NXT, early) == 4.5 * 3600
    assert wait_seconds(DEADLINE - timedelta(hours=8.5), NXT, early) == 5 * 3600      # under GitHub's 6 h limit
    assert wait_seconds(DEADLINE - timedelta(hours=9), NXT, early) == 0               # too early: a later check gets it
    assert wait_seconds(DEADLINE - timedelta(hours=3), NXT, early) == 0               # already in the window
    assert wait_seconds(DEADLINE - timedelta(hours=8), NXT, {"stage": "final"}) == 0
    assert wait_seconds(DEADLINE, None, None) == 0


def test_next_deadline_skips_past_ones():
    events = [{"id": 15, "deadline_time": "2026-12-12T13:30:00Z"},
              {"id": 16, "deadline_time": "2026-12-19T13:30:00Z"}]
    assert next_deadline(events, datetime(2026, 12, 13, tzinfo=timezone.utc)) == NXT
    assert next_deadline(events, datetime(2027, 1, 1, tzinfo=timezone.utc)) is None
