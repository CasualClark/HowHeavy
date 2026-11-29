# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

"""Scripted scales for development, screenshots, and tests.

Run the app with HOW_HEAVY_FAKE_SCALE=<scenario> to use one.
"""
import time
from dataclasses import dataclass
from typing import Callable, Iterator

from .backend import ScaleGoneError, ScaleInfo, ScalePermissionError
from .protocol import (
    CALIBRATE, FAULT, MOTION, OVER_WEIGHT, REZERO, STABLE, UNDER_ZERO, ZERO,
    encode_report, tare_report,
)

STAMPS_510 = "Stamps.com Model 510 5LB Scale"


@dataclass
class FakeDevice:
    info: ScaleInfo
    frames: Callable[[], Iterator]  # yields (status, raw tenths of an ounce)
    permission_denied: bool = False


class FakeHandle:
    def __init__(self, backend, device):
        self._backend = backend
        self._device = device
        self._frames = device.frames()
        self._offset = 0
        self._current_raw = 0
        self.writes = []
        self.closed = False

    def _check_present(self):
        if self._device not in self._backend.devices:
            raise ScaleGoneError("scale was unplugged")

    def read(self, timeout_ms):
        self._check_present()
        delay = min(self._backend.frame_seconds, timeout_ms / 1000)
        if delay:
            time.sleep(delay)
        try:
            status, raw = next(self._frames)
        except StopIteration:
            time.sleep(min(0.01, timeout_ms / 1000))
            return None
        if status in (ZERO, MOTION, STABLE):
            self._current_raw = raw
            if self._offset:
                adjusted = raw - self._offset
                if adjusted < 0:
                    status, raw = UNDER_ZERO, 0
                elif adjusted == 0:
                    status, raw = ZERO, 0
                else:
                    raw = adjusted
        return encode_report(status, raw)

    def write_control(self, data):
        self._check_present()
        self.writes.append(bytes(data))
        if bytes(data) == tare_report(self._device.info.vid, self._device.info.pid):
            self._offset = self._current_raw

    def close(self):
        self.closed = True


class FakeBackend:
    def __init__(self, devices, frame_seconds=0.25):
        self.devices = list(devices)
        self.frame_seconds = frame_seconds
        self.handles = []

    def enumerate(self):
        return [d.info for d in self.devices]

    def open(self, info):
        device = next((d for d in self.devices if d.info.key == info.key), None)
        if device is None:
            raise ScaleGoneError("scale was unplugged")
        if device.permission_denied:
            raise ScalePermissionError("permission denied")
        handle = FakeHandle(self, device)
        self.handles.append(handle)
        return handle


def _info(address, name=STAMPS_510):
    return ScaleInfo(0x1446, 0x6A73, 1, address, name)


def _packages():
    while True:
        for target in (98, 162, 354):  # 9.8, 16.2, 35.4 oz
            yield from [(ZERO, 0)] * 8  # 2 s
            for step in range(1, 5):  # 1 s rising
                yield (MOTION, target * step // 4)
            yield from [(STABLE, target)] * 16  # 4 s
            yield from [(MOTION, target // 2)] * 2


def _steady(raw):
    def frames():
        while True:
            yield (STABLE, raw)
    return frames


def _faults():
    while True:
        for status in (UNDER_ZERO, OVER_WEIGHT, CALIBRATE, REZERO, FAULT):
            yield from [(status, 0)] * 12


SCENARIOS = {
    "packages": lambda: [FakeDevice(_info(1), _packages)],
    "no-permission": lambda: [FakeDevice(_info(1), _packages, permission_denied=True)],
    "two-scales": lambda: [FakeDevice(_info(1), _steady(98)), FakeDevice(_info(2), _steady(354))],
    "faults": lambda: [FakeDevice(_info(1), _faults)],
}


def scenario(name):
    if name not in SCENARIOS:
        raise ValueError(f"unknown fake scale scenario {name!r}; choose from {', '.join(SCENARIOS)}")
    return FakeBackend(SCENARIOS[name]())
