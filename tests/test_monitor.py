# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

import time
from decimal import Decimal

import pytest

from how_heavy.scale.backend import ScaleInfo, ScaleIOError
from how_heavy.scale.fake import FakeBackend, FakeDevice
from how_heavy.scale.monitor import (
    ERROR, NO_PERMISSION, READING, SEARCHING, ScaleMonitor, titled,
)
from how_heavy.scale.protocol import STABLE, TARE_REPORT, ZERO

INFO_A = ScaleInfo(0x1446, 0x6A73, 1, 1, "Stamps.com 510")
INFO_B = ScaleInfo(0x1446, 0x6A73, 1, 2, "Stamps.com 510")


def steady(raw):
    def frames():
        while True:
            yield (STABLE, raw)
    return frames


def script(*items):
    return lambda: iter(items)


@pytest.fixture
def make_monitor():
    monitors = []

    def make(*devices):
        backend = FakeBackend(list(devices), frame_seconds=0.002)
        monitor = ScaleMonitor(backend, poll_seconds=60, read_timeout_ms=50)
        monitors.append(monitor)
        return monitor, backend

    yield make
    for monitor in monitors:
        monitor.stop()


def test_titled_suffixes_duplicate_names():
    other = ScaleInfo(0x0922, 0x8003, 2, 5, "Dymo")
    assert [t for _, t in titled([INFO_A, other, INFO_B])] == ["Stamps.com 510", "Dymo", "Stamps.com 510 (2)"]


def test_no_scale_is_searching(make_monitor):
    monitor, _ = make_monitor()
    monitor.poll()
    assert monitor.state == SEARCHING
    assert monitor.selected is None


def test_first_report_is_discarded(make_monitor, wait_until):
    monitor, _ = make_monitor(FakeDevice(INFO_A, script((STABLE, 11), (STABLE, 22))))
    seen = []
    monitor.connect("notify::reading", lambda m, _p: m.reading and seen.append(m.reading.value))
    monitor.poll()
    assert wait_until(lambda: seen)
    assert monitor.state == READING
    time.sleep(0.05)
    wait_until(lambda: False, timeout=0.05)
    assert seen == [Decimal("2.2")]


def test_permission_error(make_monitor, wait_until):
    monitor, _ = make_monitor(FakeDevice(INFO_A, steady(1), permission_denied=True))
    monitor.poll()
    assert wait_until(lambda: monitor.state == NO_PERMISSION)
    assert monitor.selected.info == INFO_A


def test_permission_is_retried_on_each_poll(make_monitor, wait_until):
    device = FakeDevice(INFO_A, steady(98), permission_denied=True)
    monitor, _ = make_monitor(device)
    monitor.poll()
    assert wait_until(lambda: monitor.state == NO_PERMISSION)
    device.permission_denied = False  # the user installed the udev rule
    monitor.poll()
    assert wait_until(lambda: monitor.state == READING and monitor.reading is not None)


def test_unplug_mid_read_goes_back_to_searching(make_monitor, wait_until):
    device = FakeDevice(INFO_A, steady(98))
    monitor, backend = make_monitor(device)
    monitor.poll()
    assert wait_until(lambda: monitor.reading is not None)
    backend.devices.remove(device)
    assert wait_until(lambda: monitor.state == SEARCHING)
    assert monitor.reading is None
    assert backend.handles[0].closed
    monitor.poll()
    assert monitor.selected is None
    assert monitor.scales.get_n_items() == 0


def test_enumeration_failure_is_an_error(make_monitor):
    monitor, backend = make_monitor()

    def broken():
        raise ScaleIOError("libusb is not available")

    backend.enumerate = broken
    monitor.poll()
    assert (monitor.state, monitor.error_message) == (ERROR, "libusb is not available")


def test_tare_is_sent_between_reads(make_monitor, wait_until):
    monitor, backend = make_monitor(FakeDevice(INFO_A, steady(98)))
    results = []
    monitor.connect("tare-result", lambda _m, ok: results.append(ok))
    monitor.poll()
    assert wait_until(lambda: monitor.reading is not None)
    monitor.request_tare()
    assert wait_until(lambda: results == [True])
    assert backend.handles[0].writes == [b"\x02\x01"]
    assert wait_until(lambda: monitor.reading.status == ZERO)


def test_tare_sends_usbscales_report_to_other_scales(make_monitor, wait_until):
    dymo = ScaleInfo(0x0922, 0x8003, 2, 5, "Dymo")
    monitor, backend = make_monitor(FakeDevice(dymo, steady(98)))
    monitor.poll()
    assert wait_until(lambda: monitor.reading is not None)
    monitor.request_tare()
    assert wait_until(lambda: monitor.reading.status == ZERO)
    assert backend.handles[0].writes == [TARE_REPORT]


def test_unplug_during_tare_does_not_hang(make_monitor, wait_until):
    device = FakeDevice(INFO_A, steady(98))
    monitor, backend = make_monitor(device)
    results = []
    monitor.connect("tare-result", lambda _m, ok: results.append(ok))
    monitor.poll()
    assert wait_until(lambda: monitor.reading is not None)
    backend.devices.remove(device)
    monitor.request_tare()
    assert wait_until(lambda: monitor.state == SEARCHING)
    assert results in ([], [False])
    assert backend.handles[0].closed


def test_two_scales_are_listed_and_selectable(make_monitor, wait_until):
    monitor, _ = make_monitor(FakeDevice(INFO_A, steady(98)), FakeDevice(INFO_B, steady(354)))
    monitor.poll()
    titles = [monitor.scales.get_item(i).title for i in range(monitor.scales.get_n_items())]
    assert titles == ["Stamps.com 510", "Stamps.com 510 (2)"]
    assert wait_until(lambda: monitor.reading is not None and monitor.reading.value == Decimal("9.8"))
    monitor.select(monitor.scales.get_item(1))
    assert wait_until(lambda: monitor.reading is not None and monitor.reading.value == Decimal("35.4"))


def test_changing_selection_closes_the_old_handle(make_monitor, wait_until):
    monitor, backend = make_monitor(FakeDevice(INFO_A, steady(98)), FakeDevice(INFO_B, steady(354)))
    monitor.poll()
    assert wait_until(lambda: monitor.reading is not None)
    monitor.select(monitor.scales.get_item(1))
    assert backend.handles[0].closed
    assert len(backend.handles) == 2


def test_repolling_keeps_the_same_reader(make_monitor, wait_until):
    monitor, backend = make_monitor(FakeDevice(INFO_A, steady(98)))
    monitor.poll()
    assert wait_until(lambda: monitor.reading is not None)
    monitor.poll()
    monitor.poll()
    assert len(backend.handles) == 1


def test_stop_closes_the_device_promptly(make_monitor, wait_until):
    monitor, backend = make_monitor(FakeDevice(INFO_A, steady(98)))
    monitor.poll()
    assert wait_until(lambda: monitor.reading is not None)
    started = time.monotonic()
    monitor.stop()
    assert time.monotonic() - started < 1.0
    assert backend.handles[0].closed


def test_unexpected_reader_error_is_reported_and_retried(make_monitor, wait_until):
    monitor, backend = make_monitor(FakeDevice(INFO_A, steady(98)))
    monitor.poll()
    assert wait_until(lambda: monitor.reading is not None)

    def broken(_data):
        raise RuntimeError("unexpected")

    backend.handles[0].write_control = broken
    monitor.request_tare()
    assert wait_until(lambda: monitor.state == ERROR)
    assert monitor.reading is None
    assert backend.handles[0].closed
    monitor.poll()
    assert wait_until(lambda: monitor.state == READING and monitor.reading is not None)
    assert len(backend.handles) == 2


def test_another_scale_arriving_keeps_the_selected_item(make_monitor, wait_until):
    monitor, backend = make_monitor(FakeDevice(INFO_A, steady(98)))
    monitor.poll()
    assert wait_until(lambda: monitor.reading is not None)
    selected = monitor.selected
    notified = []
    monitor.connect("notify::selected", lambda *_args: notified.append(monitor.selected))
    backend.devices.append(FakeDevice(INFO_B, steady(354)))
    monitor.poll()
    assert monitor.scales.get_n_items() == 2
    assert monitor.selected is selected
    assert notified == []
    assert len(backend.handles) == 1
