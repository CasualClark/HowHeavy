# SPDX-FileCopyrightText: 2011-2023 Eric Jiang
# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

"""HID Point-of-Sale scale reports.

Ported to Python from usbscale by Eric Jiang (GPL-3.0-or-later), and modified
for How Heavy in 2026: https://github.com/erjiang/usbscale
"""
from dataclasses import dataclass
from decimal import Decimal

REPORT_SIZE = 6
TARE_ENDPOINT = 0x02
TARE_REPORT = bytes([0x02, 0x02])  # Scale Control report: Zero Scale
TARE_TIMEOUT_MS = 2000

# Scales whose firmware ignores Zero Scale and zeroes on Enforced Zero Return
# (bit 0) instead, keyed by (vendor id, product id).
TARE_REPORT_QUIRKS = {
    (0x1446, 0x6A73): bytes([0x02, 0x01]),  # Stamps.com Model 510
}

# Status byte values (HID Point of Sale Usage Tables 1.02).
FAULT = 1
ZERO = 2
MOTION = 3
STABLE = 4
UNDER_ZERO = 5
OVER_WEIGHT = 6
CALIBRATE = 7
REZERO = 8

# Unit byte values index this table, as in usbscale's UNITS array.
UNIT_LABELS = (
    "units", "mg", "g", "kg", "ct", "taels", "gr",
    "dwt", "tonnes", "tons", "ozt", "oz", "lb",
)


@dataclass(frozen=True)
class Reading:
    status: int
    value: Decimal
    unit_code: int
    exponent: int


def unit_label(unit_code):
    if 0 <= unit_code < len(UNIT_LABELS):
        return UNIT_LABELS[unit_code]
    return UNIT_LABELS[0]


def tare_report(vid, pid):
    return TARE_REPORT_QUIRKS.get((vid, pid), TARE_REPORT)


def parse_report(data):
    """Decode a 6-byte weight report, or return None if it isn't one."""
    if len(data) < REPORT_SIZE or data[0] not in (0x03, 0x04):
        return None
    status = data[1]
    unit_code = data[2]
    exponent = data[3] - 256 if data[3] > 127 else data[3]
    raw = data[4] | (data[5] << 8)
    value = Decimal(raw) * Decimal(10) ** exponent
    return Reading(status, value, unit_code, exponent)


def encode_report(status, raw, unit_code=11, exponent=-1, report_id=0x03):
    """Build a weight report; the inverse of parse_report (used by fakes and tests)."""
    return bytes([report_id, status, unit_code, exponent & 0xFF, raw & 0xFF, (raw >> 8) & 0xFF])
