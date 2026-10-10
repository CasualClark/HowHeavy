# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from how_heavy.history.store import HistoryStore

EDT = timezone(timedelta(hours=-4))
T0 = datetime(2026, 10, 5, 13, 0, tzinfo=EDT)


@pytest.fixture
def path(tmp_path):
    return str(tmp_path / "how-heavy" / "history.json")


def numbers(store):
    return [store.model.get_item(i).number for i in range(store.model.get_n_items())]


def add(store, value="9.8"):
    return store.add(Decimal(value), 11, T0, "Stamps.com Model 510 5LB Scale")


def test_missing_file_loads_empty(path):
    store = HistoryStore(path)
    assert store.load() is True
    assert store.model.get_n_items() == 0
    assert store.next_number == 1


def test_first_save_creates_the_data_folder(path):
    store = HistoryStore(path)
    add(store)
    assert os.path.exists(path)


def test_rows_are_numbered_and_newest_first(path):
    store = HistoryStore(path)
    for value in ("1.0", "2.0", "3.0"):
        add(store, value)
    assert numbers(store) == [3, 2, 1]
    assert [e.number for e in store.entries_chronological()] == [1, 2, 3]


def test_save_and_reload_round_trip(path):
    store = HistoryStore(path)
    entry = add(store, "35.4")
    store.set_note(entry.number, "book 1 📦")
    again = HistoryStore(path)
    assert again.load() is True
    loaded = again.find(1)
    assert (loaded.note, loaded.value, loaded.unit_code, loaded.time, loaded.scale_name) == (
        "book 1 📦", Decimal("35.4"), 11, T0, "Stamps.com Model 510 5LB Scale")
    assert str(loaded.value) == "35.4"


def test_numbering_continues_across_restarts(path):
    store = HistoryStore(path)
    add(store)
    add(store)
    store.delete(2)
    again = HistoryStore(path)
    again.load()
    assert add(again).number == 3


def test_update_changes_weight_and_time(path):
    store = HistoryStore(path)
    add(store, "9.8")
    later = T0 + timedelta(seconds=30)
    store.update(1, Decimal("16.2"), 11, later)
    entry = store.find(1)
    assert (entry.value, entry.time) == (Decimal("16.2"), later)


@pytest.mark.parametrize("content", [
    "not json",
    "[]",
    '{"version": 99, "next_number": 1, "entries": []}',
    '{"version": 1, "next_number": 2, "entries": [{"number": 1}]}',
    '{"version": 1, "next_number": 2, "entries": [{"number": 1, "note": "", '
    '"time": "2026-10-05T13:00:00", "value": "1", "unit_code": 11, "scale_name": ""}]}',
    '{"version": 1, "next_number": 2, "entries": [{"number": 1, "note": "", '
    '"time": "2026-10-05T13:00:00-04:00", "value": "abc", "unit_code": 11, "scale_name": ""}]}',
])
def test_unreadable_file_is_backed_up_and_reset(path, content):
    os.makedirs(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    store = HistoryStore(path)
    assert store.load() is False
    assert store.was_reset
    assert store.model.get_n_items() == 0
    with open(path + ".bak", encoding="utf-8") as f:
        assert f.read() == content


def test_clear_resets_numbering_and_undo_restores(path):
    store = HistoryStore(path)
    add(store)
    add(store)
    snapshot = store.clear()
    assert numbers(store) == []
    assert store.next_number == 1
    store.restore(snapshot)
    assert numbers(store) == [2, 1]
    assert store.next_number == 3
    again = HistoryStore(path)
    again.load()
    assert numbers(again) == [2, 1]


def test_delete_and_undo_puts_the_row_back_in_place(path):
    store = HistoryStore(path)
    for _ in range(3):
        add(store)
    store.set_note(2, "middle")
    removed = store.delete(2)
    assert numbers(store) == [3, 1]
    add(store)  # a new row arriving before undo must survive it
    store.undo_delete(removed)
    assert numbers(store) == [4, 3, 2, 1]
    assert store.find(2).note == "middle"


def test_delete_of_unknown_number_returns_none(path):
    store = HistoryStore(path)
    assert store.delete(5) is None


def test_save_failure_keeps_data_in_memory_and_signals(tmp_path):
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("")
    store = HistoryStore(str(blocker / "history.json"))
    errors = []
    store.connect("save-failed", lambda _store, message: errors.append(message))
    add(store)
    assert store.model.get_n_items() == 1
    assert len(errors) == 1


def test_file_format(path):
    store = HistoryStore(path)
    add(store, "9.8")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    assert data == {
        "version": 1,
        "next_number": 2,
        "entries": [{
            "number": 1, "note": "", "time": "2026-10-05T13:00:00-04:00", "value": "9.8",
            "unit_code": 11, "scale_name": "Stamps.com Model 510 5LB Scale",
        }],
    }
