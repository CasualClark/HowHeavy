# SPDX-FileCopyrightText: 2011-2023 Eric Jiang
# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

"""USB access to HID POS scales.

The open/read/tare sequence is ported to Python from usbscale by Eric Jiang
(GPL-3.0-or-later), and modified for How Heavy in 2026:
https://github.com/erjiang/usbscale
"""
import errno
from dataclasses import dataclass

from .devices import SCALES
from .protocol import REPORT_SIZE, TARE_ENDPOINT, TARE_TIMEOUT_MS

DEFAULT_IN_ENDPOINT = 0x81


@dataclass(frozen=True)
class ScaleInfo:
    vid: int
    pid: int
    bus: int
    address: int
    name: str

    @property
    def key(self):
        return (self.bus, self.address)


class ScaleError(Exception):
    pass


class ScalePermissionError(ScaleError):
    pass


class ScaleGoneError(ScaleError):
    pass


class ScaleIOError(ScaleError):
    pass


def classify_errno(err):
    """Map an errno from libusb (via pyusb) to one of the three scale errors."""
    if err in (errno.EACCES, errno.EPERM):
        return ScalePermissionError
    if err in (errno.ENODEV, errno.ENOENT):
        return ScaleGoneError
    return ScaleIOError


class UsbBackend:
    """Backend over pyusb + libusb. pyusb is imported lazily so fakes don't need it."""

    def __init__(self):
        import usb.backend.libusb1
        import usb.core
        import usb.util

        self._core = usb.core
        self._util = usb.util
        self._libusb = usb.backend.libusb1.get_backend()
        self._names = {(vid, pid): name for vid, pid, name in SCALES}

    def enumerate(self):
        if self._libusb is None:
            raise ScaleIOError("libusb is not available")
        # Scan with a fresh libusb context. Inside the Flatpak sandbox libusb gets
        # no hotplug events, so a context's device list is fixed when it's created
        # and never shows a scale plugged in, or re-enumerated at a new address, later.
        self._libusb = type(self._libusb)(self._libusb.lib)
        found = []
        seen = set()
        for dev in self._core.find(find_all=True, backend=self._libusb):
            name = self._names.get((dev.idVendor, dev.idProduct))
            key = (dev.bus, dev.address)
            if name is None or key in seen:
                continue
            seen.add(key)
            found.append(ScaleInfo(dev.idVendor, dev.idProduct, dev.bus, dev.address, name))
        return found

    def open(self, info):
        libusb = self._libusb
        dev = self._core.find(bus=info.bus, address=info.address, backend=libusb)
        if dev is None:
            raise ScaleGoneError("scale was unplugged")
        # pyusb frees a device's context before the device, and the next scan
        # replaces self._libusb. Let pyusb's libusb device object hold the context
        # too, so libusb releases the device before the context exits.
        dev._ctx.dev.libusb_context = libusb
        return UsbHandle(dev, self._core, self._util)


class UsbHandle:
    def __init__(self, dev, core, util):
        self._dev = dev
        self._core = core
        self._util = util
        self._detached = False
        try:
            # Like usbscale: detach the kernel's HID driver, then claim interface 0.
            if dev.is_kernel_driver_active(0):
                dev.detach_kernel_driver(0)
                self._detached = True
            util.claim_interface(dev, 0)
        except core.USBError as err:
            self.close()
            raise self._error(err) from err
        self._in_endpoint = self._first_endpoint()

    def _first_endpoint(self):
        try:
            return self._dev[0][(0, 0)][0].bEndpointAddress
        except (self._core.USBError, IndexError, KeyError):
            return DEFAULT_IN_ENDPOINT

    def _error(self, err):
        return classify_errno(err.errno)(str(err))

    def read(self, timeout_ms):
        try:
            return bytes(self._dev.read(self._in_endpoint, REPORT_SIZE, timeout=timeout_ms))
        except self._core.USBTimeoutError:
            return None
        except self._core.USBError as err:
            raise self._error(err) from err
        except ValueError as err:  # pyusb: no such endpoint
            raise ScaleIOError(str(err)) from err

    def write_control(self, data):
        try:
            self._dev.write(TARE_ENDPOINT, data, timeout=TARE_TIMEOUT_MS)
        except self._core.USBError as err:
            raise self._error(err) from err
        except ValueError as err:  # pyusb: no OUT endpoint for tare
            raise ScaleIOError(str(err)) from err

    def close(self):
        try:
            self._util.release_interface(self._dev, 0)
        except self._core.USBError:
            pass
        if self._detached:
            try:
                self._dev.attach_kernel_driver(0)
            except self._core.USBError:
                pass
            self._detached = False
        self._util.dispose_resources(self._dev)
