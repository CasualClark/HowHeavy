# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

"""Turns scale state into what the UI shows. Pure: no GTK."""
from dataclasses import dataclass
from gettext import gettext as _

from . import weight
from .scale.protocol import (
    CALIBRATE, FAULT, MOTION, OVER_WEIGHT, REZERO, STABLE, UNDER_ZERO, ZERO,
)

HISTORY_POSITIONS = ("start", "end")
UDEV_RULES_PATH = "/etc/udev/rules.d/70-how-heavy.rules"


@dataclass(frozen=True)
class ReadingView:
    weight_text: str
    weight_dimmed: bool
    status_text: str
    status_style: str | None  # "success", "warning", or None
    copy_enabled: bool
    billable_text: str | None  # None hides the Billable row
    banner_text: str | None  # None hides the banner
    units_sensitive: bool


def present(reading, display_unit, rounding):
    if reading is None:
        return ReadingView(weight.DASH, True, _("Connecting…"), None, False, None, None, True)
    convertible = weight.is_convertible(reading.unit_code)
    show_billable = rounding != "off" and convertible
    status = reading.status

    if status in (ZERO, MOTION, STABLE):
        text = weight.format_weight(reading.value, reading.unit_code, display_unit)
        billable = (weight.format_billable(reading.value, reading.unit_code, display_unit, rounding)
                    if show_billable else None)
        if status == ZERO:
            return ReadingView(text, False, _("Zero"), None, False, billable, None, convertible)
        if status == MOTION:
            return ReadingView(text, True, _("Settling…"), None, False, billable, None, convertible)
        return ReadingView(text, False, _("Stable"), "success", True, billable, None, convertible)

    billable = weight.DASH if show_billable else None
    if status == UNDER_ZERO:
        return ReadingView(weight.DASH, False, _("Under zero — press Tare"), "warning", False,
                           billable, None, convertible)
    if status == OVER_WEIGHT:
        return ReadingView(weight.DASH, False, _("Over capacity"), "warning", False,
                           billable, None, convertible)
    banners = {
        CALIBRATE: _("The scale needs calibration"),
        REZERO: _("The scale needs to be re-zeroed"),
        FAULT: _("The scale reports a fault"),
    }
    if status in banners:
        return ReadingView(weight.DASH, False, "", None, False, billable, banners[status], convertible)
    return ReadingView(weight.DASH, False, _("Unknown scale status {code}").format(code=status),
                       "warning", False, billable, None, convertible)


def udev_rule_line(vid, pid):
    return (
        f'SUBSYSTEM=="usb", ATTR{{idVendor}}=="{vid:04x}", '
        f'ATTR{{idProduct}}=="{pid:04x}", TAG+="uaccess"'
    )


def udev_setup_command(vid, pid):
    return (
        f"echo '{udev_rule_line(vid, pid)}' | sudo tee {UDEV_RULES_PATH} "
        "&& sudo udevadm control --reload && sudo udevadm trigger"
    )


def note_display(note, number):
    """(text, dimmed) for a history row's note label."""
    if note:
        return note, False
    return str(number), True


def resolve_note(old_note, number, edited_text):
    """The note to save after editing ends.

    Escape restores the label's previous text, which for an unnamed row is
    its number; that must not turn into a note.
    """
    text = edited_text.strip()
    if not old_note and text == str(number):
        return ""
    return text


def format_row_time(time, now):
    local = time.astimezone(now.tzinfo)
    clock = local.strftime("%-I:%M %p")
    if local.date() == now.date():
        return clock
    return f"{local.strftime('%b %-d')}, {clock}"
