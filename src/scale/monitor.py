# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

"""Finds scales, owns the single reader thread, and exposes state to the UI."""
import queue
import threading
from dataclasses import dataclass

from gi.repository import Gio, GLib, GObject

from .backend import ScaleError, ScaleGoneError, ScaleIOError, ScalePermissionError
from .protocol import parse_report, tare_report

SEARCHING = "searching"
NO_PERMISSION = "no-permission"
READING = "reading"
ERROR = "error"


class ScaleItem(GObject.Object):
    __gtype_name__ = "HowHeavyScaleItem"

    title = GObject.Property(type=str, default="")

    def __init__(self, info, title):
        super().__init__(title=title)
        self.info = info


def titled(infos):
    """[(info, title)] where repeated names get " (2)", " (3)" suffixes."""
    counts = {}
    result = []
    for info in infos:
        counts[info.name] = counts.get(info.name, 0) + 1
        n = counts[info.name]
        result.append((info, info.name if n == 1 else f"{info.name} ({n})"))
    return result


def _failure(err):
    if isinstance(err, ScalePermissionError):
        return NO_PERMISSION, ""
    if isinstance(err, ScaleGoneError):
        return SEARCHING, ""
    return ERROR, str(err) or "USB error"


@dataclass
class _Worker:
    thread: threading.Thread
    stop: threading.Event
    tare: queue.SimpleQueue


class ScaleMonitor(GObject.Object):
    __gtype_name__ = "HowHeavyScaleMonitor"
    __gsignals__ = {"tare-result": (GObject.SignalFlags.RUN_LAST, None, (bool,))}

    state = GObject.Property(type=str, default=SEARCHING)
    error_message = GObject.Property(type=str, default="")
    reading = GObject.Property(type=object)  # protocol.Reading or None
    selected = GObject.Property(type=object)  # ScaleItem or None

    def __init__(self, backend, poll_seconds=2.0, read_timeout_ms=1000):
        super().__init__()
        self.backend = backend
        self.poll_seconds = poll_seconds
        self.read_timeout_ms = read_timeout_ms
        self.scales = Gio.ListStore(item_type=ScaleItem)
        self._source_id = 0
        self._generation = 0
        self._worker = None

    # Lifecycle

    def start(self):
        self.poll()
        self._source_id = GLib.timeout_add(int(self.poll_seconds * 1000), self._on_timeout)

    def stop(self):
        if self._source_id:
            GLib.source_remove(self._source_id)
            self._source_id = 0
        self._stop_worker()

    def _on_timeout(self):
        self.poll()
        return GLib.SOURCE_CONTINUE

    # Public operations

    def poll(self):
        """Enumerate scales; select, reselect, or retry as needed."""
        try:
            infos = self.backend.enumerate()
        except ScaleIOError as err:
            self._stop_worker()
            self.reading = None
            self._set_state(ERROR, str(err))
            return
        self._sync_scales(infos)
        items = self._items()
        selected = self.selected
        if selected is None or selected.info.key not in [i.info.key for i in items]:
            self._select(items[0] if items else None)
        elif self._worker is None:
            self._start_worker(selected.info)

    def select(self, item):
        if item is not None and self.selected is not None and item.info.key == self.selected.info.key:
            return
        self._select(item)

    def request_tare(self):
        if self._worker is not None:
            self._worker.tare.put(True)

    # Internals (main thread)

    def _items(self):
        return [self.scales.get_item(i) for i in range(self.scales.get_n_items())]

    def _sync_scales(self, infos):
        wanted = titled(infos)
        if [(item.info, item.title) for item in self._items()] == wanted:
            return
        existing = {(item.info, item.title): item for item in self._items()}
        self.scales.splice(0, self.scales.get_n_items(),
                           [existing.get((info, title)) or ScaleItem(info, title) for info, title in wanted])
        if self.selected is not None:
            match = next((i for i in self._items() if i.info.key == self.selected.info.key), None)
            if match is not None and match is not self.selected:
                self.selected = match  # same device, new item; reader keeps running

    def _select(self, item):
        self._stop_worker()
        self.selected = item
        self.reading = None
        if item is None:
            self._set_state(SEARCHING)
        else:
            self._start_worker(item.info)

    def _set_state(self, state, message=""):
        if self.error_message != message:
            self.error_message = message
        if self.state != state:
            self.state = state

    def _start_worker(self, info):
        self._generation += 1
        stop = threading.Event()
        tare = queue.SimpleQueue()
        thread = threading.Thread(
            target=self._run, args=(info, self._generation, stop, tare),
            name="how-heavy-reader", daemon=True,
        )
        self._worker = _Worker(thread, stop, tare)
        thread.start()

    def _stop_worker(self):
        worker, self._worker = self._worker, None
        if worker is None:
            return
        self._generation += 1  # drop anything the old thread already queued
        worker.stop.set()
        worker.thread.join(timeout=5)

    def _post(self, generation, callback, *args):
        def run():
            if generation == self._generation:
                callback(*args)
            return GLib.SOURCE_REMOVE
        GLib.idle_add(run)

    def _on_reading(self, reading):
        self.reading = reading

    def _on_worker_failed(self, state, message):
        self._worker = None
        self.reading = None
        self._set_state(state, message)

    # Reader thread

    def _run(self, info, generation, stop, tare):
        try:
            handle = self.backend.open(info)
        except ScaleError as err:
            self._post(generation, self._on_worker_failed, *_failure(err))
            return
        outcome = None
        try:
            self._post(generation, self._set_state, READING)
            discarded = False
            while not stop.is_set():
                while not tare.empty():
                    tare.get()
                    try:
                        handle.write_control(tare_report(info.vid, info.pid))
                        ok = True
                    except ScaleGoneError:
                        self._post(generation, self.emit, "tare-result", False)
                        raise
                    except ScaleError:
                        ok = False
                    self._post(generation, self.emit, "tare-result", ok)
                data = handle.read(self.read_timeout_ms)
                if data is None:
                    continue
                if not discarded:  # usbscale's WEIGH_COUNT: the first report may be stale
                    discarded = True
                    continue
                reading = parse_report(data)
                if reading is not None:
                    self._post(generation, self._on_reading, reading)
        except ScaleError as err:
            outcome = _failure(err)
        except Exception as err:  # never leave a frozen reading on screen
            outcome = ERROR, str(err) or type(err).__name__
        finally:
            handle.close()
        if outcome is not None:
            self._post(generation, self._on_worker_failed, *outcome)
