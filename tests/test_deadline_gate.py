"""The hourly check that starts the model team's final, pre-deadline run."""
from datetime import datetime, timedelta, timezone

from deadline_gate import in_final_window, is_due, next_deadline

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


def test_next_deadline_skips_past_ones():
    events = [{"id": 15, "deadline_time": "2026-12-12T13:30:00Z"},
              {"id": 16, "deadline_time": "2026-12-19T13:30:00Z"}]
    assert next_deadline(events, datetime(2026, 12, 13, tzinfo=timezone.utc)) == NXT
    assert next_deadline(events, datetime(2027, 1, 1, tzinfo=timezone.utc)) is None
