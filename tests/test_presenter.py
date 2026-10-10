# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

import pathlib
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from how_heavy import presenter, weight
from how_heavy.presenter import (
    format_row_time, note_display, present, resolve_note, udev_rule_line, udev_setup_command,
)
from how_heavy.scale.protocol import (
    CALIBRATE, FAULT, MOTION, OVER_WEIGHT, REZERO, STABLE, UNDER_ZERO, ZERO, Reading,
)

ROOT = pathlib.Path(__file__).resolve().parents[1]
DASH = weight.DASH


def r(status, value="35.4", unit=11):
    return Reading(status, Decimal(value), unit, -1)


def test_no_reading_yet():
    view = present(None, "lb-oz", "ounce")
    assert (view.weight_text, view.status_text, view.copy_enabled) == (DASH, "Connecting…", False)


def test_stable_enables_copy_and_shows_billable():
    view = present(r(STABLE), "lb-oz", "ounce")
    assert view.weight_text == "2 lb 3.4 oz"
    assert (view.status_text, view.status_style, view.weight_dimmed) == ("Stable", "success", False)
    assert view.copy_enabled
    assert view.billable_text == "2 lb 4 oz"
    assert view.banner_text is None


def test_motion_is_dimmed_and_not_copyable():
    view = present(r(MOTION, "12.0"), "oz", "ounce")
    assert (view.weight_text, view.weight_dimmed, view.status_text) == ("12.0 oz", True, "Settling…")
    assert not view.copy_enabled


def test_zero_shows_zero_in_the_selected_unit():
    view = present(r(ZERO, "0.0"), "lb-oz", "ounce")
    assert (view.weight_text, view.status_text, view.billable_text) == ("0.0 oz", "Zero", DASH)
    assert not view.copy_enabled


@pytest.mark.parametrize("status, text", [
    (UNDER_ZERO, "Under zero — press Tare"),
    (OVER_WEIGHT, "Over capacity"),
])
def test_warning_statuses(status, text):
    view = present(r(status), "lb-oz", "ounce")
    assert (view.weight_text, view.status_text, view.status_style) == (DASH, text, "warning")
    assert view.billable_text == DASH
    assert not view.copy_enabled


@pytest.mark.parametrize("status, banner", [
    (CALIBRATE, "The scale needs calibration"),
    (REZERO, "The scale needs to be re-zeroed"),
    (FAULT, "The scale reports a fault"),
])
def test_banner_statuses(status, banner):
    view = present(r(status), "lb-oz", "ounce")
    assert (view.weight_text, view.banner_text, view.copy_enabled) == (DASH, banner, False)


def test_unknown_status():
    view = present(r(42), "lb-oz", "ounce")
    assert view.status_text == "Unknown scale status 42"


def test_billable_hidden_when_rounding_is_off():
    assert present(r(STABLE), "lb-oz", "off").billable_text is None


def test_non_convertible_unit_disables_units_and_billable():
    view = present(r(STABLE, "12.5", unit=5), "kg", "ounce")
    assert (view.weight_text, view.billable_text, view.units_sensitive) == ("12.5 taels", None, False)


def test_udev_rule_matches_the_generated_rules_file():
    rules = (ROOT / "data" / "70-how-heavy.rules").read_text(encoding="utf-8").splitlines()
    assert udev_rule_line(0x1446, 0x6A73) in rules


def test_udev_setup_command():
    assert udev_setup_command(0x1446, 0x6A73) == (
        "echo 'SUBSYSTEM==\"usb\", ATTR{idVendor}==\"1446\", ATTR{idProduct}==\"6a73\", "
        "TAG+=\"uaccess\"' | sudo tee /etc/udev/rules.d/70-how-heavy.rules "
        "&& sudo udevadm control --reload && sudo udevadm trigger"
    )


def test_note_display():
    assert note_display("book 1", 3) == ("book 1", False)
    assert note_display("", 3) == ("3", True)


@pytest.mark.parametrize("old, edited, expected", [
    ("", "3", ""),  # Escape on an unnamed row restores "3": still unnamed
    ("", "  ", ""),
    ("", "book 1 ", "book 1"),
    ("book 1", "book 2", "book 2"),
    ("book 1", "", ""),  # clearing a note
    ("book 1", "3", "3"),  # renaming to the number on purpose
])
def test_resolve_note(old, edited, expected):
    assert resolve_note(old, 3, edited) == expected


def test_format_row_time():
    edt = timezone(timedelta(hours=-4))
    now = datetime(2026, 10, 5, 18, 0, tzinfo=edt)
    assert format_row_time(datetime(2026, 10, 5, 13, 2, tzinfo=edt), now) == "1:02 PM"
    assert format_row_time(datetime(2026, 10, 4, 9, 30, tzinfo=edt), now) == "Oct 4, 9:30 AM"


def _choices(key):
    schema = ET.parse(ROOT / "data" / "io.github.CasualClark.HowHeavy.gschema.xml").getroot()
    node = schema.find(f"schema/key[@name='{key}']")
    return tuple(c.get("value") for c in node.findall("choices/choice"))


def test_schema_choices_match_the_code():
    assert _choices("display-unit") == weight.DISPLAY_UNITS
    assert _choices("billable-rounding") == weight.ROUNDING_CHOICES
    assert _choices("history-position") == presenter.HISTORY_POSITIONS
