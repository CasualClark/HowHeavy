# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

import itertools
from decimal import Decimal

import pytest

from how_heavy.scale.backend import ScaleGoneError, ScaleInfo, ScalePermissionError
from how_heavy.scale.fake import SCENARIOS, FakeBackend, FakeDevice, scenario
from how_heavy.scale.protocol import STABLE, TARE_REPORT, UNDER_ZERO, ZERO, parse_report, tare_report

INFO = ScaleInfo(0x1446, 0x6A73, 1, 1, "Scale")


def frames(*items):
    return lambda: iter(items)


def test_reads_follow_the_script_and_then_time_out():
    backend = FakeBackend([FakeDevice(INFO, frames((STABLE, 98)))], frame_seconds=0)
    handle = backend.open(INFO)
    assert parse_report(handle.read(50)).value == Decimal("9.8")
    assert handle.read(50) is None


def test_tare_subtracts_the_current_load():
    script = frames((STABLE, 98), (STABLE, 98), (STABLE, 120), (ZERO, 0))
    backend = FakeBackend([FakeDevice(INFO, script)], frame_seconds=0)
    handle = backend.open(INFO)
    handle.read(50)
    handle.write_control(tare_report(INFO.vid, INFO.pid))
    assert parse_report(handle.read(50)).status == ZERO
    assert parse_report(handle.read(50)).value == Decimal("2.2")
    assert parse_report(handle.read(50)).status == UNDER_ZERO


def test_tare_ignores_a_report_the_scale_does_not_use():
    backend = FakeBackend([FakeDevice(INFO, frames((STABLE, 98), (STABLE, 98)))], frame_seconds=0)
    handle = backend.open(INFO)
    handle.read(50)
    handle.write_control(TARE_REPORT)
    assert handle.writes == [TARE_REPORT]
    assert parse_report(handle.read(50)).value == Decimal("9.8")


def test_unplugged_device_raises_gone():
    device = FakeDevice(INFO, frames((STABLE, 1)))
    backend = FakeBackend([device], frame_seconds=0)
    handle = backend.open(INFO)
    backend.devices.remove(device)
    with pytest.raises(ScaleGoneError):
        handle.read(50)
    with pytest.raises(ScaleGoneError):
        backend.open(INFO)


def test_permission_denied():
    backend = FakeBackend([FakeDevice(INFO, frames(), permission_denied=True)])
    with pytest.raises(ScalePermissionError):
        backend.open(INFO)


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_every_scenario_produces_reports(name):
    backend = scenario(name)
    backend.frame_seconds = 0
    assert backend.enumerate()
    if name == "no-permission":
        return
    handle = backend.open(backend.enumerate()[0])
    reports = [parse_report(handle.read(10)) for _ in range(40)]
    assert all(r is not None for r in reports)


def test_packages_scenario_settles_on_three_weights():
    frames_ = list(itertools.islice(SCENARIOS["packages"]()[0].frames(), 90))
    stable = sorted({raw for status, raw in frames_ if status == STABLE})
    assert stable == [98, 162, 354]


def test_unknown_scenario():
    with pytest.raises(ValueError, match="packages"):
        scenario("nope")
