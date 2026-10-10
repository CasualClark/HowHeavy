# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

import errno
from types import SimpleNamespace

import pytest

usb_core = pytest.importorskip("usb.core")

from how_heavy.scale import backend as backend_module  # noqa: E402
from how_heavy.scale.backend import (  # noqa: E402
    ScaleGoneError, ScaleInfo, ScaleIOError, ScalePermissionError, UsbBackend, UsbHandle,
    classify_errno,
)


@pytest.mark.parametrize("err, expected", [
    (errno.EACCES, ScalePermissionError),
    (errno.EPERM, ScalePermissionError),
    (errno.ENODEV, ScaleGoneError),
    (errno.ENOENT, ScaleGoneError),
    (errno.EIO, ScaleIOError),
    (errno.EBUSY, ScaleIOError),
    (None, ScaleIOError),
])
def test_classify_errno(err, expected):
    assert classify_errno(err) is expected


class FakeUsbDevice:
    def __init__(self, vid=0x1446, pid=0x6A73, bus=1, address=4, kernel_driver=True, fail=None):
        self.idVendor, self.idProduct, self.bus, self.address = vid, pid, bus, address
        self.kernel_driver = kernel_driver
        self.fail = fail
        self.calls = []

    def is_kernel_driver_active(self, interface):
        if self.fail is not None:
            raise usb_core.USBError("boom", errno=self.fail)
        return self.kernel_driver

    def detach_kernel_driver(self, interface):
        self.calls.append("detach")
        self.kernel_driver = False

    def attach_kernel_driver(self, interface):
        self.calls.append("attach")

    def __getitem__(self, index):  # dev[0][(0, 0)][0].bEndpointAddress
        endpoint = SimpleNamespace(bEndpointAddress=0x82)
        return {(0, 0): [endpoint]}

    def read(self, endpoint, size, timeout):
        self.calls.append(("read", endpoint, size, timeout))
        if self.fail == "timeout":
            raise usb_core.USBTimeoutError("timeout", errno=errno.ETIMEDOUT)
        return [3, 4, 11, 0xFF, 98, 0]

    def write(self, endpoint, data, timeout):
        self.calls.append(("write", endpoint, bytes(data), timeout))


class FakeLibusb:
    """pyusb's libusb backend as it behaves in the Flatpak sandbox, where libusb
    gets no hotplug events: a context lists only the devices on `lib.bus` when
    it was created. It logs its exit to `lib.log` when freed."""

    def __init__(self, lib):
        self.lib = lib
        self.devices = list(lib.bus)

    def __del__(self):
        self.lib.log.append(("exit", id(self)))


class FakeLibusbDevice:
    """pyusb's libusb device object, which unrefs the device when freed."""

    def __init__(self, log, context_id):
        self.log, self.context_id = log, context_id

    def __del__(self):
        self.log.append(("unref", self.context_id))


class FakeUtil:
    def __init__(self):
        self.calls = []

    def claim_interface(self, dev, interface):
        self.calls.append("claim")

    def release_interface(self, dev, interface):
        self.calls.append("release")

    def dispose_resources(self, dev):
        self.calls.append("dispose")


def test_open_detaches_claims_and_uses_the_first_endpoint():
    dev, util = FakeUsbDevice(), FakeUtil()
    handle = UsbHandle(dev, usb_core, util)
    assert dev.calls == ["detach"]
    assert util.calls == ["claim"]
    assert handle.read(1000) == bytes([3, 4, 11, 0xFF, 98, 0])
    assert dev.calls[-1] == ("read", 0x82, 6, 1000)


def test_read_timeout_returns_none():
    dev = FakeUsbDevice()
    handle = UsbHandle(dev, usb_core, FakeUtil())
    dev.fail = "timeout"
    assert handle.read(10) is None


def test_permission_denied_on_open_is_mapped_and_cleaned_up():
    util = FakeUtil()
    with pytest.raises(ScalePermissionError):
        UsbHandle(FakeUsbDevice(fail=errno.EACCES), usb_core, util)
    assert util.calls[-1] == "dispose"


def test_close_reattaches_the_kernel_driver():
    dev, util = FakeUsbDevice(), FakeUtil()
    UsbHandle(dev, usb_core, util).close()
    assert dev.calls == ["detach", "attach"]
    assert util.calls == ["claim", "release", "dispose"]


def test_close_without_detach_does_not_reattach():
    dev = FakeUsbDevice(kernel_driver=False)
    UsbHandle(dev, usb_core, FakeUtil()).close()
    assert "attach" not in dev.calls


def test_tare_writes_usbscales_report():
    dev = FakeUsbDevice()
    UsbHandle(dev, usb_core, FakeUtil()).write_control(b"\x02\x02")
    assert dev.calls[-1] == ("write", 0x02, b"\x02\x02", 2000)


def test_enumerate_keeps_known_scales_once(monkeypatch):
    devices = [
        FakeUsbDevice(0x1446, 0x6A73, 1, 4),
        FakeUsbDevice(0x1446, 0x6A73, 1, 4),  # same device reported twice
        FakeUsbDevice(0x046D, 0xC52B, 1, 5),  # a mouse
        FakeUsbDevice(0x0922, 0x8003, 2, 7),
    ]
    usb_backend = UsbBackend()
    usb_backend._libusb = FakeLibusb(SimpleNamespace(bus=[], log=[]))
    monkeypatch.setattr(usb_backend._core, "find", lambda **kwargs: iter(devices))
    assert usb_backend.enumerate() == [
        ScaleInfo(0x1446, 0x6A73, 1, 4, "Stamps.com Model 510 5LB Scale"),
        ScaleInfo(0x0922, 0x8003, 2, 7, "DYMO 1772057 Digital Postal Scale"),
    ]


def test_enumerate_without_libusb_is_an_io_error():
    usb_backend = UsbBackend()
    usb_backend._libusb = None
    with pytest.raises(ScaleIOError):
        usb_backend.enumerate()


def test_open_of_a_missing_device_is_gone(monkeypatch):
    usb_backend = UsbBackend()
    monkeypatch.setattr(usb_backend._core, "find", lambda **kwargs: None)
    with pytest.raises(ScaleGoneError):
        usb_backend.open(ScaleInfo(0x1446, 0x6A73, 1, 4, "x"))


def test_enumerate_finds_a_scale_plugged_in_after_the_first_scan(monkeypatch):
    lib = SimpleNamespace(bus=[], log=[])
    usb_backend = UsbBackend()
    usb_backend._libusb = FakeLibusb(lib)
    monkeypatch.setattr(usb_backend._core, "find", lambda backend, **kwargs: iter(backend.devices))
    assert usb_backend.enumerate() == []
    lib.bus.append(FakeUsbDevice(bus=6, address=23))
    assert usb_backend.enumerate() == [ScaleInfo(0x1446, 0x6A73, 6, 23, "Stamps.com Model 510 5LB Scale")]


def test_an_open_scale_is_released_before_its_libusb_context(monkeypatch):
    log = []
    usb_backend = UsbBackend()
    usb_backend._util = FakeUtil()
    usb_backend._libusb = FakeLibusb(SimpleNamespace(bus=[], log=log))
    first_context = id(usb_backend._libusb)

    def find(backend, find_all=False, **kwargs):
        if find_all:
            return iter(backend.devices)
        dev = FakeUsbDevice(bus=6, address=23)
        # Like pyusb's _ResourceManager, which holds (and frees) the backend before the device.
        dev._ctx = SimpleNamespace(backend=backend, dev=FakeLibusbDevice(log, id(backend)))
        return dev

    monkeypatch.setattr(usb_backend._core, "find", find)
    handle = usb_backend.open(ScaleInfo(0x1446, 0x6A73, 6, 23, "x"))
    usb_backend.enumerate()  # a later scan replaces the context the scale was opened with
    handle.close()
    del handle
    assert log == [("unref", first_context), ("exit", first_context)]


def test_default_endpoint_constant():
    assert backend_module.DEFAULT_IN_ENDPOINT == 0x81


def test_pyusb_value_errors_are_io_errors():
    # pyusb raises ValueError, not USBError, for an endpoint the device doesn't have
    # (for example a scale with no OUT endpoint 0x02 for tare).
    dev = FakeUsbDevice()
    handle = UsbHandle(dev, usb_core, FakeUtil())

    def no_endpoint(*_args, **_kwargs):
        raise ValueError("Invalid endpoint address 0x2")

    dev.write = no_endpoint
    dev.read = no_endpoint
    with pytest.raises(ScaleIOError):
        handle.write_control(b"\x02\x02")
    with pytest.raises(ScaleIOError):
        handle.read(10)
