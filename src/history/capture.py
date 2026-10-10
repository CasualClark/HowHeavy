# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

"""One history row per load: a pure state machine fed with scale readings."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from ..scale.protocol import STABLE, UNDER_ZERO, ZERO


@dataclass(frozen=True)
class Add:
    value: Decimal
    unit_code: int
    time: datetime


@dataclass(frozen=True)
class Update:
    row_id: int
    value: Decimal
    unit_code: int
    time: datetime


class Capture:
    """ARMED until an item settles; LOADED (with its row) until the scale empties."""

    def __init__(self):
        self._loaded = False
        self._row_id = None
        self._last = None

    @property
    def armed(self):
        return not self._loaded

    @property
    def row_id(self):
        return self._row_id

    def feed(self, reading, now):
        """Return Add, Update, or None for this reading."""
        if reading.status in (ZERO, UNDER_ZERO) or (reading.status == STABLE and reading.value == 0):
            self._arm()
            return None
        if reading.status != STABLE:
            return None
        key = (reading.value, reading.unit_code)
        if not self._loaded:
            self._loaded = True
            self._row_id = None
            self._last = key
            return Add(reading.value, reading.unit_code, now)
        if self._row_id is None or key == self._last:
            return None
        self._last = key
        return Update(self._row_id, reading.value, reading.unit_code, now)

    def attach(self, row_id):
        """Record the row created for the Add just returned."""
        if self._loaded:
            self._row_id = row_id

    def row_deleted(self, row_id):
        if self._row_id == row_id:
            self._row_id = None

    def disconnected(self):
        self._arm()

    def _arm(self):
        self._loaded = False
        self._row_id = None
        self._last = None
