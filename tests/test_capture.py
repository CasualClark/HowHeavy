# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from how_heavy.history.capture import Add, Capture, Update
from how_heavy.scale.protocol import (
    CALIBRATE, FAULT, MOTION, OVER_WEIGHT, REZERO, STABLE, UNDER_ZERO, ZERO, Reading,
)

T0 = datetime(2026, 10, 5, 13, 0, tzinfo=timezone(timedelta(hours=-4)))


def r(status, value="0.0", unit=11):
    return Reading(status, Decimal(value), unit, -1)


def place(capture, value, row_id=1, at=T0):
    capture.feed(r(MOTION, "3.0"), at)
    event = capture.feed(r(STABLE, value), at)
    capture.attach(row_id)
    return event


def test_settling_on_a_weight_adds_one_row():
    c = Capture()
    assert c.feed(r(ZERO), T0) is None
    assert c.feed(r(MOTION, "4.2"), T0) is None
    assert c.feed(r(STABLE, "9.8"), T0) == Add(Decimal("9.8"), 11, T0)
    c.attach(1)
    assert c.feed(r(STABLE, "9.8"), T0) is None  # repeated stable reports
    assert not c.armed
    assert c.row_id == 1


def test_adding_more_while_loaded_updates_the_same_row():
    c = Capture()
    place(c, "9.8")
    later = T0 + timedelta(seconds=5)
    assert c.feed(r(MOTION, "12.0"), later) is None
    assert c.feed(r(STABLE, "16.2"), later) == Update(1, Decimal("16.2"), 11, later)


def test_flickering_stable_weight_updates_and_never_adds():
    c = Capture()
    place(c, "9.8")
    events = [c.feed(r(STABLE, v), T0) for v in ("9.9", "9.8", "9.9", "9.8")]
    assert all(isinstance(e, Update) and e.row_id == 1 for e in events)


def test_removing_the_item_rearms_for_the_next_row():
    c = Capture()
    place(c, "9.8")
    assert c.feed(r(ZERO), T0) is None
    assert c.armed
    assert c.feed(r(STABLE, "35.4"), T0) == Add(Decimal("35.4"), 11, T0)


def test_stable_zero_rearms():
    c = Capture()
    place(c, "9.8")
    c.feed(r(STABLE, "0.0"), T0)
    assert c.armed


def test_under_zero_rearms():
    c = Capture()
    place(c, "9.8")
    c.feed(r(UNDER_ZERO), T0)
    assert c.armed


def test_disconnect_rearms():
    c = Capture()
    place(c, "9.8")
    c.disconnected()
    assert c.armed
    assert c.row_id is None


def test_motion_and_problem_statuses_change_nothing():
    c = Capture()
    place(c, "9.8")
    for status in (MOTION, OVER_WEIGHT, FAULT, CALIBRATE, REZERO, 42):
        assert c.feed(r(status, "50.0"), T0) is None
    assert not c.armed
    assert c.row_id == 1


def test_deleting_the_loaded_row_stops_updates_until_rearmed():
    c = Capture()
    place(c, "9.8")
    c.row_deleted(1)
    assert c.feed(r(STABLE, "16.2"), T0) is None
    assert c.feed(r(STABLE, "20.0"), T0) is None
    c.feed(r(ZERO), T0)
    assert isinstance(c.feed(r(STABLE, "20.0"), T0), Add)


def test_deleting_another_row_keeps_the_loaded_row():
    c = Capture()
    place(c, "9.8", row_id=7)
    c.row_deleted(3)
    assert c.feed(r(STABLE, "10.0"), T0) == Update(7, Decimal("10.0"), 11, T0)


def test_unit_change_counts_as_a_different_weight():
    c = Capture()
    place(c, "9.8")
    assert c.feed(r(STABLE, "9.8", unit=2), T0) == Update(1, Decimal("9.8"), 2, T0)
