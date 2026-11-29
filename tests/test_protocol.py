# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

from decimal import Decimal

import pytest

from how_heavy.scale import protocol
from how_heavy.scale.protocol import Reading, encode_report, parse_report, unit_label


@pytest.mark.parametrize("status", range(1, 9))
def test_every_status_code_is_passed_through(status):
    reading = parse_report(bytes([0x03, status, 11, 0xFF, 98, 0]))
    assert reading == Reading(status, Decimal("9.8"), 11, -1)


def test_status_constants_match_hid_pos_tables():
    assert (protocol.FAULT, protocol.ZERO, protocol.MOTION, protocol.STABLE) == (1, 2, 3, 4)
    assert (protocol.UNDER_ZERO, protocol.OVER_WEIGHT, protocol.CALIBRATE, protocol.REZERO) == (5, 6, 7, 8)


def test_unknown_status_is_kept():
    assert parse_report(bytes([0x03, 0x2A, 11, 0, 1, 0])).status == 42


def test_weight_bytes_are_little_endian():
    reading = parse_report(bytes([0x03, 4, 2, 0, 0x34, 0x12]))
    assert reading.value == Decimal(0x1234)


def test_max_raw_value():
    assert parse_report(bytes([0x03, 4, 2, 0, 0xFF, 0xFF])).value == Decimal(65535)


def test_negative_exponent_keeps_decimal_places():
    reading = parse_report(bytes([0x03, 4, 11, 0xFE, 0xD2, 0x04]))  # 1234 x 10^-2
    assert reading.value == Decimal("12.34")
    assert str(reading.value) == "12.34"
    assert reading.exponent == -2


def test_zero_exponent():
    assert str(parse_report(bytes([0x03, 4, 2, 0, 250, 0])).value) == "250"


def test_zero_weight_keeps_its_precision():
    assert str(parse_report(bytes([0x03, 2, 11, 0xFF, 0, 0])).value) == "0.0"


@pytest.mark.parametrize("report_id", [0x03, 0x04])
def test_weight_report_ids_are_accepted(report_id):
    assert parse_report(bytes([report_id, 4, 11, 0xFF, 1, 0])) is not None


@pytest.mark.parametrize("report_id", [0x00, 0x01, 0x02, 0x05, 0xFF])
def test_other_report_ids_are_skipped(report_id):
    assert parse_report(bytes([report_id, 4, 11, 0xFF, 1, 0])) is None


def test_short_report_is_skipped():
    assert parse_report(bytes([0x03, 4, 11])) is None


def test_unit_labels():
    assert unit_label(11) == "oz"
    assert unit_label(12) == "lb"
    assert unit_label(5) == "taels"
    assert unit_label(0) == "units"


def test_unit_code_13_and_above_is_unknown():
    assert unit_label(13) == "units"
    assert unit_label(200) == "units"


def test_encode_report_round_trips():
    data = encode_report(protocol.STABLE, 354)
    assert data == bytes([0x03, 4, 11, 0xFF, 0x62, 0x01])
    assert parse_report(data) == Reading(4, Decimal("35.4"), 11, -1)


def test_tare_report_matches_usbscale():
    assert protocol.TARE_REPORT == b"\x02\x02"
    assert protocol.TARE_ENDPOINT == 0x02
    assert protocol.tare_report(0x0922, 0x8003) == protocol.TARE_REPORT


def test_stamps_510_tares_with_enforced_zero_return():
    # The 510 ignores Zero Scale (bit 1) and zeroes on Enforced Zero Return (bit 0).
    assert protocol.tare_report(0x1446, 0x6A73) == b"\x02\x01"
