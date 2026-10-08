"""Scale identity and errors shared by every backend.

Task 10 adds the pyusb backend to this module.
"""
from dataclasses import dataclass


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
