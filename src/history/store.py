# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

"""History rows: a Gio.ListStore (newest first) persisted as JSON."""
import json
import os
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from gi.repository import Gio, GLib, GObject

FILE_VERSION = 1


class HistoryEntry(GObject.Object):
    __gtype_name__ = "HowHeavyHistoryEntry"

    number = GObject.Property(type=int, default=0)
    note = GObject.Property(type=str, default="")
    time = GObject.Property(type=object)  # aware datetime
    value = GObject.Property(type=object)  # Decimal
    unit_code = GObject.Property(type=int, default=0)
    scale_name = GObject.Property(type=str, default="")

    def __init__(self, number, note, time, value, unit_code, scale_name):
        super().__init__(number=number, note=note, unit_code=unit_code, scale_name=scale_name)
        self.time = time
        self.value = value


def _to_dict(entry):
    return {
        "number": entry.number,
        "note": entry.note,
        "time": entry.time.isoformat(),
        "value": str(entry.value),
        "unit_code": entry.unit_code,
        "scale_name": entry.scale_name,
    }


def _from_dict(data):
    time = datetime.fromisoformat(data["time"])
    if time.tzinfo is None:
        raise ValueError("history time has no UTC offset")
    return HistoryEntry(
        int(data["number"]), str(data["note"]), time, Decimal(data["value"]),
        int(data["unit_code"]), str(data["scale_name"]),
    )


@dataclass(frozen=True)
class Removed:
    """Undo token for delete()."""
    entry: dict


@dataclass(frozen=True)
class Snapshot:
    """Undo token for clear()."""
    entries: tuple
    next_number: int


class HistoryStore(GObject.Object):
    __gtype_name__ = "HowHeavyHistoryStore"
    __gsignals__ = {"save-failed": (GObject.SignalFlags.RUN_LAST, None, (str,))}

    def __init__(self, path):
        super().__init__()
        self.path = path
        self.model = Gio.ListStore(item_type=HistoryEntry)
        self.next_number = 1
        self.was_reset = False

    # Loading and saving

    def load(self):
        """Load the file. Returns False if it was unreadable and has been reset."""
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return True
        except (OSError, ValueError):
            return self._reset_corrupt()
        try:
            if data.get("version") != FILE_VERSION:
                raise ValueError("unsupported history version")
            entries = [_from_dict(item) for item in data["entries"]]
            next_number = int(data["next_number"])
        except (AttributeError, KeyError, TypeError, ValueError, ArithmeticError):
            return self._reset_corrupt()
        highest = max((e.number for e in entries), default=0)
        self._replace(entries, max(next_number, highest + 1))
        return True

    def save(self):
        data = {
            "version": FILE_VERSION,
            "next_number": self.next_number,
            "entries": [_to_dict(e) for e in self.entries_chronological()],
        }
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            GLib.file_set_contents(self.path, json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"))
        except (OSError, GLib.Error) as err:
            self.emit("save-failed", str(err))
            return False
        return True

    def _reset_corrupt(self):
        try:
            os.replace(self.path, self.path + ".bak")
        except OSError:
            pass
        self._replace([], 1)
        self.was_reset = True
        return False

    # Queries

    def entries_chronological(self):
        n = self.model.get_n_items()
        return [self.model.get_item(i) for i in range(n - 1, -1, -1)]

    def find(self, number):
        index = self._index_of(number)
        return None if index is None else self.model.get_item(index)

    # Changes (each one saves)

    def add(self, value, unit_code, time, scale_name):
        entry = HistoryEntry(self.next_number, "", time, value, unit_code, scale_name)
        self.next_number += 1
        self.model.insert(0, entry)
        self.save()
        return entry

    def update(self, number, value, unit_code, time):
        entry = self.find(number)
        if entry is None:
            return
        entry.value = value
        entry.unit_code = unit_code
        entry.time = time
        self.save()

    def set_note(self, number, note):
        entry = self.find(number)
        if entry is None or entry.note == note:
            return
        entry.note = note
        self.save()

    def delete(self, number):
        index = self._index_of(number)
        if index is None:
            return None
        removed = Removed(_to_dict(self.model.get_item(index)))
        self.model.remove(index)
        self.save()
        return removed

    def undo_delete(self, removed):
        entry = _from_dict(removed.entry)
        if self._index_of(entry.number) is not None:
            return
        # The model is newest (highest number) first.
        position = self.model.get_n_items()
        for i in range(self.model.get_n_items()):
            if self.model.get_item(i).number < entry.number:
                position = i
                break
        self.model.insert(position, entry)
        self.save()

    def clear(self):
        snapshot = Snapshot(tuple(_to_dict(e) for e in self.entries_chronological()), self.next_number)
        self._replace([], 1)
        self.save()
        return snapshot

    def restore(self, snapshot):
        self._replace([_from_dict(d) for d in snapshot.entries], snapshot.next_number)
        self.save()

    def _replace(self, chronological, next_number):
        self.model.splice(0, self.model.get_n_items(), list(reversed(chronological)))
        self.next_number = next_number

    def _index_of(self, number):
        for i in range(self.model.get_n_items()):
            if self.model.get_item(i).number == number:
                return i
        return None
